"""Local GIS workbench input, download, and map rendering operations."""

from io import BytesIO
import json
import math
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
import numpy as np
import rasterio
from shapely.geometry import LineString, Polygon

from geo import raster_environment

matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "PingFang SC", "Noto Sans CJK SC", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

STYLES = {
    "paper_clean": {"label": "学术白底 · Viridis", "ground": "#ffffff", "ink": "#1f2328", "fill": "#3b82f6", "line": "#1d4ed8", "cmap": "viridis", "contours": False},
    "atlas": {"label": "地形图集 · Terrain", "ground": "#ffffff", "ink": "#1f2937", "fill": "#6b9e78", "line": "#2d6a4f", "cmap": "terrain", "contours": True},
    "thermal": {"label": "热力分布 · YlOrRd", "ground": "#ffffff", "ink": "#1f2328", "fill": "#f59e0b", "line": "#b45309", "cmap": "YlOrRd", "contours": False},
    "ocean": {"label": "青蓝渐变 · YlGnBu", "ground": "#ffffff", "ink": "#1e293b", "fill": "#38bdf8", "line": "#0369a1", "cmap": "YlGnBu", "contours": False},
    "diverging": {"label": "冷暖对比 · RdYlBu", "ground": "#ffffff", "ink": "#1f2328", "fill": "#60a5fa", "line": "#1d4ed8", "cmap": "RdYlBu_r", "contours": False},
    "paper": {"label": "论文黑白 · Greys", "ground": "#ffffff", "ink": "#111318", "fill": "#9ca3af", "line": "#374151", "cmap": "Greys", "contours": False},
    "blue": {"label": "蓝色等高 · Blues", "ground": "#f8fafc", "ink": "#0f172a", "fill": "#60a5fa", "line": "#1e40af", "cmap": "Blues", "contours": True},
    "dark": {"label": "暗色科研 · Magma", "ground": "#111827", "ink": "#e5e7eb", "fill": "#60a5fa", "line": "#93c5fd", "cmap": "magma", "contours": False},
}
CMAPS = [
    ("auto", "跟随风格预设"),
    ("viridis", "Viridis（SCI 通用）"),
    ("magma", "Magma（紫红暖光）"),
    ("plasma", "Plasma（高对比紫黄）"),
    ("cividis", "Cividis（色盲友好）"),
    ("YlOrRd", "YlOrRd（黄橙红热力）"),
    ("YlGnBu", "YlGnBu（黄绿蓝）"),
    ("RdYlBu_r", "RdYlBu（蓝黄红对比）"),
    ("Spectral_r", "Spectral（多光谱）"),
    ("coolwarm", "Coolwarm（冷暖发散）"),
    ("terrain", "Terrain（自然地形）"),
    ("Blues", "Blues（单色深蓝）"),
    ("Greys", "Greys（论文灰度）"),
    ("turbo", "Turbo（高饱和彩虹）"),
]
DEFAULT_MAP_CONFIG = {
    "title": "",
    "unit": "",
    "cmap": "auto",
    "reverse": False,
    "bg": "auto",
    "contours": None,
    "grid": True,
    "north": True,
    "colorbar": True,
    "clip_pct": 2,
    "dpi": 240,
}
DATASETS = {"nasadem": ("NASA/NASADEM_HGT/001", "elevation"), "srtm": ("USGS/SRTMGL1_003", "elevation"),
            "copernicus": ("COPERNICUS/DEM/GLO30_2024_1", "DEM")}
OSM_TAGS = {"roads": "highway", "buildings": "building", "water": "waterway"}
MAX_BYTES = 48 * 1024 * 1024
HTTP_PROGRESS = None


def make_demo(path):
    x = np.linspace(-3.5, 3.5, 200)
    y = np.linspace(-2.6, 2.6, 150)
    xx, yy = np.meshgrid(x, y)
    z = (0.83 * np.exp(-((xx + 1.7) ** 2 + (yy - 1.0) ** 2) / 1.1)
         + .72 * np.exp(-((xx - 1.3) ** 2 / 2 + (yy + .85) ** 2) / 1.35)
         + .23 * np.sin(xx * 2 + yy) ** 2 * np.exp(-(xx ** 2 + yy ** 2) / 19))
    grid = (z * 1100 + 130).astype("float32")
    with raster_environment(), rasterio.open(path, "w", driver="GTiff", width=200, height=150, count=1,
        dtype="float32", crs="EPSG:4326", transform=rasterio.transform.from_bounds(102.1, 29.0, 102.6, 29.36, 200, 150)) as file:
        file.write(grid, 1)


