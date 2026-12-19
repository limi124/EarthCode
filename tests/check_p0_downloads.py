"""Focused P0 regression checks. Run with the project's Python environment."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import numpy as np
import rasterio
from rasterio.transform import Affine
import workbench as wb
import workbench_downloads as dl
from workbench_geo import make_demo


class Value:
    def __init__(self, data): self.data = data
    def getInfo(self): return self.data


class Region:
    def bounds(self): return self
    def coordinates(self): return Value([[[0,0],[.008,0],[.008,.008],[0,.008],[0,0]]])


class Image:
    def __init__(self, folder): self.folder, self.calls, self.fail_at = folder, 0, 2
    def bandNames(self): return Value(['elevation'])
    def toFloat(self): return self
    def clip(self, region): return self
    def unmask(self, value, sameFootprint): return self
    def getDownloadURL(self, options):
        self.calls += 1
        if self.calls == self.fail_at: raise ValueError('simulated network interruption')
        path = self.folder / f'server-{self.calls}.tif'
        width, height = options['dimensions']
        with rasterio.open(path, 'w', driver='GTiff', width=width, height=height,
                           count=1, dtype='float32', crs=options['crs'],
                           transform=Affine(*options['crs_transform'])) as dest:
            dest.write(np.ones((1,height,width), dtype='float32'))
        return path.as_uri()


def main():
    previous = getattr(wb, 'DATA', None)
    with TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        try:
            wb.DATA = root
            thread = wb.new_thread()
            identifier = thread['id']
            area = wb.set_study_area(identifier, {'name':'study', 'bbox':[120,30,121,31]})['study_area']
            request = wb.prepare_download(identifier, {'provider':'terrain'})
            wb.set_study_area(identifier, {'name':'changed', 'bbox':[110,20,111,21]})
            assert request['bbox'] == [120,30,121,31]
            assert area['file'] != wb.load(wb.thread_path(identifier)/'thread.json')['study_area']['file']
            explicit = wb.prepare_download(identifier, {'provider':'terrain', 'use_study':False, 'bbox':[100,10,101,11]})
            assert explicit['bbox'] == [100,10,101,11] and not explicit.get('study_geometry')
            with patch.object(wb, 'get_settings', return_value={'gee_project':'test'}):
                assert wb.prepare_download(identifier, {'provider':'gee','product':'srtm','scale':30})['project'] == 'test'
                try:
                    wb.prepare_download(identifier, {'provider':'gee','product':'srtm','scale':float('nan')})
                    raise AssertionError('nan accepted')
                except ValueError: pass
            tile_folder = root/'tiling'
            tile_folder.mkdir()
            image = Image(tile_folder)
            try:
                dl.tiled_image(None, image, Region(), 1, 'EPSG:4326', tile_folder, lambda **kw:None)
                raise AssertionError('failure was ignored')
            except ValueError: pass
            assert len(list((tile_folder/'tiles').glob('*.tif'))) == 1
            image.fail_at = -1
            result = dl.tiled_image(None, image, Region(), 1, 'EPSG:4326', tile_folder, lambda **kw:None)
            assert image.calls == 5  # four tiles, one failed call, first tile reused
            with rasterio.open(result) as raster:
                assert raster.width == raster.height == 891
                assert np.all(raster.read() == 1)
            task_id = 'a'*12
            task_folder = root/'downloads'/task_id
            task_folder.mkdir(parents=True)
            make_demo(task_folder/'download.tif')
            task = {'id':task_id,'thread':identifier,'request':{}}
            outcome = {'file':'download.tif','meta':{'name':'DEM','source':'test','kind':'raster','count':None}}
            wb.complete_download(task, outcome)
            wb.complete_download(task, outcome)
            assert len(wb.load(wb.thread_path(identifier)/'thread.json')['layers']) == 1
            wb.save(task_folder/'task.json', {**task,'state':'running','attempt':1,'updated':dl.now()})
            manager = dl.Downloads(root/'downloads', lambda task,result:[])
            assert manager.get(task_id)['state'] == 'failed'
            with patch.object(manager.pool, 'submit'):
                assert manager.retry(task_id)['state'] == 'queued'
                assert manager.cancel(task_id)['state'] == 'cancelled'
                assert manager.retry(task_id)['attempt'] == 3
            manager.pool.shutdown(wait=True)
            print('PASS: study snapshots, explicit bounds, scale validation, tiled resume/mosaic, idempotent import, restart recovery, cancellation/retry')
        finally:
            wb.DATA = previous


if __name__ == '__main__': main()
