"""Plan and manage detachable research jobs on a configured SSH or local worker."""

import argparse
from decimal import Decimal, ROUND_CEILING
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from remote import relative_name
from research import ROOT, fingerprint, load, save

JOBS = ROOT / "outputs" / "compute"
WORKER = Path(__file__).with_name("compute_worker.py")
OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes"]


class Local:
    def __init__(self, job, profile):
        self.directory = job / "worker"
        self.python = profile.get("python") or sys.executable

    def diagnostic(self):
        return subprocess.run([self.python, "--version"], capture_output=True, check=True, text=True, timeout=10).stdout.strip()

    def submit(self, job):
        self.directory.mkdir()
        for name in ("input.zip", "plan.json"):
            shutil.copy2(job / name, self.directory)
        shutil.copy2(WORKER, self.directory)
        with (self.directory / "supervisor.log").open("ab") as log:
            subprocess.Popen([self.python, WORKER.name], cwd=self.directory, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0, start_new_session=os.name != "nt")

    def read(self, name):
        path = self.directory / name
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

    def cancel(self):
        (self.directory / "cancel").touch()

    def fetch(self, name, target):
        source = self.directory / name
        if source.is_symlink() or not source.resolve().is_relative_to(self.directory):
            raise ValueError("Artifact escapes the worker directory")
        shutil.copy2(source, target)