def http(url, timeout=65):
    request = Request(url, headers={"User-Agent": "ResearchWorkbench/1.0 geospatial data client"})
    try:
        with urlopen(request, timeout=timeout) as response:
            chunks = []
            received = 0
            total = int(response.headers.get("Content-Length") or 0)
            while chunk := response.read(256 * 1024):
                chunks.append(chunk)
                received += len(chunk)
                if received > MAX_BYTES:
                    raise ValueError("响应超过 48 MB，请缩小下载范围。")
                if HTTP_PROGRESS:
                    HTTP_PROGRESS(stage="正在接收数据", bytes=received, total_bytes=total)
            data = b"".join(chunks)
    except (HTTPError, URLError, TimeoutError) as error:
        raise ValueError(f"数据服务暂时不可用（{getattr(error, 'code', None) or type(error).__name__}）。") from error
    if len(data) > MAX_BYTES:
        raise ValueError("响应超过 48 MB，请缩小下载范围。")
    return data


def bounds(value):
    west, south, east, north = map(float, value)
    if not (-180 <= west < east <= 180 and -85 < south < north < 85):
        raise ValueError("请输入有效的西、南、东、北经纬度范围。")
    return west, south, east, north


def osm_ways(tag, box):
    west, south, east, north = box
    area = f"{south},{west},{north},{east}"
    query = f'[out:json][timeout:25];way["{tag}"]({area});out geom;'
    encoded = urlencode({"data": query})
    try:
        payload = json.loads(http(f"https://overpass.private.coffee/api/interpreter?{encoded}", timeout=20))
        if payload.get("remark"):
            raise ValueError("OSM 查询未完成。")
        return [(way["id"], way.get("tags", {}).get("name"),
                 [(vertex["lon"], vertex["lat"]) for vertex in way.get("geometry", []) if "lon" in vertex])
                for way in payload["elements"]]
    except (ValueError, KeyError):
        if (east - west) * (north - south) > .02:
            raise ValueError("OSM 查询服务暂时不可用。请稍后重试，或缩小范围使用备用下载。") from None
    bbox = f"{west},{south},{east},{north}"
    try:
        doc = ElementTree.fromstring(http(f"https://api.openstreetmap.org/api/0.6/map?bbox={bbox}", timeout=35))
    except (ValueError, ElementTree.ParseError) as error:
        raise ValueError("OSM 数据服务暂时不可用。请稍后重试或缩小范围。") from error
    nodes = {item.attrib["id"]: (float(item.attrib["lon"]), float(item.attrib["lat"])) for item in doc.findall("node")}
    rows = []
    for way in doc.findall("way"):
        tags = {item.attrib["k"]: item.attrib["v"] for item in way.findall("tag")}
        if tag in tags:
            coords = [nodes[item.attrib["ref"]] for item in way.findall("nd") if item.attrib["ref"] in nodes]
            rows.append((int(way.attrib["id"]), tags.get("name"), coords))
    return rows


def get_osm(category, box, target):
    west, south, east, north = bounds(box)
    if (east - west) * (north - south) > .5:
        raise ValueError("请缩小 OSM 范围到 0.5 平方度以内。")
    rows = []
    for osm_id, name, coords in osm_ways(OSM_TAGS[category], (west, south, east, north)):
        if len(coords) < 2:
            continue
        geom = Polygon(coords) if category == "buildings" and len(coords) >= 4 and coords[0] == coords[-1] else LineString(coords)
        rows.append({"osm_id": osm_id, "name": name, "geometry": geom})
    if not rows:
        raise ValueError("当前范围没有匹配的 OSM 要素，请调整范围或类型。")
    frame = gpd.GeoDataFrame(rows, crs="EPSG:4326")
    frame.to_file(target, driver="GeoJSON", index=False)
    return len(frame)


