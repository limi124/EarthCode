"""Persistent local download queue and isolated GIS download worker."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import uuid4
from urllib.request import Request, urlopen

from research import load, save, terminate_tree
from geo import raster_environment

ACTIVE = {"queued", "running", "importing"}


def now():
    return datetime.now().isoformat(timespec="seconds")


class Downloads:
    def __init__(self, directory, complete):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.complete = complete
        self.lock = threading.RLock()
        self.processes = {}
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="download")
        for path in self.directory.glob('*/task.json'):
            task = load(path)
            if task['state'] in ACTIVE:
                task.update(state='failed', error='工作台已重启，点击重试继续下载。', updated=now())
                save(path, task)

    def path(self, identifier):
        if len(identifier) != 12 or any(c not in '0123456789abcdef' for c in identifier):
            raise ValueError('下载任务编号无效。')
        path = self.directory / identifier / 'task.json'
        if not path.is_file():
            raise FileNotFoundError('下载任务不存在。')
        return path

    def get(self, identifier):
        with self.lock:
            path = self.path(identifier)
            task = load(path)
            progress = path.with_name('progress.json')
            if progress.exists():
                task['progress'] = load(progress)
            # Expressions and local paths belong to the worker, not the UI.
            task.pop('request', None)
            return task

    def list(self):
        return sorted([self.get(p.parent.name) for p in self.directory.glob('*/task.json')],
                      key=lambda item: item['updated'], reverse=True)

    def submit(self, thread, request):
        identifier = uuid4().hex[:12]
        folder = self.directory / identifier
        folder.mkdir()
        task = {'id': identifier, 'thread': thread, 'name': request.get('name', request['provider']),
                'state': 'queued', 'created': now(), 'updated': now(), 'error': '',
                'request': request, 'attempt': 1}
        save(folder / 'task.json', task)
        self.pool.submit(self.run, identifier)
        return self.get(identifier)

    def cancel(self, identifier):
        with self.lock:
            path = self.path(identifier)
            task = load(path)
            if task['state'] not in ACTIVE:
                return self.get(identifier)
            process = self.processes.get(identifier)
            if process and process.poll() is None:
                terminate_tree(process.pid)
            task.update(state='cancelled', updated=now(), error='任务已取消，可点击重试。')
            save(path, task)
            return self.get(identifier)

    def retry(self, identifier):
        with self.lock:
            path = self.path(identifier)
            task = load(path)
            if task['state'] not in {'failed', 'cancelled'} or identifier in self.processes:
                raise ValueError('任务尚未结束，请稍后重试。')
            task.update(state='queued', error='', updated=now(), attempt=task['attempt'] + 1)
            path.with_name('progress.json').unlink(missing_ok=True)
            save(path, task)
            self.pool.submit(self.run, identifier)
            return self.get(identifier)

    def run(self, identifier):
        path = self.path(identifier)
        process = None
        try:
            with self.lock:
                task = load(path)
                if task['state'] != 'queued':
                    return
                task.update(state='running', updated=now())
                save(path, task)
                path.with_name('result.json').unlink(missing_ok=True)
                with path.with_name('worker.log').open('wb') as log:
                    process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--worker', str(path)],
                        stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                self.processes[identifier] = process
            process.wait()
            with self.lock:
                task = load(path)
                if task['state'] == 'cancelled':
                    return
                result_path = path.with_name('result.json')
                result = load(result_path) if result_path.exists() else {'error': '下载进程意外退出，请重试。'}
                if process.returncode or result.get('error'):
                    raise ValueError(result.get('error', '下载失败，请重试。'))
                task.update(state='importing', updated=now())
                save(path, task)
                layers = self.complete(task, result)
                task.update(state='completed', layers=layers, updated=now(), error='')
                save(path, task)
        except Exception as error:
            with self.lock:
                task = load(path)
                if task['state'] != 'cancelled':
                    task.update(state='failed', updated=now(), error=str(error))
                    save(path, task)
        finally:
            with self.lock:
                if process is not None and self.processes.get(identifier) is process:
                    self.processes.pop(identifier, None)


def download(url, target, progress):
    """Stream bytes with real progress and an atomic destination replacement."""
    temporary = target.with_name(target.name + '.' + uuid4().hex + '.part')
    try:
        with urlopen(Request(url, headers={'User-Agent': 'EarthCode/1.0'}), timeout=120) as response:
            total = int(response.headers.get('Content-Length') or 0)
            received = 0
            with temporary.open('wb') as stream:
                while chunk := response.read(256 * 1024):
                    stream.write(chunk)
                    received += len(chunk)
                    progress(stage='正在接收数据', bytes=received, total_bytes=total)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


@raster_environment()
def tiled_image(ee, image, geometry, scale, crs, folder, progress):
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window
    box = geometry.bounds().coordinates().getInfo()[0]
    west, south, east, north = min(p[0] for p in box), min(p[1] for p in box), max(p[0] for p in box), max(p[1] for p in box)
    left, bottom, right, top = transform_bounds('EPSG:4326', crs, west, south, east, north)
    output_crs = rasterio.crs.CRS.from_user_input(crs)
    unit = scale / 111320
    if output_crs.is_projected:
        unit = scale / output_crs.linear_units_factor[1]
    if output_crs.is_geographic and crs != 'EPSG:4326':
        raise ValueError('经纬度输出请使用 EPSG:4326，或选择米制投影坐标系。')
    width, height = math.ceil((right-left)/unit), math.ceil((top-bottom)/unit)
    if width < 1 or height < 1:
        raise ValueError('研究区范围为空。')
    tiles = folder / 'tiles'
    tiles.mkdir(exist_ok=True)
    bands = len(image.bandNames().getInfo())
    if not bands:
        raise ValueError('影像没有可下载波段，请检查日期和数据覆盖。')
    # Keep each float32 tile comfortably below the GEE direct-download limit.
    tile_size = max(1, min(512, int(math.sqrt(8 * 1024 * 1024 / (4 * bands)))))
    total = math.ceil(width/tile_size) * math.ceil(height/tile_size)
    completed = 0
    output = folder / 'download.tif'
    partial = folder / ('mosaic-' + uuid4().hex + '.part.tif')
    transform = from_origin(left, top, unit, unit)
    profile = dict(driver='GTiff', width=width, height=height, count=bands, dtype='float32',
                   crs=crs, transform=transform, nodata=-9999, compress='deflate', BIGTIFF='IF_SAFER')
    with rasterio.open(partial, 'w', **profile) as dest:
        for row in range(0, height, tile_size):
            for col in range(0, width, tile_size):
                tile_width, tile_height = min(tile_size, width-col), min(tile_size, height-row)
                tile = tiles / f'{row}-{col}.tif'
                progress(stage='准备 GEE 分块', completed=completed, total=total, bytes=0, total_bytes=0)
                if tile.exists():
                    try:
                        with rasterio.open(tile) as source:
                            valid = source.width == tile_width and source.height == tile_height and source.count == bands
                    except Exception:
                        valid = False
                    if not valid:
                        tile.unlink()
                if not tile.exists():
                    tile_transform = [unit, 0, left+col*unit, 0, -unit, top-row*unit]
                    url = image.toFloat().clip(geometry).unmask(-9999, sameFootprint=False).getDownloadURL({
                        'crs': crs, 'crs_transform': tile_transform, 'dimensions': [tile_width, tile_height],
                        'format': 'GEO_TIFF', 'filePerBand': False})
                    download(url, tile, progress)
                with rasterio.open(tile) as source:
                    dest.write(source.read(), window=Window(col, row, tile_width, tile_height))
                completed += 1
                progress(stage='已完成 GEE 分块', completed=completed, total=total)
    progress(stage='正在完成拼接', completed=completed, total=total)
    partial.replace(output)
    return output


@raster_environment()
def clip_file(path, geometry):
    from shapely.geometry import shape, mapping
    if not geometry:
        return
    if path.suffix == '.tif':
        import rasterio
        from rasterio.mask import mask
        from rasterio.warp import transform_geom
        with rasterio.open(path) as source:
            shapes = [transform_geom('EPSG:4326', source.crs, geometry)]
            data, transform = mask(source, shapes, crop=True, filled=False)
            profile = source.profile.copy()
            profile.update(height=data.shape[1], width=data.shape[2], transform=transform,
                           dtype='float32', nodata=-9999)
        partial = path.with_name('clipped.tif')
        with rasterio.open(partial, 'w', **profile) as dest:
            dest.write(data.astype('float32').filled(-9999))
        partial.replace(path)
    else:
        import geopandas as gpd
        frame = gpd.read_file(path).to_crs(4326)
        frame.geometry = frame.geometry.intersection(shape(geometry))
        frame = frame[~frame.geometry.is_empty & frame.geometry.notna()]
        if frame.empty:
            raise ValueError('研究区内没有匹配数据。')
        frame.to_file(path, driver='GeoJSON', index=False)


def worker(path):
    import workbench_geo as geo
    initial_task = load(path)
    request = initial_task['request']
    folder = path.parent
    progress_state = {}
    def progress(**values):
        task = load(path)
        if task['attempt'] != initial_task['attempt'] or task['state'] != 'running':
            raise RuntimeError('任务已取消或已被新的尝试替代。')
        progress_state.update(values)
        save(folder / 'progress.json', progress_state)
    try:
        progress(stage='正在连接数据服务', bytes=0, total_bytes=0)
        geo.HTTP_PROGRESS = progress
        provider = request['provider']
        target = folder / ('download.geojson' if provider in {'osm', 'admin', 'gee-vector'} else 'download.tif')
        geometry = request.get('study_geometry')
        if provider == 'admin':
            meta = geo.get_admin(request['code'], request.get('children', False), target)
        elif provider == 'osm':
            count = geo.get_osm(request['product'], request['bbox'], target)
            meta = {'name': request['name'], 'source': '© OpenStreetMap contributors · ODbL', 'kind': 'vector', 'count': count}
        elif provider == 'terrain':
            zoom = geo.get_public_dem(request['bbox'], target)
            meta = {'name': '公开 DEM', 'source': f'Mapzen / AWS Terrain Tiles · z{zoom}', 'kind': 'raster', 'count': None}
        else:
            ee = geo.gee(request.get('project'))
            if provider == 'gee-vector':
                collection = ee.deserializer.decode(request['expression'])
                if geometry:
                    region = ee.Geometry(geometry)
                    collection = collection.filterBounds(region).map(lambda feature: feature.intersection(region, 1))
                download(collection.getDownloadURL(filetype='geojson'), target, progress)
                meta = {'name': request['name'], 'source': 'Google Earth Engine', 'kind': 'vector', 'count': None}
            else:
                if geometry:
                    region = ee.Geometry(geometry)
                elif request.get('region'):
                    region = ee.deserializer.decode(request['region'])
                else:
                    region = ee.Geometry.Rectangle(request['bbox'], None, False)
                if provider == 'gee-image':
                    image = ee.deserializer.decode(request['expression'])
                else:
                    asset, band = geo.DATASETS[request['product']]
                    image = (ee.ImageCollection(asset).filterBounds(region).select(band).mosaic()
                             if request['product'] == 'copernicus' else ee.Image(asset).select(band))
                target = tiled_image(ee, image, region, request['scale'], request.get('crs', 'EPSG:4326'), folder, progress)
                meta = {'name': request['name'], 'source': 'Google Earth Engine', 'kind': 'raster', 'count': None}
        if geometry and provider in {'osm', 'terrain'}:
            progress(stage='正在按研究区边界裁剪')
            clip_file(target, geometry)
        progress(stage='正在核对坐标系和空间范围')
        geo.file_bounds(target)
        save(folder / 'result.json', {'file': target.name, 'meta': meta})
    except Exception as error:
        task = load(path)
        if task['attempt'] == initial_task['attempt'] and task['state'] == 'running':
            save(folder / 'result.json', {'error': str(error)})
        raise


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--worker':
        worker(Path(sys.argv[2]))
