"""DOM 感知回退判定。"""

from AutoTest.execution.perception.dom_observation import DomObservation

_CANNOT_DECIDE_MARKERS = ("cannot-locate", "cannot_locate", "无法定位", "无法决策", "无法基于")
# 决策层结项标记（planner 任务结项风格，与 decision_hooks 一致）
_TASK_CONCLUDED_MARKERS = ("任务结果: 通过", "任务结果: 不通过")


def should_use_dom(obs: DomObservation, min_count: int) -> bool:
    """是否应使用 DOM 感知：布局可用且节点数达到阈值。"""
    return obs.available and obs.node_count >= min_count


def is_self_declared_fail(payload) -> bool:
    """判断 DOM 模型输出是否自我声明无法定位/决策。

    Args:
        payload: DOM 模型原始文本或 action dict（含 _metadata）。

    Returns:
        True 表示应回退视觉。
    """
    if payload is None:
        return False
    if isinstance(payload, str):
        lowered = payload.lower()
        return any(marker in lowered for marker in _CANNOT_DECIDE_MARKERS)
    if isinstance(payload, dict):
        metadata = str(payload.get("_metadata", "")).lower()
        return "_metadata" in payload and (metadata in ("cannot_locate", "cannot-locate") or "cannot" in metadata)
    return False


def has_task_concluded(payload) -> bool:
    """判断 DOM 模型输出是否已完成任务结项（终态，不应回退视觉）。

    Args:
        payload: DOM 模型输出文本或 action dict（含 _metadata）。

    Returns:
        True 表示已给出任务结论（通过/不通过），直接采纳该结果。
    """
    if isinstance(payload, str):
        return any(marker in payload for marker in _TASK_CONCLUDED_MARKERS)
    if isinstance(payload, dict):
        return str(payload.get("_metadata", "")) == "finish"
    return False