def get_admin(code, children, target):
    """Download a China administrative boundary from the DataV public dataset."""
    code = str(code).strip()
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        raise ValueError("请输入六位行政区代码，例如杭州 330100。")
    suffix = "_full" if children else ""
    url = f"https://geo.datav.aliyun.com/areas_v3/bound/{code}{suffix}.json"
    payload = json.loads(http(url))
    if payload.get("type") != "FeatureCollection" or not payload.get("features"):
        raise ValueError("该行政区暂无边界数据，请检查代码或取消包含下级行政区。")
    frame = gpd.GeoDataFrame.from_features(payload["features"], crs="EPSG:4326")
    if not frame.geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        raise ValueError("数据源未返回行政区面边界。")
    frame.to_file(target, driver="GeoJSON", index=False)
    name = str(frame.iloc[0].get("name", code)) if not children else code + " 下级行政区"
    return {"name": name, "kind": "vector", "count": len(frame),
            "source": "阿里云 DataV 行政区边界 · " + url}


def gee(project):
    if not project:
        raise ValueError("请先在设置填写已启用 Earth Engine API 的 Google Cloud 项目 ID。")
    try:
        import ee
        ee.Initialize(project=project)
        return ee
    except Exception as error:
        raise ValueError("GEE 初始化失败。请检查登陆账户、Cloud 项目和 Earth Engine API 权限。") from error


def get_gee_dem(dataset, box, project, scale, target):
    west, south, east, north = bounds(box)
    if not 30 <= scale <= 1000:
        raise ValueError("分辨率需在 30–1000 米之间。")
    if (east - west) * (north - south) * (111000 / scale) ** 2 > 3_000_000:
        raise ValueError("范围与分辨率的组合过大，请缩小范围或调大像元尺寸。")
    ee = gee(project)
    asset, band = DATASETS[dataset]
    region = ee.Geometry.Rectangle([west, south, east, north], None, False)
    image = (ee.ImageCollection(asset).filterBounds(region).select(band).mosaic()
             if dataset == "copernicus" else ee.Image(asset).select(band))
    try:
        url = image.getDownloadURL({"region": region, "scale": scale, "crs": "EPSG:4326", "format": "GEO_TIFF"})
    except Exception as error:
        raise ValueError("GEE 无法创建下载。请检查项目权限、范围和数据覆盖。") from error
    target.write_bytes(http(url))


def get_public_dem(box, target):
    from rasterio.io import MemoryFile
    from rasterio.merge import merge
    from rasterio.warp import transform_bounds

    west, south, east, north = bounds(box)
    for zoom in range(12, 1, -1):
        n = 2 ** zoom
        tx = lambda longitude: min(n - 1, max(0, int((longitude + 180) / 360 * n)))
        ty = lambda latitude: min(n - 1, max(0, int((1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * n)))
        columns = range(tx(west), tx(east) + 1)
        rows = range(ty(north), ty(south) + 1)
        if len(columns) * len(rows) <= 9:
            break
    else:
        raise ValueError("请缩小公开 DEM 下载范围。")
    with raster_environment(), ExitStack() as stack:
        layers = []
        for x in columns:
            for y in rows:
                data = http(f"https://s3.amazonaws.com/elevation-tiles-prod/geotiff/{zoom}/{x}/{y}.tif")
                memory = stack.enter_context(MemoryFile(data))
                layers.append(stack.enter_context(memory.open()))
        rectangle = transform_bounds("EPSG:4326", layers[0].crs, west, south, east, north)
        merge(layers, bounds=rectangle, dst_path=target)
    return zoom


def file_bounds(path):
    if path.suffix == ".tif":
        from rasterio.warp import transform_bounds
        with raster_environment(), rasterio.open(path) as dataset:
            return list(transform_bounds(dataset.crs, "EPSG:4326", *dataset.bounds))
    return list(map(float, gpd.read_file(path).total_bounds))


def read_upload(data, name, target):
    extension = Path(name).suffix.lower()
    if extension in {".tif", ".tiff"}:
        target.write_bytes(data)
        with raster_environment(), rasterio.open(target) as raster:
            if not raster.crs:
                raise ValueError("栅格缺少坐标系。")
        return "raster", None
    with TemporaryDirectory() as scratch:
        place = Path(scratch)
        if extension == ".zip":
            with ZipFile(BytesIO(data)) as archive:
                entries = [item for item in archive.infolist() if not item.is_dir()]
                shapes = [item for item in entries if Path(item.filename).suffix.lower() == ".shp"]
                if len(shapes) != 1 or len(entries) > 40 or sum(x.file_size for x in entries) > MAX_BYTES:
                    raise ValueError("ZIP 需包含一个 Shapefile，解压后最多 48 MB。")
                stem = Path(shapes[0].filename).stem
                for member in entries:
                    path = Path(member.filename)
                    if path.stem == stem and path.suffix.lower() in {".shp", ".shx", ".dbf", ".prj", ".cpg"}:
                        (place / ("shape" + path.suffix.lower())).write_bytes(archive.read(member))
                source = place / "shape.shp"
        elif extension in {".geojson", ".json", ".gpkg", ".kml", ".fgb"}:
            source = place / ("vector" + extension)
            source.write_bytes(data)
        else:
            raise ValueError("支持 GeoJSON、GeoPackage、KML、FlatGeobuf、Shapefile ZIP 和 GeoTIFF。")
        frame = gpd.read_file(source)
        if not frame.crs and extension not in {".geojson", ".json"}:
            raise ValueError("图层缺少坐标系，请补充 CRS 再上传。")
        frame = (frame if frame.crs else frame.set_crs(4326)).to_crs(4326)
        frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty]
        if frame.empty:
            raise ValueError("文件中没有可绘制的要素。")
        frame.to_file(target, driver="GeoJSON", index=False)
        return "vector", len(frame)


