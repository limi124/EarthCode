"""Project CLI for durable OpenCode and local research runs."""

import argparse
from collections import deque
import ast
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import time
from uuid import uuid4
from xml.etree import ElementTree

import psutil

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "outputs" / "runs"
TERMINAL = {"succeeded", "failed", "partial", "timed_out", "cancelled"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fingerprint(path):
    from hashlib import file_digest
    with path.open("rb") as source:
        return file_digest(source, sha256).hexdigest()


def save(path, data):
    tmp = path.with_name(f".{path.name}-{uuid4().hex}")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def opencode():
    if os.environ.get("RESEARCH_OPENCODE"):
        return os.environ["RESEARCH_OPENCODE"]
    candidate = ROOT / "bin" / "opencode.exe"
    if candidate.is_file():
        return str(candidate)
    return shutil.which("opencode") or "opencode"


def environment(integrations=None, workbench_scope=None):
    from integrations import opencode_environment
    env = opencode_environment(integrations, workbench_scope)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONUTF8"] = "1"
    return env


def run_directory(run_id):
    if len(run_id) != 12 or any(c not in "0123456789abcdef" for c in run_id):
        raise ValueError("任务 ID 应为 12 位十六进制字符。")
    folder = RUNS / run_id
    if not (folder / "run.json").is_file():
        raise ValueError(f"任务不存在：{run_id}")
    return folder


def valid_artifact(path):
    suffix = path.suffix.lower()
    try:
        if suffix in {".json", ".geojson", ".ipynb"}:
            parsed = load(path)
            if suffix == ".geojson":
                return parsed.get("type") == "FeatureCollection" and isinstance(parsed.get("features"), list)
            return suffix == ".json" or bool(isinstance(parsed.get("cells"), list) and parsed.get("nbformat"))
        if suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8-sig"))
            return True
        if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
            from PIL import Image
            with Image.open(path) as picture:
                picture.verify()
            return True
        if suffix == ".svg":
            return ElementTree.parse(path).getroot().tag.partition("}")[-1] == "svg"
        if suffix in {".gpkg", ".sqlite"}:
            import sqlite3
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as database:
                return database.execute("PRAGMA quick_check").fetchone() == ("ok",)
        if suffix == ".pdf":
            with path.open("rb") as source:
                return source.read(5) == b"%PDF-"
        if suffix == ".html":
            prefix = path.read_text(encoding="utf-8")[:512].lower()
            return "<!doctype html" in prefix or "<html" in prefix
        if suffix == ".csv":
            import csv
            with path.open(encoding="utf-8-sig", newline="") as source:
                return len(next(csv.reader(source), [])) > 0
        return False
    except (OSError, ValueError, SyntaxError, AttributeError, ElementTree.ParseError, RuntimeError):
        return False


def artifacts(directory):
    entries = []
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(directory) or not path.is_file() or not path.stat().st_size:
            continue
        try:
            checked = valid_artifact(path)
        except Exception:
            checked = False
        entries.append({"path": path.relative_to(directory).as_posix(), "bytes": path.stat().st_size,
                        "sha256": fingerprint(path), "format_verified": checked})
    return entries


def start(spec, inputs=(), wait=False):
    if not 1 <= spec["timeout_seconds"] <= 86400:
        raise ValueError("运行时限应在 1–86400 秒之间。")
    sources = [Path(path).resolve(strict=True) for path in inputs]
    if any(not path.is_file() for path in sources):
        raise ValueError("输入必须是文件。")
    if len({path.name.casefold() for path in sources}) != len(sources):
        raise ValueError("输入文件名重复。")
    for name in spec.get("expected", []):
        relative = PurePosixPath(name)
        if not name or "\\" in name or ":" in name or relative.is_absolute() or ".." in relative.parts or str(relative) != name:
            raise ValueError("--expect 需要相对于 artifacts 的文件路径。")
    job = RUNS / uuid4().hex[:12]
    job.mkdir(parents=True)
    (job / "inputs").mkdir()
    (job / "artifacts").mkdir()
    manifest = {**spec, "id": job.name, "status": "queued", "created_utc": now(), "inputs": []}
    for source in sources:
        snapshot = job / "inputs" / source.name
        shutil.copy2(source, snapshot)
        manifest["inputs"].append({"name": source.name, "source": str(source), "sha256": fingerprint(snapshot)})
    save(job / "run.json", manifest)
    if spec.get("prompt"):
        (job / "prompt.txt").write_text(spec["prompt"], encoding="utf-8")
    supervisor = [sys.executable, str(Path(__file__).resolve()), "_worker", job.name]
    with (job / "supervisor.log").open("ab") as log:
        process = subprocess.Popen(supervisor, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                   start_new_session=os.name != "nt")
    # The worker has sole write ownership of run.json after this launch.
    print(job.name, flush=True)
    if wait:
        process.wait()
    return job


def terminate_tree(pid):
    try:
        root = psutil.Process(pid)
        targets = root.children(recursive=True)[::-1] + [root]
        for process in targets:
            try:
                process.terminate()
            except psutil.NoSuchProcess:
                continue
        _, alive = psutil.wait_procs(targets, timeout=3)
        for process in alive:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                continue
    except psutil.NoSuchProcess:
        pass


def worker(job):
    manifest = load(job / "run.json")
    deadline = time.monotonic() + manifest["timeout_seconds"]
    output = job / "artifacts"
    if manifest["engine"] == "python-demo":
        command = [sys.executable, str(ROOT / "scripts/demo.py"), "--out", str(output / "demo")]
    else:
        prompt = (f"当前任务目录为 {job.as_posix()}。输入快照在 inputs/，交付物都放 artifacts/。"
                  "保留输入原样，运行代码并验证结果。无有效成果时如实说明。\n\n" + manifest["prompt"])
        command = [opencode(), "run", "--agent", "research", "--format", "json", "--dir", str(job)]
        if os.environ.get("RESEARCH_OPENCODE_PURE") == "1":
            command.append("--pure")
        if manifest.get("model"):
            command += ["--model", manifest["model"]]
        command.extend(["--", prompt])
    manifest.update(status="running", started_utc=now(), supervisor_pid=os.getpid(),
                    command=command, python=sys.version.split()[0], runtime=sys.executable)
    save(job / "run.json", manifest)
    process = None
    try:
        with (job / "run.log").open("ab", buffering=0) as log:
            if (job / "cancel").exists():
                manifest["status"] = "cancelled"
            else:
                process = subprocess.Popen(command, cwd=job, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=environment())
                while process.poll() is None:
                    if (job / "cancel").exists() or time.monotonic() >= deadline:
                        manifest["status"] = "cancelled" if (job / "cancel").exists() else "timed_out"
                        terminate_tree(process.pid)
                        break
                    time.sleep(0.25)
                manifest["exit_code"] = process.wait(timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError, psutil.Error) as error:
        if process is not None and process.poll() is None:
            terminate_tree(process.pid)
        manifest.update(status="failed", error=str(error))
    manifest["artifacts"] = artifacts(output)
    if manifest["status"] == "running":
        successful = manifest.get("exit_code") == 0
        if manifest["engine"] == "opencode" and (job / "run.log").exists():
            for line in (job / "run.log").read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("type") == "error":
                    manifest["error"] = event.get("error", "OpenCode reported an error")
                    successful = False
        if manifest["engine"] == "python-demo" and successful:
            from checks import checks
            manifest["checks"] = checks(output / "demo")
            successful = all(manifest["checks"].values())
        available = {item["path"] for item in manifest["artifacts"] if item["format_verified"]}
        manifest["missing_expected"] = sorted(set(manifest.get("expected") or []) - available)
        successful = successful and not manifest["missing_expected"]
        verified = bool(available)
        manifest["status"] = "succeeded" if successful and verified else ("partial" if verified else "failed")
    manifest["finished_utc"] = now()
    save(job / "run.json", manifest)


def print_run(job, tail=0):
    data = load(job / "run.json")
    if data["status"] == "running" and not psutil.pid_exists(data["supervisor_pid"]):
        data.update(status="failed", error="任务监督进程已退出，结果需要复核。")
    print(json.dumps(data, ensure_ascii=False, indent=2))
    if tail and (job / "run.log").is_file():
        with (job / "run.log").open(encoding="utf-8", errors="replace") as source:
            print("".join(deque(source, maxlen=tail)))
    return data["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("prompt")
    run.add_argument("--input", action="append", default=[])
    run.add_argument("--model")
    run.add_argument("--expect", action="append", default=[])
    for command in (run, sub.add_parser("demo"), sub.add_parser("rerun")):
        command.add_argument("--wait", action="store_true")
        command.add_argument("--timeout", type=int, default=600)
        if command.prog.endswith(" rerun"):
            command.add_argument("id")
    for action in ("status", "stop", "_worker", "preview"):
        command = sub.add_parser(action)
        command.add_argument("id")
        if action == "status":
            command.add_argument("--tail", type=int, default=15)
        if action == "preview":
            command.add_argument("artifact")
    sub.add_parser("history")
    sub.add_parser("launch")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--mcp", action="store_true")
    args = parser.parse_args()
    if args.action == "_worker":
        return worker(run_directory(args.id))
    if args.action == "doctor":
        from integrations import doctor as check_integrations
        return check_integrations(args.mcp, opencode())
    if args.action == "launch":
        return subprocess.call([opencode(), "--agent", "research"], cwd=ROOT, env=environment())
    if args.action == "history":
        entries = [load(path) for path in RUNS.glob("*/run.json")]
        for entry in sorted(entries, key=lambda item: item["created_utc"], reverse=True):
            print(entry["id"], entry["status"], entry["engine"], entry["created_utc"])
        return
    if args.action in {"run", "demo", "rerun"}:
        if args.action == "rerun":
            old = run_directory(args.id)
            prior = load(old / "run.json")
            files = [old / "inputs" / item["name"] for item in prior["inputs"]]
            if any(fingerprint(path) != item["sha256"] for path, item in zip(files, prior["inputs"])):
                raise ValueError("输入快照已变更，无法按原任务重跑。")
            spec = {key: prior.get(key) for key in ("engine", "prompt", "model")}
            spec["expected"] = prior.get("expected", [])
            spec["rerun_of"] = args.id
        else:
            files = getattr(args, "input", [])
            spec = {"engine": "opencode" if args.action == "run" else "python-demo",
                    "prompt": getattr(args, "prompt", None), "model": getattr(args, "model", None),
                    "expected": getattr(args, "expect", [])}
        job = start({**spec, "timeout_seconds": args.timeout}, files, args.wait)
        return int(print_run(job) != "succeeded") if args.wait else 0
    job = run_directory(args.id)
    if args.action == "status":
        print_run(job, args.tail)
    elif args.action == "stop":
        if load(job / "run.json")["status"] not in TERMINAL:
            (job / "cancel").touch()
            print("已请求停止。请用 status 查看实际结果。")
    elif args.action == "preview":
        output = job / "artifacts"
        path = (output / args.artifact).resolve(strict=True)
        if not path.is_relative_to(output) or path.suffix.lower() not in {".png", ".jpg", ".svg", ".pdf", ".html"}:
            parser.error("预览文件必须是该任务内的图片、PDF 或 HTML。")
        print(path)
        if os.name == "nt":
            os.startfile(path)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
