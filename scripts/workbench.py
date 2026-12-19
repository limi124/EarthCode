"""Local conversation, data and cartography UI on the existing OpenCode runner."""

import argparse
import asyncio
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from configparser import ConfigParser, Error as ConfigError
from datetime import datetime
from hashlib import sha256
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from threading import RLock, Thread
import time
from urllib.parse import unquote, urlsplit
from uuid import uuid4
from zipfile import BadZipFile, ZipFile
from io import BytesIO

from research import ROOT, environment, load, opencode, save, terminate_tree
from integrations import probe, profiles, server, substitute
from workbench_geo import CMAPS, DATASETS, DEFAULT_MAP_CONFIG, MAX_BYTES, OSM_TAGS, STYLES, file_bounds, get_admin, gee, get_gee_dem, get_osm, get_public_dem, make_demo, read_upload, render, sanitize_map_config
from workbench_skills import find_skills, github_package
from workbench_community import COOKIE_NAME, MAX_HUB_BODY, MAX_MAP_BYTES, SESSION_AGE, Community, LoginRequired, shared_origin, shared_request
from workbench_downloads import Downloads
import workbench_hosted as hosted

ASSETS = ROOT / "workbench"
ONBOARDING_MARKER = "onboarding-v1.done"
HEX = re.compile(r"[a-f0-9]{12}")
SKILL = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
LOCK = RLock()
RENDER_LOCK = RLock()
AGENT_LOCK = RLock()
GIS_AUTO_LOCK = RLock()
RUNNING = set()
ACTIVE_LOGS = {}
ACTIVE_PROCS = {}
CANCELLED = set()
GEE_AUTH = None
DOWNLOADS = None
LOCAL_URL = ""
ADMIN_CATALOG = None
ADMIN_LOCK = RLock()
GEE_CHECK = {"state": "unchecked", "message": "未验证"}
DEFAULTS = {
    "model_mode": "personal",
    "official_origin": "",
    "model": os.environ.get("RESEARCH_WORKBENCH_MODEL", ""),
    "gee_project": "",
    "style": "paper_clean",
    "api_provider": "opencode",
    "api_base_url": "",
}
API_PROVIDERS = {
    "opencode": {"env": None, "base_url": ""},
    "openrouter": {"env": "OPENROUTER_API_KEY", "base_url": ""},
    "deepseek": {"env": "DEEPSEEK_API_KEY", "base_url": ""},
    "openai": {"env": "OPENAI_API_KEY", "base_url": ""},
    "anthropic": {"env": "ANTHROPIC_API_KEY", "base_url": ""},
    "google": {"env": "GOOGLE_GENERATIVE_AI_API_KEY", "base_url": ""},
    "siliconflow": {"env": "WORKBENCH_CUSTOM_API_KEY", "base_url": "https://api.siliconflow.cn/v1"},
    "dashscope": {"env": "WORKBENCH_CUSTOM_API_KEY", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1"},
    "custom": {"env": "WORKBENCH_CUSTOM_API_KEY", "base_url": ""},
}
GIS_FIELDS = {"qgis-desktop": ("port",), "arcgis-pro": ("python", "root"), "arcgis-bridge": ("url",)}
GIS_LABELS = {"qgis-desktop": "QGIS 桌面", "arcgis-pro": "ArcGIS Pro · ArcPy", "arcgis-bridge": "ArcGIS Pro · 当前窗口"}


def gis_overrides():
    path = DATA / "gis.json"
    return load(path) if path.exists() else {}


def default_arcpy():
    if os.environ.get("RESEARCH_ARCPY_PYTHON") or os.name != "nt":
        return os.environ.get("RESEARCH_ARCPY_PYTHON", "")
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ESRI\ArcGISPro") as key:
            installation = winreg.QueryValueEx(key, "InstallDir")[0]
        path = Path(installation) / "bin/Python/envs/arcgispro-py3/python.exe"
        return str(path) if path.is_file() else ""
    except OSError:
        return ""


def gis_settings():
    effective = profiles(gis_overrides())
    result = {}
    for name, fields in GIS_FIELDS.items():
        profile = effective[name]
        result[name] = {key: profile.get(key, "") for key in ("enabled", *fields)}
        if name == "arcgis-pro":
            if result[name]["python"] == "{env:RESEARCH_ARCPY_PYTHON}":
                result[name]["python"] = default_arcpy()
            if result[name]["root"] == "{project}":
                result[name]["root"] = str(ROOT)
    return result


def gis_profile(name, data):
    enabled = data.get("enabled")
    if type(enabled) is not bool:
        raise ValueError("请选择是否启用连接。")
    if name == "qgis-desktop":
        port = str(data.get("port", "")).strip()
        if not port.isdecimal() or len(port) > 5 or not 1 <= int(port) <= 65535:
            raise ValueError("QGIS 端口必须为 1–65535。")
        return {"enabled": enabled, "port": int(port)}
    if name == "arcgis-pro":
        python = str(data.get("python", "")).strip()
        root = str(data.get("root", "")).strip() or "{project}"
        return {"enabled": enabled, "python": python or "{env:RESEARCH_ARCPY_PYTHON}", "root": root}
    return {"enabled": enabled, "url": str(data.get("url", "")).strip()}


def gis_definition(name, profile):
    if name == "arcgis-pro":
        if not Path(substitute(profile["root"])).is_dir():
            raise ValueError("ArcGIS 工程目录不存在。")
        if profile["python"] == "{env:RESEARCH_ARCPY_PYTHON}":
            profile = {**profile, "python": default_arcpy()}
        if not profile["python"] or not Path(substitute(profile["python"])).is_file():
            raise ValueError("请选择 ArcGIS Pro 的 ArcPy Python 可执行文件。")
    if name == "qgis-desktop" and not shutil.which("uvx"):
        raise ValueError("系统未找到 uvx，请安装 uv 后重启工作台。")
    return server(name, profile)


def test_gis(name, profile):
    definition = gis_definition(name, profile)
    if name == "qgis-desktop":
        try:
            with socket.create_connection(("127.0.0.1", int(profile["port"])), timeout=2):
                pass
        except OSError as error:
            raise ValueError("QGIS 桌面插件未响应。请在 QGIS 启动 MCP 插件并核对端口。") from error
    readonly = {"qgis-desktop": ["get_project_info"], "arcgis-pro": ["environment"]}.get(name, [])
    try:
        result = asyncio.run(probe(definition, readonly))
    except Exception as error:
        raise ValueError("MCP 握手失败。请确认服务正在运行并检查配置。") from error
    if not result["tools"] or result["state"] == "read_only_failed" or (readonly and result["state"] != "read_only_passed"):
        raise ValueError("MCP 已响应，但只读检查未通过。请检查工程或 ArcPy 许可。")
    return {"server": result["server"], "tools": len(result["tools"]), "checked": result.get("sample")}


def gis_command(prompt):
    text = prompt.casefold().strip().rstrip("。.!！")
    if text == "/gis":
        return tuple(GIS_FIELDS)
    if len(text) > 100 or "\n" in text or re.search(r"不要|别|取消|停止|禁用|怎么|如何|是否|教程|what|how|don't", text):
        return ()
    if not re.search(r"配置|接入|连接|设置|configure|set up", text):
        return ()
    explicit = re.search(r"(?:自动\s*(?:配置|接入|连接|设置)|mcp|autoconfig|automatically)", text)
    direct = re.fullmatch(r"(?:请|帮我|给我)?\s*(?:配置|接入|连接|设置|configure|set up)\s*"
                          r"(?:qgis|arcgis(?:\s+pro)?|arcpy|gis)(?:\s*(?:和|与|、|and)\s*(?:qgis|arcgis(?:\s+pro)?|arcpy|gis))?[吧吗]?", text)
    if not explicit and not direct:
        return ()
    selected = []
    if re.search(r"(?<![a-z0-9])qgis(?![a-z0-9])", text):
        selected.append("qgis-desktop")
    if re.search(r"(?<![a-z0-9])arc(?:gis|py)(?![a-z0-9])", text):
        if "当前窗口" not in text and "桥接" not in text:
            selected.append("arcgis-pro")
        if "arcpy" not in text:
            selected.append("arcgis-bridge")
    if not selected and (re.search(r"(?<![a-z0-9])gis(?![a-z0-9])", text) or "地理软件" in text):
        return tuple(GIS_FIELDS)
    return tuple(selected)


def qgis_auto_ports(port, explicit):
    candidates = [port] if explicit else [os.environ.get("QGIS_MCP_PORT"), port, 9876]
    if not explicit and os.environ.get("APPDATA"):
        config_dir = Path(os.environ["APPDATA"]) / "QGIS/QGIS3/profiles/default/QGIS"
        for config in config_dir.glob("QGIS*.ini"):
            try:
                settings = ConfigParser(interpolation=None)
                settings.read_string(config.read_text(encoding="utf-8-sig", errors="replace"))
                candidates.extend([settings.get("qgis_mcp", "port", fallback=""),
                                   settings.get("General", r"qgis_mcp\port", fallback="")])
            except (OSError, ConfigError):
                continue
    return list(dict.fromkeys(int(value) for value in candidates if str(value).isdecimal() and 1 <= int(value) <= 65535))


def auto_gis(selected):
    with GIS_AUTO_LOCK:
        before = gis_overrides()
        effective = profiles(before)

        def detect(name):
            profile = effective[name]
            if name == "arcgis-bridge" and not profile["url"]:
                return {"state": "needs_setup", "message": "请先在 ArcGIS Pro 启动兼容插件，并填写它提供的本机 MCP 地址。"}, None
            if name == "arcgis-pro" and profile["python"] == "{env:RESEARCH_ARCPY_PYTHON}":
                python = default_arcpy()
                if not python:
                    return {"state": "needs_setup", "message": "未检测到 ArcPy 环境。请确认已安装 ArcGIS Pro，或手动填写 ArcPy Python 路径。"}, None
                profile = {**profile, "python": python}
            options = [profile]
            if name == "qgis-desktop":
                explicit = "port" in before.get(name, {}) or int(profile["port"]) != 9876
                options = [{**profile, "port": port} for port in qgis_auto_ports(profile["port"], explicit)]
            reason = "没有可用的配置。"
            for option in options:
                try:
                    tested = test_gis(name, {**option, "enabled": True})
                    settings = {key: option[key] for key in GIS_FIELDS[name]}
                    return {"state": "enabled", "message": f"连接通过，已启用（{tested['tools']} 个工具）。"}, {**settings, "enabled": True}
                except ValueError as error:
                    reason = str(error)
            return {"state": "needs_setup", "message": reason}, None

        with ThreadPoolExecutor(max_workers=len(selected)) as pool:
            detected = dict(zip(selected, pool.map(detect, selected)))
        with LOCK:
            current = gis_overrides()
            updated = dict(current)
            for name, (result, settings) in detected.items():
                if settings is None:
                    continue
                if before.get(name) != current.get(name):
                    result.update(state="changed", message="检测期间手动配置已变更。已保留本次手动配置。")
                else:
                    updated[name] = settings
            if updated != current:
                save(DATA / "gis.json", updated)
        return {name: result for name, (result, _) in detected.items()}


def run_gis_chat(identifier, selected):
    try:
        results = auto_gis(selected)
        reply = "\n".join(f"{GIS_LABELS[name]}：{item['message']}" for name, item in results.items())
        failed = False
    except Exception as error:
        print(f"GIS automatic setup: {type(error).__name__}", file=sys.stderr)
        reply, failed = "自动配置未完成。请在「QGIS / ArcGIS 连接」检查本机设置。", True
    with LOCK:
        try:
            mutate(identifier, lambda t: t["messages"].append({"role": "assistant", "text": reply, "error": failed}))
        finally:
            RUNNING.discard(identifier)


def thread_path(identifier):
    if not HEX.fullmatch(identifier):
        raise ValueError("无效的对话 ID。")
    folder = DATA / "threads" / identifier
    if not (folder / "thread.json").is_file():
        raise FileNotFoundError("对话不存在。")
    return folder


def get_settings():
    path = DATA / "settings.json"
    saved = load(path) if path.exists() else {}
    return {key: saved.get(key, default) for key, default in DEFAULTS.items()}


def get_api_secret(settings):
    path = DATA / "secrets.json"
    try:
        record = load(path)
    except (OSError, ValueError):
        return ""
    if not isinstance(record, dict):
        return ""
    # Never reuse a key with another provider or API endpoint, even after a partial save.
    if any(record.get(k) != settings[k] for k in ("api_provider", "api_base_url")):
        return ""
    return str(record.get("api_key", "")).strip()


def save_api_secret(value, settings):
    path = DATA / "secrets.json"
    if not value:
        path.unlink(missing_ok=True)
        return
    save(path, {"api_provider": settings["api_provider"], "api_base_url": settings["api_base_url"], "api_key": value})
    if os.name == "posix":
        path.chmod(0o600)


def public_settings():
    with LOCK:
        settings = get_settings()
        return {**settings, "api_key_set": bool(get_api_secret(settings))}


def provider_url(provider, value):
    if provider != "custom":
        return API_PROVIDERS[provider]["base_url"]
    url = str(value or "").strip().rstrip("/")
    parts = urlsplit(url)
    if (not parts.hostname or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or re.search(r"[\s\\\x00-\x1f\x7f]", url)):
        raise ValueError("请填写完整的 API Base URL，不要包含凭据、查询参数或片段。")
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}):
        raise ValueError("API Base URL 需使用 HTTPS，本机地址也可使用 HTTP。")
    if parts.port == 0:
        raise ValueError("API 端口无效。")
    return url


