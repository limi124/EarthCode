"""Offline regression tests for community permissions, migrations and Beijing-day statistics."""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import workbench_community as community


ADMIN = "owner@example.invalid"
NOW = int(datetime.fromisoformat("2026-12-19T00:02:00+08:00").timestamp())


class CommunityTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.env = {"RESEARCH_COMMUNITY_ADMIN_EMAIL": ADMIN, "RESEARCH_SMTP_HOST": "smtp.invalid"}
        self.enterContext(patch.object(community.os, "environ", self.env))
        self.enterContext(patch.object(community.time, "time", return_value=NOW))
        self.mail = self.enterContext(patch.object(community.Community, "email_code"))
        self.hub = community.Community(self.folder)

    def login(self, email, name):
        response = self.hub.request_code(email)
        code = response.get("local_code") or self.mail.call_args.args[1]
        return self.hub.signin(email, code, name, "Lab")

    def test_admin_requires_verified_session(self):
        del self.env["RESEARCH_SMTP_HOST"]
        local, token = self.login(ADMIN, "Admin")
        self.assertFalse(local["admin"])
        self.env["RESEARCH_SMTP_HOST"] = "smtp.invalid"
        with self.assertRaises(PermissionError):
            self.hub.dashboard(token)
        with self.assertRaises(community.LoginRequired):
            self.hub.dashboard("")
        _, reader = self.login("reader@example.invalid", "Reader")
        with self.assertRaises(PermissionError):
            self.hub.dashboard(reader)

    def test_community_actions_and_moderation(self):
        owner, token = self.login(ADMIN, "Admin")
        author, _ = self.login("writer@example.invalid", "Author")
        post = self.hub.publish(author, "方法", "贡献脚本", kind="contribution")
        qa = self.hub.publish(author, "提问", "如何复现？", b"\x89PNG\r\n\x1a\n", "qa")
        self.hub.comment(owner, qa, "试试导入图层。")
        for who, action in ((None, "like"), (author, "moderate"), (owner, "solve")):
            with self.assertRaises(PermissionError):
                self.hub.post_action(who, qa, action)
        with self.assertRaises(ValueError):
            self.hub.post_action(author, post, "solve")
        self.assertTrue(self.hub.post_action(author, qa, "solve")["solved"])
        self.assertTrue(self.hub.feed(None)[0]["solved"])
        self.assertFalse(self.hub.post_action(author, qa, "solve")["solved"])
        self.assertEqual(self.hub.post_action(owner, qa, "like")["likes"], 1)
        self.assertEqual(self.hub.post_action(author, qa, "like")["likes"], 2)
        self.assertFalse(self.hub.feed(None)[0]["liked"])
        self.assertTrue(self.hub.feed(owner)[0]["liked"])
        self.assertEqual(self.hub.post_action(author, qa, "like")["likes"], 1)
        self.assertEqual(self.hub.dashboard(token)["contributors"], 2)
        self.assertTrue(self.hub.post_action(owner, qa, "moderate")["moderated"])
        self.assertEqual([p["id"] for p in self.hub.feed(owner)], [post])
        self.assertEqual(self.hub.comments(qa), [])
        with self.assertRaises(FileNotFoundError):
            self.hub.image(qa)
        with self.assertRaises(FileNotFoundError):
            self.hub.comment(author, qa, "test")
        with self.assertRaises(FileNotFoundError):
            self.hub.post_action(owner, qa, "like")
        data = self.hub.dashboard(token)
        self.assertEqual((data["posts"], data["comments"], data["contributors"]), (1, 0, 1))
        self.hub.remove(author, qa)
        with self.hub.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM post_likes").fetchone()[0], 0)

    def test_dashboard(self):
        admin, token = self.login(ADMIN, "Admin")
        writer, _ = self.login("writer@example.invalid", "Author")
        self.hub.publish(writer, "建议", "添加研究范围", kind="discussion")
        data = self.hub.dashboard(token)
        self.assertEqual((data["official_calls"], data["official_tokens"]), (0, 0))
        self.assertNotIn(ADMIN, json.dumps(data))
        self.assertEqual(set(data["users"][0]), {"id", "name", "affiliation", "registered_at",
                                                 "last_active", "posts", "comments", "calls", "tokens"})
        # Check both sides of Beijing midnight on the first and last day.
        first = NOW - 120 - 6 * 86400
        with self.hub.connect() as db:
            db.execute("UPDATE accounts SET registered_at=?,last_active=? WHERE id=?",
                       (first - 1, first - 1, admin["id"]))
            db.execute("CREATE TABLE official_usage(id TEXT PRIMARY KEY, account INTEGER, created INTEGER,"
                       "status TEXT, tokens INTEGER)")
            db.executemany("INSERT INTO official_usage VALUES(?,?,?,?,?)", [
                ("a", writer["id"], first - 1, "ok", 10), ("b", admin["id"], first, "ok", 5),
                ("c", writer["id"], NOW - 121, "ok", 7), ("d", writer["id"], NOW - 120, "ok", 8),
                ("e", writer["id"], NOW, "failed", 100), ("f", writer["id"], NOW, "pending", 50),
            ])
        data = self.hub.dashboard(token)
        self.assertEqual((data["registered"], data["new7"], data["active7"]), (2, 1, 2))
        self.assertEqual((data["official_calls"], data["official_tokens"]), (4, 30))
        self.assertEqual([day["calls"] for day in data["trend"]], [1, 0, 0, 0, 0, 1, 1])
        self.assertEqual(data["trend"][-1], {"date": "2026-12-19", "new": 1, "posts": 1, "calls": 1})
        self.assertEqual(data["users"][0]["tokens"], 25)
        self.hub.signout(token)
        with self.assertRaises(community.LoginRequired):
            self.hub.dashboard(token)

    def test_legacy_upgrade(self):
        folder = self.folder / "legacy"
        folder.mkdir()
        with closing(sqlite3.connect(folder / "community.sqlite3")) as db:
            db.executescript("""
                CREATE TABLE accounts(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL);
                INSERT INTO accounts VALUES(1,'legacy@example.invalid','Earlier');
                CREATE TABLE posts(id INTEGER PRIMARY KEY, account INTEGER, title TEXT, description TEXT,
                                   image BLOB, created INTEGER);
                INSERT INTO posts VALUES(1,1,'Old','Legacy post',X'00',0);
            """)
        community.Community(folder)
        self.hub = community.Community(folder)
        _, token = self.login(ADMIN, "Admin")
        data = self.hub.dashboard(token)
        self.assertEqual((data["registered"], data["new7"], data["active7"]), (2, 1, 1))
        user = next(row for row in data["users"] if row["id"] == 1)
        self.assertEqual((user["registered_at"], user["last_active"]), (0, 0))
        old = self.hub.feed(None)[0]
        self.assertEqual((old["kind"], old["likes"], old["solved"]), ("map", 0, False))


if __name__ == "__main__":
    unittest.main()
