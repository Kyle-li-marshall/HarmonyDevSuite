"""HomeGraph project-index lifecycle helpers shared by routes and task startup."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
from pathlib import Path
from typing import Any
from functools import lru_cache

from utils.task_supervisor import COMPLETED, FAILED, TIMED_OUT, TaskSupervisor
from utils.which import which


MCP_LIBRARY_FILE = Path(__file__).resolve().parent.parent / "data" / "mcp_library.json"


def is_homegraph_enabled_for_task(
    scenario_id: str,
    coding_agent_type: Any,
    *,
    library_path: Path = MCP_LIBRARY_FILE,
) -> bool:
    """Return whether the selected task agent has an enabled HomeGraph MCP."""
    if "android-to-kmp" not in (scenario_id or "") and "android-to-arkts" not in (
        scenario_id or ""
    ):
        return False
    raw_agent_type = getattr(coding_agent_type, "value", coding_agent_type)
    agent_type = "deveco-code" if str(raw_agent_type) == "deveco-coder" else str(raw_agent_type)
    try:
        data = json.loads(library_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return any(
        item.get("templateId") == "homegraph"
        and item.get("enabled", True)
        and item.get("agentType") == agent_type
        for item in data.get("instances", [])
    )


def task_has_benchmark_prepare(task: Any) -> bool:
    """Benchmark source paths are placeholders until this node clones the repository."""
    pipeline = getattr(task, "pipeline", None)
    return any(
        getattr(node, "execution_mode", None) == "benchmark-prepare"
        for node in getattr(pipeline, "nodes", [])
    )


def _clean_output(value: str) -> str:
    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value or "")
    return " ".join(value.split())


def _project_root(project_path: str) -> Path:
    root = Path(project_path).expanduser().resolve()
    markers = (
        "settings.gradle",
        "settings.gradle.kts",
        "build.gradle",
        "build.gradle.kts",
        "build-profile.json5",
        "hvigorfile.ts",
        "oh-package.json5",
    )
    if not root.is_dir() or not any((root / marker).exists() for marker in markers):
        raise ValueError("请选择 Android 或 HarmonyOS 工程根目录")
    return root


def _has_fts5(node_command: str) -> bool:
    probe = (
        "const {DatabaseSync}=require('node:sqlite');"
        "const d=new DatabaseSync(':memory:');"
        "d.exec('create virtual table x using fts5(v)')"
    )
    try:
        result = subprocess.run([node_command, "-e", probe], capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace")
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@lru_cache(maxsize=1)
def homegraph_command() -> list[str]:
    """Return a HomeGraph command backed by a Node runtime with SQLite FTS5."""
    executable = shutil.which("homegraph")
    if not executable:
        raise ValueError("未安装 HomeGraph CLI，请先在 MCP 库中安装")
    node = shutil.which("node")
    if node and _has_fts5(node):
        return [executable]
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        raise ValueError("当前 Node.js 缺少 SQLite FTS5，且未找到 npx 兼容运行时")
    # HomeGraph 1.4.x supports Node <25. The npm-distributed Node 24 binary
    # includes SQLite FTS5 and stays isolated from the user's system Node.
    return [npx, "-y", "node@24", executable]


def _run(
    args: list[str],
    project_path: str,
    timeout: int,
    *,
    supervisor: TaskSupervisor | None = None,
    task_id: str = "system-homegraph",
) -> subprocess.CompletedProcess[str]:
    command = homegraph_command()
    root = _project_root(project_path)
    try:
        process = subprocess.Popen(
            [*command, *args], cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=True, encoding="utf-8", errors="replace",
        )
        if supervisor is not None:
            supervisor.register_process(
                task_id,
                process,
                name=f"homegraph-{args[0] if args else 'command'}",
                owner="homegraph",
            )
        outcome = FAILED
        try:
            stdout, stderr = process.communicate(timeout=timeout)
            outcome = COMPLETED if process.returncode == 0 else FAILED
        except subprocess.TimeoutExpired as exc:
            outcome = TIMED_OUT
            # HomeGraph starts Node worker children. Terminate the whole process
            # group so a timed-out request does not leave locks or workers behind.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate()
            raise RuntimeError(f"HomeGraph 操作超过 {timeout} 秒，已停止后台进程") from exc
        finally:
            if supervisor is not None:
                supervisor.unregister_process(task_id, process.pid, outcome)
        return subprocess.CompletedProcess([*command, *args], process.returncode, stdout, stderr)
    except OSError as exc:
        raise RuntimeError(f"HomeGraph 启动失败：{exc}") from exc


def get_index_status(
    project_path: str,
    *,
    supervisor: TaskSupervisor | None = None,
    task_id: str = "system-homegraph",
) -> dict[str, Any]:
    """Return project index state without mutating it."""
    if not shutil.which("homegraph"):
        return {"installed": False, "indexed": False, "status": "cli_missing", "detail": "未安装 HomeGraph CLI"}
    try:
        run_options = (
            {"supervisor": supervisor, "task_id": task_id}
            if supervisor is not None
            else {}
        )
        result = _run(
            ["status", "--json", str(_project_root(project_path))],
            project_path,
            30,
            **run_options,
        )
    except (ValueError, RuntimeError) as exc:
        return {"installed": True, "indexed": False, "status": "unavailable", "detail": str(exc)}
    raw_detail = result.stdout or result.stderr
    detail = _clean_output(raw_detail)
    status_payload: dict[str, Any] = {}
    try:
        parsed = json.loads(result.stdout)
        if isinstance(parsed, dict):
            status_payload = parsed
    except (json.JSONDecodeError, TypeError):
        pass
    needs_rebuild = result.returncode != 0 and any(
        marker in detail.lower() for marker in ("duplicate column", "schema", "migration")
    )
    initialized = status_payload.get("initialized")
    if isinstance(initialized, bool):
        indexed = result.returncode == 0 and initialized
    else:
        indexed = result.returncode == 0 and "not initialized" not in detail.lower()
    if status_payload and result.returncode == 0:
        detail = "索引已就绪" if indexed else "尚未建立索引"
    return {
        "installed": True,
        "indexed": indexed,
        "status": "ready" if indexed else ("needs_rebuild" if needs_rebuild else "not_initialized"),
        "detail": detail or ("索引已就绪" if indexed else "尚未建立索引"),
    }


def update_index(
    project_path: str,
    *,
    force_init: bool = False,
    supervisor: TaskSupervisor | None = None,
    task_id: str = "system-homegraph",
) -> dict[str, Any]:
    """Initialize an absent index, otherwise incrementally synchronize it."""
    root = _project_root(project_path)
    call_options = (
        {"supervisor": supervisor, "task_id": task_id}
        if supervisor is not None
        else {}
    )
    current = get_index_status(str(root), **call_options)
    if not current["installed"]:
        raise ValueError(current["detail"])
    rebuild = current.get("status") == "needs_rebuild"
    if rebuild:
        removed = _run(
            ["uninit", "--force", str(root)],
            str(root),
            60,
            **call_options,
        )
        if removed.returncode != 0:
            detail = _clean_output(removed.stderr or removed.stdout)
            # Some legacy schemas fail during HomeGraph's own pre-uninit DB
            # migration. The directory contains generated index data only, so
            # remove it directly and let init build a clean current schema.
            if "duplicate column" in detail.lower() or "schema" in detail.lower():
                shutil.rmtree(root / ".homegraph", ignore_errors=False)
            else:
                raise RuntimeError(detail or "旧版 HomeGraph 索引清理失败")
    initialize = force_init or not current["indexed"]
    args = ["init", "-i", str(root)] if initialize else ["sync", str(root)]
    result = _run(args, str(root), 900, **call_options)
    if result.returncode != 0:
        detail = _clean_output(result.stderr or result.stdout)
        # HomeGraph sync may hit internal RangeError (e.g. negative count on
        # edge cases).  Fall back to a full re-init so the task can proceed.
        if not initialize and "RangeError" in detail:
            shutil.rmtree(root / ".homegraph", ignore_errors=True)
            init_result = _run(
                ["init", "-i", str(root)],
                str(root),
                900,
                **call_options,
            )
            if init_result.returncode != 0:
                init_detail = _clean_output(init_result.stderr or init_result.stdout)
                raise RuntimeError(init_detail or "HomeGraph 索引初始化失败 (sync 回退)")
            return {
                "installed": True,
                "indexed": True,
                "status": "ready",
                "action": "reinitialized",
                "detail": _clean_output(init_result.stdout or init_result.stderr) or "索引已重建 (sync 回退)",
            }
        raise RuntimeError(detail or "HomeGraph 索引操作失败")
    return {
        "installed": True,
        "indexed": True,
        "status": "ready",
        "action": "reinitialized" if rebuild else ("initialized" if initialize else "synced"),
        "detail": _clean_output(result.stdout or result.stderr) or ("索引已建立" if initialize else "索引已同步"),
    }