def normalize_model(provider, value):
    model = str(value).strip()
    if not model:
        return ""
    if provider != "opencode":
        prefix = "custom" if provider in {"custom", "siliconflow", "dashscope"} else provider
        if not model.startswith(prefix + "/"):
            if "/" in model and prefix not in {"custom", "openrouter"}:
                raise ValueError("模型 ID 与服务商不匹配，请填写该服务商的模型名。")
            model = f"{prefix}/{model}"
    if len(model) > 180 or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*/[^\s/\x00-\x1f\x7f]+(?:/[^\s/\x00-\x1f\x7f]+)*", model):
        raise ValueError("模型格式为 provider/model。")
    return model


def update_settings(data, community_origin=""):
    current = get_settings()
    mode = data.get("model_mode", current["model_mode"])
    if mode not in ("personal", "official"):
        raise ValueError("请选择自带 API 或官方模型。")
    origin = current["official_origin"] if mode == "official" else ""
    if data.get("model_mode") == "official":
        if not community_origin or data.get("official_origin") != community_origin:
            raise ValueError("请先连接共享社区，核对官方模型服务地址后重新保存。")
        origin = community_origin
        # The personal profile stays on this computer, including its bound secret.
        data = {k: data[k] for k in ("style", "gee_project") if k in data}
    provider = str(data.get("api_provider", current["api_provider"])).strip()
    if provider not in API_PROVIDERS:
        raise ValueError("不支持的模型服务商。")
    previous_url = current["api_base_url"] if provider == current["api_provider"] else ""
    base_url = provider_url(provider, data.get("api_base_url", previous_url))
    model = normalize_model(provider, data.get("model", current["model"]))
    project = str(data.get("gee_project", current["gee_project"])).strip()
    style = data.get("style", current["style"])
    if project and not re.fullmatch(r"[a-z][a-z0-9-]{4,62}", project):
        raise ValueError("请输入 Google Cloud 项目 ID。")
    if style not in STYLES:
        raise ValueError("地图风格无效。")
    new_key = str(data.get("api_key") or "").strip()
    if provider == "opencode" and new_key:
        raise ValueError("请在 OpenCode 中登录，或选择具体的服务商后填写 Key。")
    if re.search(r"[\x00-\x1f\x7f]", new_key):
        raise ValueError("API Key 不可包含控制字符。")
    changed = (provider, base_url) != (current["api_provider"], current["api_base_url"])
    if get_api_secret(current) and changed and not (new_key or data.get("clear_api_key")):
        raise ValueError("更换服务商或 API 地址时，请填写新 Key 或勾选清除旧 Key。")
    settings = {"model": model, "gee_project": project, "style": style,
                "model_mode": mode, "official_origin": origin,
                "api_provider": provider, "api_base_url": base_url}
    if new_key or data.get("clear_api_key") or changed:
        save_api_secret(new_key, settings)
    save(DATA / "settings.json", settings)
    if project != current["gee_project"]:
        GEE_CHECK.update(state="unchecked", message="未验证")
    return public_settings()


def apply_custom_provider(config, settings):
    if settings.get("model_mode") == "official":
        config.setdefault("provider", {})["earthcode"] = {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Earth Code 官方模型",
            "options": {"baseURL": settings["official_origin"] + "/api/community/v1",
                        "apiKey": "{env:EARTHCODE_TURN_TICKET}"},
            "models": {hosted.MODEL_ID: {"name": "Earth Code 官方模型"}},
        }
        return
    if settings["api_provider"] not in {"siliconflow", "dashscope", "custom"}:
        return
    model_id = settings["model"].removeprefix("custom/")
    config.setdefault("provider", {})["custom"] = {
        "npm": "@ai-sdk/openai-compatible",
        "name": "Earth Code API",
        "options": {"baseURL": settings["api_base_url"], "apiKey": "{env:WORKBENCH_CUSTOM_API_KEY}"},
        "models": {model_id: {"name": model_id}},
    }


