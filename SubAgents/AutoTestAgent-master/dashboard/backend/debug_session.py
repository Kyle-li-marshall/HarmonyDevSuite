import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, AsyncGenerator

from agents import Agent, Runner, ModelSettings
from agents.memory import SQLiteSession
from agents.stream_events import RawResponsesStreamEvent, RunItemStreamEvent, AgentUpdatedStreamEvent

from AutoTest.config import config_manager, AppConfig
from AutoTest.single_agent.mcp import create_adapter_from_device_info
from AutoTest.single_agent.prompt_loader import SINGLE_AGENT_PROMPT
from AutoTest.models import CustomOpenAIChatCompletionsModel
from openai import AsyncOpenAI, AsyncAzureOpenAI

_logger = logging.getLogger("webui.debug")


@dataclass
class DebugSession:
    task_id: str
    session: SQLiteSession
    agent: Agent
    adapter: object
    session_db_path: str
    status: str = "active"


_active_sessions: dict[str, DebugSession] = {}


def _find_session_db(task_report_dir: str) -> Optional[Path]:
    """查找调试会话数据库文件（原始实现，保留供内部使用）"""
    report_path = Path(task_report_dir)
    if not report_path.exists():
        return None
    db_files = list(report_path.rglob("debug_session.db"))
    if db_files:
        return max(db_files, key=lambda f: f.stat().st_mtime)
    return None


def has_session_file(task_report_dir: str) -> bool:
    # TASK-2: 使用缓存版本，避免每次调用都执行 rglob
    from utils.path_cache import find_session_db as cached_find_session_db
    return cached_find_session_db(task_report_dir) is not None


def _create_client(config: AppConfig):
    from AutoTest.apirec.client_factory import create_llm_client
    from AutoTest.apirec.source import RecordingSource
    
    return create_llm_client(
        config=config,
        source=RecordingSource.DEBUG_SESSION.value,
        sync=False,
    )


# TASK-5: 配置文件 mtime 缓存，避免每次 startSession 都重新读取配置文件
_config_mtime_cache: dict[str, float] = {}


def _load_config_if_changed():
    """
    仅在配置文件发生变化时重新加载配置

    通过比较 config.yaml 和 config.local.yaml 的 mtime 判断是否需要重新加载。
    减少 startSession 中不必要的文件 I/O 操作。
    """
    import os
    config_dir = getattr(config_manager, '_config_dir', None)
    config_files = []

    # 尝试获取配置文件路径
    for name in ('config.yaml', 'config.local.yaml'):
        if config_dir:
            path = os.path.join(str(config_dir), name)
        else:
            # 回退到默认路径
            path = os.path.join(os.getcwd(), 'AutoTest', 'config', name)
        if os.path.exists(path):
            config_files.append(path)

    # 检查 mtime 是否有变化
    changed = False
    for path in config_files:
        try:
            current_mtime = os.path.getmtime(path)
            cached_mtime = _config_mtime_cache.get(path, 0)
            if current_mtime != cached_mtime:
                _config_mtime_cache[path] = current_mtime
                changed = True
        except OSError:
            changed = True

    if changed or not _config_mtime_cache:
        config_manager.load_file_config()

    return config_manager.get_effective_config()


