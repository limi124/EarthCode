"""Scoped ArcGIS Pro and read-only ArcGIS REST MCP endpoints."""

import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from mcp.server.mcpserver import MCPServer

MODE = sys.argv[1]
ROOT = Path(os.environ["RESEARCH_GIS_ROOT"]).resolve(strict=True)
WORKBENCH = Path(os.environ["RESEARCH_GIS_WORKBENCH"]).resolve(strict=True) if os.environ.get("RESEARCH_GIS_WORKBENCH") else None
mcp = MCPServer(MODE)


def scoped(value, endings, write=False):
    path = Path(value)
    base = WORKBENCH if WORKBENCH and path.parts[:1] in {("inputs",), ("artifacts",)} else ROOT
    path = (path if path.is_absolute() else base / path).resolve()
    allowed = path.is_relative_to(ROOT)
    if WORKBENCH:
        allowed = allowed or path.is_relative_to(WORKBENCH / "artifacts") or (
            not write and path.is_relative_to(WORKBENCH / "inputs"))
    if not allowed or path.suffix.lower() not in endings:
        raise ValueError("Path or file format is outside this integration's project scope")
    if write and (path.exists() or not path.parent.is_dir()):
        raise ValueError("Output must be new, with an existing parent directory")
    if not write and not path.is_file():
        raise ValueError("Source file does not exist")
    return str(path)


def arc(operation, **values):
    command = [os.environ["RESEARCH_ARCPY_PYTHON"], str(Path(__file__).with_name("arc_worker.py"))]
    result = subprocess.run(command, input=json.dumps({"op": operation, **values}), encoding="utf-8",
                            capture_output=True, timeout=150, env={**os.environ, "PYTHONUTF8": "1"})
    try:
        answer = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as error:
        raise RuntimeError(f"ArcPy process did not return JSON (exit {result.returncode})") from error
    if not answer.get("ok"):
        raise RuntimeError(f"{answer.get('error_type')}: {answer.get('reason')}")
    return answer


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, msg, headers, new_url):
        return None


def endpoint(value):
    parts = urlsplit(value)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or parts.port not in {None, 443}):
        raise ValueError("Expected an HTTPS ArcGIS endpoint without credentials or query parameters")
    return parts


def rest(url, parameters, expected_geojson=False):
    host = endpoint(url).hostname
    portal_host = endpoint(portal()).hostname
    allowed = {portal_host, *os.environ.get("RESEARCH_ARCGIS_HOSTS", "").lower().split(",")}
    if host not in allowed:
        raise ValueError("Feature host must be listed in the project integration configuration")
    body = dict(parameters)
    token = os.environ.get(os.environ.get("RESEARCH_ARCGIS_TOKEN_ENV", "ARCGIS_PORTAL_TOKEN"))
    token_hosts = {portal_host, *os.environ.get("RESEARCH_ARCGIS_TOKEN_HOSTS", "").lower().split(",")}
    if token and host in token_hosts:
        body["token"] = token
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
    query = urlencode(body)
    request = (Request(url, data=query.encode(), headers=headers) if "token" in body
               else Request(f"{url}?{query}", headers=headers))
    try:
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(24_000_001)
    except HTTPError as error:
        raise RuntimeError(f"ArcGIS HTTP {error.code}") from error
    if len(raw) > 24_000_000:
        raise ValueError("Response too large. Query fewer features or fields.")
    payload = json.loads(raw)
    if "error" in payload:
        error = payload["error"]
        raise RuntimeError(f"ArcGIS REST {error.get('code')}: {error.get('message', 'request rejected')}")
    if expected_geojson and payload.get("type") != "FeatureCollection":
        raise RuntimeError("ArcGIS endpoint did not return a GeoJSON feature collection")
    return payload


def portal():
    return os.environ["RESEARCH_ARCGIS_PORTAL"].rstrip("/")


