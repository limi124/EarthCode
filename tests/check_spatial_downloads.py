"""Regression checks for spatial conversation outputs and administrative downloads."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import workbench as wb
import earthcode_gee
from workbench_geo import get_admin, make_demo


def main():
    previous_data, previous_cwd = getattr(wb, "DATA", None), Path.cwd()
    with TemporaryDirectory() as temporary:
        try:
            wb.DATA = Path(temporary).resolve()
            thread = wb.new_thread()
            folder = wb.thread_path(thread['id'])
            artifacts = folder / 'artifacts'
            make_demo(artifacts / 'dem.tif')
            nested = artifacts / 'nested'
            nested.mkdir()
            vector = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'name': 'sample'}, 'geometry': {'type': 'Polygon', 'coordinates': [[[120,30],[121,30],[121,31],[120,30]]]}}]}
            (nested / 'boundary.geojson').write_text(json.dumps(vector))
            assert wb.import_artifact_layers(thread['id']) == []
            result = wb.load(folder / 'thread.json')
            assert len(result['layers']) == 2
            assert wb.import_artifact_layers(thread['id']) == []
            assert len(wb.load(folder / 'thread.json')['layers']) == 2
            vector['features'][0]['properties']['name'] = 'updated'
            (nested / 'boundary.geojson').write_text(json.dumps(vector))
            assert wb.import_artifact_layers(thread['id']) == []
            assert len(wb.load(folder / 'thread.json')['layers']) == 2
            (artifacts / 'broken.tif').write_text('incomplete')
            assert len(wb.import_artifact_layers(thread['id'])) == 1
            with patch('workbench_geo.http', return_value=json.dumps(vector).encode()):
                assert get_admin('330100', False, artifacts / 'admin.geojson')['count'] == 1
                try:
                    get_admin('../bad', False, artifacts / 'bad.geojson')
                    raise AssertionError('invalid code accepted')
                except ValueError:
                    pass
            os.chdir(folder)
            assert Path(earthcode_gee._download((artifacts / 'dem.tif').as_uri(), 'artifacts/copy.tif')).exists()
            try:
                earthcode_gee._download((artifacts / 'dem.tif').as_uri(), '../outside.tif')
                raise AssertionError('outside output accepted')
            except ValueError:
                pass
            with patch.dict(os.environ, {'EARTHCODE_GEE_PROJECT': 'test-project'}), patch('workbench_geo.gee') as init:
                earthcode_gee.initialize()
                init.assert_called_once_with('test-project')
            for layer in wb.load(folder / "thread.json")['layers']:
                assert wb.map_preview(thread['id'], layer['id'], 'paper_clean')[:8] == b'\x89PNG\r\n\x1a\n'
            print('PASS: import, deduplication, replacement, partial-file errors, admin validation, GEE project, atomic download, map rendering')
        finally:
            os.chdir(previous_cwd)
            wb.DATA = previous_data


if __name__ == '__main__':
    main()