async def start_debug_session(task_id: str, task_report_dir: str, app_package: Optional[str] = None) -> DebugSession:
    if task_id in _active_sessions:
        raise ValueError(f"Debug session already active for task {task_id}")

    # TASK-2: 使用缓存版本的 _find_session_db
    from utils.path_cache import find_session_db as cached_find_session_db
    session_db = cached_find_session_db(task_report_dir)
    if not session_db:
        raise FileNotFoundError(f"No debug_session.db found in {task_report_dir}")

    # TASK-5: 配置文件加载优化，仅在文件变化时重新加载
    config = _load_config_if_changed()

    if not config.unified_base_url or not config.unified_model_name:
        raise ValueError("Unified model not configured")

    client, model_settings = _create_client(config)
    model = CustomOpenAIChatCompletionsModel(
        model=config.unified_model_name,
        openai_client=client,
    )

    session = SQLiteSession("debug_session", db_path=str(session_db))

    adapter = create_adapter_from_device_info(
        config.device_sn, config.ip, config.port, config
    )
    try:
        await adapter.__aenter__()
    except Exception:
        try:
            await adapter.__aexit__(None, None, None)
        except Exception:
            pass
        raise

    # TASK-5 (RC-4 优化): adapter.reset() 条件化执行
    # 调试恢复场景（已有历史会话数据）跳过 reset，避免不必要的设备操作耗时
    # 仅在全新会话（session_db 中没有历史消息）时执行 reset
    is_recovery = await _has_existing_messages(session_db)
    if not is_recovery:
        try:
            # 传入 app_package：仅终止被测应用，避免清理所有后台应用
            await adapter.reset(app_package=app_package)
        except Exception as e:
            _logger.warning(f"Adapter reset failed: {e}")
    else:
        _logger.info(f"跳过 adapter.reset()：检测到已有会话数据（调试恢复场景）")

    try:
        agent = Agent(
            name="SingleAgent",
            instructions=SINGLE_AGENT_PROMPT,
            model=model,
            mcp_servers=[adapter.mcp_server],
            tools=[],
            model_settings=model_settings,
        )

        debug_session = DebugSession(
            task_id=task_id,
            session=session,
            agent=agent,
            adapter=adapter,
            session_db_path=str(session_db),
        )
        _active_sessions[task_id] = debug_session
        _logger.info(f"Debug session started for task {task_id}")
        return debug_session
    except Exception:
        # 如果 Agent 创建或注册失败，清理 adapter 资源
        try:
            await adapter.__aexit__(None, None, None)
        except Exception:
            pass
        raise


async def _has_existing_messages(session_db: Path) -> bool:
    """
    检查会话数据库是否已有历史消息

    用于判断是否为调试恢复场景，以决定是否跳过 adapter.reset()

    Args:
        session_db: 会话数据库文件路径

    Returns:
        True 表示有已有消息（恢复场景），False 表示新会话
    """
    import sqlite3
    try:
        def _check_sync():
            conn = sqlite3.connect(str(session_db), check_same_thread=False)
            try:
                cursor = conn.execute("SELECT COUNT(*) FROM agent_messages LIMIT 1")
                count = cursor.fetchone()[0]
                return count > 0
            except Exception:
                return False
            finally:
                conn.close()

        return await asyncio.to_thread(_check_sync)
    except Exception:
        return False


async def stop_debug_session(task_id: str):
    debug_session = _active_sessions.pop(task_id, None)
    if not debug_session:
        return

    debug_session.status = "stopped"
    try:
        await debug_session.adapter.__aexit__(None, None, None)
    except Exception as e:
        _logger.warning(f"Adapter cleanup failed: {e}")

    try:
        debug_session.session.close()
    except Exception as e:
        _logger.warning(f"Session close failed: {e}")

    _logger.info(f"Debug session stopped for task {task_id}")


def get_debug_session(task_id: str) -> Optional[DebugSession]:
    return _active_sessions.get(task_id)


async def get_history(task_id: str) -> list[dict]:
    """
    从活跃会话中获取历史记录

    复用 _format_items_to_history() 进行格式化，避免重复的解析逻辑。
    """
    debug_session = _active_sessions.get(task_id)
    if not debug_session:
        return []

    items = await debug_session.session.get_items()
    return _format_items_to_history(items)


