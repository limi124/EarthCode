"""Standalone desktop window launcher for the Spatial Research Workbench."""

import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
WINDOW_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def find_free_port(preferred: int = 8765) -> int:
    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", candidate))
                return sock.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("无法分配本机可用端口。")


def detect_opencode() -> str:
    if os.environ.get("RESEARCH_OPENCODE"):
        return os.environ["RESEARCH_OPENCODE"]
    path = ROOT / "bin" / "opencode.exe"
    if path.is_file():
        return str(path)
    return shutil.which("opencode") or ""


def wait_for_server(url: str, proc: subprocess.Popen, timeout: float = 20.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urlopen(url + "api/state", timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except (URLError, OSError):
            time.sleep(0.25)
    return False


def find_edge() -> str:
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("LocalAppData", "")) / "Microsoft/Edge/Application/msedge.exe",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which("msedge") or ""


def open_window(url: str, data_dir: Path) -> None:
    try:
        import webview  # type: ignore

        webview.create_window(
            "Earth Code · 地理科研智能体",
            url,
            width=1380,
            height=880,
            min_size=(960, 620),
            text_select=True,
        )
        webview.start(gui="edgechromium" if os.name == "nt" else None)
        return
    except Exception:
        pass

    edge = find_edge()
    if edge:
        profile = data_dir / "desktop-profile"
        profile.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                edge,
                f"--app={url}",
                "--window-size=1380,880",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            check=False,
        )
        return

    webbrowser.open(url)
    print(f"地理研究工作台已运行在 {url}，按 Ctrl+C 退出。", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description="启动地理研究工作台桌面应用窗口")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".workbench")
    parser.add_argument("--check-only", action="store_true", help="仅验证服务启动并退出")
    args = parser.parse_args()

    data_dir = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}/"

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    oc = detect_opencode()
    if oc:
        env["RESEARCH_OPENCODE"] = oc

    log_path = data_dir / "desktop-server.log"
    with log_path.open("wb") as log_file:
        server_proc = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts" / "workbench.py"), "--port", str(port), "--data-dir", str(data_dir)],
            cwd=str(ROOT),
            env=env,
            stdout=log_file,
            stderr=log_file,
            stdin=subprocess.DEVNULL,
            creationflags=WINDOW_FLAGS,
        )

    try:
        if not wait_for_server(url, server_proc):
            raise RuntimeError(f"工作台后台服务启动失败，请查看日志：{log_path}")
        if args.check_only:
            print(f"OK {url}", flush=True)
            return
        open_window(url, data_dir)
    finally:
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    main()
