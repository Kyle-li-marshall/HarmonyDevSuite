"""Executor 侧工具统一产出格式。

所有底层 UI 工具（custom_tools / skill_tools）的返回值
统一为单层 JSON：

- 成功: ``{"success": true, "action": <工具名>, "message": <可读描述>, ...extra}``
- 失败: ``{"success": false, "action": <工具名>, "error": <错误信息>}``

执行出口（engine 的 ``_execute_tool``）通过 :func:`merge_tool_envelope`
把任意工具产出归一为上述格式后再回传给模型。

格式边界（Planner 侧）：
- 设备操作类工具（start_app/go_back/wait 等）使用本格式，失败可经 ``success``
  字段被 decision_hooks 程序化检测并终局；
- ``execute``/``verify``/``delegate_skill`` 保持自有结构（planner replan/断言契约）；
- ``summary`` 为 LLM 行为引导话术，非操作结果，不包装。
"""

import json
from typing import Any


def build_tool_output(
    action: str,
    success: bool = True,
    message: str = "",
    error: str | None = None,
    **extra: Any,
) -> str:
    """构造统一工具产出 JSON 字符串。

    ``extra`` 为工具特有字段（如 normalized / rect / text），平铺进 payload。
    """
    payload: dict[str, Any] = {"success": success, "action": action}
    if success:
        payload["message"] = message
    if error is not None:
        payload["error"] = error
    payload.update(extra)
    return json.dumps(payload, ensure_ascii=False)


def parse_tool_output(output: Any) -> dict[str, Any] | None:
    """解析工具产出中的统一格式 payload。

    返回至少含 ``success`` 字段的 dict；非 JSON 字符串或不含 ``success``
    时返回 None，以兼容尚未统一的纯文本工具产出。
    """
    if not isinstance(output, str):
        return None
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict) and "success" in data:
        return data
    return None


def merge_tool_envelope(name: str, output: Any, success: bool) -> str:
    """把工具产出归一为统一格式（执行出口专用）。

    - 产出已是统一 JSON：透传内层字段并补齐缺失的 action；
      内层 success=False 优先于外层判定（工具自报失败），
      内层 success=True 但执行器异常时以执行器判定为准。
    - 其余（纯文本 / 非 JSON）：包裹为 ``{"success", "action", "output"}``。
    - 最终失败但无 error 字段时补充 error。
    """
    payload = parse_tool_output(output)
    if payload is not None:
        envelope = dict(payload)
        envelope.setdefault("action", name)
        final_success = False if not envelope["success"] else success
    else:
        envelope = {"success": success, "action": name, "output": output}
        final_success = success
    envelope["success"] = bool(final_success)
    if not envelope["success"] and not envelope.get("error"):
        envelope["error"] = str(output) if output is not None else "tool execution failed"
    return json.dumps(envelope, ensure_ascii=False)
