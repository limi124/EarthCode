"""Offline HTTP regression for maps, model settings and local chat dispatch."""

from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from queue import Queue
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def check(wb, address):
    dummy_key = uuid4().hex
    calls = Queue()
    headers = {"Content-Type": "application/json"}

    def call(path, data=None, status=200):
        body = data if data is None or isinstance(data, bytes) else json.dumps(data).encode()
        method = "GET" if data is None else "POST"
        with closing(HTTPConnection(*address, timeout=30)) as client:
            client.request(method, "/api/" + path, body, headers)
            response = client.getresponse()
            if cookie := response.getheader("Set-Cookie"):
                headers["Cookie"] = cookie.split(";", 1)[0]
            raw = response.read()
            assert dummy_key.encode() not in raw, "The API exposed the stored key"
            assert response.status == status, (path, response.status, raw[:250])
            return json.loads(raw) if response.headers.get_content_type() == "application/json" else raw

    state = call("state")
    assert state["app"]["version"] and state["settings"]["api_provider"] == "opencode"
    assert state["app"]["onboarding_seen"] is False
    assert not state["settings"]["api_key_set"] and not state.get("account")
    demo = state["threads"][0]
    layer = demo["layers"][0]["id"]
    preview = call(f"preview/{demo['id']}/{layer}/paper_clean")
    assert preview.startswith(b"\x89PNG\r\n\x1a\n")
    export = call(f"threads/{demo['id']}/export", {"style": "paper_clean", "layer": layer, "format": "pdf"})
    assert call(f"files/{demo['id']}/{export['file']}").startswith(b"%PDF-")

    # A key may only be reused with the provider and endpoint it was saved for.
    call("settings", {"api_provider": "opencode", "api_key": dummy_key}, 400)
    config = {"api_provider": "custom", "model": "offline-test", "api_key": dummy_key}
    call("settings", {**config, "api_base_url": "http://example.invalid/v1"}, 400)
    endpoint = "http://127.0.0.1:11434/v1"
    settings = call("settings", {**config, "api_base_url": endpoint})
    assert settings["api_key_set"] and "api_key" not in settings
    assert settings["model"] == "custom/offline-test"
    assert dummy_key not in (wb.DATA / "settings.json").read_text(encoding="utf-8")
    call("settings", {"api_base_url": "https://example.invalid/v1"}, 400)
    call("settings", {"api_provider": "openai", "model": "offline-test"}, 400)
    saved = call("state")["settings"]
    assert saved["api_provider"] == "custom" and saved["api_base_url"] == endpoint
    assert saved["api_key_set"] and "api_key" not in saved

    # The launcher and browser both read state before the user sees the tour.
    marker = wb.DATA / "onboarding-v1.done"
    route = "onboarding/seen"
    assert call("state")["app"]["onboarding_seen"] is False
    call(route, status=404)
    for invalid in (b"", b"null", [], {"seen": True}):
        call(route, invalid, 400)
    with patch.dict(headers, {"Content-Type": "text/plain"}):
        call(route, {}, 400)
    assert not marker.exists()
    existing = {name: (wb.DATA / name).read_bytes() for name in ("settings.json", "secrets.json")}
    assert call(route, {}) == {"ok": True}
    assert marker.is_file() and call("state")["app"]["onboarding_seen"] is True
    timestamp = marker.stat().st_mtime_ns
    assert call(route, {}) == {"ok": True} and marker.stat().st_mtime_ns == timestamp
    assert all((wb.DATA / name).read_bytes() == content for name, content in existing.items())
    other = wb.DATA / "second-profile"
    other.mkdir()
    with patch.object(wb, "DATA", other):
        assert call("state")["app"]["onboarding_seen"] is False
        assert not (other / marker.name).exists()
    assert call("state")["app"]["onboarding_seen"] is True

    runtime = {}
    wb.inject_api_env(runtime, saved)
    assert runtime.get("WORKBENCH_CUSTOM_API_KEY") == dummy_key
    wb.inject_api_env(runtime, {**saved, "api_base_url": "https://example.invalid/v1"})
    assert "WORKBENCH_CUSTOM_API_KEY" not in runtime

    # Search and chat should use the same model without writing the key into OpenCode config.
    with patch.object(wb, "find_skills", return_value={"results": []}) as search:
        call("skills/search", {"query": "geopandas"})
        _, model, _, config, env = search.call_args.args
        assert model == saved["model"] and env["WORKBENCH_CUSTOM_API_KEY"] == dummy_key
        assert dummy_key not in json.dumps(config)
        assert config["provider"]["custom"]["options"]["baseURL"] == endpoint
        folder = wb.thread_path(demo["id"])
        wb.setup_agent(folder, demo, saved)
        disk_config = (folder / "opencode.json").read_text(encoding="utf-8")
        assert dummy_key not in disk_config
        assert json.loads(disk_config)["provider"] == config["provider"]

    def fake_chat(identifier, prompt, settings):
        with wb.LOCK:
            wb.mutate(identifier, lambda t: t["messages"].append({"role": "assistant", "text": "fixture"}))
            wb.RUNNING.discard(identifier)
        calls.put((identifier, prompt, settings))

    prompt = "Summarize the local layer"

    def check_chat():
        tid = call("threads", {})["id"]
        for action, payload in (("chat", {"text": prompt}), ("retry", {})):
            assert call(f"threads/{tid}/{action}", payload, 202)["running"]
            identifier, message, selected = calls.get(timeout=5)
            assert (identifier, message, selected["model"]) == (tid, prompt, "custom/offline-test")
            assert selected["api_base_url"] == endpoint and "api_key" not in selected
        thread = next(t for t in call("state")["threads"] if t["id"] == tid)
        assert [m["role"] for m in thread["messages"]] == ["user", "assistant"]

    with patch.object(wb, "run_chat", fake_chat):
        check_chat()
        email = "reader@example.invalid"
        code = call("community/code", {"email": email})["local_code"]
        call("community/signin", {"email": email, "code": code, "name": "Reader"})
        assert call("state")["account"]["name"] == "Reader"
        check_chat()
        call("community/signout", {})
        assert not call("state")["account"]
    cleared = call("settings", {"api_provider": "opencode", "model": "", "clear_api_key": True})
    assert not cleared["api_key_set"] and not wb.get_api_secret(saved)