def sanitize_map_config(raw):
    cfg = dict(DEFAULT_MAP_CONFIG)
    if not isinstance(raw, dict):
        return cfg
    cfg["title"] = str(raw.get("title", "")).strip()[:80]
    cfg["unit"] = str(raw.get("unit", "")).strip()[:40]
    cmap = str(raw.get("cmap", "auto")).strip()
    valid_cmaps = {k for k, _ in CMAPS}
    cfg["cmap"] = cmap if cmap in valid_cmaps else "auto"
    cfg["reverse"] = bool(raw.get("reverse", False))
    bg = str(raw.get("bg", "auto")).strip()
    cfg["bg"] = bg if bg in {"auto", "#ffffff", "#fafaf7", "#f4f6f8", "#111827"} else "auto"
    contours = raw.get("contours")
    cfg["contours"] = None if contours is None else bool(contours)
    cfg["grid"] = bool(raw.get("grid", True))
    cfg["north"] = bool(raw.get("north", True))
    cfg["colorbar"] = bool(raw.get("colorbar", True))
    try:
        clip_pct = float(raw.get("clip_pct", 2))
    except (TypeError, ValueError):
        clip_pct = 2.0
    cfg["clip_pct"] = max(0.0, min(15.0, clip_pct))
    try:
        dpi = int(raw.get("dpi", 240))
    except (TypeError, ValueError):
        dpi = 240
    cfg["dpi"] = dpi if dpi in {150, 240, 300, 600} else 240
    return cfg


