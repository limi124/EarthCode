"""Run a bounded Python job on a user-configured Linux SSH target."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile


def relative_name(name):
    path = PurePosixPath(name)
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", name)
            or ".." in path.parts or str(path) != name):
        raise ValueError(f"任务文件需要安全的相对路径：{name}")
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--entry", required=True, help="Relative Python script to run")
    parser.add_argument("--upload", action="append", default=[])
    parser.add_argument("--fetch", action="append", default=[])
    parser.add_argument("--arg", action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--minutes", type=int)
    parser.add_argument("--execute", action="store_true", help="Connect and transfer the declared files")
    args = parser.parse_args()

    profile = json.loads(args.config.read_text(encoding="utf-8-sig"))["profiles"][args.profile]
    target = profile["ssh_target"]
    if not re.fullmatch(r"(?:[A-Za-z0-9_][\w.-]*@)?[A-Za-z0-9][\w.-]*", target):
        parser.error("ssh_target 需为 SSH 别名、主机名或 user@host。端口等设置放在 SSH 配置中。")
    maximum = profile["max_minutes"]
    minutes = args.minutes if args.minutes is not None else maximum
    if type(maximum) is not int or not 1 <= minutes <= maximum <= 1440:
        parser.error("任务时限须在 1 分钟与配置上限之间，配置上限最多 1440 分钟。")
    names = list(dict.fromkeys(relative_name(name) for name in [args.entry, *args.upload]))
    fetch = list(dict.fromkeys(relative_name(name) for name in ["run.log", *args.fetch]))
    if set(names) & {"run.log", "input.zip"}:
        parser.error("run.log 和 input.zip 是任务内部文件名。")
    root = Path.cwd()
    sources = {name: (root / name).resolve() for name in names}
    if any(not path.is_relative_to(root) or not path.is_file() for path in sources.values()):
        parser.error("上传清单必须是当前目录内存在的文件。")
    out = args.out.resolve()
    if out.exists():
        parser.error(f"输出目录已存在：{out}")
    plan = {"target": target, "upload": names, "fetch": fetch, "minutes": minutes, "out": str(out)}
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    if not args.execute:
        return 0

    remote = f"research-agent-runs/{uuid4().hex}"
    print(f"Remote task directory: {remote}", flush=True)
    options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=yes"]
    ssh = ["ssh", *options, target]
    scp = ["scp", *options]
    interpreter = profile.get("python", "python3")
    if not isinstance(interpreter, str) or not interpreter or interpreter.startswith("-"):
        parser.error("python 需为远端解释器命令或绝对路径。")
    command = shlex.join(["timeout", "--kill-after=15s", f"{minutes}m", interpreter, args.entry, *args.arg])
    out.mkdir(parents=True, exist_ok=False)
    missing = []
    with TemporaryDirectory(dir=out) as staging:
        with ZipFile(Path(staging) / "input.zip", "w", ZIP_DEFLATED) as bundle:
            for name, path in sources.items():
                bundle.write(path, arcname=name)
        unpack = shlex.join([interpreter, "-m", "zipfile", "-e", "input.zip", "."])
        try:
            subprocess.run([*ssh, f"mkdir -p research-agent-runs && mkdir {remote}"], check=True, timeout=30)
            subprocess.run([*scp, "input.zip", f"{target}:{remote}/input.zip"],
                           cwd=staging, check=True, timeout=900)
            try:
                result = subprocess.run([*ssh, f"cd {remote} && ({unpack} && {command}) > run.log 2>&1"],
                                        timeout=minutes * 60 + 120)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 124
            for name in fetch:
                destination = out / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                try:
                    receipt = subprocess.run([*scp, f"{target}:{remote}/{name}", destination.name],
                                             cwd=destination.parent, timeout=900)
                    if receipt.returncode:
                        missing.append(name)
                except subprocess.TimeoutExpired:
                    missing.append(name)
        except (OSError, subprocess.SubprocessError) as error:
            print(f"远程操作失败：{type(error).__name__}")
            code = getattr(error, "returncode", 1)
            missing = [name for name in fetch if not (out / name).is_file()]
    (out / "run.json").write_text(json.dumps({**plan, "remote_dir": remote, "exit_code": code,
                                             "missing": missing}, ensure_ascii=False, indent=2), encoding="utf-8")
    return code or bool(missing)


if __name__ == "__main__":
    raise SystemExit(main())