def main():
    with TemporaryDirectory(prefix="earthcode-http-") as tmp:
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
        env.update(PROJ_NETWORK="OFF", MPLCONFIGDIR=tmp, TEMP=tmp, TMP=tmp, TMPDIR=tmp)
        with patch.dict(os.environ, env, clear=True):
            import workbench as wb

            # Match main(): Windows TEMP can contain an 8.3 alias such as RUNNER~1.
            wb.DATA = Path(tmp).resolve()
            wb.COMMUNITY = wb.Community(wb.DATA)
            wb.new_thread(demo=True)
            wb.DOWNLOADS = wb.Downloads(wb.DATA / "downloads", wb.complete_download)
            with wb.DOWNLOADS.pool, wb.ThreadingHTTPServer(("127.0.0.1", 0), wb.Workbench) as server:
                server.community_only = False
                server.community_origin = server.public_origin = ""
                lookup = socket.getaddrinfo
                connect = socket.socket.connect

                def local_lookup(host, port, *args, **kwargs):
                    if (host, port) != server.server_address:
                        raise RuntimeError("External lookup blocked")
                    return lookup(host, port, *args, **kwargs)

                def local_connect(sock, address):
                    if address != server.server_address:
                        raise RuntimeError("External connection blocked")
                    return connect(sock, address)

                with patch.object(socket, "getaddrinfo", local_lookup), patch.object(socket.socket, "connect", local_connect):
                    worker = Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        check(wb, server.server_address)
                    finally:
                        server.shutdown()
                        worker.join()
    print("PASS: offline state, onboarding, map preview/export, key protection, anonymous and signed-in chat/retry (mock runner)")


if __name__ == "__main__":
    main()