def render(source, target, style, demo=False, config=None):
    theme = STYLES.get(style, STYLES["paper_clean"])
    cfg = sanitize_map_config(config)

    ground = theme["ground"] if cfg["bg"] == "auto" else cfg["bg"]
    is_dark = ground.lower() in {"#111827", "#0f172a"}
    ink = "#e5e7eb" if is_dark else ("#1f2328" if cfg["bg"] != "auto" else theme["ink"])
    grid_color = "#64748b" if is_dark else "#94a3b8"
    spine_color = "#334155" if is_dark else "#cbd5e1"

    cmap_name = theme["cmap"] if cfg["cmap"] == "auto" else cfg["cmap"]
    if cfg["reverse"]:
        cmap_name = cmap_name[:-2] if cmap_name.endswith("_r") else f"{cmap_name}_r"
    show_contours = theme.get("contours", False) if cfg["contours"] is None else cfg["contours"]

    # Determine data aspect ratio so figure fits tightly with zero awkward margins
    if source.suffix == ".tif":
        with raster_environment(), rasterio.open(source) as file:
            factor = min(1.0, 1200 / max(file.width, file.height))
            data = file.read(1, out_shape=(max(1, int(file.height * factor)), max(1, int(file.width * factor))), masked=True)
            left, bottom, right, top = file.bounds
            extent = (left, right, bottom, top)
        dx = max(abs(right - left), 1e-9)
        dy = max(abs(top - bottom), 1e-9)
        aspect = max(0.75, min(1.75, dx / dy))
    else:
        frame = gpd.read_file(source)
        left, bottom, right, top = frame.total_bounds
        dx = max(abs(right - left), 1e-9)
        dy = max(abs(top - bottom), 1e-9)
        aspect = max(0.75, min(1.75, dx / dy))

    fig_h = 5.2
    fig_w = fig_h * aspect + (0.95 if (source.suffix == ".tif" and cfg["colorbar"]) else 0.35)
    figure = Figure(figsize=(fig_w, fig_h), facecolor=ground, constrained_layout=True)
    axis = figure.add_subplot(111, facecolor=ground)

    axis.tick_params(colors=ink, labelsize=8, length=3.5, width=0.7)
    axis.xaxis.set_major_locator(MaxNLocator(nbins=5))
    axis.yaxis.set_major_locator(MaxNLocator(nbins=5))
    try:
        axis.ticklabel_format(style="plain", useOffset=False)
    except AttributeError:
        pass
    for spine in axis.spines.values():
        spine.set_color(spine_color)
        spine.set_linewidth(0.8)

    if cfg["grid"]:
        axis.grid(color=grid_color, alpha=0.22, linewidth=0.5, linestyle="--")
        axis.set_axisbelow(True)

    if source.suffix == ".tif":
        values = data.compressed()
        values = values[np.isfinite(values)]
        if not len(values):
            raise ValueError("栅格范围没有有效像元。")
        pct = cfg["clip_pct"]
        low, high = np.percentile(values, [pct, 100 - pct]) if pct > 0 else (float(np.min(values)), float(np.max(values)))
        if high <= low:
            low, high = float(np.min(values)), float(np.max(values)) + 1e-6
        map_image = axis.imshow(data, extent=extent, cmap=cmap_name, vmin=low, vmax=high, interpolation="nearest")
        if show_contours and min(data.shape) > 2 and high > low:
            axis.contour(
                np.linspace(left, right, data.shape[1]),
                np.linspace(top, bottom, data.shape[0]),
                data,
                levels=np.linspace(low, high, 11)[1:-1],
                colors=[ink],
                linewidths=0.4,
                alpha=0.38,
            )
        if demo:
            axis.plot(
                [102.14, 102.21, 102.28, 102.34, 102.41, 102.52, 102.58],
                [29.34, 29.31, 29.29, 29.22, 29.19, 29.15, 29.07],
                color="#0284c7", lw=2.2, zorder=5,
            )
        if cfg["colorbar"]:
            bar = figure.colorbar(map_image, ax=axis, fraction=0.036, pad=0.025, shrink=0.88)
            bar.outline.set_edgecolor(spine_color)
            bar.outline.set_linewidth(0.7)
            bar.ax.tick_params(labelsize=8, colors=ink, width=0.7)
            unit_label = cfg["unit"] or ("高程 (m)" if demo else "")
            if unit_label:
                bar.set_label(unit_label, color=ink, fontsize=8.5, labelpad=6)
    else:
        for flavor in ("Polygon", "LineString", "Point"):
            subset = frame[frame.geom_type.str.contains(flavor)]
            if not subset.empty:
                subset.plot(
                    ax=axis,
                    color=theme["fill"] if flavor == "Polygon" else theme["line"],
                    edgecolor=ink,
                    linewidth=0.7,
                    markersize=12,
                    alpha=0.85 if flavor == "Polygon" else 0.95,
                )
        axis.set_aspect("equal", adjustable="box")

    if cfg["title"]:
        axis.set_title(cfg["title"], color=ink, fontsize=11.5, fontweight="bold", pad=10)

    if cfg["north"]:
        axis.text(0.955, 0.945, "N", ha="center", va="center", transform=axis.transAxes, color=ink, fontsize=9.5, fontweight="bold")
        axis.annotate(
            "",
            xy=(0.955, 0.91),
            xytext=(0.955, 0.82),
            xycoords="axes fraction",
            arrowprops={"arrowstyle": "-|>", "color": ink, "lw": 1.0, "mutation_scale": 10},
        )

    out_dpi = cfg["dpi"] if str(target).lower().endswith((".png", ".pdf", ".svg")) else 180
    figure.savefig(target, dpi=out_dpi, facecolor=ground, bbox_inches="tight", pad_inches=0.14)
