"""Local map community, account sessions, and optional SMTP sign-in."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import hmac
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


SCHEMA = """
CREATE TABLE IF NOT EXISTS codes(
    email TEXT PRIMARY KEY, salt TEXT NOT NULL, digest TEXT NOT NULL,
    issued INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS accounts(
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    affiliation TEXT NOT NULL DEFAULT '', registered_at INTEGER NOT NULL DEFAULT 0,
    last_active INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions(
    digest TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id), expires INTEGER NOT NULL,
    email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS posts(
    id INTEGER PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts(id),
    title TEXT NOT NULL, description TEXT NOT NULL, image BLOB NOT NULL, created INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'map', tags TEXT NOT NULL DEFAULT '',
    solved INTEGER NOT NULL DEFAULT 0, moderated_at INTEGER NOT NULL DEFAULT 0,
    moderator INTEGER REFERENCES accounts(id)
);
CREATE TABLE IF NOT EXISTS post_likes(
    post INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    account INTEGER NOT NULL REFERENCES accounts(id), PRIMARY KEY(post,account)
);
CREATE TABLE IF NOT EXISTS comments(
    id INTEGER PRIMARY KEY, post INTEGER NOT NULL REFERENCES posts(id),
    account INTEGER NOT NULL REFERENCES accounts(id), text TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_post ON comments(post,id);
CREATE INDEX IF NOT EXISTS posts_created ON posts(created);
"""
BEIJING = timezone(timedelta(hours=8))
COOKIE_NAME = "research_community"
SESSION_AGE = 7 * 24 * 3600
MAX_MAP_BYTES = 6_000_000
MAX_HUB_BODY = 8_020_000


class LoginRequired(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, msg, headers, new_url):
        return None


def shared_origin(value):
    parts = urlsplit(value)
    if (not parts.hostname or parts.username or parts.password or parts.query or parts.fragment
            or parts.path not in {"", "/"}
            or (parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in {"localhost","127.0.0.1","::1"}))):
        raise ValueError("共享社区地址须为 HTTPS 站点根地址，本机测试可用 HTTP。")
    return value.rstrip("/")


def shared_request(origin, parts, body, token):
    route = "/".join(parts)
    allowed = {"account", "profile", "feed", "code", "signin", "signout", "publish",
               "registration-stats", "admin/dashboard", "hosted-ticket"}
    post_routes = {"comments", "map", "remove", "like", "solve", "moderate"}
    if route not in allowed and not (
            len(parts) == 2 and parts[0] in post_routes and re.fullmatch(r"[1-9][0-9]{0,17}", parts[1])):
        raise FileNotFoundError("社区页面不存在。")
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        headers["Cookie"] = f"{COOKIE_NAME}={token}"
    request = Request(origin + "/api/community/" + route, data=body, headers=headers)
    try:
        try:
            result = build_opener(NoRedirect()).open(request, timeout=30)
        except HTTPError as error:
            if 400 <= error.code < 500:
                result = error
            else:
                raise
        with result:
            expected = "image/png" if parts[0] == "map" and result.code == 200 else "application/json"
            if result.headers.get_content_type() != expected:
                raise ValueError("共享社区返回了无效响应。")
            data = result.read(MAX_MAP_BYTES + 1)
            if len(data) > MAX_MAP_BYTES:
                raise ValueError("共享社区响应过大。")
            cookie = result.headers.get("Set-Cookie", "") if route in {"signin","signout"} else ""
            match = re.match(rf"^{COOKIE_NAME}=([A-Za-z0-9_-]{{43}}|);", cookie)
            return data, result.headers.get("Content-Type"), result.code, match[1] if match else None
    except (URLError, TimeoutError) as error:
        raise ValueError("暂时无法连接共享社区，请稍后重试。") from error


def account_email(value):
    email = str(value).strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[a-z0-9._+%-]+@[a-z0-9.-]+\.[a-z]{2,63}", email):
        raise ValueError("请输入有效的邮箱地址。")
    return email


def text_field(value, label, maximum, optional=False):
    text = str(value).strip() if isinstance(value, str) else ""
    if len(text) > maximum or (not text and not optional):
        raise ValueError(f"{label}需填写，最多 {maximum} 字。" if not optional else f"{label}最多 {maximum} 字。")
    return text


def token_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def code_digest(code, salt):
    return hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(salt), 180_000).hex()


class Community:
    def __init__(self, folder):
        self.database = folder / "community.sqlite3"
        self._smtp_password = os.environ.get("RESEARCH_SMTP_PASSWORD", "")
        admin = os.environ.get("RESEARCH_COMMUNITY_ADMIN_EMAIL", "").strip()
        self._admin_email = account_email(admin) if admin else ""
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            for table in ("codes", "sessions"):
                if not any(row["name"] == "email_verified" for row in db.execute(f"PRAGMA table_info({table})")):
                    db.execute(f"ALTER TABLE {table} ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
            acc_cols = {row["name"] for row in db.execute("PRAGMA table_info(accounts)")}
            if "affiliation" not in acc_cols:
                db.execute("ALTER TABLE accounts ADD COLUMN affiliation TEXT NOT NULL DEFAULT ''")
            for field in ("registered_at", "last_active"):
                if field not in acc_cols:
                    db.execute(f"ALTER TABLE accounts ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0")
            post_cols = {row["name"] for row in db.execute("PRAGMA table_info(posts)")}
            if "kind" not in post_cols:
                db.execute("ALTER TABLE posts ADD COLUMN kind TEXT NOT NULL DEFAULT 'map'")
            if "tags" not in post_cols:
                db.execute("ALTER TABLE posts ADD COLUMN tags TEXT NOT NULL DEFAULT ''")
            for field in ("solved", "moderated_at"):
                if field not in post_cols:
                    db.execute(f"ALTER TABLE posts ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0")
            if "moderator" not in post_cols:
                db.execute("ALTER TABLE posts ADD COLUMN moderator INTEGER REFERENCES accounts(id)")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=15)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    @property
    def local_code(self):
        return not os.environ.get("RESEARCH_SMTP_HOST")

    @staticmethod
    def _touch(db, account_id):
        db.execute("UPDATE accounts SET last_active=? WHERE id=?", (int(time.time()), account_id))

    def request_code(self, email):
        email = account_email(email)
        now = int(time.time())
        salt, code = secrets.token_hex(16), f"{secrets.randbelow(1_000_000):06d}"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT issued FROM codes WHERE email = ?", (email,)).fetchone()
            if existing and existing["issued"] > now - 60:
                raise ValueError("请等待 60 秒再获取验证码。")
            if db.execute("SELECT count(*) FROM codes WHERE issued > ?", (now - 600,)).fetchone()[0] >= 24:
                raise ValueError("验证码请求频率过高，请稍后再试。")
            db.execute("DELETE FROM codes WHERE issued <= ?", (now - 600,))
            db.execute("INSERT OR REPLACE INTO codes(email,salt,digest,issued,email_verified) VALUES(?,?,?,?,?)",
                       (email, salt, code_digest(code, salt), now, int(not self.local_code)))
        if self.local_code:
            return {"message": "本机试用验证码已生成。", "local_code": code}
        try:
            self.email_code(email, code)
        except (OSError, ValueError, smtplib.SMTPException) as error:
            with self.connect() as db:
                db.execute("DELETE FROM codes WHERE email = ? AND salt = ?", (email, salt))
            raise ValueError("验证码发送失败。请检查 SMTP 连接和发件人配置。") from error
        return {"message": "验证码已发送到邮箱，10 分钟内有效。"}

    def email_code(self, email, code):
        host = os.environ["RESEARCH_SMTP_HOST"]
        sender = os.environ.get("RESEARCH_SMTP_FROM", "")
        username = os.environ.get("RESEARCH_SMTP_USER")
        if not sender:
            raise ValueError("缺少 SMTP 发件人。")
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = sender, email, "地理研究工作台登录验证码"
        message.set_content(f"你的登录验证码是 {code}，10 分钟内有效。")
        with smtplib.SMTP_SSL(host, int(os.environ.get("RESEARCH_SMTP_PORT", "465")),
                              timeout=12, context=ssl.create_default_context()) as mail:
            if username:
                mail.login(username, self._smtp_password)
            mail.send_message(message)

    def signin(self, email, code, name, affiliation=""):
        email = account_email(email)
        code = str(code).strip()
        if not re.fullmatch(r"[0-9]{6}", code):
            raise ValueError("请输入六位验证码。")
        name = text_field(name, "昵称", 30, optional=True)
        affiliation = text_field(affiliation, "学校或单位", 60, optional=True)
        now = int(time.time())
        token = secrets.token_urlsafe(32)
        accepted = False
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            challenge = db.execute("SELECT * FROM codes WHERE email = ?", (email,)).fetchone()
            if challenge and challenge["issued"] > now - 600 and challenge["attempts"] < 5:
                accepted = hmac.compare_digest(code_digest(code, challenge["salt"]), challenge["digest"])
                if accepted:
                    # Retain the issuance timestamp to enforce resend limits after use.
                    db.execute("UPDATE codes SET attempts = 5 WHERE email = ?", (email,))
                    row = db.execute("SELECT id,name,affiliation FROM accounts WHERE email = ?", (email,)).fetchone()
                    if row is None:
                        nickname = name or f"地理研究者 {secrets.token_hex(3)}"
                        account_id = db.execute(
                            "INSERT INTO accounts(email,name,affiliation,registered_at,last_active) VALUES(?,?,?,?,?)",
                            (email, nickname, affiliation, now, now),
                        ).lastrowid
                        account = {"id": account_id, "name": nickname, "affiliation": affiliation}
                    else:
                        account = dict(row)
                        self._touch(db, account["id"])
                        if affiliation and not account["affiliation"]:
                            db.execute("UPDATE accounts SET affiliation = ? WHERE id = ?", (affiliation, account["id"]))
                            account["affiliation"] = affiliation
                    db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
                    email_verified = challenge["email_verified"]
                    db.execute("INSERT INTO sessions(digest,account,expires,email_verified) VALUES(?,?,?,?)",
                               (token_digest(token), account["id"], now + SESSION_AGE, email_verified))
                else:
                    db.execute("UPDATE codes SET attempts = attempts + 1 WHERE email = ?", (email,))
        if not accepted:
            raise ValueError("验证码无效或已过期。连续输错五次后，请重新获取。")
        return {"id": account["id"], "name": account["name"], "affiliation": account["affiliation"],
                "email": email,
                "admin": self.is_admin(email, email_verified)}, token

    def update_profile(self, account, name, affiliation):
        name = text_field(name, "昵称", 30)
        affiliation = text_field(affiliation, "学校或单位", 60, optional=True)
        with self.connect() as db:
            db.execute("UPDATE accounts SET name=?, affiliation=?, last_active=? WHERE id=?",
                       (name, affiliation, int(time.time()), account["id"]))
        return {**account, "name": name, "affiliation": affiliation}

    def is_admin(self, email, email_verified):
        return bool(email_verified and not self.local_code and email == self._admin_email)

    def account(self, token, required=False):
        account = None
        if token and len(token) <= 64:
            with self.connect() as db:
                account = db.execute("""SELECT a.id,a.email,a.name,a.affiliation,s.email_verified FROM sessions s JOIN accounts a ON a.id=s.account
                                      WHERE s.digest=? AND s.expires>?""", (token_digest(token), int(time.time()))).fetchone()
        if not account and required:
            raise LoginRequired("请先登录社区账号。")
        if not account:
            return None
        public = dict(account)
        public["admin"] = self.is_admin(public["email"], public.pop("email_verified"))
        return public

    def registration_stats(self, token):
        if not self.account(token, required=True)["admin"]:
            raise PermissionError("只有社区管理员可以查看注册人数。")
        with self.connect() as db:
            return {"registered": db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]}

    def dashboard(self, token):
        """Seven Beijing calendar days. Active means sign-in, community activity or a successful model call."""
        if not self.account(token, required=True)["admin"]:
            raise PermissionError("只有已验证的社区管理员可以查看用户面板。")
        now = int(time.time())
        today = datetime.fromtimestamp(now, BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
        start = int((today - timedelta(days=6)).timestamp())
        trend = [{"date": (today.date() - timedelta(days=i)).isoformat(), "new": 0, "posts": 0, "calls": 0}
                 for i in range(6, -1, -1)]
        with self.connect() as db:
            db.execute("BEGIN")
            users = [dict(row) for row in db.execute("""
                WITH published AS (
                    SELECT account, COUNT(*) AS total, MAX(created) AS latest
                    FROM posts WHERE moderated_at=0 GROUP BY account
                ), replies AS (
                    SELECT c.account, COUNT(*) AS total, MAX(c.created) AS latest
                    FROM comments c JOIN posts p ON p.id=c.post WHERE p.moderated_at=0 GROUP BY c.account
                )
                SELECT a.id, a.name, a.affiliation, a.registered_at,
                       MAX(a.last_active, COALESCE(p.latest,0), COALESCE(c.latest,0)) AS last_active,
                       COALESCE(p.total,0) AS posts, COALESCE(c.total,0) AS comments
                FROM accounts a LEFT JOIN published p ON p.account=a.id LEFT JOIN replies c ON c.account=a.id
            """)]
            for day, count in db.execute("""
                    SELECT (created-?)/86400, COUNT(*) FROM posts
                    WHERE moderated_at=0 AND created BETWEEN ? AND ? GROUP BY 1""", (start, start, now)):
                trend[day]["posts"] = count

            usage = {}
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='official_usage'").fetchone():
                usage = {row["account"]: row for row in db.execute("""
                    SELECT account, COUNT(*) AS calls, COALESCE(SUM(tokens),0) AS tokens, MAX(created) AS latest
                    FROM official_usage WHERE status='ok' GROUP BY account
                """)}
                for day, count in db.execute("""
                        SELECT (created-?)/86400, COUNT(*) FROM official_usage
                        WHERE status='ok' AND created BETWEEN ? AND ? GROUP BY 1""", (start, start, now)):
                    trend[day]["calls"] = count

        for user in users:
            calls = usage.get(user["id"])
            user["calls"] = calls["calls"] if calls else 0
            user["tokens"] = calls["tokens"] if calls else 0
            if calls:
                user["last_active"] = max(user["last_active"], calls["latest"] or 0)
            if start <= user["registered_at"] <= now:
                trend[(user["registered_at"] - start) // 86400]["new"] += 1
        users.sort(key=lambda user: (user["last_active"], user["id"]), reverse=True)
        return {
            "registered": len(users),
            "active7": sum(start <= u["last_active"] <= now for u in users),
            "new7": sum(day["new"] for day in trend),
            "posts": sum(u["posts"] for u in users),
            "comments": sum(u["comments"] for u in users),
            "contributors": sum(u["posts"] + u["comments"] > 0 for u in users),
            "official_calls": sum(row["calls"] for row in usage.values()),
            "official_tokens": sum(row["tokens"] for row in usage.values()),
            "trend": trend,
            "users": users,
        }

    def signout(self, token):
        if token:
            with self.connect() as db:
                db.execute("DELETE FROM sessions WHERE digest=?", (token_digest(token),))

    def feed(self, viewer):
        with self.connect() as db:
            rows = db.execute("""SELECT p.id,p.title,p.description,p.created,p.kind,p.tags,p.solved,
                         (length(p.image) > 0) AS has_image,
                         a.name AS author, a.affiliation AS author_affiliation,
                         coalesce(p.account=:viewer,0) AS mine,
                         (SELECT count(*) FROM post_likes l WHERE l.post=p.id) AS likes,
                         EXISTS(SELECT 1 FROM post_likes l WHERE l.post=p.id AND l.account=:viewer) AS liked,
                         (SELECT count(*) FROM comments c WHERE c.post=p.id) AS comments
                         FROM posts p JOIN accounts a ON a.id=p.account
                         WHERE p.moderated_at=0 ORDER BY p.id DESC LIMIT 80""",
                         {"viewer": viewer["id"] if viewer else None})
            return [{**row, "liked": bool(row["liked"]), "solved": bool(row["solved"])} for row in rows]

    def post_action(self, account, identifier, action):
        if not account:
            raise PermissionError("请先登录社区账号。")
        if action not in {"like", "solve", "moderate"}:
            raise ValueError("社区操作无效。")
        if action == "moderate" and not self.is_admin(account.get("email"), account.get("admin")):
            raise PermissionError("只有已验证的社区管理员可以下架帖子。")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            post = db.execute("SELECT account,kind,solved FROM posts WHERE id=? AND moderated_at=0",
                              (identifier,)).fetchone()
            if not post:
                raise FileNotFoundError("帖子不存在或已下架。")
            if action == "like":
                pair = (identifier, account["id"])
                liked = not db.execute("DELETE FROM post_likes WHERE post=? AND account=?", pair).rowcount
                if liked:
                    db.execute("INSERT INTO post_likes(post,account) VALUES(?,?)", pair)
                count = db.execute("SELECT COUNT(*) FROM post_likes WHERE post=?", (identifier,)).fetchone()[0]
                result = {"liked": liked, "likes": count}
            elif action == "solve":
                if post["account"] != account["id"]:
                    raise PermissionError("只有作者可以标记解决或重新打开提问。")
                if post["kind"] != "qa":
                    raise ValueError("只有问答帖可以标记为已解决。")
                solved = not post["solved"]
                db.execute("UPDATE posts SET solved=? WHERE id=?", (solved, identifier))
                result = {"solved": solved}
            else:
                db.execute("UPDATE posts SET moderated_at=?, moderator=? WHERE id=?",
                           (int(time.time()), account["id"], identifier))
                result = {"moderated": True}
            self._touch(db, account["id"])
            return {"ok": True, **result}

    def image(self, identifier):
        with self.connect() as db:
            post = db.execute("SELECT image FROM posts WHERE id=? AND moderated_at=0", (identifier,)).fetchone()
        if post is None or not post["image"]:
            raise FileNotFoundError("地图图片不存在。")
        return post["image"]

    def comments(self, identifier):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""SELECT c.id,c.text,c.created,a.name AS author,a.affiliation AS author_affiliation
                       FROM comments c JOIN accounts a ON a.id=c.account JOIN posts p ON p.id=c.post
                       WHERE c.post=? AND p.moderated_at=0 ORDER BY c.id DESC LIMIT 100""",
                       (identifier,))]

    def publish(self, account, title, description, image=b"", kind="map", tags=""):
        kind = str(kind or "map").strip()
        if kind not in {"map", "qa", "discussion", "contribution"}:
            raise ValueError("帖子分类无效。")
        title = text_field(title, "标题", 80)
        description = text_field(description, "内容", 4000, optional=(kind == "map"))
        raw_tags = text_field(tags, "标签", 80, optional=True)
        clean_tags = ",".join(t.strip()[:16] for t in re.split(r"[,，\s]+", raw_tags) if t.strip())[:80]
        if image:
            if len(image) > MAX_MAP_BYTES or not image.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("附带地图预览须为 6 MB 以内的 PNG。")
        elif kind == "map":
            raise ValueError("分享地图作品需要附带地图预览 PNG。")
        with self.connect() as db:
            self._touch(db, account["id"])
            return db.execute(
                "INSERT INTO posts(account,title,description,image,created,kind,tags) VALUES(?,?,?,?,?,?,?)",
                (account["id"], title, description, image or b"", int(time.time()), kind, clean_tags),
            ).lastrowid

    def comment(self, account, identifier, text):
        text = text_field(text, "评论", 500)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM posts WHERE id=? AND moderated_at=0", (identifier,)).fetchone():
                raise FileNotFoundError("帖子不存在或已下架。")
            db.execute("INSERT INTO comments(post,account,text,created) VALUES(?,?,?,?)",
                       (identifier, account["id"], text, int(time.time())))
            self._touch(db, account["id"])

    def remove(self, account, identifier):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM posts WHERE id=? AND account=?", (identifier, account["id"])).fetchone():
                raise FileNotFoundError("找不到你发布的帖子。")
            db.execute("DELETE FROM comments WHERE post=?", (identifier,))
            db.execute("DELETE FROM posts WHERE id=?", (identifier,))
            self._touch(db, account["id"])