def inject_api_env(runtime, settings):
    runtime.pop("WORKBENCH_CUSTOM_API_KEY", None)
    runtime.pop("EARTHCODE_HOSTED_KEY", None)
    runtime.pop("EARTHCODE_TURN_TICKET", None)
    if settings.get("model_mode") == "official":
        for spec in API_PROVIDERS.values():
            if spec["env"]:
                runtime.pop(spec["env"], None)
        runtime["EARTHCODE_TURN_TICKET"] = settings["_ticket"]
        return
    variable = API_PROVIDERS[settings["api_provider"]]["env"]
    if variable:
        secret = get_api_secret(settings)
        if secret:
            runtime[variable] = secret


def skill_description(path):
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    parts = text.split("---", 2)
    fields = parts[1] if len(parts) == 3 and not parts[0].strip() else ""
    match = re.search(r"(?m)^description:[ \t]*(.+)$", fields)
    if not match:
        return ""
    value = match[1].strip().strip("'\"")
    return value[:220]


def skill_catalog():
    result = []
    for shelf, built_in in ((ROOT / ".opencode" / "skills", True), (DATA / "skills", False)):
        for item in sorted(shelf.glob("*/SKILL.md")):
            if SKILL.fullmatch(item.parent.name):
                result.append({"name": item.parent.name, "built_in": built_in, "description": skill_description(item)})
    return result


def new_thread(demo=False):
    identifier = uuid4().hex[:12]
    folder = DATA / "threads" / identifier
    (folder / "inputs").mkdir(parents=True)
    (folder / "artifacts").mkdir()
    thread = {"id": identifier, "title": "岷江流域地形示例" if demo else "新对话", "demo": demo,
              "updated": datetime.now().isoformat(timespec="seconds"), "messages": [], "layers": [],
              "style": get_settings()["style"], "skills": [item["name"] for item in skill_catalog() if item["built_in"]]}
    if demo:
        make_demo(folder / "inputs" / "terrain-demo.tif")
        thread["layers"] = [{"id": "terrain-demo", "file": "terrain-demo.tif", "name": "合成地形 DEM", "kind": "raster",
                              "source": "本地合成示例", "bounds": [102.1, 29.0, 102.6, 29.36], "count": None}]
        thread["messages"] = [{"role": "user", "text": "用这份示例 DEM 做一个地形预览，我想试试不同的出图风格。"},
                              {"role": "assistant", "text": "合成 DEM 已加载到本对话。右侧可以查看等高线和高程，选择地形图集、论文黑白或蓝色等高风格，再导出 PNG、PDF 或 SVG。"}]
    save(folder / "thread.json", thread)
    return thread


def mutate(identifier, update):
    with LOCK:
        folder = thread_path(identifier)
        thread = load(folder / "thread.json")
        update(thread)
        thread["updated"] = datetime.now().isoformat(timespec="seconds")
        save(folder / "thread.json", thread)
        return thread


def setup_agent(folder, thread, settings):
    config = load(ROOT / "opencode.json")
    permission = config.setdefault("agent", {}).setdefault("research", {}).setdefault("permission", {})
    permission["external_directory"] = "deny"
    permission["edit"].update({"thread.json": "deny", "turn-*.log": "deny"})
    built_ins = {item["name"] for item in skill_catalog() if item["built_in"]}
    masks = {"*": "deny", **dict.fromkeys(thread["skills"], "allow")}
    permission["skill"] = masks
    apply_custom_provider(config, settings)
    save(folder / "opencode.json", config)
    agent = folder / ".opencode" / "agents"
    agent.mkdir(parents=True, exist_ok=True)
    definition = (ROOT / ".opencode/agents/research.md").read_text(encoding="utf-8")
    definition += (f'\n\n工作台随附脚本位于 `{ROOT / "scripts"}`。需要复用脚本时，用 Python 和脚本的绝对路径执行，'
                   '工作目录保持在当前对话目录。只有任务涉及本地数据或产物时才检查目录。普通对话直接回答。\n')
    (agent / "research.md").write_text(definition, encoding="utf-8")
    for name in thread["skills"]:
        source = (ROOT / ".opencode/skills" if name in built_ins else DATA / "skills") / name
        target = folder / ".opencode/skills" / name
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)


def summarize_tool_event(event):
    if not isinstance(event, dict) or event.get("type") != "tool_use":
        return None
    part = event.get("part") or {}
    tool = str(part.get("tool") or "").strip()
    if not tool:
        return None
    state = part.get("state") or {}
    inp = state.get("input") if isinstance(state.get("input"), dict) else {}
    title = str(state.get("title") or "").strip()
    if tool == "bash":
        detail = str(inp.get("command") or title).strip().splitlines()[0] if (inp.get("command") or title) else ""
        label = "运行命令"
    elif tool in {"write", "edit"}:
        fp = str(inp.get("filePath") or inp.get("path") or title)
        detail = Path(fp).name if fp else ""
        label = "编辑文件" if tool == "edit" else "写入文件"
    elif tool == "read":
        fp = str(inp.get("filePath") or inp.get("path") or title)
        detail = Path(fp).name if fp else ""
        label = "读取文件"
    elif tool in {"glob", "grep", "list"}:
        detail = str(inp.get("pattern") or inp.get("path") or title)
        label = "检索目录"
    elif tool == "skill":
        detail = str(inp.get("name") or title)
        label = "加载技能"
    else:
        detail = title or str(next(iter(inp.values()), "")) if inp else ""
        label = tool
    detail = " ".join(str(detail).split())
    if len(detail) > 68:
        detail = detail[:65] + "…"
    return f"{label} · {detail}" if detail else label


def parse_tool_trace(log_path, limit=12):
    if not log_path or not log_path.is_file():
        return []
    try:
        raw = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    steps = []
    for line in raw.splitlines():
        if '"tool_use"' not in line:
            continue
        try:
            item = summarize_tool_event(json.loads(line))
        except ValueError:
            continue
        if item and (not steps or steps[-1] != item):
            steps.append(item)
    return steps[-limit:]


def parse_token_usage(log_path):
    totals = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0, "total": 0}
    if not log_path or not log_path.is_file():
        return totals
    try:
        raw = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return totals
    for line in raw.splitlines():
        if '"step_finish"' not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict) or event.get("type") != "step_finish":
            continue
        part = event.get("part")
        tokens = part.get("tokens") if isinstance(part, dict) else None
        if not isinstance(tokens, dict):
            continue
        cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
        for field, value in (
            ("input", tokens.get("input")), ("output", tokens.get("output")),
            ("reasoning", tokens.get("reasoning")), ("cache_read", cache.get("read")),
            ("cache_write", cache.get("write")), ("total", tokens.get("total")),
        ):
            if type(value) is int and value >= 0:
                totals[field] += value
    return totals


