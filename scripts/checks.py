"""Independently verify outputs from the bundled benchmark."""

import argparse
import csv
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
import sqlite3
from xml.etree import ElementTree


def checks(directory):
    root = Path(directory)

    def json_file(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    def rows(name):
        with (root / name).open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    def prediction_check():
        data = rows("predictions.csv")
        report = json_file("metrics.json")
        if len(data) != 111 or len({int(row["row_id"]) for row in data}) != 111:
            return False
        if report["metric"] != "MAE" or (report["split_seed"], report["train_rows"], report["test_rows"]) != (42, 331, 111):
            return False
        examples = sorted((int(row["row_id"]), float(row["observed"])) for row in data)
        fingerprint = sha256(json.dumps(examples, separators=(",", ":")).encode()).hexdigest()
        if fingerprint != "6eebc38a25d160a0171853083a6da6f9c66e6943b374442a398a285d05783c4a":
            return False
        for field, metric in (("baseline", "baseline_mae"), ("predicted", "model_mae")):
            error = sum(abs(float(row["observed"]) - float(row[field])) for row in data) / len(data)
            if not isfinite(error) or not isclose(error, report[metric], rel_tol=1e-8):
                return False
        # Values refer to this fixed sklearn dataset and split.
        return isclose(report["baseline_mae"], 65.52742168150024, abs_tol=1e-7) and report["model_mae"] < report["baseline_mae"]

    def geo_check():
        audit = json_file("geo.json")
        counts = {row["zone"]: int(row["point_count"]) for row in rows("zones.csv")}
        return (audit["crs"] == "EPSG:32650" and counts == {"West": 2, "East": 1}
                and [audit[name] for name in ("total", "assigned", "ambiguous", "outside")] == [5, 3, 1, 1])

    def gpkg_check():
        path = root / "zones.gpkg"
        if not path.is_file():
            return False
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as database:
            counts = dict(database.execute("SELECT zone, point_count FROM zones"))
            geometry = database.execute("SELECT geometry_type_name, srs_id FROM gpkg_geometry_columns WHERE table_name='zones'").fetchone()
        return counts == {"West": 2, "East": 1} and geometry == ("POLYGON", 32650)

    def figure_check(name):
        png = (root / f"{name}.png").read_bytes()
        svg = ElementTree.parse(root / f"{name}.svg").getroot()
        return png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 5000 and svg.tag.endswith("}svg")

    validators = {"heldout_metrics": prediction_check, "geographic_audit": geo_check,
                  "result_layer": gpkg_check, "regression_figure": lambda: figure_check("model"),
                  "thematic_map": lambda: figure_check("map")}
    results = {}
    for name, validate in validators.items():
        try:
            results[name] = bool(validate())
        except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error, ElementTree.ParseError):
            results[name] = False
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    result = checks(parser.parse_args().output.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(not all(result.values()))
