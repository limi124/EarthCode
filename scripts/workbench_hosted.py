"""Optional server-side relay for one operator-configured chat model."""

from http.client import HTTPException
import json
import os
import re
import secrets
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from workbench_community import NoRedirect, token_digest

MODEL_ID = "earth-code"
MAX_BODY = 128_000
MAX_REPLY = 2_000_000
TICKET = re.compile(r"[A-Za-z0-9_-]{43}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS official_usage(
    id TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id),
    created INTEGER NOT NULL, status TEXT NOT NULL, tokens INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS official_usage_time ON official_usage(created);
CREATE INDEX IF NOT EXISTS official_usage_account ON official_usage(account,created);
CREATE INDEX IF NOT EXISTS official_usage_pending ON official_usage(status,created);
"""


class HostedError(ValueError):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def limit(name, default, maximum):
    variable = "EARTHCODE_HOSTED_" + name
    value = os.getenv(variable, str(default)).strip()
    if not re.fullmatch(r"[0-9]{1,9}", value) or not 1 <= int(value) <= maximum:
        raise ValueError(f"{variable} 须设为 1 到 {maximum} 之间的整数。")
    return int(value)


def session_account(db, digest, now):
    session = db.execute("SELECT account,email_verified FROM sessions WHERE digest=? AND expires>?",
                         (digest, now)).fetchone()
    if not session:
        raise HostedError("请登录社区后再使用官方模型。", 401)
    if not session["email_verified"]:
        raise HostedError("请使用邮箱验证码完成验证，本机试用账号无法使用官方模型。", 403)
    return session["account"]


class HostedGateway:
    def __init__(self, community, dev=False):
        self.community = community
        self.url = os.getenv("EARTHCODE_HOSTED_UPSTREAM", "").strip()
        self.model = os.getenv("EARTHCODE_HOSTED_MODEL", "").strip()
        self._key = os.getenv("EARTHCODE_HOSTED_KEY", "").strip()
        try:
            url = urlsplit(self.url)
            valid = (url.hostname and url.username is None and url.password is None and not url.query
                     and not url.fragment and url.port != 0 and not re.search(r"[\s\\\x00-\x1f\x7f]", self.url))
            if dev:
                valid = valid and url.scheme == "http" and url.hostname in {"127.0.0.1", "::1", "localhost"}
            else:
                valid = valid and url.scheme == "https"
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("官方模型请配置完整 HTTPS 接口地址，隔离测试仅支持本机 HTTP。")
        if not re.fullmatch(r"[\x21-\x7e]{1,256}", self.model) or not re.fullmatch(r"[\x21-\x7e]{1,4096}", self._key):
            raise ValueError("请在服务端配置有效的官方模型名称和密钥。")
        self.daily = limit("DAILY_LIMIT", 30, 100_000)
        self.site_daily = limit("SITE_DAILY_LIMIT", 300, 10_000_000)
        self.per_minute = limit("PER_MINUTE", 6, 600)
        self.concurrent = limit("MAX_CONCURRENT", 3, 100)
        self.output = limit("MAX_OUTPUT_TOKENS", 2048, 32_768)
        self._tickets = {}
        self._lock = Lock()
        with community.connect() as db:
            db.executescript(SCHEMA)

    def quota(self, account):
        now = int(time.time())
        midnight = now - (now + 8 * 3600) % 86400
        with self.community.connect() as db:
            used = db.execute("SELECT COUNT(*) FROM official_usage WHERE account=? AND created>=?",
                              (account, midnight)).fetchone()[0]
            total = db.execute("SELECT COUNT(*) FROM official_usage WHERE created>=?", (midnight,)).fetchone()[0]
        return {"limit": self.daily, "used": used, "available": max(0, min(self.daily-used, self.site_daily-total))}

    def ticket(self, token):
        if not isinstance(token, str) or not TICKET.fullmatch(token):
            raise HostedError("请先登录社区。", 401)
        session = token_digest(token)
        with self.community.connect() as db:
            session_account(db, session, int(time.time()))
        # A turn can make several tool calls. Keep only digests in memory.
        raw = secrets.token_urlsafe(32)
        with self._lock:
            now = time.monotonic()
            self._tickets = {key: item for key, item in self._tickets.items() if item[1] > now}
            if len(self._tickets) >= 4096 or sum(s == session for s, _ in self._tickets.values()) >= 60:
                raise HostedError("官方模型会话过多，请稍后再试。", 429)
            self._tickets[token_digest(raw)] = (session, now + 600)
        return {"ticket": raw, "model": MODEL_ID}

    def _reserve(self, ticket):
        if not isinstance(ticket, str) or not TICKET.fullmatch(ticket):
            raise HostedError("官方模型票据无效。", 401)
        with self.community.connect() as db:
            # Serialize admission across threads, then release the DB before network I/O.
            db.execute("BEGIN IMMEDIATE")
            with self._lock:
                session, expiry = self._tickets.get(token_digest(ticket), (None, 0))
                if not session or expiry <= time.monotonic():
                    raise HostedError("官方模型票据已失效，请重新发送。", 401)
            now = int(time.time())
            account = session_account(db, session, now)
            midnight = now - (now + 8 * 3600) % 86400
            # Reclaim reservations abandoned when the service was stopped.
            db.execute("UPDATE official_usage SET status='expired' WHERE status='pending' AND created<?", (now - 300,))
            today = db.execute("SELECT COUNT(*) FROM official_usage WHERE created>=?", (midnight,)).fetchone()[0]
            if today >= self.site_daily:
                raise HostedError("全站官方模型今日调用已达上限，北京时间零点重置。", 429)
            personal = db.execute("SELECT COUNT(*) FROM official_usage WHERE account=? AND created>=?",
                                  (account, midnight)).fetchone()[0]
            if personal >= self.daily:
                raise HostedError("你的官方模型今日调用已达上限，北京时间零点重置。", 429)
            recent = db.execute("SELECT COUNT(*) FROM official_usage WHERE account=? AND created>?",
                                (account, now - 60)).fetchone()[0]
            if recent >= self.per_minute:
                raise HostedError("官方模型调用过于频繁，请稍候再试。", 429)
            active = db.execute("SELECT account FROM official_usage WHERE status='pending'").fetchall()
            if any(row["account"] == account for row in active):
                raise HostedError("你的上一条官方模型请求仍在处理。", 429)
            if len(active) >= self.concurrent:
                raise HostedError("官方模型当前并发已满，请稍后再试。", 429)
            identifier = secrets.token_hex(16)
            db.execute("INSERT INTO official_usage(id,account,created,status) VALUES(?,?,?,'pending')",
                       (identifier, account, now))
            return identifier

    def _body(self, payload):
        if not isinstance(payload, dict) or payload.get("model") != MODEL_ID or payload.get("n", 1) != 1:
            raise HostedError("只支持单条官方模型响应。", 400)
        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages or not all(isinstance(m, dict) for m in messages):
            raise HostedError("模型消息格式无效。", 400)
        requested = payload.get("max_completion_tokens", payload.get("max_tokens", self.output))
        if type(requested) is not int or requested < 1:
            raise HostedError("输出长度须为正整数。", 400)
        allowed = ("messages", "tools", "tool_choice", "parallel_tool_calls", "temperature", "top_p", "stop", "response_format")
        params = {k: payload[k] for k in allowed if k in payload}
        params.update(model=self.model, stream=False, max_tokens=min(requested, self.output))
        try:
            raw = json.dumps(params, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        except (TypeError, ValueError, RecursionError):
            raise HostedError("模型请求格式无效。", 400) from None
        if len(raw) > MAX_BODY:
            raise HostedError("发送给官方模型的上下文过长，请缩短对话。", 413)
        return raw

    def _request(self, body):
        request = Request(self.url, data=body, headers={
            "Authorization": f"Bearer {self._key}", "Content-Type": "application/json", "Accept": "application/json",
        })
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=90) as response:
                raw = response.read(MAX_REPLY + 1)
        except HTTPError as error:
            error.close()
            if error.code == 429:
                raise HostedError("官方模型服务繁忙，请稍后再试。", 503) from None
            raise HostedError("官方模型服务未能处理请求，请联系管理员。", 502) from None
        except TimeoutError:
            raise HostedError("官方模型响应超时。", 504) from None
        except (OSError, HTTPException, ValueError):
            raise HostedError("暂时无法连接官方模型服务。", 502) from None
        if len(raw) > MAX_REPLY:
            raise HostedError("官方模型响应过大。", 502)
        return normalize_reply(raw, self.output)

    def reply(self, ticket, payload):
        body = self._body(payload)
        identifier = self._reserve(ticket)
        status, tokens = "error", 0
        try:
            result = self._request(body)
            tokens = result["usage"]["total_tokens"]
            status = "ok"
            return result
        except HostedError as error:
            status = f"error_{error.status}"
            raise
        finally:
            with self.community.connect() as db:
                db.execute("UPDATE official_usage SET status=?,tokens=? WHERE id=?", (status, tokens, identifier))


def normalize_reply(raw, output_limit):
    """Return only ordinary chat fields, with a public model name and our own ID."""
    try:
        reply = json.loads(raw)
        choice, = reply["choices"]
        source = choice["message"]
        content, tools = source.get("content"), source.get("tool_calls")
        if (content is not None and not isinstance(content, str)) or not (content or tools):
            raise ValueError
        message = {"role": "assistant", "content": content}
        if tools:
            if not isinstance(tools, list) or not all(isinstance(t, dict) and t.get("type") == "function"
                    and isinstance(t.get("id"), str) and isinstance(t["function"]["name"], str)
                    and isinstance(t["function"]["arguments"], str) for t in tools):
                raise ValueError
            message["tool_calls"] = tools
        finish = choice.get("finish_reason") or ("tool_calls" if tools else "stop")
        if finish not in {"stop", "length", "tool_calls", "content_filter"}:
            raise ValueError
        counts = reply.get("usage") or {}
        usage = {k: counts.get(k, 0) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
        if not all(type(n) is int and 0 <= n < 1_000_000_000 for n in usage.values()):
            raise ValueError
        if usage["completion_tokens"] > output_limit:
            raise ValueError
        usage["total_tokens"] = max(usage["total_tokens"], usage["prompt_tokens"] + usage["completion_tokens"])
        result = {"id": "chatcmpl-" + secrets.token_hex(12), "object": "chat.completion", "created": int(time.time()),
                  "model": MODEL_ID, "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": usage}
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
        return result
    except (TypeError, KeyError, AttributeError, ValueError, RecursionError):
        raise HostedError("官方模型响应格式无效。", 502) from None


def events(reply):
    """Adapt one completed chat response to OpenAI-compatible server-sent events."""
    base = {k: reply[k] for k in ("id", "created", "model")}
    base["object"] = "chat.completion.chunk"
    choice = reply["choices"][0]
    delta = dict(choice["message"])
    if "tool_calls" in delta:
        delta["tool_calls"] = [dict(tool, index=i) for i, tool in enumerate(delta["tool_calls"])]
    chunks = (
        dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": None}]),
        dict(base, choices=[{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}]),
        dict(base, choices=[], usage=reply["usage"]),
    )
    return ("".join("data: " + json.dumps(c, ensure_ascii=False) + "\n\n" for c in chunks) + "data: [DONE]\n\n").encode()
