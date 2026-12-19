"""Resolve project-local MCP profiles and run live, read-only health checks."""

import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
QGIS_PACKAGE = "git+https://github.com/nkarasiak/qgis-mcp.git@v0.15.5"


def profiles(overrides=None):
    example = json.loads((ROOT / "integrations.example.json").read_text(encoding="utf-8"))
    path = Path(os.environ.get("RESEARCH_INTEGRATIONS", ROOT / "integrations.local.json"))
    if path.is_file():
        supplied = json.loads(path.read_text(encoding="utf-8-sig"))
        unknown = supplied.keys() - example.keys()
        if unknown:
            raise ValueError(f"Unknown integrations: {sorted(unknown)}")
    else:
        supplied = {}
    overrides = overrides or {}
    return {name: {**profile, **supplied.get(name, {}), **overrides.get(name, {})}
            for name, profile in example.items()}


def substitute(value):
    def read_env(match):
        name = match[1]
        if not os.environ.get(name):
            raise ValueError(f"Missing environment variable {name}")
        return os.environ[name]
    return re.sub(r"\{env:([A-Za-z_][A-Za-z_0-9]*)\}", read_env, value.replace("{project}", str(ROOT)))


def server(name, config):
    if not config.get("enabled"):
        return None
    if name == "qgis-desktop":
        port = int(config.get("port", 9876))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid QGIS bridge port")
        uvx = shutil.which("uvx")
        if not uvx:
            raise ValueError("uvx is required for QGIS MCP")
        command = [uvx, "--from", config.get("package", QGIS_PACKAGE), "qgis-mcp-server"]
        return {"type": "local", "command": command, "environment": {
            "QGIS_MCP_HOST": "127.0.0.1", "QGIS_MCP_PORT": str(port), "QGIS_MCP_TRANSPORT": "stdio",
            "QGIS_MCP_AUTO_CONFIRM": "0", "QGIS_MCP_INSTANCES": "", "QGIS_MCP_TOOL_MODE": "granular",
        }, "timeout": 20000}
    if name in {"arcgis-pro", "arcgis-web"}:
        args = [sys.executable, str(ROOT / "scripts/gis_mcp.py"), name]
        env = {"RESEARCH_GIS_ROOT": substitute(config.get("root", "{project}"))}
        if name == "arcgis-pro":
            env["RESEARCH_ARCPY_PYTHON"] = substitute(config["python"])
            if not Path(env["RESEARCH_ARCPY_PYTHON"]).is_file():
                raise ValueError("ArcPy Python executable does not exist")
        else:
            env["RESEARCH_ARCGIS_PORTAL"] = substitute(config["portal"])
            env["RESEARCH_ARCGIS_HOSTS"] = ",".join(config.get("feature_hosts", []))
            env["RESEARCH_ARCGIS_TOKEN_HOSTS"] = ",".join(config.get("token_hosts", []))
            env["RESEARCH_ARCGIS_TOKEN_ENV"] = config.get("token_env", "ARCGIS_PORTAL_TOKEN")
        return {"type": "local", "command": args, "environment": env, "timeout": 180000}
    url = substitute(config["url"])
    address = urlsplit(url)
    if name == "arcgis-bridge":
        if (address.scheme != "http" or address.hostname not in {"127.0.0.1", "::1"}
                or not address.port or address.username or address.password or address.query or address.fragment):
            raise ValueError("请填写本机 ArcGIS Pro 插件的 MCP 地址，例如 http://127.0.0.1:8766/mcp。")
    elif not url.startswith("https://"):
        raise ValueError("Remote MCP requires an HTTPS URL")
    entry = {"type": "remote", "url": url, "headers": {key: substitute(value) for key, value in config.get("headers", {}).items()}}
    if "oauth" in config:
        entry["oauth"] = config["oauth"]
    return entry


def opencode_environment(overrides=None, workbench_scope=None):
    env = os.environ.copy()
    overlay = json.loads(env.get("OPENCODE_CONFIG_CONTENT", "{}"))
    configured = overlay.setdefault("mcp", {})
    for name, profile in profiles(overrides).items():
        if profile.get("enabled"):
            definition = server(name, profile)
            if workbench_scope is not None and name == "arcgis-pro":
                definition["environment"]["RESEARCH_GIS_WORKBENCH"] = str(workbench_scope)
            configured[name] = definition
        elif overrides and name in overrides:
            configured[name] = {"enabled": False}
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(overlay)
    return env


async def probe(definition, readonly, arguments=None):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def check(read, write):
        async with ClientSession(read, write, read_timeout_seconds=40) as session:
            hello = await session.initialize()
            listing = await session.list_tools()
            names = sorted(tool.name for tool in listing.tools)
            outcome = {"state": "connected", "server": hello.server_info.name, "tools": names}
            tool = next((candidate for candidate in readonly if candidate in names), None)
            if tool:
                result = await session.call_tool(tool, arguments or {})
                payload = result.structured_content or [item.text for item in result.content if item.type == "text"]
                failed = bool(result.is_error)
                if isinstance(payload, dict) and payload.get("ok") is False:
                    failed = True
                if isinstance(payload, dict) and payload.get("license") in {"NotInitialized", "Unavailable"}:
                    failed = True
                outcome.update(state="read_only_failed" if failed else "read_only_passed", sample=tool, result=payload)
            return outcome

    async with asyncio.timeout(60):
        if definition["type"] == "local":
            cmd, *args = definition["command"]
            options = StdioServerParameters(command=cmd, args=args, env={**os.environ, **definition["environment"]})
            async with stdio_client(options) as (read, write):
                return await check(read, write)
        from httpx2 import AsyncClient
        from mcp.client.streamable_http import streamable_http_client
        async with AsyncClient(headers=definition["headers"], timeout=45) as http:
            async with streamable_http_client(definition["url"], http_client=http) as (read, write):
                return await check(read, write)


def doctor(live, executable):
    try:
        result = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=8, check=True)
        runtime = {"state": "ready", "version": result.stdout.strip(), "path": executable}
    except (OSError, subprocess.SubprocessError) as error:
        runtime = {"state": "unavailable", "reason": type(error).__name__, "path": executable}
    connectors = {}
    for name, profile in profiles().items():
        try:
            definition = server(name, profile)
            if definition is None:
                connectors[name] = {"state": "disabled"}
            elif not live:
                connectors[name] = {"state": "configured"}
            elif name == "qgis-desktop":
                port = int(profile["port"])
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=2):
                        pass
                except OSError:
                    connectors[name] = {"state": "desktop_unreachable", "port": port}
                    continue
                connectors[name] = asyncio.run(probe(definition, ["diagnose", "get_project_info"]))
            else:
                selected = {"arcgis-pro": ["environment"], "arcgis-web": ["portal_info"],
                            "arcgis-docs": ["fetch_esri_developer_focus_areas"]}.get(name, [])
                connectors[name] = asyncio.run(probe(definition, selected))
        except (ValueError, KeyError) as error:
            connectors[name] = {"state": "needs_configuration", "reason": str(error)}
        except Exception as error:
            root = error
            while isinstance(root, BaseExceptionGroup):
                root = root.exceptions[0]
            response = getattr(root, "response", None)
            status = getattr(response, "status_code", None)
            connectors[name] = {"state": "authorization_required" if status in {401, 403} else "handshake_failed",
                                "reason": type(root).__name__, "http_status": status}
    print(json.dumps({"opencode": runtime, "python": sys.version.split()[0], "mcp": connectors},
                     ensure_ascii=False, indent=2))