def run_chat(identifier, prompt, settings):
    model = settings["model"]
    scope = [settings["model_mode"], settings["api_provider"], model.partition("/")[0],
             settings.get("official_origin") or settings.get("api_base_url") or ""]
    folder = thread_path(identifier)
    process = None
    reply = []
    session = None
    failed = None
    try:
        thread = load(folder / "thread.json")
        setup_agent(folder, thread, settings)
        overrides = gis_overrides()
        if overrides.get("arcgis-pro", {}).get("python") == "{env:RESEARCH_ARCPY_PYTHON}" and default_arcpy():
            overrides["arcgis-pro"]["python"] = default_arcpy()
        runtime = environment(overrides, folder)
        inject_api_env(runtime, settings)
        runtime["EARTHCODE_WORKBENCH_URL"] = LOCAL_URL
        runtime["EARTHCODE_THREAD"] = identifier
        runtime["EARTHCODE_STUDY_AREA"] = str(folder / "inputs" / thread["study_area"]["file"]) if thread.get("study_area") else ""
        runtime["EARTHCODE_GEE_PROJECT"] = settings["gee_project"]
        runtime["PYTHONPATH"] = str(ROOT / "scripts") + os.pathsep + runtime.get("PYTHONPATH", "")
        command = [opencode(), "run", "--pure", "--agent", "research", "--format", "json", "--dir", str(folder), "--model", model]
        if thread.get("session") and thread.get("session_model") == model and thread.get("session_scope") == scope:
            command += ["--session", thread["session"]]
        briefing = (f"仅在当前对话目录工作，输入放在 inputs，结果放到 artifacts。绘图风格为 {STYLES[thread['style']]['label']}。"
                    "\n")
        briefing += (
            f"执行 Python 必须使用 {sys.executable}。GEE 项目 ID 在环境变量 EARTHCODE_GEE_PROJECT。"
            "已授权的本机凭据由 ee.Initialize 自动读取。GEE 任务请导入 earthcode_gee，"
            "调用 ee = earthcode_gee.initialize()，然后编写并实际运行 Earth Engine Python 代码。"
            "使用 earthcode_gee.download_image(image, region, scale, 'artifacts/名称.tif') 下载栅格，"
            "使用 earthcode_gee.download_features(collection, 'artifacts/名称.geojson') 下载矢量。"
            "下载结果会自动加入地图图层。保留脚本、数据集 ID、日期、波段、分辨率和坐标系。"
            "项目未配置或授权失败时提示用户打开 GEE 配置。不得伪造成功或用合成数据替代。"
            "大范围任务请分块下载至 artifacts 的独立 GeoTIFF 文件。下载错误请如实报告。\n"
        )
        if thread.get("study_area"):
            briefing += "当前研究区：" + json.dumps(thread["study_area"], ensure_ascii=False) + "\n"
        if thread["layers"]:
            layers = [{"name": layer["name"], "file": f"inputs/{layer['file']}"} for layer in thread["layers"]]
            briefing += "当前对话可用图层：" + json.dumps(layers, ensure_ascii=False) + "\n"
        # OpenCode owns model history. Never replay transcript text into a new provider or session.
        command.extend(["--", briefing + "\n用户消息：\n" + prompt])
        output = folder / ("turn-" + uuid4().hex[:12] + ".log")
        ACTIVE_LOGS[identifier] = output
        CANCELLED.discard(identifier)
        with AGENT_LOCK:
            for attempt in range(2):
                if identifier in CANCELLED:
                    break
                with output.open("wb") as log:
                    process = subprocess.Popen(command, cwd=folder, env=runtime, stdout=log, stderr=log,
                                               stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    ACTIVE_PROCS[identifier] = process
                    try:
                        process.wait(timeout=int(os.environ.get("RESEARCH_TURN_TIMEOUT", "600")))
                    except subprocess.TimeoutExpired:
                        terminate_tree(process.pid)
                        raise
                    finally:
                        ACTIVE_PROCS.pop(identifier, None)
                events = output.read_text(encoding="utf-8", errors="replace")
                if identifier in CANCELLED or attempt or "database is locked" not in events or '"sessionID":' in events:
                    break
                time.sleep(1)
        if identifier in CANCELLED:
            failed = "已停止本次回答。"
        else:
            for line in events.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict):
                    continue
                session = event.get("sessionID") or session
                if event.get("type") == "text":
                    reply.append(event.get("part", {}).get("text", ""))
                if event.get("type") == "error":
                    failed = ("官方模型暂时无法响应，请检查登录状态、服务限额或切换到自带 API。"
                              if settings.get("model_mode") == "official"
                              else "模型返回错误。请核对 OpenCode 账号与模型 ID。")
            if (process and process.returncode) or not any(reply):
                failed = failed or "OpenCode 未返回回答。请确认模型、授权和终端运行环境。"
    except subprocess.TimeoutExpired:
        failed = "此轮运行超时。可以缩小任务范围后再试。"
    except ValueError as error:
        failed = f"检查 GIS 连接或运行环境：{error}"
    except Exception:
        failed = "智能体启动失败。请检查 OpenCode 路径和模型设置。"
    finally:
        was_cancelled = identifier in CANCELLED
        CANCELLED.discard(identifier)
        ACTIVE_PROCS.pop(identifier, None)
        log_path = ACTIVE_LOGS.pop(identifier, None)
        final_tools = parse_tool_trace(log_path, limit=16)
        usage = parse_token_usage(log_path)
        import_warnings = []
        if not was_cancelled:
            try:
                import_warnings = import_artifact_layers(identifier)
            except Exception as error:
                import_warnings = [f"空间成果导入失败：{error}"]
        with LOCK:
            def finish(thread):
                if session and not failed and not was_cancelled:
                    thread.update(session=session, session_model=model, session_scope=scope)
                msg = {"role": "assistant", "text": failed or "\n".join(reply), "error": bool(failed and not was_cancelled)}
                if import_warnings:
                    msg["text"] += "\n\n" + "\n".join(import_warnings)
                if final_tools:
                    msg["tools"] = final_tools
                msg["usage"] = {"tokens": usage["total"] or None}
                if any(usage.values()):
                    msg["usage"]["details"] = {k:v for k,v in usage.items() if k != "total"}
                thread["messages"].append(msg)
            try:
                mutate(identifier, finish)
            finally:
                RUNNING.discard(identifier)


def import_artifact_layers(identifier):
    """Import completed spatial artifacts once per content hash, including nested outputs."""
    folder = thread_path(identifier)
    artifacts = folder / "artifacts"
    warnings = []
    extensions = {".tif", ".tiff", ".geojson", ".gpkg", ".kml", ".fgb", ".shp"}
    for source in sorted(artifacts.rglob("*")):
        if not source.is_file() or source.is_symlink() or artifacts.resolve() not in source.resolve().parents:
            continue
        if source.suffix.lower() not in extensions:
            continue
        relative = source.relative_to(artifacts).as_posix()
        target = None
        try:
            digest = sha256()
            files = sorted(source.parent.glob(source.stem + ".*")) if source.suffix.lower() == ".shp" else [source]
            for part in files:
                if part.is_symlink() or artifacts.resolve() not in part.resolve().parents:
                    raise ValueError("成果包含外部链接")
                with part.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
            fingerprint = digest.hexdigest()
            with LOCK:
                current = load(folder / "thread.json")
                if any(layer.get("artifact") == relative and layer.get("fingerprint") == fingerprint
                       for layer in current["layers"]):
                    continue
                layer_id = uuid4().hex[:12]
                raster = source.suffix.lower() in {".tif", ".tiff"}
                target = folder / "inputs" / (layer_id + (".tif" if raster else ".geojson"))
                if raster:
                    shutil.copyfile(source, target)
                    kind, count = "raster", None
                elif source.suffix.lower() == ".shp":
                    import geopandas as gpd
                    frame = gpd.read_file(source)
                    if not frame.crs or frame.empty:
                        raise ValueError("矢量为空或缺少坐标系")
                    frame.to_crs(4326).to_file(target, driver="GeoJSON", index=False)
                    kind, count = "vector", len(frame)
                else:
                    kind, count = read_upload(source.read_bytes(), source.name, target)
                layer = {"id": layer_id, "file": target.name, "name": source.stem,
                         "kind": kind, "count": count, "source": "AI 对话成果 · " + relative,
                         "artifact": relative, "fingerprint": fingerprint, "bounds": file_bounds(target)}
                def register(thread):
                    thread["layers"] = [item for item in thread["layers"] if item.get("artifact") != relative]
                    thread["layers"].append(layer)
                mutate(identifier, register)
        except Exception as error:
            if target:
                target.unlink(missing_ok=True)
            warnings.append(f"{relative} 未加入地图：{error}")
    return warnings


def admin_catalog():
    global ADMIN_CATALOG
    from workbench_geo import http
    with ADMIN_LOCK:
        if ADMIN_CATALOG is None:
            rows = json.loads(http("https://geo.datav.aliyun.com/areas_v3/bound/all.json"))
            ADMIN_CATALOG = [{"code": str(item["adcode"]), "name": item["name"],
                              "level": item["level"], "parent": str(item["parent"] or "")}
                             for item in rows]
        return ADMIN_CATALOG


def set_study_area(identifier, data):
    import geopandas as gpd
    from shapely.geometry import box, mapping, shape
    from workbench_geo import bounds
    folder = thread_path(identifier)
    with LOCK:
        thread = load(folder / "thread.json")
        if data.get("clear"):
            return mutate(identifier, lambda item: item.pop("study_area", None))
        if data.get("layer"):
            layer = next(item for item in thread["layers"] if item["id"] == data["layer"])
            if layer["kind"] != "vector":
                geometry = box(*layer["bounds"])
            else:
                frame = gpd.read_file(asset_path(identifier, layer)).to_crs(4326)
                if not frame.geom_type.isin(["Polygon", "MultiPolygon"]).all():
                    raise ValueError("请选择面边界图层，或使用经纬度范围。")
                geometry = frame.geometry.unary_union
            name = layer["name"]
        else:
            geometry = box(*bounds(data["bbox"]))
            name = str(data.get("name", "框选研究区")).strip()[:80] or "研究区"
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError("研究区为空或包含无效几何，请修复边界后再设置。")
        bounds(geometry.bounds)
        payload = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"name": name}, "geometry": mapping(geometry)}]}
        region_id = uuid4().hex[:12]
        filename = f"study-area-{region_id}.geojson"
        save(folder / "inputs" / filename, payload)
        area = {"id": region_id, "name": name, "file": filename, "bounds": list(geometry.bounds)}
        return mutate(identifier, lambda item: item.update(study_area=area))


