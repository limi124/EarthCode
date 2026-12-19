"""GEE helpers available to Earth Code conversation scripts."""
import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4


def initialize():
    from workbench_geo import gee
    return gee(os.environ.get("EARTHCODE_GEE_PROJECT", ""))


def _download(url, target, vector=False):
    target = Path(target).resolve()
    artifacts = (Path.cwd() / "artifacts").resolve()
    if artifacts not in target.parents:
        raise ValueError("下载结果必须保存到当前对话的 artifacts 目录。")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.stem + "." + uuid4().hex + ".part")
    try:
        request = Request(url, headers={"User-Agent": "EarthCode/1.0"})
        with urlopen(request, timeout=120) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
        if vector:
            import geopandas as gpd
            payload = json.loads(temporary.read_text(encoding="utf-8"))
            frame = gpd.GeoDataFrame.from_features(payload["features"], crs="EPSG:4326")
            if frame.empty:
                raise ValueError("GEE 返回空矢量集合。")
        else:
            import rasterio
            with rasterio.open(temporary) as dataset:
                if not dataset.crs or not dataset.count:
                    raise ValueError("GEE 返回的栅格缺少坐标系或波段。")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return str(target)


def study_region():
    """Return the exact WGS84 study geometry captured for this conversation turn."""
    path = os.environ.get("EARTHCODE_STUDY_AREA")
    if not path:
        raise ValueError("当前对话还没有研究区，请先点击研究区设置。")
    ee = initialize()
    geometry = json.loads(Path(path).read_text(encoding="utf-8"))["features"][0]["geometry"]
    return ee.Geometry(geometry)


def _managed_download(payload, target, wait):
    base = os.environ.get("EARTHCODE_WORKBENCH_URL")
    thread = os.environ.get("EARTHCODE_THREAD")
    if not base or not thread:
        raise ValueError("后台分块下载需要从 Earth Code 对话中运行。")
    path = Path(target).resolve()
    if not path.is_relative_to((Path.cwd() / "artifacts").resolve()):
        raise ValueError("下载结果必须保存到当前对话的 artifacts 目录。")
    payload.update(output=path.relative_to(Path.cwd()).as_posix(), name=path.stem)
    request = Request(f"{base}/api/threads/{thread}/download", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    from urllib.error import HTTPError
    try:
        with urlopen(request, timeout=30) as response:
            task = json.load(response)["task"]
    except HTTPError as error:
        raise ValueError(json.load(error).get("error", str(error))) from error
    print("已提交后台下载任务 " + task['id'], flush=True)
    if not wait:
        return task
    while task['state'] not in {'completed', 'failed', 'cancelled'}:
        time.sleep(1)
        with urlopen(f"{base}/api/downloads/{task['id']}", timeout=30) as response:
            task = json.load(response)
    if task['state'] != 'completed':
        raise ValueError(task.get('error') or '下载未完成，请在下载任务中心查看。')
    return str(path)


def download_image(image, region, scale, target, crs="EPSG:4326", wait=True):
    """Queue an image download, automatically tile and mosaic, then add it to the map."""
    if Path(target).suffix.lower() not in {".tif", ".tiff"}:
        raise ValueError("栅格输出文件需使用 .tif 或 .tiff。")
    if not __import__('math').isfinite(float(scale)) or float(scale) <= 0:
        raise ValueError("像元尺寸必须为正数。")
    import ee
    if region is None:
        region = study_region()
    return _managed_download({"provider": "gee-image", "expression": ee.serializer.encode(image),
                              "region": ee.serializer.encode(region), "scale": float(scale),
                              "crs": crs, "use_study": False}, target, wait)


def download_features(collection, target, wait=True, use_study=True):
    if Path(target).suffix.lower() != ".geojson":
        raise ValueError("矢量输出文件需使用 .geojson。")
    import ee
    return _managed_download({"provider": "gee-vector", "expression": ee.serializer.encode(collection),
                              "use_study": use_study}, target, wait)
