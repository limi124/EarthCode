"""Run live MCP acceptance against a dedicated test project and public sample data."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

import geopandas as gpd
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from integrations import profiles, server


async def acceptance(args):
    destination = args.out.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    points = destination / "points.shp"
    gpd.GeoDataFrame({"point_id": [1, 2, 3]}, geometry=[Point(500000, 3400000), Point(500500, 3400000),
                     Point(501000, 3400000)], crs="EPSG:32650").to_file(points, index=False)
    report = {}
    for engine in args.engine:
        definition = server(engine, profiles()[engine])
        if definition is None:
            raise ValueError(f"Enable {engine} in the project integration config")
        executable, *arguments = definition["command"]
        options = StdioServerParameters(command=executable, args=arguments,
                                       env={**os.environ, **definition["environment"]})
        async with stdio_client(options) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=150) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}

                async def call(name, params=None):
                    assert name in names, (name, names)
                    result = await session.call_tool(name, params or {})
                    data = result.structured_content or [item.text for item in result.content if item.type == "text"]
                    assert not result.is_error, (name, data)
                    return data

                report[engine] = {"tools": len(names)}
                if engine == "qgis-desktop":
                    if not args.qgis_project:
                        raise ValueError("Provide the path to an open, dedicated --qgis-project")
                    status = await call("diagnose")
                    info = await call("get_project_info")
                    target = args.qgis_project.resolve().as_posix().casefold()
                    if target not in json.dumps(info, ensure_ascii=False).replace("\\\\", "/").casefold():
                        raise ValueError(f"QGIS active project differs from test project: {info}")
                    buffered = destination / "qgis-buffer.gpkg"
                    await call("execute_processing", {"algorithm": "native:buffer", "parameters": {
                        "INPUT": points.as_posix(), "DISTANCE": 40, "SEGMENTS": 16, "OUTPUT": buffered.as_posix(),
                    }, "load_results": True, "timeout": 30})
                    await call("render_map", {"path": (destination / "qgis-map.png").as_posix(), "width": 960, "height": 600})
                    with Image.open(destination / "qgis-map.png") as picture:
                        assert picture.size == (960, 600) and len(picture.convert("RGB").getcolors(10000) or [0] * 10) > 2
                    data = gpd.read_file(buffered)
                    assert len(data) == 3 and (data.area.between(4500, 5500)).all()
                    report[engine].update(diagnose=status, features=len(data), area_m2=data.area.round(2).tolist(), map="qgis-map.png")
                if engine == "arcgis-pro":
                    license_info = await call("environment")
                    details = await call("describe_layer", {"source": str(points)})
                    assert details["count"] == 3
                    buffered = destination / "arcgis-buffer.shp"
                    await call("buffer", {"source": str(points), "target": str(buffered), "meters": 40})
                    data = gpd.read_file(buffered).to_crs(32650)
                    assert len(data) == 3 and (data.area.between(4500, 5500)).all()
                    report[engine].update(environment=license_info, features=len(data), area_m2=data.area.round(2).tolist())
                    if args.arcgis_project:
                        info = await call("project_info", {"project": str(args.arcgis_project.resolve())})
                        await call("save_project_copy", {"project": str(args.arcgis_project.resolve()),
                                                         "target": str(destination / "copy.aprx")})
                        copied = await call("project_info", {"project": str(destination / "copy.aprx")})
                        assert copied == info
                        report[engine]["project"] = info
                        if args.arcgis_layout:
                            image = destination / "arcgis-layout.png"
                            await call("export_layout", {"project": str(destination / "copy.aprx"),
                                                         "layout": args.arcgis_layout, "target": str(image)})
                            with Image.open(image) as picture:
                                assert picture.width > 500 and picture.height > 500
                                assert len(picture.convert("RGB").getcolors(10000) or [0] * 10) > 2
                            report[engine]["export"] = image.name
                if engine == "arcgis-web":
                    info = await call("portal_info")
                    output = destination / "public.geojson"
                    receipt = await call("export_features", {"layer_url": args.layer, "target": str(output), "limit": 3})
                    data = gpd.read_file(output)
                    assert 0 < len(data) == receipt["features"] <= 3 and data.crs.to_epsg() == 4326
                    report[engine].update(portal=info, export=receipt)
                (destination / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", action="append", required=True, choices=["qgis-desktop", "arcgis-pro", "arcgis-web"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--qgis-project", type=Path)
    parser.add_argument("--arcgis-project", type=Path)
    parser.add_argument("--arcgis-layout")
    parser.add_argument("--layer", default="https://sampleserver6.arcgisonline.com/arcgis/rest/services/Census/MapServer/3")
    print(json.dumps(asyncio.run(acceptance(parser.parse_args())), ensure_ascii=False, indent=2))
