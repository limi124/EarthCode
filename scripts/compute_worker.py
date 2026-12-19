"""Self-contained worker copied to a user's Linux host alongside an input bundle."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from zipfile import ZipFile


def main():
    root = Path.cwd()
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))

    def report(state, **fields):
        temp = root / "state.tmp"
        temp.write_text(json.dumps({"status": state, "updated": time.time(), **fields}), encoding="utf-8")
        temp.replace(root / "state.json")

    project = root / "files"
    project.mkdir(exist_ok=False)
    try:
        with ZipFile(root / "input.zip") as bundle:
            for item in bundle.infolist():
                if not (project / item.filename).resolve().is_relative_to(project):
                    raise ValueError("Invalid archive path")
            bundle.extractall(project)
        if (root / "cancel").exists():
            report("cancelled")
            return
        deadline = time.monotonic() + plan["seconds"]
        with (root / "run.log").open("wb") as log:
            process = subprocess.Popen([sys.executable, plan["entry"], *plan["args"]], cwd=project, stdout=log, stderr=log,
                                       stdin=subprocess.DEVNULL, start_new_session=os.name != "nt")
            report("running", pid=process.pid)
            while process.poll() is None:
                cancel = (root / "cancel").exists()
                if cancel or time.monotonic() >= deadline:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                    else:
                        os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        if os.name == "nt":
                            process.kill()
                        else:
                            os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                    report("cancelled" if cancel else "timed_out", exit_code=process.returncode)
                    return
                time.sleep(.25)
        report("succeeded" if process.returncode == 0 else "failed", exit_code=process.returncode)
    except Exception as exc:
        report("failed", error=f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
