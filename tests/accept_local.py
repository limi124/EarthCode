"""Verify reproducible local workflows, lifecycle, budgets and RSI decisions."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import Point, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from checks import checks
from geo import raster_environment


def run(project, script, *args, succeeds=True):
    result = subprocess.run([sys.executable, str(project / "scripts" / f"{script}.py"), *map(str, args)],
                            cwd=project, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=80)
    assert (result.returncode == 0) == succeeds, (result.args, result.stdout, result.stderr)
    return result.stdout.strip()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


with TemporaryDirectory(prefix="research-accept-") as location:
    project = Path(location) / "project"
    # Only stage the code and fixtures used below. Never copy user workspaces or credentials.
    for relative in (
        "scripts/analyze.py", "scripts/checks.py", "scripts/compute.py", "scripts/compute_worker.py",
        "scripts/demo.py", "scripts/figures.py", "scripts/geo.py", "scripts/integrations.py",
        "scripts/remote.py", "scripts/research.py", "scripts/rsi.py",
        "compute.example.json", "figure.example.json", "integrations.example.json",
        ".opencode/skills/research-figures/SKILL.md",
    ):
        destination = project / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    demo = project / "demo"
    run(project, "demo", "--out", demo)
    assert all(checks(demo).values())
    job = run(project, "research", "demo", "--wait").splitlines()[0]
    replay = run(project, "research", "rerun", job, "--wait").splitlines()[0]
    receipt = load(project / "outputs/runs" / replay / "run.json")
    assert receipt["status"] == "succeeded" and receipt["rerun_of"] == job and all(receipt["checks"].values())

    table = pd.DataFrame({"x": range(48), "site": [f"s{i // 8}" for i in range(48)],
                          "kind": ["a", "b"] * 24, "y": np.arange(48) * 1.5, "label": [0, 1] * 24})
    table.loc[4, "kind"] = None
    table.to_excel(project / "sample.xlsx", index=False)
    table.to_parquet(project / "sample.parquet", index=False)
    run(project, "analyze", "explore", "sample.xlsx", "--out", "explore")
    assert load(project / "explore/profile.json")["fields"]["kind"]["missing"] == 1
    run(project, "analyze", "regression", "sample.parquet", "--target", "y", "--split", "group", "--split-column", "site", "--out", "regression")
    run(project, "analyze", "classification", "sample.parquet", "--target", "label", "--exclude", "y", "--out", "classification")
    for folder in ("regression", "classification"):
        prediction = pd.read_csv(project / folder / "predictions.csv")
        report = load(project / folder / "metrics.json")
        expected = (prediction.observed == prediction.predicted).mean() if folder == "classification" else (prediction.observed - prediction.predicted).abs().mean()
        assert abs(report["model"] - expected) < 1e-8 and len(prediction) == report["test_rows"]
        assert (project / folder / "model.joblib").is_file()
    run(project, "analyze", "predict", "sample.parquet", "--model-dir", "classification", "--out", "inference")
    assert len(pd.read_csv(project / "inference/predictions.csv")) == 48
    run(project, "figures", "explore/clean.csv", "--panel", "scatter,x,y", "--panel", "hist,y", "--interactive", "--out", "figure")
    assert (project / "figure/figure.html").stat().st_size > 10000 and (project / "figure/figure.pdf").read_bytes().startswith(b"%PDF-")

    gpd.GeoDataFrame(geometry=[Point(500000, 3400000), Point(500010, 3400010)], crs=32650).to_file(project / "points.gpkg")
    gpd.GeoDataFrame(geometry=[box(499999, 3399999, 500020, 3400020)], crs=32650).to_file(project / "areas.gpkg")
    with raster_environment(), rasterio.open(project / "raster.tif", "w", driver="GTiff", width=2, height=2, count=1, dtype="int16", crs=32650,
                       transform=from_origin(500000, 3400020, 10, 10), nodata=-9999) as ds:
        ds.write(np.array([[2, 4], [-9999, 6]], dtype=np.int16), 1)
    run(project, "geo", "buffer", "points.gpkg", "--meters", 40, "--crs", 32650, "--out", "buffer")
    run(project, "geo", "reproject", "points.gpkg", "--crs", "EPSG:4326", "--out", "reproject")
    run(project, "geo", "join", "points.gpkg", "--overlay", "areas.gpkg", "--out", "join")
    run(project, "geo", "clip", "points.gpkg", "--overlay", "areas.gpkg", "--out", "clip")
    run(project, "geo", "zonal", "areas.gpkg", "--overlay", "raster.tif", "--out", "zonal", "--field", "pixel_mean")
    spatial = pd.read_csv(project / "zonal/result.csv").iloc[0]
    assert spatial.valid_pixels == 3 and spatial.pixel_mean == 4
    assert load(project / "join/geo.json")["matches"] == 2
    assert load(project / "reproject/geo.json")["output"]["crs"] == "EPSG:4326"

    test_file = project / "task.py"
    test_file.write_text('import sys,time\nfrom pathlib import Path\nif "sleep" in sys.argv: time.sleep(15)\nif "fail" in sys.argv: raise SystemExit(3)\nPath("result.json").write_text("{}")\n')
    compute = ["--config", "compute.example.json"]
    run(project, "compute", *compute, "submit", "--profile", "local", "--entry", "task.py", succeeds=False)
    for mode, seconds, expected in [("success", 8, "succeeded"), ("fail", 8, "failed"), ("sleep", 1, "timed_out"), ("sleep", 12, "cancelled")]:
        job = run(project, "compute", *compute, "submit", "--profile", "local", "--entry", "task.py", "--arg", mode,
                  "--seconds", seconds, "--confirm")
        if expected == "cancelled":
            run(project, "compute", *compute, "cancel", job)
        for _ in range(40):
            state = json.loads(run(project, "compute", *compute, "status", job))["status"]
            if state in {"succeeded", "failed", "timed_out", "cancelled"}:
                break
            time.sleep(.15)
        assert state == expected, (state, expected)
        if expected == "succeeded":
            run(project, "compute", *compute, "fetch", job, "--file", "result.json", "--file", "run.log")
            assert load(project / "outputs/compute" / job / "artifacts/result.json") == {}
    (project / "over-budget.json").write_text('{"profiles":{"local":{"provider":"local","hourly_price":500,"max_cost":1,"max_minutes":10}}}')
    run(project, "compute", "--config", "over-budget.json", "plan", "--profile", "local", "--entry", "task.py", succeeds=False)

    active = project / ".opencode/skills/research-figures/SKILL.md"
    original = active.read_bytes()
    (project / "evidence.md").write_text("Reference benchmark reproduces missing SVG export.")
    (project / "prompt.md").write_text("Export a map following the current figure skill.")
    (project / "candidate.md").write_bytes(original + b"\n<!-- benchmark: map-svg -->\n")
    proposal = run(project, "rsi", "stage", "--skill", "research-figures", "--candidate", "candidate.md", "--evidence", "evidence.md")
    run(project, "rsi", "compare", proposal, "--baseline", demo, "--candidate", project / "explore")
    run(project, "rsi", "promote", proposal, "--approve", succeeds=False)
    report = json.loads(run(project, "rsi", "trial", proposal, "--mode", "fixture", "--prompt", "prompt.md"))
    assert report["eligible"] and report["gains"] == ["thematic_map"]
    run(project, "rsi", "promote", proposal, "--approve")
    assert active.read_bytes() != original
    run(project, "rsi", "rollback", proposal, "--approve")
    assert active.read_bytes() == original

print("Local workflow, artifacts, lifecycle, cost cap and isolated RSI checks passed.")