async def chat_stream(task_id: str, message: str) -> AsyncGenerator[str, None]:
    debug_session = _active_sessions.get(task_id)
    if not debug_session:
        yield f"data: {json.dumps({'type': 'error', 'content': 'Debug session not active'}, ensure_ascii=False)}\n\n"
        return

    try:
        result = Runner.run_streamed(
            debug_session.agent, message, session=debug_session.session
        )

        reasoning_started = False
        response_started = False

        async for event in result.stream_events():
            if isinstance(event, RawResponsesStreamEvent):
                data_event = event.data
                event_type = getattr(data_event, "type", None)

                if event_type == "response.reasoning_summary_text.delta":
                    if not reasoning_started:
                        yield f"data: {json.dumps({'type': 'reasoning_start'}, ensure_ascii=False)}\n\n"
                        reasoning_started = True
                    delta = getattr(data_event, "delta", "")
                    if delta:
                        yield f"data: {json.dumps({'type': 'reasoning', 'content': delta}, ensure_ascii=False)}\n\n"

                elif event_type == "response.output_text.delta":
                    if reasoning_started and not response_started:
                        yield f"data: {json.dumps({'type': 'reasoning_end'}, ensure_ascii=False)}\n\n"
                        reasoning_started = False
                    if not response_started:
                        yield f"data: {json.dumps({'type': 'response_start'}, ensure_ascii=False)}\n\n"
                        response_started = True
                    delta = getattr(data_event, "delta", "")
                    if delta:
                        yield f"data: {json.dumps({'type': 'text', 'content': delta}, ensure_ascii=False)}\n\n"

            elif isinstance(event, RunItemStreamEvent):
                item = getattr(event, "item", None)
                if item is not None:
                    item_type = getattr(item, "type", "")
                    if item_type == "function_call":
                        name = getattr(item, "name", "")
                        arguments = getattr(item, "arguments", "{}")
                        try:
                            args = json.loads(arguments) if isinstance(arguments, str) else arguments
                        except (json.JSONDecodeError, TypeError):
                            args = {}
                        yield f"data: {json.dumps({'type': 'tool_call', 'name': name, 'arguments': args}, ensure_ascii=False)}\n\n"
                    elif item_type == "function_call_output":
                        output = getattr(item, "output", "")
                        yield f"data: {json.dumps({'type': 'tool_result', 'content': str(output)}, ensure_ascii=False)}\n\n"

        if reasoning_started:
            yield f"data: {json.dumps({'type': 'reasoning_end'}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"

    except Exception as e:
        _logger.exception(f"Chat stream error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'content': str(e)}, ensure_ascii=False)}\n\n"


def _format_items_to_history(items: list) -> list[dict]:
    history = []
    for item in items:
        if not isinstance(item, dict):
            continue
        item_type = item.get("type", item.get("role", ""))
        role = item.get("role", "")
        if role == "user":
            content = item.get("content", "")
            if isinstance(content, list):
                text_parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "input_text":
                        text_parts.append(part.get("text", ""))
                    elif isinstance(part, str):
                        text_parts.append(part)
                content = "".join(text_parts)
            history.append({"role": "user", "content": content})
        elif role == "assistant":
            content = item.get("content", "")
            if isinstance(content, list):
                text_parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "output_text":
                        text_parts.append(part.get("text", ""))
                    elif isinstance(part, str):
                        text_parts.append(part)
                content = "".join(text_parts)
            history.append({"role": "assistant", "content": content})
        elif item_type == "reasoning" or "summary" in item:
            summary = item.get("summary", [])
            reasoning_text = "".join(
                s.get("text", "") for s in summary if isinstance(s, dict)
            )
            if reasoning_text:
                history.append({"role": "reasoning", "content": reasoning_text})
        elif item_type == "function_call":
            name = item.get("name", "")
            arguments = item.get("arguments", "{}")
            try:
                args = json.loads(arguments) if isinstance(arguments, str) else arguments
            except (json.JSONDecodeError, TypeError):
                args = {}
            history.append({"role": "tool_call", "name": name, "arguments": args})
        elif item_type == "function_call_output":
            output = item.get("output", "")
            if isinstance(output, list):
                text_parts = []
                for part in output:
                    if isinstance(part, dict) and part.get("type") == "input_text":
                        text_parts.append(part.get("text", ""))
                    elif isinstance(part, str):
                        text_parts.append(part)
                output = "\n".join(text_parts)
            history.append({"role": "tool_result", "content": output})
    return history


# TASK-3 (RC-5 修复): 添加 limit/offset 分页参数，避免全量读取大量历史消息
async def read_history_from_file(
    db_path: str,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """
    从 SQLite 会话文件读取历史记录（支持分页）

    Args:
        db_path: 数据库文件路径
        limit: 返回消息数量上限，默认 50，最大 500
        offset: 跳过的消息数量，默认 0

    Returns:
        格式化后的历史消息列表
    """
    import sqlite3
    db = Path(db_path)
    if not db.exists():
        return []

    # 限制参数范围
    limit = max(1, min(limit, 500))
    offset = max(0, offset)

    def _read_sync():
        conn = sqlite3.connect(str(db), check_same_thread=False)
        try:
            # TASK-3: 使用 SQL LIMIT/OFFSET 实现分页，避免全量读取
            cursor = conn.execute(
                "SELECT message_data FROM agent_messages ORDER BY id ASC LIMIT ? OFFSET ?",
                (limit, offset),
            )
            items = []
            for (message_data,) in cursor.fetchall():
                try:
                    items.append(json.loads(message_data))
                except json.JSONDecodeError:
                    continue
            return items
        finally:
            conn.close()

    items = await asyncio.to_thread(_read_sync)
    return _format_items_to_history(items)


async def cleanup_all_sessions():
    for task_id in list(_active_sessions.keys()):
        await stop_debug_session(task_id)
