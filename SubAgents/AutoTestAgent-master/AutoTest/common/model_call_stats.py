"""模型调用时长统计：按 planner / executor / verify 分层累加，运行最末一次性输出汇总。

各模型调用点在单次调用结束后调用 ``record_model_call(duration, layer=...)``（或使用
``measure_model_call(layer=...)`` 上下文管理器）上报耗时；运行结束后调用
``format_model_call_summary`` 得到各层及合计的「总时长 + 平均每次时长」文案。
"""

from contextlib import contextmanager
import time

LAYER_PLANNER = "planner"
LAYER_EXECUTOR = "executor"
LAYER_VERIFY = "verify"

_LAYERS = (LAYER_PLANNER, LAYER_EXECUTOR, LAYER_VERIFY)

# 各层累计：{layer: {"total": 总时长秒, "count": 调用次数}}
_model_stats: dict[str, dict[str, float]] = {layer: {"total": 0.0, "count": 0} for layer in _LAYERS}


def record_model_call(duration: float, layer: str = LAYER_EXECUTOR) -> None:
    """累加一次模型调用时长（秒），按 layer 归类为 planner / executor / verify。"""
    if duration < 0:
        duration = 0.0
    stats = _model_stats.setdefault(layer, {"total": 0.0, "count": 0})
    stats["total"] += duration
    stats["count"] += 1


@contextmanager
def measure_model_call(layer: str = LAYER_EXECUTOR):
    """上下文管理器：包裹模型调用，退出时按指定 layer 自动记录耗时。"""
    start = time.perf_counter()
    try:
        yield
    finally:
        record_model_call(time.perf_counter() - start, layer=layer)


def format_model_call_summary(stats: dict[str, dict[str, float]] | None = None) -> str:
    """返回各层（planner/executor/verify）及合计的统计汇总文案。

    ``stats`` 缺省为当前统计窗口；传入由 ``get_model_call_stats`` 累积的字典也可
    格式化任意聚合结果（如多用例总计）。
    """
    source = stats if stats is not None else _model_stats
    lines = ["模型调用统计："]
    grand_total = 0.0
    grand_count = 0

    for layer in _LAYERS:
        entry = source.get(layer, {"total": 0.0, "count": 0})
        total = entry["total"]
        count = int(entry["count"])
        grand_total += total
        grand_count += count
        if count == 0:
            lines.append(f"  {layer}: 无调用记录")
        else:
            lines.append(f"  {layer}: {count} 次，总时长 {total:.2f}s，平均 {total / count:.2f}s")

    if grand_count == 0:
        return "模型调用统计：无调用记录"

    lines.append(f"  合计: {grand_count} 次，总时长 {grand_total:.2f}s，平均 {grand_total / grand_count:.2f}s")
    return "\n".join(lines)


def get_model_call_stats() -> dict[str, dict[str, float]]:
    """返回当前统计窗口的快照，供上层按用例累加。"""
    return {layer: {"total": entry["total"], "count": int(entry["count"])} for layer, entry in _model_stats.items()}


def reset_model_call_stats() -> None:
    """清空当前统计窗口（供用例间隔离与测试重置使用）。"""
    global _model_stats
    _model_stats = {layer: {"total": 0.0, "count": 0} for layer in _LAYERS}
