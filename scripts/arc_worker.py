"""Run a named operation in the user's licensed ArcPy interpreter."""

import json
from pathlib import Path
import sys

import arcpy


def run(request):
    operation = request["op"]
    arcpy.env.overwriteOutput = False
    if operation == "environment":
        return {"version": arcpy.GetInstallInfo().get("Version"), "license": arcpy.ProductInfo()}
    if operation == "describe":
        source = request["source"]
        info = arcpy.Describe(source)
        return {"kind": info.dataType, "crs": info.spatialReference.name,
                "count": int(arcpy.management.GetCount(source)[0])}
    if operation == "buffer":
        source, target, distance = request["source"], request["target"], request["meters"]
        reference = arcpy.Describe(source).spatialReference
        if reference.name == "Unknown":
            raise ValueError("The input CRS is unknown")
        arcpy.analysis.Buffer(source, target, f"{distance} Meters", method="GEODESIC")
        return {"path": target, "count": int(arcpy.management.GetCount(target)[0]),
                "distance_meters": distance, "method": "GEODESIC"}
    aprx = arcpy.mp.ArcGISProject(request["project"])
    if operation == "project_info":
        return {"maps": [{"name": view.name, "layers": [layer.name for layer in view.listLayers()]}
                         for view in aprx.listMaps()], "layouts": [layout.name for layout in aprx.listLayouts()]}
    if operation == "save_copy":
        aprx.saveACopy(request["target"])
        return {"path": request["target"]}
    if operation == "export_layout":
        layout = next((item for item in aprx.listLayouts() if item.name == request["layout"]), None)
        if layout is None:
            raise ValueError("Layout not found")
        if Path(request["target"]).suffix.lower() == ".png":
            layout.exportToPNG(request["target"], resolution=150)
        else:
            layout.exportToPDF(request["target"], resolution=150)
        return {"path": request["target"], "layout": layout.name}
    raise ValueError("Unknown ArcPy operation")


if __name__ == "__main__":
    try:
        result = {"ok": True, **run(json.load(sys.stdin))}
    except Exception as error:
        result = {"ok": False, "error_type": type(error).__name__, "reason": str(error)[:1200]}
    print(json.dumps(result, ensure_ascii=True))
