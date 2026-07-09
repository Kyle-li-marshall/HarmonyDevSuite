"""
路径查找缓存工具

提供 _find_case_dir_by_index 和 _find_session_db 的带缓存版本，
避免重复文件系统操作（RC-3 修复）。

缓存策略：
- 模块级字典缓存，TTL=120 秒
- 以 (task_dir, exec_index) 或 (report_dir,) 为 key
- 超时后自动失效，下次调用重新查找
"""

import json
import time
from pathlib import Path
from typing import Optional


# 缓存 TTL（秒）
_CACHE_TTL = 120

# 缓存字典：key -> (result, timestamp)
_case_dir_cache: dict[str, tuple[Optional[str], float]] = {}
_session_db_cache: dict[str, tuple[Optional[Path], float]] = {}


def find_case_dir_by_index(task_dir: str, exec_index: int) -> Optional[str]:
    """
    根据执行索引查找用例目录（带缓存）

    缓存原始 _find_case_dir_by_index 的结果，TTL=120 秒。
    避免同一请求链路中多次读取 task_results.jsonl 和遍历目录。

    Args:
        task_dir: 任务目录路径
        exec_index: 执行索引

    Returns:
        用例目录路径，未找到返回 None
    """
    cache_key = f"{task_dir}::{exec_index}"
    now = time.monotonic()

    cached = _case_dir_cache.get(cache_key)
    if cached is not None:
        result, ts = cached
        if now - ts < _CACHE_TTL:
            return result

    # 缓存未命中或已过期，执行实际查找
    result = _find_case_dir_by_index_impl(task_dir, exec_index)
    _case_dir_cache[cache_key] = (result, now)
    return result


def find_session_db(task_report_dir: str) -> Optional[Path]:
    """
    查找调试会话数据库文件（带缓存）

    缓存原始 _find_session_db 的结果，TTL=120 秒。
    避免多次 rglob 搜索 debug_session.db。

    Args:
        task_report_dir: 报告目录路径

    Returns:
        debug_session.db 文件路径，未找到返回 None
    """
    cache_key = task_report_dir
    now = time.monotonic()

    cached = _session_db_cache.get(cache_key)
    if cached is not None:
        result, ts = cached
        if now - ts < _CACHE_TTL:
            return result

    # 缓存未命中或已过期，执行实际查找
    result = _find_session_db_impl(task_report_dir)
    _session_db_cache[cache_key] = (result, now)
    return result


# 缓存字典：key -> (result, timestamp)
_case_bundle_cache: dict[str, tuple[Optional[str], float]] = {}


def find_case_bundle_name_by_index(task_dir: str, exec_index: int) -> Optional[str]:
    """
    根据执行索引查找被测应用包名（带缓存）

    读取 task_results.jsonl，匹配 exec_index，返回 app_package（兼容旧格式 bundle_name）。
    用于调试启动前仅清理被测应用，避免清理所有后台应用。

    Args:
        task_dir: 任务目录路径
        exec_index: 执行索引

    Returns:
        被测应用包名（app_package / bundle_name），未找到返回 None
    """
    cache_key = f"{task_dir}::{exec_index}"
    now = time.monotonic()

    cached = _case_bundle_cache.get(cache_key)
    if cached is not None:
        result, ts = cached
        if now - ts < _CACHE_TTL:
            return result

    result = _find_case_bundle_name_by_index_impl(task_dir, exec_index)
    _case_bundle_cache[cache_key] = (result, now)
    return result


def clear_caches():
    """清除所有路径缓存（用于测试或手动刷新）"""
    _case_dir_cache.clear()
    _session_db_cache.clear()
    _case_bundle_cache.clear()


# ============================================================================
# 内部实现（从原 debug.py / batch.py 提取，保持一致逻辑）
# ============================================================================

def _find_case_dir_by_index_impl(task_dir: str, exec_index: int) -> Optional[str]:
    """根据执行索引查找用例目录（原始实现）"""
    jsonl_file = Path(task_dir) / "task_results.jsonl"
    if jsonl_file.exists():
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if item.get("exec_index") == exec_index:
                        case_dir = item.get("report_dir", "")
                        if case_dir and Path(case_dir).exists():
                            return case_dir
                except json.JSONDecodeError:
                    continue

    task_path = Path(task_dir)
    if task_path.exists():
        prefix = f"{str(exec_index).zfill(3)}_"
        for d in task_path.iterdir():
            if d.is_dir() and d.name.startswith(prefix):
                return str(d)

    return None


def _find_session_db_impl(task_report_dir: str) -> Optional[Path]:
    """查找调试会话数据库文件（原始实现）"""
    report_path = Path(task_report_dir)
    if not report_path.exists():
        return None
    db_files = list(report_path.rglob("debug_session.db"))
    if db_files:
        return max(db_files, key=lambda f: f.stat().st_mtime)
    return None


def _find_case_bundle_name_by_index_impl(task_dir: str, exec_index: int) -> Optional[str]:
    """根据执行索引查找被测应用包名（原始实现）

    优先取 app_package（AutoTest/batch.py 写入），兼容 bundle_name
    （batch_execute_cases.py 旧格式）；空字符串视为未设置返回 None。
    """
    jsonl_file = Path(task_dir) / "task_results.jsonl"
    if not jsonl_file.exists():
        return None

    with open(jsonl_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                if item.get("exec_index") == exec_index:
                    bundle = item.get("app_package") or item.get("bundle_name") or ""
                    return bundle.strip() or None
            except json.JSONDecodeError:
                continue
    return None