class SSH:
    def __init__(self, job, profile):
        self.target = profile["ssh_target"]
        if not re.fullmatch(r"(?:[A-Za-z0-9_][\w.-]*@)?[A-Za-z0-9][\w.-]*", self.target):
            raise ValueError("Use an SSH alias, name or user@host")
        base = relative_name(profile.get("remote_directory", "research-agent-runs"))
        self.directory = f"{base}/{job.name}"
        self.python = profile.get("python", "python3")

    def execute(self, command, timeout=20):
        result = subprocess.run(["ssh", *OPTIONS, self.target, command], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", check=True, timeout=timeout)
        return result.stdout

    def diagnostic(self):
        return self.execute(shlex.join([self.python, "--version"])).strip()

    def submit(self, job):
        self.execute(f"mkdir -p {shlex.quote(self.directory.rsplit('/', 1)[0])} && mkdir {shlex.quote(self.directory)}")
        shutil.copy2(WORKER, job / WORKER.name)
        subprocess.run(["scp", *OPTIONS, "input.zip", "plan.json", WORKER.name, f"{self.target}:{self.directory}/"],
                       cwd=job, timeout=900, check=True)
        path = shlex.quote(self.directory)
        command = shlex.join([self.python, WORKER.name])
        self.execute(f"cd {path} && (nohup {command} >supervisor.log 2>&1 </dev/null &)")

    def read(self, name):
        path = shlex.quote(f"{self.directory}/{name}")
        return self.execute(f"if test -f {path}; then tail -c 200000 {path}; fi")

    def cancel(self):
        self.execute("touch " + shlex.quote(f"{self.directory}/cancel"))

    def fetch(self, name, target):
        subprocess.run(["scp", *OPTIONS, f"{self.target}:{self.directory}/{name}", target.name],
                       cwd=target.parent, timeout=900, check=True)


PROVIDERS = {"local": Local, "ssh": SSH}


def profile_fingerprint(profile):
    return sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()


def plan(args, profile):
    minutes = profile.get("max_minutes", 30)
    if type(minutes) is not int:
        raise ValueError("Profile max_minutes must be an integer")
    limit = minutes * 60
    if not 1 <= args.seconds <= limit <= 86400:
        raise ValueError("Requested runtime exceeds profile limit")
    entry = relative_name(args.entry)
    names = list(dict.fromkeys(relative_name(path) for path in [entry, *args.upload]))
    root = Path.cwd()
    paths = {name: (root / name).resolve(strict=True) for name in names}
    if any(not path.is_relative_to(root) or not path.is_file() for path in paths.values()):
        raise ValueError("Input file must resolve inside the current workspace")
    price = profile.get("hourly_price")
    budget = profile.get("max_cost")
    if budget is not None and price is None:
        raise ValueError("A monetary cap requires a configured hourly price")
    if price is None:
        estimate = "unknown"
    else:
        rate = Decimal(str(price))
        if not rate.is_finite() or rate < 0:
            raise ValueError("Hourly price must be finite and non-negative")
        estimate = (rate * args.seconds / Decimal(3600)).quantize(Decimal(".01"), rounding=ROUND_CEILING)
        if budget is not None:
            maximum = Decimal(str(budget))
            if not maximum.is_finite() or maximum < 0 or estimate > maximum:
                raise ValueError("Estimated task runtime cost exceeds the configured cap or the cap is invalid")
    return {"entry": entry, "args": args.arg, "seconds": args.seconds, "profile": args.profile,
            "upload": {name: fingerprint(path) for name, path in paths.items()}, "estimated_task_cost": str(estimate),
            "currency": profile.get("currency"), "provider": profile.get("provider", "ssh"),
            "profile_sha256": profile_fingerprint(profile), "ssh_target": profile.get("ssh_target"),
            "instance_owned_by_app": False, "instance_state": "unchanged"}, paths


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, default=ROOT / "compute.local.json")
    parts = cli.add_subparsers(dest="action", required=True)
    check = parts.add_parser("doctor")
    check.add_argument("--profile", required=True)
    for name in ("plan", "submit", "resume"):
        cmd = parts.add_parser(name)
        cmd.add_argument("--profile", required=True)
        cmd.add_argument("--entry", required=True)
        cmd.add_argument("--upload", action="append", default=[])
        cmd.add_argument("--arg", action="append", default=[])
        cmd.add_argument("--seconds", type=int, default=300)
        if name != "plan":
            cmd.add_argument("--confirm", required=True, action="store_true")
        if name == "resume":
            cmd.add_argument("--checkpoint", required=True)
            cmd.add_argument("--checkpoint-flag", default="--resume")
    for name in ("status", "logs", "cancel", "fetch"):
        command = parts.add_parser(name)
        command.add_argument("id")
        if name == "fetch":
            command.add_argument("--file", action="append", required=True)
    args = cli.parse_args()
    profiles = load(args.config)["profiles"]
    if args.action == "doctor":
        profile = profiles[args.profile]
        print(PROVIDERS[profile.get("provider", "ssh")](JOBS / "doctor", profile).diagnostic())
        return
    if args.action in {"plan", "submit", "resume"}:
        if args.action == "resume":
            args.upload.append(args.checkpoint)
            args.arg.extend([args.checkpoint_flag, args.checkpoint])
        profile = profiles[args.profile]
        task, files = plan(args, profile)
        if args.action == "plan":
            print(json.dumps(task, ensure_ascii=False, indent=2))
            return
        job = JOBS / uuid4().hex[:12]
        job.mkdir(parents=True)
        save(job / "plan.json", task)
        provider = PROVIDERS[task["provider"]](job, profile)
        with ZipFile(job / "input.zip", "w", ZIP_DEFLATED) as package:
            for name, path in files.items():
                package.write(path, name)
        try:
            provider.submit(job)
        except (OSError, subprocess.SubprocessError) as error:
            save(job / "submit.json", {"status": "submission_failed", "error": type(error).__name__})
            print(job.name, flush=True)
            raise
        print(job.name)
        return
    if not re.fullmatch(r"[0-9a-f]{12}", args.id):
        raise ValueError("Invalid compute job ID")
    job = JOBS / args.id
    request = load(job / "plan.json")
    profile = profiles[request["profile"]]
    if request["profile_sha256"] != profile_fingerprint(profile):
        raise ValueError("Compute profile has changed. Restore the original profile before accessing this job.")
    provider = PROVIDERS[request["provider"]](job, profile)
    if args.action == "status":
        state = provider.read("state.json")
        if not state and (job / "submit.json").is_file():
            state = (job / "submit.json").read_text(encoding="utf-8")
        print(json.dumps({"id": job.name, "instance_state": "unchanged", **(json.loads(state) if state else {"status": "queued"})}))
    elif args.action == "logs":
        print(provider.read("run.log") or provider.read("supervisor.log"))
    elif args.action == "cancel":
        provider.cancel()
    elif args.action == "fetch":
        for name in args.file:
            safe = relative_name(name)
            source = "run.log" if safe == "run.log" else f"files/{safe}"
            target = job / "artifacts" / safe
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.resolve().is_relative_to(job) or target.exists():
                raise ValueError(f"Artifact target already exists or escapes the job: {target}")
            staging = target.with_name(f"fetch-{uuid4().hex}")
            try:
                provider.fetch(source, staging)
                staging.rename(target)
            finally:
                staging.unlink(missing_ok=True)
            print(target)


if __name__ == "__main__":
    try:
        main()
    except (ArithmeticError, KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from exc