if MODE == "arcgis-pro":
    @mcp.tool(structured_output=True)
    def environment() -> dict[str, Any]:
        """Check ArcGIS Pro version and ArcPy licensing."""
        return arc("environment")

    @mcp.tool(structured_output=True)
    def describe_layer(source: str) -> dict[str, Any]:
        """Return feature count and CRS of an existing shapefile under the project root."""
        return arc("describe", source=scoped(source, {".shp"}))

    @mcp.tool(structured_output=True)
    def buffer(source: str, target: str, meters: float) -> dict[str, Any]:
        """Make a geodesic buffer in meters as a new shapefile."""
        if not math.isfinite(meters) or meters <= 0:
            raise ValueError("Buffer distance must be positive")
        output = scoped(target, {".shp"}, write=True)
        if any(Path(output).with_suffix(ext).exists() for ext in (".dbf", ".shx", ".prj", ".cpg")):
            raise ValueError("An output shapefile component already exists")
        return arc("buffer", source=scoped(source, {".shp"}), target=output, meters=meters)

    @mcp.tool(structured_output=True)
    def project_info(project: str) -> dict[str, Any]:
        """List maps, layers and layouts in a saved APRX file."""
        return arc("project_info", project=scoped(project, {".aprx"}))

    @mcp.tool(structured_output=True)
    def save_project_copy(project: str, target: str) -> dict[str, Any]:
        """Save a new copy of a saved APRX without modifying the source."""
        return arc("save_copy", project=scoped(project, {".aprx"}), target=scoped(target, {".aprx"}, write=True))

    @mcp.tool(structured_output=True)
    def export_layout(project: str, layout: str, target: str) -> dict[str, Any]:
        """Export a named layout from a saved APRX to a new PNG or PDF."""
        return arc("export_layout", project=scoped(project, {".aprx"}), layout=layout,
                   target=scoped(target, {".png", ".pdf"}, write=True))

elif MODE == "arcgis-web":
    @mcp.tool(structured_output=True)
    def portal_info() -> dict[str, Any]:
        """Read the version and owning system of the configured ArcGIS Portal."""
        info = rest(portal() + "/sharing/rest/info", {"f": "json"})
        return {key: info.get(key) for key in ("currentVersion", "owningSystemUrl")}

    @mcp.tool(structured_output=True)
    def search_items(query: str, limit: int = 10) -> dict[str, Any]:
        """Search accessible ArcGIS Portal content. Results contain item IDs and service URLs."""
        if not 1 <= limit <= 50 or not query.strip():
            raise ValueError("Provide a query and a limit of 1–50")
        data = rest(portal() + "/sharing/rest/search", {"f": "json", "q": query, "num": limit})
        return {"total": data.get("total"), "items": [{key: item.get(key) for key in ("id", "title", "type", "url")}
                                                     for item in data.get("results", [])]}

    @mcp.tool(structured_output=True)
    def export_features(layer_url: str, target: str, where: str = "1=1", limit: int = 100) -> dict[str, Any]:
        """Query up to 500 public or authorized ArcGIS features as a new WGS84 GeoJSON."""
        if not 1 <= limit <= 500 or not where.strip():
            raise ValueError("Provide a filter and a limit of 1–500")
        if not re.search(r"/(?:FeatureServer|MapServer)/\d+$", endpoint(layer_url).path, re.IGNORECASE):
            raise ValueError("URL must identify an ArcGIS feature or map service layer")
        file = Path(scoped(target, {".geojson"}, write=True))
        data = rest(layer_url + "/query", {"f": "geojson", "where": where, "outFields": "*", "outSR": "4326",
                                           "returnGeometry": "true", "resultRecordCount": limit}, expected_geojson=True)
        features = data.get("features", [])
        if not isinstance(features, list) or len(features) > limit:
            raise RuntimeError("Service did not honor the requested feature limit")
        with file.open("x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, allow_nan=False)
        return {"path": str(file), "features": len(features), "crs": "EPSG:4326",
                "possibly_truncated": bool(data.get("exceededTransferLimit")) or len(features) == limit}

else:
    raise ValueError(f"Unknown GIS mode {MODE}")

if __name__ == "__main__":
    mcp.run()