def prepare_download(identifier, data):
    from workbench_geo import bounds
    import math
    folder = thread_path(identifier)
    thread = load(folder / "thread.json")
    request = dict(data)
    provider = request.get("provider")
    if provider not in {"admin", "osm", "terrain", "gee", "gee-image", "gee-vector"}:
        raise ValueError("请选择支持的数据来源。")
    request["name"] = str(request.get("name") or {"admin": "行政区边界", "osm": "OSM 矢量", "terrain": "公开 DEM", "gee": "GEE DEM", "gee-image": "GEE 影像", "gee-vector": "GEE 矢量"}[provider])[:120]
    if request.get("set_study"):
        request["prior_study"] = thread.get("study_area", {}).get("id")
    if provider == "admin":
        code = str(request.get("code", ""))
        if not re.fullmatch(r"[0-9]{6}", code):
            raise ValueError("请选择行政区或填写六位行政代码。")
        request["code"] = code
        request["children"] = bool(request.get("children"))
    else:
        if request.get("use_study", True) and thread.get("study_area"):
            area = thread["study_area"]
            payload = load(folder / "inputs" / area["file"])
            request["study_geometry"] = payload["features"][0]["geometry"]
            request["bbox"] = area["bounds"]
            request["study_name"] = area["name"]
        else:
            request.pop("study_geometry", None)
        if provider not in {"gee-image", "gee-vector"} or request.get("bbox"):
            request["bbox"] = list(bounds(request["bbox"]))
        if provider == "osm" and request.get("product") not in OSM_TAGS:
            raise ValueError("OSM 数据类型无效。")
        if provider.startswith("gee"):
            request["project"] = get_settings().get("gee_project", "")
            if not request["project"]:
                raise ValueError("请先在 GEE 配置中保存项目 ID 并验证连接。")
            if provider != "gee-vector":
                request["scale"] = float(request.get("scale", 30))
                if not math.isfinite(request["scale"]) or request["scale"] <= 0:
                    raise ValueError("像元尺寸必须为正数。")
            if provider == "gee" and request.get("product") not in DATASETS:
                raise ValueError("GEE 数据集无效。")
            if provider in {"gee-image", "gee-vector"} and not request.get("expression"):
                raise ValueError("缺少 GEE 下载表达式。")
            if provider == "gee-image" and not any(request.get(key) for key in ("region", "bbox", "study_geometry")):
                raise ValueError("请指定 GEE 下载范围或设置研究区。")
    output = request.get("output")
    if output:
        output_path = (folder / output).resolve()
        if not output_path.is_relative_to((folder / "artifacts").resolve()) or output_path.suffix.lower() not in {".tif", ".tiff", ".geojson"}:
            raise ValueError("成果必须保存在 artifacts 目录，格式为 GeoTIFF 或 GeoJSON。")
        if provider == 'gee-vector' and output_path.suffix.lower() != '.geojson':
            raise ValueError('GEE 矢量成果需保存为 GeoJSON。')
        if provider == 'gee-image' and output_path.suffix.lower() not in {'.tif', '.tiff'}:
            raise ValueError('GEE 栅格成果需保存为 GeoTIFF。')
        request["output"] = str(output_path.relative_to(folder))
    return request


def complete_download(task, result):
    identifier = task["thread"]
    folder = thread_path(identifier)
    source = DATA / "downloads" / task["id"] / result["file"]
    # Deterministic layer IDs make a retried final import idempotent.
    layer_id = task["id"]
    extension = ".tif" if result["meta"]["kind"] == "raster" else ".geojson"
    target_path = folder / "inputs" / (layer_id + extension)
    temp = target_path.with_suffix('.part')
    shutil.copyfile(source, temp)
    temp.replace(target_path)
    layer = {**result["meta"], "id": layer_id, "file": target_path.name, "bounds": file_bounds(target_path), "download": task["id"]}
    request = task["request"]
    if request.get("output"):
        output = folder / request["output"]
        output.parent.mkdir(parents=True, exist_ok=True)
        partial = output.with_suffix(output.suffix + '.part')
        shutil.copyfile(source, partial)
        partial.replace(output)
        layer.update(artifact=output.relative_to(folder / "artifacts").as_posix())
        with output.open('rb') as stream:
            digest = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        layer['fingerprint'] = digest.hexdigest()
    def register(thread):
        thread['layers'] = [item for item in thread['layers'] if item['id'] != layer_id and
                            not (layer.get('artifact') and item.get('artifact') == layer['artifact'])]
        thread['layers'].append(layer)
    mutate(identifier, register)
    if request.get('set_study'):
        with LOCK:
            current = load(folder / 'thread.json').get('study_area', {}).get('id')
            if current == request.get('prior_study'):
                set_study_area(identifier, {'layer': layer_id})
    return [layer_id]


def asset_path(identifier, layer):
    return thread_path(identifier) / "inputs" / layer["file"]


