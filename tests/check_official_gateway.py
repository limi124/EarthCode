"""Optional model relay contract. All accounts and the upstream server are local fixtures."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import workbench_hosted as hosted
from workbench_community import Community, token_digest


class Clock:
    # Start two minutes before midnight in UTC+8.
    now = 20_000 * 86400 - 8 * 3600 - 120

    @classmethod
    def time(cls):
        return cls.now

    monotonic = time


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer " + self.server.key
        assert data["model"] == "fixture" and not data["stream"]
        assert data["max_tokens"] == 128 and "user" not in data
        self.server.calls += 1
        mode = data["messages"][-1]["content"]
        if mode == "wait":
            self.server.started.set()
            assert self.server.resume.wait(10)
        if mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "/blocked")
            self.end_headers()
            return
        message = {"role": "assistant", "content": "完成"}
        if mode == "tool":
            message = {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call1", "type": "function", "function": {"name": "inspect", "arguments": "{}"}}]}
        result = {"choices": [{"message": message}], "model": "fixture",
                  "usage": {"prompt_tokens": 8, "completion_tokens": 3}}
        if mode == "bad":
            result = {"error": self.server.key}
        raw = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def rejected(status, func, *args):
    try:
        func(*args)
    except hosted.HostedError as error:
        assert error.status == status and str(error)
        assert os.environ["EARTHCODE_HOSTED_KEY"] not in str(error)
        return str(error)
    raise AssertionError(f"Expected HTTP {status}")


def check(folder, provider):
    community = Community(folder)

    def signin(index, verified=True):
        token = secrets.token_urlsafe(32)
        with community.connect() as db:
            account = db.execute("INSERT INTO accounts(email,name) VALUES(?,?)",
                                 (f"person{index}@example.invalid", "Test")).lastrowid
            db.execute("INSERT INTO sessions(digest,account,expires,email_verified) VALUES(?,?,?,?)",
                       (token_digest(token), account, Clock.now + 3600, verified))
        return token

    try:
        hosted.HostedGateway(community)
    except ValueError:
        pass
    else:
        raise AssertionError("Production must refuse plaintext HTTP")
    gateway = hosted.HostedGateway(community, dev=True)
    rejected(401, gateway.ticket, "")
    rejected(403, gateway.ticket, signin(0, False))
    session = signin(1)
    issued = gateway.ticket(session)
    a = issued["ticket"]
    b = gateway.ticket(signin(2))["ticket"]
    c = gateway.ticket(signin(3))["ticket"]
    assert hosted.TICKET.fullmatch(a) and issued["model"] == hosted.MODEL_ID

    def send(ticket, content):
        return gateway.reply(ticket, {"model": hosted.MODEL_ID, "stream": True, "user": "ignored",
                                      "max_tokens": 9999, "messages": [{"role": "user", "content": content}]})

    rejected(401, send, secrets.token_urlsafe(32), "invalid")
    rejected(413, send, a, "x" * hosted.MAX_BODY)
    rejected(400, gateway.reply, a, {"model": "different", "messages": [{}]})
    private = secrets.token_hex(24)
    first = send(a, private)
    assert first["model"] == hosted.MODEL_ID and first["usage"]["total_tokens"] == 11
    assert first["choices"][0]["message"]["content"] == "完成"
    tool = send(a, "tool")
    frames = hosted.events(tool).decode().strip().split("\n\n")
    assert frames[-1] == "data: [DONE]"
    chunks = [json.loads(frame.removeprefix("data: ")) for frame in frames[:-1]]
    assert chunks[0]["choices"][0]["delta"]["tool_calls"][0]["index"] == 0
    assert chunks[1]["choices"][0]["finish_reason"] == "tool_calls"
    assert chunks[2]["usage"] == tool["usage"]
    rejected(502, send, a, "bad")
    assert "频繁" in rejected(429, send, a, "too fast")

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(send, b, "wait")
        try:
            assert provider.started.wait(5)
            assert "上一条" in rejected(429, send, b, "parallel")
            assert "并发" in rejected(429, send, c, "parallel")
        finally:
            provider.resume.set()
        pending.result(timeout=5)
    Clock.now += 61
    rejected(502, send, a, "redirect")
    assert "你的" in rejected(429, send, a, "account cap")
    send(b, "last")
    assert "全站" in rejected(429, send, c, "site cap")
    assert provider.calls == 6
    Clock.now += 59
    send(a, "new day")
    community.signout(session)
    rejected(401, send, a, "signed out")
    Clock.now += 600
    rejected(401, send, b, "expired")

    with community.connect() as db:
        rows = db.execute("SELECT * FROM official_usage").fetchall()
        assert len(rows) == provider.calls == 7
        assert sum(r["status"] == "ok" for r in rows) == 5
        assert sum(r["tokens"] for r in rows) == 55
        assert sum(r["status"] == "error_502" for r in rows) == 2
        dump = "\n".join(db.iterdump())
        assert all(secret not in dump for secret in (a, b, c, session, private, provider.key))


def main():
    with TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), Provider) as provider:
        provider.key = secrets.token_hex(24)
        provider.calls = 0
        provider.started, provider.resume = Event(), Event()
        env = {
            "EARTHCODE_HOSTED_UPSTREAM": f"http://127.0.0.1:{provider.server_port}/v1/chat/completions",
            "EARTHCODE_HOSTED_MODEL": "fixture",
            "EARTHCODE_HOSTED_KEY": provider.key,
            "EARTHCODE_HOSTED_MAX_OUTPUT_TOKENS": "128",
            "EARTHCODE_HOSTED_DAILY_LIMIT": "4",
            "EARTHCODE_HOSTED_SITE_DAILY_LIMIT": "6",
            "EARTHCODE_HOSTED_PER_MINUTE": "3",
            "EARTHCODE_HOSTED_MAX_CONCURRENT": "1",
        }
        worker = Thread(target=provider.serve_forever, daemon=True)
        worker.start()
        try:
            with patch.dict(os.environ, env, clear=True), patch.object(hosted, "time", Clock):
                check(Path(folder), provider)
        finally:
            provider.shutdown()
            worker.join()
    print("PASS: verified sessions, ticket expiry, private relay, SSE tools, quotas, concurrency and UTC+8 reset")


if __name__ == "__main__":
    main()
