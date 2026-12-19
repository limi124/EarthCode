"""Stage, compare, promote, and roll back project skill revisions."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

from checks import checks
from research import fingerprint, opencode

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".opencode" / "skills"
HISTORY = ROOT / ".rsi"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def stage(skill, candidate, evidence):
    if not re.fullmatch(r"research-[a-z-]+", skill):
        raise ValueError("请选择一个已有的 research-* 技能。")
    active = SKILLS / skill / "SKILL.md"
    before = active.read_bytes()
    after = candidate.read_bytes()
    frontmatter = after.decode("utf-8-sig").split("---", 2)
    if (len(frontmatter) != 3 or frontmatter[0].strip() or not frontmatter[2].strip()
            or f"name: {skill}" not in frontmatter[1].splitlines()
            or not re.search(r"(?m)^description:\s+\S", frontmatter[1])):
        raise ValueError("候选技能必须保留现用技能 ID，并提供 description 和正文。")
    if before == after or not evidence.read_text(encoding="utf-8-sig").strip():
        raise ValueError("需要有实际改动的候选技能和非空证据文件。")
    proposal = HISTORY / uuid4().hex[:12]
    proposal.mkdir(parents=True, exist_ok=False)
    (proposal / "before.md").write_bytes(before)
    (proposal / "candidate.md").write_bytes(after)
    shutil.copyfile(evidence, proposal / "evidence.md")
    save(proposal / "proposal.json", {"skill": skill, "before": digest(before), "candidate": digest(after)})
    print(proposal.name)


def compare(baseline, candidate):
    if baseline.resolve() == candidate.resolve() or not baseline.is_dir() or not candidate.is_dir():
        raise ValueError("请提供两个不同且存在的实验结果目录。")
    old, new = checks(baseline.resolve()), checks(candidate.resolve())
    gains = [name for name in old if new[name] and not old[name]]
    regressions = [name for name in old if old[name] and not new[name]]
    return {"baseline": old, "candidate": new, "gains": gains, "regressions": regressions,
            "eligible": bool(gains) and not regressions and all(new.values())}


def run_trial(proposal, skill, prompt, model, seconds, mode):
    if not prompt.strip() or not 1 <= seconds <= 1200:
        raise ValueError("对照试验需要固定提示和 1–1200 秒时限。")
    if mode == "model" and not model:
        raise ValueError("模型对照需要 --model。")
    root = proposal / f"trial-{uuid4().hex[:10]}"
    root.mkdir()
    description = {"model": model, "mode": mode, "timeout_seconds": seconds, "prompt_sha256": digest(prompt.encode()),
                   "benchmark_sha256": fingerprint(ROOT / "scripts/demo.py"), "checker_sha256": fingerprint(ROOT / "scripts/checks.py")}
    copies = {}
    commands = ["python run_benchmark.py --out artifacts --map-formats png",
                "python run_benchmark.py --out artifacts --map-formats png,svg"]
    for trial_name, version in (("baseline", "before.md"), ("candidate", "candidate.md")):
        box = root / trial_name
        entry = box / ".opencode" / "skills" / skill / "SKILL.md"
        entry.parent.mkdir(parents=True)
        shutil.copyfile(proposal / version, entry)
        shutil.copyfile(ROOT / "scripts/demo.py", box / "run_benchmark.py")
        (box / "prompt.txt").write_text(prompt, encoding="utf-8")
        if mode == "fixture":
            formats = "png,svg" if "<!-- benchmark: map-svg -->" in entry.read_text(encoding="utf-8-sig") else "png"
            command = [sys.executable, "run_benchmark.py", "--out", "artifacts", "--map-formats", formats]
            env = os.environ.copy()
        else:
            config = {"agent": {"rsi-trial": {"mode": "primary", "description": "Isolated reference benchmark", "permission": {
                "*": "deny", "skill": {"*": "deny", skill: "allow"}, "external_directory": "deny",
                "bash": {"*": "deny", **dict.fromkeys(commands, "allow")},
            }}}}
            env = {**os.environ, "OPENCODE_CONFIG_CONTENT": json.dumps(config),
                   "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""), "PYTHONUTF8": "1"}
            command = [opencode(), "run", "--pure", "--agent", "rsi-trial", "--model", model, "--format", "json", "--",
                       f"先加载 {skill}，仅运行以下两个允许的命令之一。根据技能决定地图输出要求。\n"
                       + "\n".join(commands) + "\n\n" + prompt]
        with (box / "run.log").open("wb") as log:
            result = subprocess.run(command, cwd=box, env=env, stdout=log, stderr=log, timeout=seconds)
        copies[trial_name] = {"path": str(box / "artifacts"), "code": result.returncode,
                              "skill_sha256": fingerprint(entry), "log_sha256": fingerprint(box / "run.log")}
        if not (box / "artifacts").exists():
            (box / "artifacts").mkdir()
    report = compare(Path(copies["baseline"]["path"]), Path(copies["candidate"]["path"]))
    report["eligible"] = report["eligible"] and all(item["code"] == 0 for item in copies.values())
    record = {**report, "trial": {**description, "runs": copies, "id": root.name},
              "baseline_dir": copies["baseline"]["path"], "candidate_dir": copies["candidate"]["path"]}
    save(root / "report.json", record)
    save(proposal / "comparison.json", record)
    print(json.dumps(record, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    new = actions.add_parser("stage")
    new.add_argument("--skill", required=True)
    new.add_argument("--candidate", required=True, type=Path)
    new.add_argument("--evidence", required=True, type=Path)
    trial = actions.add_parser("compare")
    trial.add_argument("id")
    trial.add_argument("--baseline", required=True, type=Path)
    trial.add_argument("--candidate", required=True, type=Path)
    evaluation = actions.add_parser("trial")
    evaluation.add_argument("id")
    evaluation.add_argument("--mode", choices=["fixture", "model"], default="model")
    evaluation.add_argument("--model")
    evaluation.add_argument("--prompt", type=Path, required=True)
    evaluation.add_argument("--timeout", type=int, default=120)
    for action in ("promote", "rollback"):
        command = actions.add_parser(action)
        command.add_argument("id")
        command.add_argument("--approve", action="store_true", required=True)
    args = parser.parse_args()
    if args.action == "stage":
        return stage(args.skill, args.candidate, args.evidence)
    if not re.fullmatch(r"[0-9a-f]{12}", args.id):
        parser.error("无效的候选 ID。")
    proposal = HISTORY / args.id
    meta = load(proposal / "proposal.json")
    skill = SKILLS / meta["skill"] / "SKILL.md"
    before, after = (proposal / "before.md").read_bytes(), (proposal / "candidate.md").read_bytes()
    if digest(before) != meta["before"] or digest(after) != meta["candidate"]:
        parser.error("登记的版本已被改动，请重新登记。")
    if args.action == "trial":
        return run_trial(proposal, meta["skill"], args.prompt.read_text(encoding="utf-8-sig"), args.model, args.timeout, args.mode)
    if args.action == "compare":
        report = compare(args.baseline, args.candidate)
        save(proposal / "comparison.json", {"baseline_dir": str(args.baseline.resolve()),
                                            "candidate_dir": str(args.candidate.resolve()), **report})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    if args.action == "promote":
        report = load(proposal / "comparison.json")
        if "trial" in report:
            trial = report["trial"]
            if trial["checker_sha256"] != fingerprint(ROOT / "scripts/checks.py") or trial["benchmark_sha256"] != fingerprint(ROOT / "scripts/demo.py"):
                parser.error("评测基准已变化，请重新对照。")
            for name, version in (("baseline", "before"), ("candidate", "candidate")):
                receipt = trial["runs"][name]
                folder = Path(receipt["path"]).parent
                if (fingerprint(folder / "run.log") != receipt["log_sha256"] or
                        fingerprint(folder / ".opencode" / "skills" / meta["skill"] / "SKILL.md") != meta[version]):
                    parser.error("评测输入或日志已变化，请重新对照。")
        if not report["eligible"] or not compare(Path(report["baseline_dir"]), Path(report["candidate_dir"]))["eligible"]:
            parser.error("只有新增通过项、无回归且通过全部检查的候选可以发布。")
        expected, replacement = before, after
    else:
        expected, replacement = after, before
    if skill.read_bytes() != expected:
        parser.error("现用技能已变化。请先检查当前版本。")
    staging = skill.with_name(f".update-{uuid4().hex}")
    staging.write_bytes(replacement)
    staging.replace(skill)
    print(f"{args.action}: {meta['skill']} ({args.id})")


if __name__ == "__main__":
    main()
