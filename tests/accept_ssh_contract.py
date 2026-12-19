"""Verify SSH command, input upload, fetch and cancellation contracts without a host."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from compute import SSH


with TemporaryDirectory() as location:
    job = Path(location) / "abcdef123456"
    job.mkdir()
    (job / "plan.json").write_text("{}", encoding="utf-8")
    test_profile = {"ssh_target": "test-compute", "remote_directory": "workspaces/research", "python": "/opt/torch/bin/python3"}
    worker = SSH(job, test_profile)
    with ZipFile(job / "input.zip", "w") as bundle:
        bundle.writestr("task.py", "print('test')")
    seen = []

    def fake_run(command, **kwargs):
        seen.append(command)
        if command[0] == "scp" and command[-1] == "received.json":
            (Path(kwargs["cwd"]) / "received.json").write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout='{"status": "running"}', stderr="")

    with patch("compute.subprocess.run", side_effect=fake_run):
        worker.submit(job)
        assert worker.read("state.json") == '{"status": "running"}'
        worker.cancel()
        worker.fetch("files/result.json", job / "received.json")
    assert seen[1][-4:-1] == ["input.zip", "plan.json", "compute_worker.py"]
    assert "nohup /opt/torch/bin/python3" in seen[2][-1]
    assert seen[4][-1] == "touch workspaces/research/abcdef123456/cancel"
    assert seen[5][-2] == "test-compute:workspaces/research/abcdef123456/files/result.json"
    assert (job / "received.json").is_file()
    with patch("compute.subprocess.run", side_effect=subprocess.CalledProcessError(255, "ssh")):
        try:
            worker.submit(job)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("Submission errors must reach the job manager")

print("SSH connection, staging, detach, status, cancel, fetch and failure contract passed (mocked transport).")
