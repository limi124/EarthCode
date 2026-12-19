"""Generate and run a reproducible ML and GIS smoke-test workflow."""

import argparse
from pathlib import Path
import json

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from shapely.geometry import box
from sklearn.datasets import load_diabetes
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def save_plot(figure, path, formats=("png", "svg")):
    for extension in formats:
        figure.savefig(path.with_suffix(f".{extension}"), dpi=170, bbox_inches="tight")
    plt.close(figure)


def regression(out):
    dataset = load_diabetes(as_frame=True, scaled=False)
    train_x, test_x, train_y, test_y = train_test_split(
        dataset.data, dataset.target, test_size=0.25, random_state=42
    )
    baseline = DummyRegressor(strategy="mean").fit(train_x, train_y).predict(test_x)
    predicted = make_pipeline(StandardScaler(), Ridge(alpha=1)).fit(train_x, train_y).predict(test_x)
    result = pd.DataFrame({"observed": test_y, "baseline": baseline, "predicted": predicted})
    result.to_csv(out / "predictions.csv", index_label="row_id")
    metrics = {
        "metric": "MAE", "split_seed": 42, "train_rows": len(train_x), "test_rows": len(test_x),
        "baseline_mae": mean_absolute_error(test_y, baseline),
        "model_mae": mean_absolute_error(test_y, predicted),
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    figure, axis = plt.subplots(figsize=(6, 4), layout="constrained")
    axis.scatter(test_y, predicted, s=20, c="#167b80", alpha=0.75, edgecolors="none")
    limits = [min(test_y.min(), min(predicted)), max(test_y.max(), max(predicted))]
    axis.plot(limits, limits, color="#394c54", lw=1, ls="--")
    axis.set(xlabel="Observed target", ylabel="Predicted target", title="Ridge regression · held-out predictions")
    save_plot(figure, out / "model")


def geography(out, formats=("png", "svg")):
    areas = gpd.GeoDataFrame({"zone": ["West", "East"]}, geometry=[
        box(500000, 3400000, 501000, 3401000), box(501000, 3400000, 502000, 3401000)
    ], crs="EPSG:32650")
    points = gpd.GeoDataFrame(geometry=gpd.points_from_xy(
        [500100, 500300, 501200, 501000, 503000], [3400200, 3400700, 3400200, 3400300, 3400200]
    ), crs=areas.crs)
    matches = points.sjoin(areas, predicate="intersects")
    unique = matches.loc[~matches.index.duplicated(keep=False)]
    areas["point_count"] = unique.index_right.value_counts().reindex(areas.index, fill_value=0)
    areas.to_file(out / "zones.gpkg", layer="zones", index=False)
    areas[["zone", "point_count"]].to_csv(out / "zones.csv", index=False)
    audit = {"total": len(points), "assigned": len(unique), "ambiguous": matches.index.nunique() - len(unique),
             "outside": len(points) - matches.index.nunique(), "crs": areas.crs.to_string()}
    (out / "geo.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")

    figure, axis = plt.subplots(figsize=(6, 3.5), layout="constrained")
    areas.plot(ax=axis, column="point_count", cmap="GnBu", edgecolor="#31565a", linewidth=1,
               vmin=0, vmax=2)
    points.loc[unique.index].plot(ax=axis, color="#f08c37", markersize=12, zorder=2)
    for point, row in zip(areas.representative_point(), areas.itertuples()):
        axis.annotate(f"{row.zone} · {row.point_count}", (point.x, point.y), ha="center", va="center",
                      bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.9})
    axis.set_title("Points assigned to synthetic zones")
    axis.set_axis_off()
    save_plot(figure, out / "map", formats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--map-formats", choices=["png", "png,svg"], default="png,svg")
    args = parser.parse_args()
    output = args.out
    output.mkdir(parents=True, exist_ok=False)
    regression(output)
    geography(output, args.map_formats.split(","))
