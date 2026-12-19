"""Offline integration of the desktop, a shared community and a mock model provider."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from queue import Queue
import secrets
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.put((self.path, self.headers.get("Authorization"), data))
        payload = json.dumps({
            "model": "private-fixture-model",
            "choices": [{"message": {"role": "assistant", "content": "Local reply"}}],
            "usage": {"prompt_tokens": 13, "completion_tokens": 4, "total_tokens": 17},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@contextmanager
def serve(*servers):
    # Allow only the three exact sockets used by this test, even on machines with a system proxy.
    allowed = {s.server_address for s in servers}
    lookup, connect = socket.getaddrinfo, socket.socket.connect

    def local_lookup(host, port, *args, **kwargs):
        if (host, int(port)) not in allowed:
            raise RuntimeError("External lookup blocked")
        return lookup(host, port, *args, **kwargs)

    def local_connect(sock, address):
        if address not in allowed:
            raise RuntimeError("External connection blocked")
        return connect(sock, address)

    with patch.object(socket, "getaddrinfo", local_lookup), patch.object(socket.socket, "connect", local_connect):
        workers = [Thread(target=s.serve_forever, args=(0.05,), daemon=True) for s in servers]
        for worker in workers:
            worker.start()
        try:
            yield
        finally:
            for server in servers:
                server.shutdown()
            for worker in workers:
                worker.join()


class Client:
    def __init__(self, server, hidden):
        self.address = server.server_address
        self.hidden = hidden
        self.cookie = ""

    def call(self, path, data=None, status=200, bearer=None):
        headers = {"Content-Type": "application/json"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        body = json.dumps(data).encode() if data is not None else None
        with closing(HTTPConnection(*self.address, timeout=10)) as client:
            client.request("GET" if body is None else "POST", "/api/" + path, body, headers)
            response = client.getresponse()
            if cookie := response.getheader("Set-Cookie"):
                assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
                self.cookie = "" if "Max-Age=0" in cookie else cookie.split(";", 1)[0]
            raw = response.read()
            assert all(value.encode() not in raw for value in self.hidden), "Sensitive response"
            assert response.status == status, (path, response.status, raw[:250])
            return json.loads(raw)

    def login(self, address, name, mailbox):
        result = self.call("community/code", {"email": address})
        assert "local_code" not in result
        profile = {"email": address, "code": mailbox.pop(address), "name": name}
        account = self.call("community/signin", profile)["account"]
        assert self.cookie and self.call("community/account")["account"] == account
        return account


def check(wb, desktop, hub, provider):
    key = secrets.token_hex(20)
    hidden = [key, os.environ["EARTHCODE_HOSTED_KEY"], "private-fixture-model"]
    admin, writer, relay = Client(desktop, hidden), Client(desktop, hidden), Client(hub, hidden)
    origin = desktop.community_origin
    relay.call("state", status=404)
    assert writer.call("state")["community_origin"] == origin
    account = writer.call("community/account")
    assert account["shared"] and account["official_available"] and account["account"] is None
    assert account["official_quota"] is None
    assert account["qq_group"] == ""
    with patch.dict(os.environ, {"EARTHCODE_QQ_GROUP": "123456789"}):
        assert writer.call("community/account")["qq_group"] == "123456789"
    writer.call("community/admin/dashboard", status=401)
    writer.call("community/publish", {"title": "Test"}, 401)
    mailbox = {}
    with patch.object(wb.COMMUNITY, "email_code", side_effect=lambda email, code: mailbox.update({email: code})):
        assert admin.login("admin@example.invalid", "Admin", mailbox)["admin"]
        author = writer.login("writer@example.invalid", "Writer", mailbox)
        assert not author["admin"]
    assert admin.cookie != writer.cookie
    for client in (admin, writer):
        name, value = client.cookie.split("=", 1)
        assert name.startswith(wb.COOKIE_NAME + "_")
        hidden.append(value)
    writer.call("community/admin/dashboard", status=403)
    qa = writer.call("community/publish", {"kind": "qa", "title": "Projection", "description": "Which CRS?"}, 201)["id"]
    shared = writer.call("community/publish", {"kind": "contribution", "title": "Script", "description": "CRS fix"}, 201)["id"]
    admin.call(f"community/comments/{qa}", {"text": "Check the units."}, 201)
    assert admin.call(f"community/like/{qa}", {})["likes"] == 1
    admin.call(f"community/solve/{qa}", {}, 403)
    assert writer.call(f"community/solve/{qa}", {})["solved"]
    writer.call(f"community/moderate/{shared}", {}, 403)
    assert admin.call(f"community/moderate/{shared}", {})["moderated"]
    post, = writer.call("community/feed")["posts"]
    assert post["mine"] and post["solved"] and post["likes"] == post["comments"] == 1 and not post["liked"]
    assert admin.call("community/feed")["posts"][0]["liked"]

    personal = writer.call("settings", {"model_mode": "personal", "api_provider": "custom", "model": "personal",
                                        "api_base_url": "http://127.0.0.1:11434/v1", "api_key": key})
    assert personal["api_key_set"]
    writer.call("settings", {"model_mode": "official"}, 400)
    writer.call("settings", {"model_mode": "official", "official_origin": "https://example.invalid"}, 400)
    assert writer.call("state")["settings"] == personal
    official = writer.call("settings", {"model_mode": "official", "official_origin": origin, "clear_api_key": True})
    assert official["model_mode"] == "official" and official["official_origin"] == origin and official["api_key_set"]
    tid = writer.call("threads", {})["id"]
    chat = f"threads/{tid}/chat"
    prompt = "Private test prompt"
    calls = Queue()

    def fake_chat(identifier, text, settings):
        with wb.LOCK:
            wb.RUNNING.discard(identifier)
        calls.put((identifier, text, settings))

    with patch.object(wb, "run_chat", fake_chat):
        with patch.object(wb, "RUNNING", {"other-task"}):
            writer.call(chat, {"text": prompt}, 409)
        with patch.object(desktop, "community_origin", ""):
            writer.call(chat, {"text": prompt}, 400)
        assert writer.call(chat, {"text": prompt}, 202)["running"]
        identifier, text, turn = calls.get(timeout=5)
        assert (identifier, text, turn["model"]) == (tid, prompt, "earthcode/" + wb.hosted.MODEL_ID)
        runtime = {"EARTHCODE_HOSTED_KEY": hidden[1], "WORKBENCH_CUSTOM_API_KEY": key, "OPENAI_API_KEY": key}
        wb.inject_api_env(runtime, turn)
        ticket = runtime["EARTHCODE_TURN_TICKET"]
        assert wb.hosted.TICKET.fullmatch(ticket) and ticket not in hidden
        assert runtime == {"EARTHCODE_TURN_TICKET": ticket}
        hidden.append(ticket)
        folder = wb.thread_path(tid)
        wb.setup_agent(folder, wb.load(folder / "thread.json"), turn)
        options = wb.load(folder / "opencode.json")["provider"]["earthcode"]["options"]
        assert options["baseURL"] == origin + "/api/community/v1"
        assert options["apiKey"] == "{env:EARTHCODE_TURN_TICKET}"
        for path in (wb.DATA / "settings.json", folder / "thread.json", folder / "opencode.json"):
            assert all(value not in path.read_text(encoding="utf-8") for value in hidden)
        assert "_ticket" not in writer.call("state")["settings"]

        payload = {"model": wb.hosted.MODEL_ID, "messages": [{"role": "user", "content": prompt}]}
        route = "community/v1/chat/completions"
        reply = relay.call(route, payload, bearer=ticket)
        assert reply["choices"][0]["message"]["content"] == "Local reply"
        assert reply["model"] == wb.hosted.MODEL_ID and reply["usage"]["total_tokens"] == 17
        path, auth, request = provider.calls.get(timeout=5)
        assert path == "/v1/chat/completions" and auth == "Bearer " + hidden[1]
        assert request["model"] == hidden[2] and request["messages"] == payload["messages"]
        assert key not in json.dumps(request) and ticket not in json.dumps(request)
        stats = admin.call("community/admin/dashboard")
        assert stats["registered"] == stats["contributors"] == 2
        assert stats["official_calls"] == 1 and stats["official_tokens"] == 17
        quota = writer.call("community/account")["official_quota"]
        assert quota["used"] == 1 and quota["available"] == quota["limit"] - 1
        assert prompt not in json.dumps(stats) and "@example.invalid" not in json.dumps(stats)
        row = next(u for u in stats["users"] if u["id"] == author["id"])
        assert row["calls"] == 1 and row["tokens"] == 17

        writer.call("community/signout", {})
        assert not writer.cookie and not writer.call("community/account")["account"]
        relay.call(route, payload, 401, bearer=ticket)
        writer.call(chat, {"text": prompt}, 401)
        assert calls.empty() and provider.calls.empty()
        assert writer.call("settings", {"model_mode": "personal"}) == personal
        writer.call(chat, {"text": "Local task"}, 202)
        _, _, turn = calls.get(timeout=5)
        assert turn["model"] == "custom/personal" and "_ticket" not in turn
        wb.inject_api_env(runtime, turn)
        assert runtime == {"WORKBENCH_CUSTOM_API_KEY": key}
        assert admin.call("community/admin/dashboard")["official_calls"] == 1


def main():
    loopback = ("127.0.0.1", 0)
    with TemporaryDirectory(prefix="earthcode-hub-") as tmp, ThreadingHTTPServer(loopback, Provider) as provider:
        provider.calls = Queue()
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
        env.update(PROJ_NETWORK="OFF", MPLCONFIGDIR=tmp, TEMP=tmp, TMP=tmp, TMPDIR=tmp, NO_PROXY="*",
                   RESEARCH_SMTP_HOST="smtp.invalid", RESEARCH_COMMUNITY_ADMIN_EMAIL="admin@example.invalid",
                   EARTHCODE_HOSTED_UPSTREAM=f"http://127.0.0.1:{provider.server_port}/v1/chat/completions",
                   EARTHCODE_HOSTED_MODEL="private-fixture-model", EARTHCODE_HOSTED_KEY=secrets.token_hex(20))
        with patch.dict(os.environ, env, clear=True):
            import workbench as wb

            wb.DATA = Path(tmp).resolve()
            wb.COMMUNITY = wb.Community(wb.DATA)
            with ThreadingHTTPServer(loopback, wb.Workbench) as hub, ThreadingHTTPServer(loopback, wb.Workbench) as desktop:
                hub.community_only = True
                hub.community_origin = hub.public_origin = ""
                hub.hosted_gateway = wb.hosted.HostedGateway(wb.COMMUNITY, dev=True)
                desktop.community_only = False
                desktop.public_origin = ""
                desktop.community_origin = f"http://127.0.0.1:{hub.server_port}"
                with serve(provider, hub, desktop):
                    check(wb, desktop, hub, provider)
    print("PASS: shared sessions, community permissions, model switching, relay usage and sign-out")


if __name__ == "__main__":
    main()
