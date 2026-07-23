"""MCP template, instance, and scenario binding management."""
from __future__ import annotations

import json
import http.client
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from services.homegraph_service import homegraph_command
from utils.which import which as _which

_IS_WIN = os.name == "nt"
_SUBPROCESS_KW = {
    "creationflags": subprocess.CREATE_NO_WINDOW,
    "encoding": "utf-8",
    "errors": "replace",
} if _IS_WIN else {
    "encoding": "utf-8",
    "errors": "replace",
}

router = APIRouter(prefix="/api/mcp-library", tags=["mcp-library"])

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "mcp_library.json"
HOME_DIR = Path.home()
_LOCK = Lock()
DEVELOPER_KNOWLEDGE_MCP_ID = "harmonyos-developer-knowledge"
DEVELOPER_KNOWLEDGE_MCP_URL = "https://connect-api.cloud.huawei.com/api/developerknowledge/mcp"

DEFAULT_TEMPLATES = [
    {"id": "deveco-cli", "name": "DevEco CLI MCP", "category": "harmonyos", "description": "Official HarmonyOS ArkTS/C++ diagnostics MCP server bundled with DevEco CLI (requires DevEco Studio 6.1+)", "transport": "stdio", "command": "devecocli", "args": ["serve", "mcp"], "envKeys": ["PROJECT_PATH", "DEVECO_PATH", "NODE_MAX_OLD_SPACE_SIZE"], "tools": [{"name": "check", "description": "检查 ArkTS 与 C/C++ 文件并返回静态诊断结果", "input": "files[]", "fileTypes": [".ets", ".c/.cpp", ".h/.hpp"]}], "icon": "🔷"},
    {"id": DEVELOPER_KNOWLEDGE_MCP_ID, "name": "鸿蒙开发者知识 MCP", "category": "harmonyos", "description": "实时检索并获取鸿蒙官方开发者文档，包括 API 参考、开发指南、最佳实践和应用上架规范", "transport": "streamable-http", "command": "", "args": [], "url": DEVELOPER_KNOWLEDGE_MCP_URL, "envKeys": [], "tools": [
        {"name": "searchDocuments", "description": "检索最新的鸿蒙官方开发者文档并返回匹配片段与文档标识"},
        {"name": "getDocumentsById", "description": "根据文档标识获取一个或多个文档的完整内容（最多 10 个）"},
    ], "toolCount": 2, "icon": "📚"},
    {"id": "hypium", "name": "Hypium MCP", "category": "device", "description": "HarmonyOS UI automation and test execution", "transport": "stdio", "command": "node", "args": [], "envKeys": ["HDC_PATH", "DEVICE_SN"], "icon": "📱"},
    {"id": "hdc-device", "name": "HarmonyOS Device", "category": "device", "description": "HDC device discovery, install, launch and diagnostics", "transport": "stdio", "command": "hdc-mcp", "args": [], "envKeys": ["HDC_PATH"], "icon": "🧭"},
    {"id": "android-studio", "name": "Android Studio IDE MCP", "category": "ide", "description": "将当前 Android Studio 工程的检查、搜索、编辑和构建能力提供给 Agent", "transport": "sse", "command": "", "args": [], "url": "", "envKeys": [], "tools": [
        {"name": "build_project", "description": "构建工程"},
        {"name": "create_new_file", "description": "创建文件"},
        {"name": "execute_run_configuration", "description": "执行运行配置"},
        {"name": "execute_terminal_command", "description": "执行终端命令"},
        {"name": "find_files_by_glob", "description": "按 Glob 查找文件"},
        {"name": "find_files_by_name_keyword", "description": "按名称查找文件"},
        {"name": "get_all_open_file_paths", "description": "获取已打开文件"},
        {"name": "get_file_problems", "description": "获取 IDE 文件诊断"},
        {"name": "get_file_text_by_path", "description": "读取文件内容"},
        {"name": "get_project_dependencies", "description": "获取项目依赖"},
        {"name": "get_project_modules", "description": "获取项目模块"},
        {"name": "get_repositories", "description": "获取版本库"},
        {"name": "get_run_configurations", "description": "获取运行配置"},
        {"name": "get_symbol_info", "description": "查询符号信息"},
        {"name": "list_directory_tree", "description": "查看目录树"},
        {"name": "open_file_in_editor", "description": "在编辑器中打开文件"},
        {"name": "reformat_file", "description": "格式化文件"},
        {"name": "rename_refactoring", "description": "安全重命名"},
        {"name": "replace_text_in_file", "description": "替换文件文本"},
        {"name": "search_in_files_by_regex", "description": "正则搜索工程"},
        {"name": "search_in_files_by_text", "description": "文本搜索工程"},
    ], "toolCount": 21, "icon": "🛠️"},
    {"id": "homegraph", "name": "HomeGraph MCP", "category": "code-intelligence", "description": "为 Android/KMP 工程建立本地代码图谱，提供符号、调用链和影响范围查询", "transport": "stdio", "command": "homegraph", "args": ["serve", "--mcp"], "envKeys": [], "tools": [
        {"name": "homegraph_explore", "description": "探索相关源码与调用路径"},
        {"name": "homegraph_search", "description": "搜索符号与位置"},
        {"name": "homegraph_node", "description": "读取符号源码与关系"},
        {"name": "homegraph_callers", "description": "查询调用方"},
        {"name": "homegraph_callees", "description": "查询被调用方"},
        {"name": "homegraph_impact", "description": "分析变更影响范围"},
        {"name": "homegraph_files", "description": "查看索引文件树"},
        {"name": "homegraph_status", "description": "检查索引状态"},
    ], "toolCount": 8, "icon": "🕸️"},
    {"id": "browser", "name": "Browser MCP", "category": "automation", "description": "Browser navigation, inspection and screenshots", "transport": "stdio", "command": "browser-mcp", "args": [], "envKeys": [], "icon": "🌐"},
    {"id": "filesystem", "name": "Filesystem MCP", "category": "utility", "description": "Scoped filesystem resources and file operations", "transport": "stdio", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem"], "envKeys": [], "icon": "📁"},
    {"id": "github", "name": "GitHub MCP", "category": "connector", "description": "Repositories, issues, pull requests and code search", "transport": "stdio", "command": "github-mcp-server", "args": ["stdio"], "envKeys": ["GITHUB_TOKEN"], "icon": "🔗"},
    {"id": "anchor-d2c-mcp", "name": "Anchor D2C MCP", "category": "d2c", "description": "Figma 设计稿转 React 代码 MCP（含截图、布局树、JSX 代码）", "transport": "stdio", "command": "npx", "args": ["-y", "anchor-d2c-mcp@latest", "stdio"], "envKeys": ["FIGMA_ACCESS_TOKEN", "MCP_TEXT_FALLBACK", "ENABLE_IMAGE_EMBED", "ENABLE_VECTOR_EMBED"], "tools": [{"name": "figma_to_code_convert", "description": "将 Figma 节点转换为 React/Tailwind JSX 代码", "input": "url, framework, generationMode"}, {"name": "figma_to_code_fetch_screenshot", "description": "获取 Figma 节点截图", "input": "url"}], "icon": "🎨"},
]


class InstancePayload(BaseModel):
    templateId: str | None = None
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    transport: Literal["stdio", "sse", "streamable-http"] = "stdio"
    command: str = ""
    args: list[str] = []
    url: str = ""
    env: dict[str, str] = {}
    enabled: bool = True
    scope: Literal["global", "project", "scenario"] = "global"


class InstanceImportPayload(BaseModel):
    config: dict[str, Any]
    scope: Literal["global", "project", "scenario"] = "global"
    enabled: bool = True
    overwrite: bool = False


class BindingPayload(BaseModel):
    scenarioId: str = Field(min_length=1)
    instanceIds: list[str] = []


class DevecoInstallPayload(BaseModel):
    agent: Literal["opencode", "deveco-code"]
    scope: Literal["global", "project"] = "project"
    projectPath: str = ""
    force: bool = False


class AndroidStudioInstallPayload(DevecoInstallPayload):
    endpoint: str = ""


class DeveloperKnowledgeInstallPayload(DevecoInstallPayload):
    scope: Literal["global", "project"] = "project"


class HomeGraphInstallPayload(BaseModel):
    agent: Literal["opencode", "deveco-code"]
    force: bool = False


def _agent_specs() -> dict[str, dict[str, Any]]:
    return {
        "opencode": {
            "name": "OpenCode",
            "command": "opencode",
            "globalPath": HOME_DIR / ".config/opencode/opencode.json",
            "projectPath": Path(".opencode/opencode.json"),
        },
        "deveco-code": {
            "name": "DevEco Code",
            "command": "deveco",
            "globalPath": HOME_DIR / ".config/deveco/deveco.jsonc",
            "projectPath": Path(".deveco/deveco.jsonc"),
        },
    }


def _read_jsonc(path: Path) -> dict[str, Any]:
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return {}
    raw = path.read_text(encoding="utf-8")
    without_comments = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
    without_comments = re.sub(r"(^|\s)//.*$", r"\1", without_comments, flags=re.M)
    without_trailing_commas = re.sub(r",\s*([}\]])", r"\1", without_comments)
    try:
        value = json.loads(without_trailing_commas)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=409, detail=f"Cannot safely update invalid agent config {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=409, detail=f"Agent config must contain a JSON object: {path}")
    return value


def _write_agent_config(path: Path, config: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def _deveco_mcp_entry(project_path: str) -> dict[str, Any]:
    """DevEco MCP server entry.

    Historically this called `devecocli serve mcp`, but that bundled server
    only exposes the `check` (ArkTS/C++ static analysis) tool. The richer
    device-interaction tools — `start_app`, `save_ui_screenshot`,
    `get_app_ui_tree`, `perform_ui_action`, `verify_ui` — live in the
    DevEco Toolbox package `@deveco-codegenie/mcp` (a.k.a. DevEco MCP),
    which is what we spawn here. `DEVECO_PATH` must point at the user's
    DevEco Studio install so the toolbox can locate ohpm/hvigor/hdc.
    """
    environment = {
        "PROJECT_PATH": project_path or ".",
        "NODE_MAX_OLD_SPACE_SIZE": "8192",
    }
    deveco_path = os.environ.get("DEVECO_PATH")
    if not deveco_path:
        # Fallback to the canonical Windows install path so the toolbox
        # can still find DevEco Studio if the env var wasn't exported.
        default_win = r"C:\Program Files\Huawei\DevEco Studio"
        if os.path.isdir(default_win):
            deveco_path = default_win
    if deveco_path:
        environment["DEVECO_PATH"] = deveco_path
    return {
        "type": "local",
        "command": ["npx", "-y", "@deveco-codegenie/mcp"],
        "environment": environment,
        "enabled": True,
    }


def _android_studio_mcp_entry(endpoint: str) -> dict[str, Any]:
    return {"type": "remote", "url": endpoint, "enabled": True}


def _developer_knowledge_mcp_entry() -> dict[str, Any]:
    return {"type": "remote", "url": DEVELOPER_KNOWLEDGE_MCP_URL, "enabled": True}


def _homegraph_mcp_entry() -> dict[str, Any]:
    return {"type": "local", "command": [*homegraph_command(), "serve", "--mcp"], "enabled": True}


def _clean_process_output(value: str) -> str:
    without_ansi = re.sub(r"\x1b\[[0-9;]*m", "", value or "")
    return " ".join(without_ansi.split())


def _probe_deveco_compatibility(project_path: str = "") -> tuple[bool, str]:
    executable = _which("devecocli")
    if not executable:
        return False, "devecocli is not installed"
    try:
        probe = subprocess.run(
            [executable, "device", "list"],
            cwd=project_path or None,
            capture_output=True,
            text=True,
            timeout=30,
            **_SUBPROCESS_KW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"DevEco CLI compatibility check failed: {exc}"
    detail = _clean_process_output(probe.stderr or probe.stdout)
    if probe.returncode != 0:
        return False, detail or "DevEco CLI compatibility check failed"
    return True, "DevEco CLI and DevEco Studio compatibility check passed"


def _probe_instance(instance: dict[str, Any]) -> tuple[str, str]:
    compatible, detail = _probe_deveco_compatibility(instance.get("projectPath", ""))
    if not compatible:
        return "unavailable", detail
    agent_type = instance.get("agentType")
    if not agent_type:
        return "ready", detail
    spec = _agent_specs().get(agent_type)
    executable = _which(spec["command"]) if spec else None
    if not executable:
        return "unavailable", f"{spec['name'] if spec else agent_type} is not installed"
    try:
        probe = subprocess.run(
            [executable, "mcp", "list"],
            cwd=instance.get("projectPath") or None,
            capture_output=True,
            text=True,
            timeout=40,
            **_SUBPROCESS_KW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "unavailable", f"Agent MCP startup check failed: {exc}"
    output = _clean_process_output((probe.stdout or "") + " " + (probe.stderr or ""))
    if probe.returncode != 0:
        return "unavailable", output or "Agent MCP startup check failed"
    if "deveco-mcp" not in output:
        return "unavailable", "Agent did not load the deveco-mcp configuration"
    if re.search(r"deveco-mcp\s+failed\b", output, flags=re.I):
        return "unavailable", output
    return "ready", f"{spec['name']} loaded deveco-mcp successfully"


def _android_studio_server_status(endpoint: str) -> tuple[bool, str]:
    if not endpoint:
        return False, "Android Studio MCP endpoint has not been detected"
    match = re.match(r"^https?://([^/:]+)(?::(\d+))?", endpoint)
    if not match:
        return False, "Android Studio MCP URL is invalid"
    host = match.group(1)
    port = int(match.group(2) or (443 if endpoint.startswith("https://") else 80))
    try:
        connection = http.client.HTTPConnection(host, port, timeout=1.0)
        connection.request("GET", "/sse", headers={"Accept": "text/event-stream"})
        response = connection.getresponse()
        content_type = response.getheader("Content-Type", "").lower()
        connection.close()
    except (OSError, http.client.HTTPException) as exc:
        return False, f"Android Studio MCP service is not reachable at {endpoint}: {exc}"
    if response.status != 200 or "text/event-stream" not in content_type:
        return False, f"The service at {endpoint} is not an Android Studio SSE MCP endpoint"
    return True, f"Android Studio MCP service detected at {endpoint}"


def _discover_android_studio_mcp() -> tuple[bool, str, str]:
    """Discover once; callers persist the returned endpoint for later checks."""
    try:
        import psutil
    except ImportError:
        return False, "", "Automatic detection requires psutil"

    candidate_ports: set[int] = set()
    try:
        processes = psutil.process_iter(["pid", "name", "exe", "cmdline"])
        for process in processes:
            info = process.info
            values = [info.get("name") or "", info.get("exe") or "", *(info.get("cmdline") or [])]
            identity = " ".join(values).lower()
            name = (info.get("name") or "").lower()
            if "android studio" not in identity and name not in {"studio", "studio.exe", "studio64.exe"}:
                continue
            try:
                connections = process.net_connections(kind="tcp")
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                continue
            for item in connections:
                if item.status != psutil.CONN_LISTEN or not item.laddr:
                    continue
                host = str(item.laddr.ip).lower()
                if host in {"127.0.0.1", "::1", "::127.0.0.1"}:
                    candidate_ports.add(int(item.laddr.port))
    except (psutil.AccessDenied, psutil.Error) as exc:
        return False, "", f"Unable to inspect Android Studio network listeners: {exc}"

    if not candidate_ports:
        return False, "", "Android Studio is not running or has no local MCP listener"
    for port in sorted(candidate_ports):
        endpoint = f"http://127.0.0.1:{port}/sse"
        running, _ = _android_studio_server_status(endpoint)
        if running:
            return True, endpoint, f"Detected Android Studio MCP at {endpoint}"
    return False, "", "Android Studio is running, but its MCP Server is not enabled"


def _probe_android_studio_instance(instance: dict[str, Any]) -> tuple[str, str]:
    endpoint = instance.get("url") or ""
    reachable, detail = _android_studio_server_status(endpoint)
    if not reachable:
        return "unavailable", detail
    agent_type = instance.get("agentType")
    spec = _agent_specs().get(agent_type)
    executable = _which(spec["command"]) if spec else None
    if not executable:
        return "unavailable", f"{spec['name'] if spec else agent_type} is not installed"
    try:
        probe = subprocess.run(
            [executable, "mcp", "list"],
            cwd=instance.get("projectPath") or None,
            capture_output=True,
            text=True,
            timeout=40,
            **_SUBPROCESS_KW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "unavailable", f"Agent MCP connection check failed: {exc}"
    output = _clean_process_output((probe.stdout or "") + " " + (probe.stderr or ""))
    if probe.returncode != 0:
        return "unavailable", output or "Agent MCP connection check failed"
    if "android-studio" not in output:
        return "unavailable", "Agent did not load the android-studio MCP configuration"
    if re.search(r"android-studio\s+failed\b", output, flags=re.I):
        return "unavailable", output
    if not re.search(r"android-studio\s+connected\b", output, flags=re.I):
        return "unavailable", output or "Agent has not connected to Android Studio MCP"
    return "ready", f"{spec['name']} connected to Android Studio MCP"


def _probe_homegraph_instance(instance: dict[str, Any]) -> tuple[str, str]:
    if not _which("homegraph"):
        return "unavailable", "HomeGraph CLI is not installed"
    agent_type = instance.get("agentType")
    spec = _agent_specs().get(agent_type)
    executable = _which(spec["command"]) if spec else None
    if not executable:
        return "unavailable", f"{spec['name'] if spec else agent_type} is not installed"
    try:
        probe = subprocess.run(
            [executable, "mcp", "list"], capture_output=True, text=True, timeout=40,
            **_SUBPROCESS_KW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "unavailable", f"Agent MCP startup check failed: {exc}"
    output = _clean_process_output((probe.stdout or "") + " " + (probe.stderr or ""))
    if probe.returncode != 0 or not re.search(r"homegraph\s+connected\b", output, flags=re.I):
        return "unavailable", output or "Agent did not connect to HomeGraph MCP"
    return "ready", f"{spec['name']} connected to HomeGraph MCP"


def _default_data() -> dict[str, Any]:
    return {"templates": DEFAULT_TEMPLATES, "instances": [], "bindings": []}


def _load() -> dict[str, Any]:
    with _LOCK:
        if not DATA_FILE.exists():
            DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
            DATA_FILE.write_text(json.dumps(_default_data(), ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = _default_data()
        data["templates"] = DEFAULT_TEMPLATES
        data.setdefault("instances", [])
        data.setdefault("bindings", [])
        return data


def _save(data: dict[str, Any]) -> None:
    with _LOCK:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp = DATA_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(DATA_FILE)


def _mask_instance(instance: dict[str, Any]) -> dict[str, Any]:
    result = dict(instance)
    result["env"] = {key: ("••••••••" if value else "") for key, value in instance.get("env", {}).items()}
    result["configuredEnvKeys"] = [key for key, value in instance.get("env", {}).items() if value]
    return result


def _parse_mcp_import(payload: InstanceImportPayload) -> list[dict[str, Any]]:
    config = payload.config
    if isinstance(config.get("mcpServers"), dict):
        raw_servers = config["mcpServers"]
    elif isinstance(config.get("mcp"), dict):
        raw_servers = config["mcp"]
    elif "command" in config or "url" in config:
        raw_servers = {str(config.get("name") or "Imported MCP"): config}
    else:
        raw_servers = {
            key: value
            for key, value in config.items()
            if key != "$schema"
        }

    if not raw_servers:
        raise HTTPException(status_code=400, detail="JSON 中没有可导入的 MCP 配置")

    instances: list[dict[str, Any]] = []
    errors: list[str] = []
    for raw_name, raw_spec in raw_servers.items():
        name = str(raw_name).strip()
        if not name or not isinstance(raw_spec, dict):
            errors.append(f"{raw_name}: 配置必须是对象")
            continue

        command_value = raw_spec.get("command")
        url = str(raw_spec.get("url") or "").strip()
        command = ""
        args: list[str] = []
        if isinstance(command_value, list) and command_value:
            command = str(command_value[0]).strip()
            args = [str(item) for item in command_value[1:]]
        elif isinstance(command_value, str):
            command = command_value.strip()
            raw_args = raw_spec.get("args", [])
            if not isinstance(raw_args, list):
                errors.append(f"{name}: args 必须是数组")
                continue
            args = [str(item) for item in raw_args]

        if command:
            transport = "stdio"
        elif url:
            requested_transport = str(raw_spec.get("transport") or raw_spec.get("type") or "").lower()
            transport = "sse" if requested_transport == "sse" or url.rstrip("/").endswith("/sse") else "streamable-http"
        else:
            errors.append(f"{name}: 缺少 command 或 url")
            continue

        raw_env = raw_spec.get("env", raw_spec.get("environment", {}))
        if not isinstance(raw_env, dict):
            errors.append(f"{name}: env/environment 必须是对象")
            continue
        env = {
            str(key): str(value)
            for key, value in raw_env.items()
            if str(key).strip()
        }
        instances.append({
            "templateId": None,
            "name": name,
            "description": str(raw_spec.get("description") or "通过 JSON 导入"),
            "transport": transport,
            "command": command,
            "args": args,
            "url": url,
            "env": env,
            "enabled": bool(raw_spec.get("enabled", payload.enabled)),
            "scope": payload.scope,
        })

    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    return instances


@router.get("")
async def list_library():
    data = _load()
    return {**data, "instances": [_mask_instance(item) for item in data["instances"]]}


@router.get("/agents")
async def list_supported_agents():
    cli_executable = _which("devecocli")
    compatible, compatibility_detail = _probe_deveco_compatibility()
    result = []
    for agent_id, spec in _agent_specs().items():
        executable = _which(spec["command"])
        result.append({
            "id": agent_id,
            "name": spec["name"],
            "installed": bool(executable),
            "executable": executable or "",
            "supportsGlobal": True,
            "supportsProject": True,
            "devecoCliInstalled": bool(cli_executable),
            "devecoCliExecutable": cli_executable or "",
            "devecoReady": compatible,
            "devecoDetail": compatibility_detail,
        })
    return result


@router.post("/deveco-cli/install")
async def install_deveco_cli():
    existing = _which("devecocli")
    if existing:
        compatible, detail = _probe_deveco_compatibility()
        return {"installed": True, "executable": existing, "compatible": compatible, "detail": detail}
    npm = _which("npm") or _which("npm.cmd")
    if not npm:
        raise HTTPException(status_code=400, detail="Node.js/npm is required to install DevEco CLI")
    try:
        result = subprocess.run(
            [npm, "install", "-g", "@deveco-test/deveco-cli@latest"],
            capture_output=True,
            text=True,
            timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(status_code=500, detail=f"DevEco CLI installation failed: {exc}") from exc
    if result.returncode != 0:
        detail = _clean_process_output(result.stderr or result.stdout)
        raise HTTPException(status_code=500, detail=detail or "DevEco CLI installation failed")
    executable = _which("devecocli")
    if not executable:
        raise HTTPException(status_code=500, detail="Installation completed but devecocli is not available on PATH")
    compatible, detail = _probe_deveco_compatibility()
    return {"installed": True, "executable": executable, "compatible": compatible, "detail": detail}


@router.post("/templates/deveco-cli/install")
async def install_deveco_mcp(payload: DevecoInstallPayload):
    if not _which("devecocli"):
        raise HTTPException(status_code=400, detail="devecocli is not installed")
    spec = _agent_specs()[payload.agent]
    if not _which(spec["command"]):
        raise HTTPException(status_code=400, detail=f"{spec['name']} is not installed")

    project_path = ""
    if payload.scope == "project":
        if not payload.projectPath.strip():
            raise HTTPException(status_code=400, detail="Project path is required for project scope")
        project_root = Path(payload.projectPath).expanduser().resolve()
        if not project_root.is_dir() or not (project_root / "build-profile.json5").exists():
            raise HTTPException(status_code=400, detail="Select a HarmonyOS project root containing build-profile.json5")
        project_path = str(project_root)
        config_path = project_root / spec["projectPath"]
    else:
        config_path = spec["globalPath"]

    config = _read_jsonc(config_path)
    mcp = config.setdefault("mcp", {})
    if not isinstance(mcp, dict):
        raise HTTPException(status_code=409, detail=f"The mcp field is not an object in {config_path}")
    desired = _deveco_mcp_entry(project_path)
    current = mcp.get("deveco-mcp")
    if current is not None and current != desired and not payload.force:
        raise HTTPException(status_code=409, detail=f"A different deveco-mcp configuration already exists in {config_path}")
    mcp["deveco-mcp"] = desired
    config.setdefault("$schema", "https://opencode.ai/config.json")
    _write_agent_config(config_path, config)

    data = _load()
    deployment_key = f"{payload.agent}:{payload.scope}:{project_path}"
    existing = next((item for item in data["instances"] if item.get("deploymentKey") == deployment_key and item.get("templateId") == "deveco-cli"), None)
    now = time.time()
    values = {
        "templateId": "deveco-cli",
        "name": f"DevEco CLI MCP · {spec['name']}",
        "description": f"Installed for {spec['name']} ({payload.scope})",
        "transport": "stdio",
        "command": "devecocli",
        "args": ["serve", "mcp"],
        "url": "",
        "env": desired["environment"],
        "enabled": True,
        "scope": payload.scope,
        "agentType": payload.agent,
        "projectPath": project_path,
        "configPath": str(config_path),
        "deploymentKey": deployment_key,
        "healthStatus": "unknown",
        "healthDetail": f"Configuration written to {config_path}; startup not checked",
        "updatedAt": now,
    }
    if existing:
        existing.update(values)
        instance = existing
    else:
        instance = {"id": f"mcp-{uuid.uuid4().hex[:8]}", **values, "createdAt": now}
        data["instances"].append(instance)
    status, detail = _probe_instance(instance)
    instance.update({"healthStatus": status, "healthDetail": detail, "lastCheckedAt": time.time()})
    _save(data)
    return _mask_instance(instance)


@router.get("/android-studio/status")
async def android_studio_status():
    running, endpoint, detail = _discover_android_studio_mcp()
    return {"running": running, "endpoint": endpoint, "detail": detail}


@router.post("/templates/harmonyos-developer-knowledge/install")
async def install_developer_knowledge_mcp(payload: DeveloperKnowledgeInstallPayload):
    spec = _agent_specs()[payload.agent]
    if not shutil.which(spec["command"]):
        raise HTTPException(status_code=400, detail=f"{spec['name']} is not installed")

    project_path = ""
    if payload.scope == "project":
        if not payload.projectPath.strip():
            raise HTTPException(status_code=400, detail="Project path is required for project scope")
        project_root = Path(payload.projectPath).expanduser().resolve()
        if not project_root.is_dir():
            raise HTTPException(status_code=400, detail="Select an existing project directory")
        project_path = str(project_root)
        config_path = project_root / spec["projectPath"]
    else:
        config_path = spec["globalPath"]

    config = _read_jsonc(config_path)
    mcp = config.setdefault("mcp", {})
    if not isinstance(mcp, dict):
        raise HTTPException(status_code=409, detail=f"The mcp field is not an object in {config_path}")
    desired = _developer_knowledge_mcp_entry()
    current = mcp.get(DEVELOPER_KNOWLEDGE_MCP_ID)
    if current is not None and current != desired and not payload.force:
        raise HTTPException(
            status_code=409,
            detail=f"A different {DEVELOPER_KNOWLEDGE_MCP_ID} configuration already exists in {config_path}",
        )
    mcp[DEVELOPER_KNOWLEDGE_MCP_ID] = desired
    config.setdefault("$schema", "https://opencode.ai/config.json")
    _write_agent_config(config_path, config)

    data = _load()
    deployment_key = f"{DEVELOPER_KNOWLEDGE_MCP_ID}:{payload.agent}:{payload.scope}:{project_path}"
    existing = next((item for item in data["instances"] if item.get("deploymentKey") == deployment_key), None)
    now = time.time()
    values = {
        "templateId": DEVELOPER_KNOWLEDGE_MCP_ID,
        "name": f"鸿蒙开发者知识 MCP · {spec['name']}",
        "description": f"鸿蒙官方开发者文档远程检索（{spec['name']} · {payload.scope}）",
        "transport": "streamable-http",
        "command": "",
        "args": [],
        "url": DEVELOPER_KNOWLEDGE_MCP_URL,
        "env": {},
        "enabled": True,
        "scope": payload.scope,
        "agentType": payload.agent,
        "projectPath": project_path,
        "configPath": str(config_path),
        "deploymentKey": deployment_key,
        "healthStatus": "configured",
        "healthDetail": f"Configuration written to {config_path}",
        "lastCheckedAt": now,
        "updatedAt": now,
    }
    if existing:
        existing.update(values)
        instance = existing
    else:
        instance = {"id": f"mcp-{uuid.uuid4().hex[:8]}", **values, "createdAt": now}
        data["instances"].append(instance)
    _save(data)
    return _mask_instance(instance)


@router.post("/templates/android-studio/install")
async def install_android_studio_mcp(payload: AndroidStudioInstallPayload):
    spec = _agent_specs()[payload.agent]
    if not _which(spec["command"]):
        raise HTTPException(status_code=400, detail=f"{spec['name']} is not installed")
    if not payload.endpoint or not re.match(r"^https?://", payload.endpoint):
        raise HTTPException(status_code=400, detail="Detect an active Android Studio MCP endpoint before configuring the Agent")
    endpoint_ready, endpoint_detail = _android_studio_server_status(payload.endpoint)
    if not endpoint_ready:
        raise HTTPException(status_code=400, detail=endpoint_detail)
    project_path = ""
    if payload.scope == "project":
        if not payload.projectPath.strip():
            raise HTTPException(status_code=400, detail="Project path is required for project scope")
        project_root = Path(payload.projectPath).expanduser().resolve()
        gradle_markers = ("settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts")
        if not project_root.is_dir() or not any((project_root / name).exists() for name in gradle_markers):
            raise HTTPException(status_code=400, detail="Select an Android Studio project root containing a Gradle settings or build file")
        project_path = str(project_root)
        config_path = project_root / spec["projectPath"]
    else:
        config_path = spec["globalPath"]
    config = _read_jsonc(config_path)
    mcp = config.setdefault("mcp", {})
    if not isinstance(mcp, dict):
        raise HTTPException(status_code=409, detail=f"The mcp field is not an object in {config_path}")
    desired = _android_studio_mcp_entry(payload.endpoint)
    current = mcp.get("android-studio")
    if current is not None and current != desired and not payload.force:
        raise HTTPException(status_code=409, detail=f"A different android-studio configuration already exists in {config_path}")
    mcp["android-studio"] = desired
    config.setdefault("$schema", "https://opencode.ai/config.json")
    _write_agent_config(config_path, config)
    data = _load()
    deployment_key = f"android-studio:{payload.agent}:{payload.scope}:{project_path}"
    existing = next((item for item in data["instances"] if item.get("deploymentKey") == deployment_key), None)
    now = time.time()
    values = {
        "templateId": "android-studio", "name": f"Android Studio IDE MCP · {spec['name']}",
        "description": f"Connected for {spec['name']} ({payload.scope})", "transport": "sse",
        "command": "", "args": [], "url": payload.endpoint, "env": {}, "enabled": True,
        "scope": payload.scope, "agentType": payload.agent, "projectPath": project_path,
        "configPath": str(config_path), "deploymentKey": deployment_key, "healthStatus": "unknown",
        "healthDetail": f"Configuration written to {config_path}; connection not checked", "updatedAt": now,
    }
    if existing:
        existing.update(values)
        instance = existing
    else:
        instance = {"id": f"mcp-{uuid.uuid4().hex[:8]}", **values, "createdAt": now}
        data["instances"].append(instance)
    status, detail = _probe_android_studio_instance(instance)
    instance.update({"healthStatus": status, "healthDetail": detail, "lastCheckedAt": time.time()})
    _save(data)
    return _mask_instance(instance)


@router.post("/templates/homegraph/install")
async def install_homegraph_mcp(payload: HomeGraphInstallPayload):
    if not _which("homegraph"):
        raise HTTPException(status_code=400, detail="HomeGraph CLI is not installed")
    spec = _agent_specs()[payload.agent]
    if not _which(spec["command"]):
        raise HTTPException(status_code=400, detail=f"{spec['name']} is not installed")
    config_path = spec["globalPath"]

    config = _read_jsonc(config_path)
    mcp = config.setdefault("mcp", {})
    if not isinstance(mcp, dict):
        raise HTTPException(status_code=409, detail=f"The mcp field is not an object in {config_path}")
    desired = _homegraph_mcp_entry()
    current = mcp.get("homegraph")
    if current is not None and current != desired and not payload.force:
        raise HTTPException(status_code=409, detail=f"A different homegraph configuration already exists in {config_path}")
    mcp["homegraph"] = desired
    config.setdefault("$schema", "https://opencode.ai/config.json")
    _write_agent_config(config_path, config)

    data = _load()
    deployment_key = f"homegraph:{payload.agent}:global"
    existing = next((item for item in data["instances"] if item.get("deploymentKey") == deployment_key), None)
    now = time.time()
    runtime_command = homegraph_command()
    values = {
        "templateId": "homegraph", "name": f"HomeGraph MCP · {spec['name']}",
        "description": "HomeGraph code graph tools (global)", "transport": "stdio",
        "command": runtime_command[0], "args": [*runtime_command[1:], "serve", "--mcp"], "url": "", "env": {},
        "enabled": True, "scope": "global", "agentType": payload.agent,
        "projectPath": "", "configPath": str(config_path), "deploymentKey": deployment_key,
        "healthStatus": "unknown",
        "healthDetail": f"Configuration written to {config_path}", "updatedAt": now,
    }
    if existing:
        existing.update(values)
        instance = existing
    else:
        instance = {"id": f"mcp-{uuid.uuid4().hex[:8]}", **values, "createdAt": now}
        data["instances"].append(instance)
    status, detail = _probe_homegraph_instance(instance)
    instance.update({"healthStatus": status, "healthDetail": detail, "lastCheckedAt": time.time()})
    _save(data)
    return _mask_instance(instance)


@router.post("/instances")
async def create_instance(payload: InstancePayload):
    data = _load()
    now = time.time()
    instance = {"id": f"mcp-{uuid.uuid4().hex[:8]}", **payload.model_dump(), "healthStatus": "unknown", "healthDetail": "Not checked", "createdAt": now, "updatedAt": now}
    data["instances"].append(instance)
    _save(data)
    return _mask_instance(instance)


@router.post("/instances/import")
async def import_instances(payload: InstanceImportPayload):
    imported = _parse_mcp_import(payload)
    data = _load()
    now = time.time()
    created = []
    updated = []
    skipped = []

    for values in imported:
        existing = next(
            (
                item for item in data["instances"]
                if not item.get("agentType")
                and str(item.get("name") or "").casefold() == values["name"].casefold()
            ),
            None,
        )
        if existing and not payload.overwrite:
            skipped.append(existing["name"])
            continue
        if existing:
            existing.update({**values, "updatedAt": now})
            updated.append(_mask_instance(existing))
            continue

        instance = {
            "id": f"mcp-{uuid.uuid4().hex[:8]}",
            **values,
            "healthStatus": "unknown",
            "healthDetail": "Not checked",
            "createdAt": now,
            "updatedAt": now,
        }
        data["instances"].append(instance)
        created.append(_mask_instance(instance))

    if created or updated:
        _save(data)
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "total": len(imported),
    }


@router.put("/instances/{instance_id}")
async def update_instance(instance_id: str, payload: InstancePayload):
    data = _load()
    for index, current in enumerate(data["instances"]):
        if current["id"] != instance_id:
            continue
        incoming = payload.model_dump()
        incoming["env"] = {key: (current.get("env", {}).get(key, "") if value == "••••••••" else value) for key, value in incoming["env"].items()}
        updated = {**current, **incoming, "updatedAt": time.time()}
        data["instances"][index] = updated
        _save(data)
        return _mask_instance(updated)
    raise HTTPException(status_code=404, detail="MCP instance not found")


@router.delete("/instances/{instance_id}")
async def delete_instance(instance_id: str):
    data = _load()
    removed = next((item for item in data["instances"] if item["id"] == instance_id), None)
    if removed and removed.get("templateId") == "deveco-cli" and removed.get("configPath"):
        config_path = Path(removed["configPath"])
        config = _read_jsonc(config_path)
        mcp = config.get("mcp")
        expected = _deveco_mcp_entry(removed.get("projectPath", ""))
        if isinstance(mcp, dict) and mcp.get("deveco-mcp") == expected:
            del mcp["deveco-mcp"]
            if not mcp:
                config.pop("mcp", None)
            _write_agent_config(config_path, config)
    if removed and removed.get("templateId") == "android-studio" and removed.get("configPath"):
        config_path = Path(removed["configPath"])
        config = _read_jsonc(config_path)
        mcp = config.get("mcp")
        expected = _android_studio_mcp_entry(removed.get("url") or "")
        if isinstance(mcp, dict) and mcp.get("android-studio") == expected:
            del mcp["android-studio"]
            if not mcp:
                config.pop("mcp", None)
            _write_agent_config(config_path, config)
    if removed and removed.get("templateId") == DEVELOPER_KNOWLEDGE_MCP_ID and removed.get("configPath"):
        config_path = Path(removed["configPath"])
        config = _read_jsonc(config_path)
        mcp = config.get("mcp")
        expected = _developer_knowledge_mcp_entry()
        if isinstance(mcp, dict) and mcp.get(DEVELOPER_KNOWLEDGE_MCP_ID) == expected:
            del mcp[DEVELOPER_KNOWLEDGE_MCP_ID]
            if not mcp:
                config.pop("mcp", None)
            _write_agent_config(config_path, config)
    if removed and removed.get("templateId") == "homegraph" and removed.get("configPath"):
        config_path = Path(removed["configPath"])
        config = _read_jsonc(config_path)
        mcp = config.get("mcp")
        if isinstance(mcp, dict) and mcp.get("homegraph") == _homegraph_mcp_entry():
            del mcp["homegraph"]
            if not mcp:
                config.pop("mcp", None)
            _write_agent_config(config_path, config)
    before = len(data["instances"])
    data["instances"] = [item for item in data["instances"] if item["id"] != instance_id]
    if len(data["instances"]) == before:
        raise HTTPException(status_code=404, detail="MCP instance not found")
    for binding in data["bindings"]:
        binding["instanceIds"] = [item for item in binding.get("instanceIds", []) if item != instance_id]
    _save(data)
    return {"success": True}


@router.post("/instances/{instance_id}/health")
async def check_instance_health(instance_id: str):
    data = _load()
    for instance in data["instances"]:
        if instance["id"] != instance_id:
            continue
        if instance.get("templateId") == "android-studio":
            status, detail = _probe_android_studio_instance(instance)
        elif instance.get("templateId") == "homegraph":
            status, detail = _probe_homegraph_instance(instance)
        elif instance["transport"] == "stdio":
            executable = _which(instance.get("command", ""))
            status = "ready" if executable else "unavailable"
            detail = executable or f"Command not found: {instance.get('command') or '(empty)'}"
            # DevEco CLI performs its DevEco Studio compatibility gate before
            # starting MCP. Run the trusted, non-mutating device discovery command
            # so an installed CLI with an incompatible Studio is not shown as ready.
            if executable and instance.get("command") == "devecocli":
                status, detail = _probe_instance(instance)
        else:
            status = "configured" if instance.get("url") else "unavailable"
            detail = instance.get("url") or "Server URL is required"
        instance.update({"healthStatus": status, "healthDetail": detail, "lastCheckedAt": time.time(), "updatedAt": time.time()})
        _save(data)
        return _mask_instance(instance)
    raise HTTPException(status_code=404, detail="MCP instance not found")


@router.put("/bindings/{scenario_id}")
async def update_binding(scenario_id: str, payload: BindingPayload):
    if payload.scenarioId != scenario_id:
        raise HTTPException(status_code=400, detail="Scenario id mismatch")
    data = _load()
    valid_ids = {item["id"] for item in data["instances"]}
    unknown = set(payload.instanceIds) - valid_ids
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown MCP instances: {', '.join(sorted(unknown))}")
    binding = {"scenarioId": scenario_id, "instanceIds": payload.instanceIds, "updatedAt": time.time()}
    data["bindings"] = [item for item in data["bindings"] if item.get("scenarioId") != scenario_id]
    data["bindings"].append(binding)
    _save(data)
    return binding
