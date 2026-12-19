"""Vector and raster workflows independent of QGIS and ArcGIS."""

import argparse
from contextlib import contextmanager
import math
import os
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyproj import CRS
import rasterio
from rasterio.mask import mask

from research import save


def vector(path):
    data = gpd.read_file(path).reset_index(drop=True)
    if data.crs is None:
        raise ValueError(f"缺少清晰的 CRS：{path.name}")
    return data


def check(data):
    return {"crs": data.crs.to_string(), "count": len(data), "empty": int(data.geometry.is_empty.sum()),
            "missing": int(data.geometry.isna().sum()), "invalid": int((~data.geometry.is_valid & data.geometry.notna()).sum()),
            "types": sorted(data.geom_type.dropna().unique().tolist())}


def require_geometries(audit):
    if audit["empty"] or audit["missing"] or audit["invalid"] or not audit["count"]:
        raise ValueError(f"输入含空、缺失或无效几何，或无要素：{audit}")


def metric_crs(code):
    reference = CRS.from_user_input(code)
    if not reference.is_projected or len(reference.axis_info) < 2 or any(
        axis.unit_conversion_factor != 1.0 for axis in reference.axis_info[:2]
    ):
        raise ValueError("距离分析需要用户指定适用的米制投影 CRS。")
    return reference


def zonal(data, raster, all_touched):
    with raster_environment(), rasterio.open(raster) as image:
        if image.crs is None:
            raise ValueError("栅格缺少 CRS。")
        samples = []
        for geometry in data.to_crs(image.crs).geometry:
            try:
                pixels, _ = mask(image, [geometry], indexes=1, crop=True, filled=False, all_touched=all_touched)
                values = pixels.compressed()
                values = values[~((values != values) | (values == float("inf")) | (values == -float("inf")))]
            except ValueError as error:
                if "do not overlap" not in str(error):
                    raise
                values = []
            samples.append((len(values), float(values.mean()) if len(values) else None))
        audit = {"raster_crs": image.crs.to_string(), "nodata": str(image.nodata), "band": 1,
                 "all_touched": all_touched, "zones_without_pixels": sum(count == 0 for count, _ in samples)}
    result = data.copy()
    result["valid_pixels"] = [count for count, _ in samples]
    result["pixel_mean"] = [mean for _, mean in samples]
    return result, audit


@contextmanager
def raster_environment():
    bundled = Path(rasterio.__file__).parent / "proj_data"
    if not (bundled / "proj.db").is_file():
        with rasterio.Env():
            yield
        return
    keys = ("PROJ_DATA", "PROJ_LIB")
    previous = {key: os.environ.get(key) for key in keys}
    try:
        for key in keys:
            os.environ[key] = str(bundled)
        with rasterio.Env():
            yield
    finally:
        for key, value in previous.items():
            if value is not None:
                os.environ[key] = value
            else:
                os.environ.pop(key, None)


def draw(data, output, title, field, palette):
    figure, axis = plt.subplots(figsize=(8, 5), layout="constrained")
    settings = {"column": field, "cmap": palette, "legend": True, "missing_kwds": {"color": "#cccccc"}} if field else {"color": "#198e8b"}
    data.plot(ax=axis, edgecolor="#344d54", linewidth=0.55, **settings)
    axis.set_title(title)
    axis.set_xlabel(f"X · {data.crs.to_string()}")
    axis.set_ylabel("Y")
    for suffix in ("png", "svg", "pdf"):
        figure.savefig(output / f"map.{suffix}", dpi=180)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["inspect", "reproject", "buffer", "join", "clip", "zonal"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--crs")
    parser.add_argument("--meters", type=float)
    parser.add_argument("--predicate", choices=["intersects", "within", "contains"], default="intersects")
    parser.add_argument("--all-touched", action="store_true")
    parser.add_argument("--title", default="Spatial analysis")
    parser.add_argument("--field")
    parser.add_argument("--palette", default="GnBu")
    args = parser.parse_args()
    result = vector(args.source)
    audit = {"engine": "local-python", "operation": args.operation, "input": args.source.name, "source": check(result)}
    if args.operation != "inspect":
        require_geometries(audit["source"])
    if args.operation == "reproject":
        result = result.to_crs(args.crs)
    if args.operation == "buffer":
        if args.meters is None or not math.isfinite(args.meters) or args.meters <= 0:
            parser.error("缓冲距离必须为正数。")
        result = result.to_crs(metric_crs(args.crs))
        result.geometry = result.buffer(args.meters)
        audit.update(distance_meters=args.meters, buffer_method="planar", buffer_crs=result.crs.to_string())
    if args.operation in {"join", "clip", "zonal"} and not args.overlay:
        parser.error("该操作需要 --overlay。")
    if args.operation in {"join", "clip"}:
        extra = vector(args.overlay).to_crs(result.crs)
        require_geometries(check(extra))
        audit["overlay"] = args.overlay.name
        if args.operation == "join":
            if "index_right" in result.columns or "index_right" in extra.columns:
                parser.error("请先重命名输入中的保留字段 index_right。")
            result = result.sjoin(extra, how="left", predicate=args.predicate)
            count = result["index_right"].notna().groupby(level=0).sum()
            audit.update(predicate=args.predicate, matches=int(count.sum()), unmatched=int((count == 0).sum()),
                         multi_matched=int((count > 1).sum()), matching_policy="preserve all matches")
        else:
            result = result.clip(extra)
    if args.operation == "zonal":
        if set(audit["source"]["types"]) - {"Polygon", "MultiPolygon"}:
            parser.error("分区统计需要面图层。")
        if {"valid_pixels", "pixel_mean"} & set(result.columns):
            parser.error("请先重命名输入中与结果冲突的字段。")
        result, detail = zonal(result, args.overlay, args.all_touched)
        audit.update(detail, overlay=args.overlay.name)
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "geo.json", {**audit, "output": check(result)})
    if args.operation != "inspect":
        result.to_file(args.out / "result.gpkg", layer="result", index=False)
        result.drop(columns=result.geometry.name).to_csv(args.out / "result.csv", index=False)
        if len(result):
            draw(result, args.out, args.title, args.field, args.palette)


if __name__ == "__main__":
    main()