def map_config_sig(config):
    cfg = sanitize_map_config(config)
    return sha256(json.dumps(cfg, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def map_preview(identifier, layer_id, style):
    folder = thread_path(identifier)
    thread = load(folder / "thread.json")
    layer = next((item for item in thread["layers"] if item["id"] == layer_id), None)
    if layer is None:
        raise FileNotFoundError("当前对话没有这个图层。")
    if style not in STYLES:
        raise ValueError("地图风格无效。")
    cfg = sanitize_map_config(thread.get("map_config"))
    sig = map_config_sig(cfg)
    preview = folder / f"{layer['id']}-{style}-{sig}.png"
    with RENDER_LOCK:
        if not preview.is_file():
            render(asset_path(identifier, layer), preview, style, layer["id"] == "terrain-demo", config=cfg)
        return preview.read_bytes()


def attach_layer(identifier, layer, source):
    layer["bounds"] = file_bounds(source)
    return mutate(identifier, lambda t: t["layers"].append(layer))


def install_skill(name, raw):
    available = {item["name"] for item in skill_catalog()}
    files = {}
    if name.lower().endswith(".zip"):
        with ZipFile(BytesIO(raw)) as archive:
            members = [item for item in archive.infolist() if not item.is_dir()]
            manifests = [item for item in members if Path(item.filename).name == "SKILL.md"]
            if len(manifests) != 1 or len(members) > 200 or sum(item.file_size for item in members) > 12_000_000:
                raise ValueError("ZIP 需包含一个 SKILL.md，总解压大小最多 12 MB。")
            parent = Path(manifests[0].filename).parent
            for item in members:
                path = Path(item.filename)
                if path.is_absolute() or ".." in path.parts or not path.is_relative_to(parent):
                    raise ValueError("所有文件必须包含在同一技能目录。")
                relative = path.relative_to(parent)
                if any(not re.fullmatch(r"[\w. -]+", part) or part.startswith(".") for part in relative.parts):
                    raise ValueError("技能包含不受支持的文件路径。")
                files[relative] = archive.read(item)
    elif name.lower().endswith(".md"):
        files[Path("SKILL.md")] = raw
    else:
        raise ValueError("请选择 SKILL.md 或技能 ZIP。")
    manifest = files[Path("SKILL.md")].decode("utf-8-sig")
    parts = manifest.split("---", 2)
    fields = parts[1] if len(parts) == 3 and not parts[0].strip() else ""
    match = re.search(r"(?m)^name:[ \t]*['\"]?([a-z0-9-]+)['\"]?[ \t]*$", fields)
    if not match or not SKILL.fullmatch(match[1]) or not re.search(r"(?m)^description:[ \t]*\S", fields):
        raise ValueError("SKILL.md 需有 name 和 description，名称使用小写字母、数字或连字符。")
    key = match[1]
    if key in available:
        raise ValueError("该名称的技能已存在。")
    folder = DATA / "skills" / key
    folder.mkdir(parents=True, exist_ok=False)
    for path, data in files.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return key


class Workbench(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, payload, mime, status=200, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def json(self, payload, status=200, cookie=None):
        self.send(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8", status, cookie)

    def session_name(self):
        # Browsers share localhost cookies across ports. Bind remote sessions to the configured hub.
        origin = self.server.community_origin
        return COOKIE_NAME + "_" + sha256(origin.encode()).hexdigest()[:16] if origin else COOKIE_NAME

    def session_token(self):
        try:
            morsel = SimpleCookie(self.headers.get("Cookie", "")).get(self.session_name())
        except CookieError:
            morsel = None
        return morsel.value if morsel else ""

    def turn_settings(self):
        with LOCK:
            settings = get_settings()
        if settings["model_mode"] != "official":
            return settings
        # A ticket is short-lived. Avoid leaving it queued behind another long tool run.
        with LOCK:
            if RUNNING:
                raise hosted.HostedError("请等待当前任务完成，再使用官方模型。", 409)
        origin = self.server.community_origin
        if not origin or origin != settings["official_origin"]:
            raise ValueError("共享社区地址已变更或未配置，请在设置里重新确认模型来源。")
        token = self.session_token()
        if not hosted.TICKET.fullmatch(token):
            raise LoginRequired("请先登录共享社区，再使用官方模型。")
        body, _, status, _ = shared_request(origin, ["hosted-ticket"], b"{}", token)
        result = json.loads(body)
        if status == 401:
            raise LoginRequired("请先登录共享社区，再使用官方模型。")
        if status != 200:
            raise hosted.HostedError(result.get("error", "官方模型暂时不可用。"), status)
        ticket = result.get("ticket")
        if not isinstance(ticket, str) or not hosted.TICKET.fullmatch(ticket) or result.get("model") != hosted.MODEL_ID:
            raise ValueError("官方模型服务返回了无效凭据。")
        return {**settings, "model": "earthcode/" + hosted.MODEL_ID, "_ticket": ticket}

    def community(self, parts, post):
        token = self.session_token()
        route = "/".join(parts)
        gateway = getattr(self.server, "hosted_gateway", None)
        if route in {"hosted-ticket", "v1/chat/completions"}:
            if not post or not self.server.community_only:
                raise FileNotFoundError("接口不存在。")
            if not gateway:
                return self.json({"error": "此社区尚未启用官方模型。"}, 503)
            if route == "hosted-ticket":
                self.community_body(256)
                return self.json(gateway.ticket(token))
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer ") or not hosted.TICKET.fullmatch(auth[7:]):
                raise LoginRequired("请登录后使用官方模型。")
            values = json.loads(self.community_body(hosted.MAX_BODY))
            result = gateway.reply(auth[7:], values)
            if values.get("stream"):
                return self.send(hosted.events(result), "text/event-stream; charset=utf-8")
            return self.json(result)
        if self.server.community_origin:
            raw = self.community_body(12_000) if post else None
            if post and route == "publish":
                # Verify sign-in before rendering and transmitting the chosen map.
                viewer, _, code, _ = shared_request(self.server.community_origin, ["account"], None, token)
                if code != 200 or not json.loads(viewer).get("account"):
                    raise LoginRequired("请先登录社区账号。")
                values = json.loads(raw)
                payload_out = {
                    "title": values["title"],
                    "description": values.get("description", ""),
                    "kind": values.get("kind", "map"),
                    "tags": values.get("tags", ""),
                }
                if values.get("thread") and values.get("layer"):
                    image = map_preview(values["thread"], values["layer"], values["style"])
                    if len(image) > MAX_MAP_BYTES:
                        raise ValueError("地图预览须为 6 MB 以内的 PNG。")
                    payload_out["png"] = b64encode(image).decode()
                raw = json.dumps(payload_out).encode()
            payload, mime, status, session = shared_request(self.server.community_origin, parts, raw, token)
            return self.send(payload, mime, status, self.community_cookie(session) if session is not None else None)
        if not post:
            if route == "account":
                group = os.environ.get("EARTHCODE_QQ_GROUP", "").strip()
                account = COMMUNITY.account(token)
                return self.json({"account": account, "local_code": COMMUNITY.local_code,
                                  "official_quota": gateway.quota(account["id"]) if gateway and account else None,
                                  "qq_group": group if re.fullmatch(r"[1-9][0-9]{4,11}", group) else "",
                                  "official_available": bool(gateway and self.server.community_only),
                                  "shared": self.server.community_only})
            if route == "admin/dashboard":
                return self.json(COMMUNITY.dashboard(token))
            if route == "registration-stats":
                try:
                    return self.json(COMMUNITY.registration_stats(token))
                except PermissionError as error:
                    return self.json({"error": str(error)}, 403)
            if route == "feed":
                return self.json({"posts": COMMUNITY.feed(COMMUNITY.account(token))})
            if len(parts) == 2 and parts[1].isdigit():
                identifier = int(parts[1])
                if parts[0] == "map":
                    return self.send(COMMUNITY.image(identifier), "image/png")
                if parts[0] == "comments":
                    return self.json({"comments": COMMUNITY.comments(identifier)})
            raise FileNotFoundError("社区页面不存在。")
        if route not in {"code", "signin", "signout", "profile", "publish"} and not (
                len(parts) == 2 and parts[0] in {"comments", "remove", "like", "solve", "moderate"} and parts[1].isdigit()):
            raise FileNotFoundError("社区操作不存在。")
        data = json.loads(self.community_body(MAX_HUB_BODY if self.server.community_only and route == "publish" else 12_000))
        if route == "code":
            return self.json(COMMUNITY.request_code(data["email"]))
        if route in {"signin", "signout"}:
            if route == "signin":
                account, new_token = COMMUNITY.signin(data["email"], data["code"], data.get("name", ""), data.get("affiliation", ""))
                COMMUNITY.signout(token)
                token = new_token
            else:
                COMMUNITY.signout(token)
                account, token = None, ""
            return self.json({"account": account}, cookie=self.community_cookie(token))
        account = COMMUNITY.account(token, required=True)
        if route == "profile":
            updated = COMMUNITY.update_profile(account, data.get("name", ""), data.get("affiliation", ""))
            return self.json({"account": updated})
        if route == "publish":
            kind = str(data.get("kind", "map")).strip()
            tags = str(data.get("tags", "")).strip()
            image = b""
            if self.server.community_only:
                if data.get("png"):
                    from PIL import Image, UnidentifiedImageError
                    raw = BytesIO(b64decode(data["png"], validate=True))
                    output = BytesIO()
                    try:
                        with Image.open(raw, formats=["PNG"]) as uploaded:
                            if uploaded.width * uploaded.height > 12_000_000:
                                raise ValueError("地图图片像素过多。")
                            uploaded.convert("RGBA").save(output, format="PNG", optimize=True)
                    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
                        raise ValueError("地图预览不是有效的 PNG。") from error
                    image = output.getvalue()
            elif data.get("thread") and data.get("layer"):
                image = map_preview(data["thread"], data["layer"], data["style"])
            ident = COMMUNITY.publish(account, data["title"], data.get("description", ""), image, kind=kind, tags=tags)
            return self.json({"id": ident}, 201)
        if len(parts) == 2 and parts[1].isdigit():
            identifier = int(parts[1])
            if parts[0] in {"like", "solve", "moderate"}:
                return self.json(COMMUNITY.post_action(account, identifier, parts[0]))
            if parts[0] == "comments":
                COMMUNITY.comment(account, identifier, data["text"])
                return self.json({"ok": True}, 201)
            if parts[0] == "remove":
                COMMUNITY.remove(account, identifier)
                return self.json({"ok": True})
        raise FileNotFoundError("社区操作不存在。")

    def community_body(self, maximum):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("社区请求必须使用 JSON 格式。")
        if not 0 <= int(self.headers.get("Content-Length", "0")) <= maximum:
            raise ValueError("社区请求内容过长。")
        return self.body() or b"{}"

    def community_cookie(self, token):
        transport = "; Secure" if self.server.public_origin.startswith("https://") else ""
        return f"{self.session_name()}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_AGE if token else 0}{transport}"

    def body(self):
        count = int(self.headers.get("Content-Length", "0"))
        if not 0 <= count <= MAX_BYTES:
            raise ValueError("文件最多 48 MB。")
        return self.rfile.read(count)

    def do_GET(self):
        self.handle_api(False)

    def do_POST(self):
        self.handle_api(True)

    def handle_api(self, post):
        host = self.headers.get("Host", "")
        hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.server.public_origin:
            hosts.add(urlsplit(self.server.public_origin).netloc)
        if host not in hosts:
            return self.json({"error": "仅允许本地工作台访问。"}, 403)
        origin = self.headers.get("Origin")
        if post and origin and origin not in {f"http://{host}", self.server.public_origin}:
            return self.json({"error": "来源无效。"}, 403)
        parts = urlsplit(self.path).path.strip("/").split("/")
        try:
            if parts[:2] == ["api", "community"]:
                return self.community(parts[2:], post)
            if self.server.community_only:
                raise FileNotFoundError("社区服务仅提供社区 API。")
            if not post and len(parts) == 4 and parts[:2] == ["api", "threads"] and parts[3] == "study-geometry":
                folder = thread_path(parts[2])
                area = load(folder / "thread.json").get("study_area")
                if not area:
                    return self.json(None)
                return self.json(load(folder / "inputs" / area["file"])["features"][0]["geometry"])
            if not post and parts == ["api", "admin", "catalog"]:
                return self.json(admin_catalog())
            if not post and len(parts) == 3 and parts[:2] == ["api", "downloads"]:
                return self.json(DOWNLOADS.get(parts[2]))
            if not post and parts == ["api", "state"]:
                threads = [load(item) for item in DATA.glob("threads/*/thread.json")]
                for thread in threads:
                    artifacts = thread_path(thread["id"]) / "artifacts"
                    thread["files"] = sorted(path.name for path in artifacts.iterdir() if path.is_file() and not path.is_symlink() and not path.name.startswith("."))
                live_tools = {tid: parse_tool_trace(ACTIVE_LOGS.get(tid), limit=8) for tid in RUNNING}
                viewer = None if self.server.community_origin else COMMUNITY.account(self.session_token())
                return self.json({"threads": sorted(threads, key=lambda t:t["updated"], reverse=True), "skills": skill_catalog(),
                                  "community_origin": self.server.community_origin,
                                  "settings": public_settings(), "account": viewer,
                                  "styles": STYLES, "cmaps": CMAPS, "default_map_config": DEFAULT_MAP_CONFIG,
                                  "downloads": DOWNLOADS.list() if DOWNLOADS else [], "running": sorted(RUNNING), "running_tools": live_tools,
                                  "gee": GEE_CHECK, "gee_installed": bool(find_spec("ee")),
                                  "app": {"version": load(ROOT / "version.json")["version"],
                                          "onboarding_seen": (DATA / ONBOARDING_MARKER).is_file()}})
            if not post and parts == ["api", "gis"]:
                return self.json(gis_settings())
            if not post and len(parts) == 4 and parts[:2] == ["api", "files"]:
                folder = thread_path(parts[2])
                name = unquote(parts[3])
                if not name or len(name) > 236 or Path(name).name != name or name.startswith(".") or any(c in name for c in "\\/:\x00"):
                    raise ValueError("文件名无效。")
                candidates = [folder / shelf / name for shelf in ("inputs", "artifacts")]
                path = next((item for item in candidates if item.is_file() and item.resolve().is_relative_to(folder)), None)
                if path is None:
                    raise FileNotFoundError("文件尚未生成。")
                mime = {".png":"image/png", ".pdf":"application/pdf", ".tif":"image/tiff"}.get(path.suffix, "application/octet-stream")
                with path.open("rb") as stream:
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.send_header("Content-Length", str(os.fstat(stream.fileno()).st_size))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    shutil.copyfileobj(stream, self.wfile, length=1024 * 1024)
                return
            if not post and len(parts) == 5 and parts[:2] == ["api", "preview"]:
                return self.send(map_preview(*parts[2:]), "image/png")
            if not post and len(parts) == 1 and parts[0] in {
                    "", "app.css", "app.js", "community.css", "community.js", "p0.js", "tour.css", "tour.js"}:
                file = ASSETS / (parts[0] or "index.html")
                return self.send(file.read_bytes(), (mimetypes.guess_type(file)[0] or "text/plain") + "; charset=utf-8")
            if post:
                return self.post(parts)
            raise FileNotFoundError("页面不存在。")
        except FileNotFoundError as error:
            self.json({"error": str(error)}, 404)
        except LoginRequired as error:
            self.json({"error": str(error)}, 401)
        except PermissionError:
            self.json({"error": "没有权限执行此操作。"}, 403)
        except hosted.HostedError as error:
            self.json({"error": str(error)}, error.status)
        except (KeyError, ValueError, StopIteration, BadZipFile) as error:
            self.json({"error": str(error) or "请求缺少必要字段。"}, 400)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass
        except Exception as error:
            print(f"Workbench: {type(error).__name__}", file=sys.stderr)
            self.json({"error": "操作失败。请检查文件格式、数据服务和输入参数。"}, 500)

    def post(self, parts):
        global GEE_AUTH
        raw = self.body()
        data = {} if parts[-1] in {"upload", "import"} else json.loads(raw or b"{}")
        if parts == ["api", "onboarding", "seen"]:
            if self.headers.get_content_type() != "application/json" or not raw or data != {}:
                raise ValueError("请发送空 JSON 对象。")
            # The desktop launcher probes /api/state before opening the window.
            # Only an explicit acknowledgement from the UI counts as a visit.
            with LOCK:
                marker = DATA / ONBOARDING_MARKER
                if not marker.is_file():
                    marker.touch()
            return self.json({"ok": True})
        if len(parts) == 4 and parts[:2] == ["api", "downloads"]:
            if parts[3] == 'cancel':
                return self.json(DOWNLOADS.cancel(parts[2]))
            if parts[3] == 'retry':
                return self.json(DOWNLOADS.retry(parts[2]))
            raise ValueError('下载任务操作无效。')
        if parts == ["api", "threads"]:
            return self.json(new_thread())
        if parts == ["api", "gis", "auto"]:
            return self.json({"results": auto_gis(tuple(GIS_FIELDS))})
        if len(parts) == 4 and parts[:2] == ["api", "gis"] and parts[2] in GIS_FIELDS:
            name, action = parts[2:]
            if action not in {"save", "test"}:
                raise FileNotFoundError("GIS 操作不存在。")
            settings = gis_profile(name, data)
            effective = profiles({name: settings})[name]
            if action == "test":
                return self.json(test_gis(name, {**effective, "enabled": True}))
            if settings["enabled"]:
                gis_definition(name, effective)
            with LOCK:
                save(DATA / "gis.json", {**gis_overrides(), name: settings})
            return self.json(gis_settings()[name])
        if parts == ["api", "settings"]:
            if data.get("model_mode") == "official":
                origin = self.server.community_origin
                if not origin or data.get("official_origin") != origin:
                    raise ValueError("请先连接共享社区并确认服务地址。")
                body, _, status, _ = shared_request(origin, ["account"], None, self.session_token())
                info = json.loads(body)
                if status != 200 or not info.get("account"):
                    raise LoginRequired("请先登录共享社区，再使用官方模型。")
                if not info.get("shared") or not info.get("official_available"):
                    raise ValueError("此社区尚未启用官方模型。")
            with LOCK:
                settings = update_settings(data, self.server.community_origin)
            return self.json(settings)
        if parts == ["api", "gee", "check"]:
            try:
                gee(get_settings()["gee_project"])
            except ValueError as error:
                GEE_CHECK.update(state="unverified",message=str(error))
                raise
            GEE_CHECK.update(state="connected",message="已连接")
            return self.json(GEE_CHECK)
        if parts == ["api", "gee", "auth"]:
            if not find_spec("ee"):
                raise ValueError("当前环境缺少 earthengine-api。")
            if not get_settings()["gee_project"]:
                raise ValueError("请先保存 GEE 项目 ID。")
            with LOCK:
                if not GEE_AUTH or GEE_AUTH.poll() is not None:
                    with (DATA / "gee-auth.log").open("wb") as log:
                        GEE_AUTH = subprocess.Popen([sys.executable, "-c", "import ee; ee.Authenticate(auth_mode='localhost:0', force=True)"],
                            stdout=log, stderr=log, cwd=DATA, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            GEE_CHECK.update(state="pending",message="请在 Google 页面完成授权，然后点验证。")
            return self.json(GEE_CHECK)
        if parts == ["api", "skills", "import"]:
            with LOCK:
                key = install_skill(unquote(self.headers.get("X-Filename", "SKILL.md")), raw)
            return self.json({"name": key})
        if parts == ["api", "skills", "search"]:
            settings = self.turn_settings()
            config, runtime = {}, os.environ.copy()
            if settings["model"]:
                apply_custom_provider(config, settings)
                inject_api_env(runtime, settings)
            return self.json(find_skills(str(data["query"]), settings["model"], AGENT_LOCK, config, runtime))
        if parts == ["api", "skills", "github"]:
            package = github_package(str(data["url"]))
            with LOCK:
                key = install_skill("skill.zip", package)
            return self.json({"name": key})
        if len(parts) != 4 or parts[:2] != ["api", "threads"]:
            raise FileNotFoundError("接口不存在。")
        identifier, action = parts[2:]
        folder = thread_path(identifier)
        thread = load(folder / "thread.json")
        if action == "study-area":
            return self.json(set_study_area(identifier, data))
        if action == "download":
            request = prepare_download(identifier, data)
            return self.json({"task": DOWNLOADS.submit(identifier, request)}, 202)
        if action == "name":
            title = str(data["title"]).strip()
            if not title or len(title) > 60:
                raise ValueError("对话名称为 1–60 个字。")
            return self.json(mutate(identifier, lambda t:t.update(title=title)))
        if action == "style":
            style = data.get("style", thread.get("style", "paper_clean"))
            if style not in STYLES:
                raise ValueError("地图风格无效。")
            def update_style(t):
                t["style"] = style
                if "map_config" in data:
                    t["map_config"] = sanitize_map_config(data["map_config"])
            return self.json(mutate(identifier, update_style))
        if action == "skills":
            names = data["skills"]
            if not isinstance(names, list) or set(names) - {item["name"] for item in skill_catalog()}:
                raise ValueError("所选技能不存在。")
            return self.json(mutate(identifier, lambda t:t.update(skills=list(dict.fromkeys(names)))))
        if action in {"chat", "retry"}:
            messages = thread.get("messages") or []
            if action == "retry":
                last_user_idx = next((i for i in range(len(messages) - 1, -1, -1)
                                      if messages[i].get("role") == "user"), None)
                if last_user_idx is None:
                    raise ValueError("当前对话没有可重新发送的用户消息。")
                prompt = str(messages[last_user_idx].get("text", "")).strip()
            else:
                prompt = str(data["text"]).strip()
            if not 1 <= len(prompt) <= 16000:
                raise ValueError("请填写任务描述，最多 16000 字。")
            automatic = gis_command(prompt)
            settings = None if automatic else self.turn_settings()
            with LOCK:
                if identifier in RUNNING:
                    return self.json({"error": "这条对话正在运行。"}, 409)
                if settings and settings.get("model_mode") == "official" and RUNNING:
                    return self.json({"error": "请等待当前任务完成，再使用官方模型。"}, 409)
                if automatic:
                    worker, args = run_gis_chat, (identifier, automatic)
                else:
                    if not settings["model"]:
                        raise ValueError("请先在设置里填写模型 ID。自动配置 GIS 可以直接发送 /gis。")
                    worker, args = run_chat, (identifier, prompt, settings)

                def prepare_turn(t):
                    if action == "retry":
                        t["messages"] = t["messages"][:last_user_idx + 1]
                    else:
                        t["messages"].append({"role": "user", "text": prompt})
                        if t["title"] == "新对话":
                            t["title"] = prompt.splitlines()[0][:28]

                if action == "retry" and load(folder / "thread.json").get("messages") != messages:
                    return self.json({"error": "对话已更新，请刷新再重试。"}, 409)
                mutate(identifier, prepare_turn)
                RUNNING.add(identifier)
                Thread(target=worker, args=args, daemon=True).start()
            return self.json({"running": True}, 202)
        if action == "stop":
            CANCELLED.add(identifier)
            proc = ACTIVE_PROCS.get(identifier)
            if proc and proc.poll() is None:
                terminate_tree(proc.pid)
            return self.json({"stopped": True})
        if action == "export":
            style, extension = data["style"], data["format"]
            if style not in STYLES or extension not in {"png", "pdf", "svg"}:
                raise ValueError("导出格式或风格无效。")
            layer = next(item for item in thread["layers"] if item["id"] == data["layer"])
            filename = f"map-{style}-{uuid4().hex[:8]}.{extension}"
            cfg = sanitize_map_config(thread.get("map_config"))
            with RENDER_LOCK:
                render(asset_path(identifier, layer), folder / "artifacts" / filename, style, layer["id"] == "terrain-demo", config=cfg)
            return self.json({"file":filename})
        if action == "upload":
            layer_id = uuid4().hex[:12]
            name = Path(unquote(self.headers.get("X-Filename", ""))).name[:150]
            raster = Path(name).suffix.lower() in {".tif", ".tiff"}
            target = folder / "inputs" / (layer_id + (".tif" if raster else ".geojson"))
            try:
                kind, count = read_upload(raw, name, target)
                layer = {"id": layer_id, "file": target.name, "name": name,
                         "source": "本地上传", "kind": kind, "count": count}
                attach_layer(identifier, layer, target)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            return self.json({"layer": layer})
        raise FileNotFoundError("操作不存在。")


def configure_hub(path):
    """Read only explicitly supported server settings. Process environment takes precedence."""
    config = load(path)
    allowed = {
        "RESEARCH_COMMUNITY_PUBLIC_ORIGIN", "RESEARCH_COMMUNITY_ADMIN_EMAIL", "EARTHCODE_QQ_GROUP",
        "RESEARCH_SMTP_HOST", "RESEARCH_SMTP_PORT", "RESEARCH_SMTP_FROM",
        "RESEARCH_SMTP_USER", "RESEARCH_SMTP_PASSWORD",
        "EARTHCODE_HOSTED_UPSTREAM", "EARTHCODE_HOSTED_MODEL", "EARTHCODE_HOSTED_KEY",
        "EARTHCODE_HOSTED_DAILY_LIMIT", "EARTHCODE_HOSTED_SITE_DAILY_LIMIT",
        "EARTHCODE_HOSTED_PER_MINUTE", "EARTHCODE_HOSTED_MAX_CONCURRENT",
        "EARTHCODE_HOSTED_MAX_OUTPUT_TOKENS",
    }
    if not isinstance(config, dict) or set(config) - allowed:
        raise ValueError("社区配置字段不匹配，请对照 community.example.json。")
    for key, value in config.items():
        if type(value) not in (int, str) or "\x00" in str(value):
            raise ValueError(f"{key} 的配置值无效。")
        if value != "":
            os.environ.setdefault(key, str(value))


def main():
    global DATA, COMMUNITY, DOWNLOADS, LOCAL_URL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--community-only", action="store_true", help="仅启动共享社区 API")
    parser.add_argument("--community-config", type=Path, help="服务端专用 JSON，字段见 community.example.json")
    args = parser.parse_args()
    if args.community_config:
        if not args.community_only:
            parser.error("--community-config 仅用于独立社区服务，请勿给桌面端配置服务器密钥。")
        try:
            configure_hub(args.community_config)
        except (OSError, ValueError) as exc:
            parser.error(f"读取社区配置失败：{exc}")
    DATA = (args.data_dir or ROOT / (".community" if args.community_only else ".workbench")).resolve()
    remote = os.environ.get("RESEARCH_COMMUNITY_URL", "").strip()
    public = os.environ.get("RESEARCH_COMMUNITY_PUBLIC_ORIGIN", "").strip() if args.community_only else ""
    if args.community_only and not all(os.environ.get(k, "").strip() for k in ("RESEARCH_SMTP_HOST", "RESEARCH_SMTP_FROM")):
        parser.error("共享社区服务需要配置 RESEARCH_SMTP_HOST 和 RESEARCH_SMTP_FROM。")
    if remote and args.community_only:
        parser.error("共享社区服务不能同时代理至另一个社区。")
    if remote:
        remote = shared_origin(remote)
    if public:
        public = shared_origin(public)
    if args.community_only:
        DATA.mkdir(parents=True, exist_ok=True)
    else:
        (DATA / "threads").mkdir(parents=True, exist_ok=True)
    COMMUNITY = Community(DATA)
    # The community sends mail in this process. Agent and GIS subprocesses do not need this credential.
    os.environ.pop("RESEARCH_SMTP_PASSWORD", None)
    os.environ.pop("RESEARCH_COMMUNITY_ADMIN_EMAIL", None)
    if not args.community_only and not any(DATA.glob("threads/*/thread.json")):
        new_thread(demo=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Workbench)
    server.community_only, server.community_origin, server.public_origin = args.community_only, remote, public
    enabled = any(os.environ.get("EARTHCODE_HOSTED_" + name) for name in ("UPSTREAM", "KEY", "MODEL"))
    server.hosted_gateway = hosted.HostedGateway(COMMUNITY) if args.community_only and enabled else None
    os.environ.pop("EARTHCODE_HOSTED_KEY", None)
    os.environ.pop("EARTHCODE_TURN_TICKET", None)
    LOCAL_URL = f"http://127.0.0.1:{server.server_port}"
    if not args.community_only:
        DOWNLOADS = Downloads(DATA / "downloads", complete_download)
    print(LOCAL_URL, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
