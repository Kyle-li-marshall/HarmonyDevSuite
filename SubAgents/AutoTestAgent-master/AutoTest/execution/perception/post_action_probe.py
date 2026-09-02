"""动作后即时取证：动作类工具执行后立刻截图 + dump DOM，与执行前快照 diff。

解决瞬时反馈问题：toast/tips 类反馈 1-2 秒即逝，下一轮 LLM 感知时已消失，
模型无从判断动作是否生效而重复执行。取证在工具返回后立刻进行
（hdc 取证本身有数百毫秒耗时，天然等待瞬时反馈渲染），
diff 结论经 :func:`append_probe_to_envelope` 拼进 tool result 回灌给模型；
证据本体（截图+布局）经报告层 :meth:`ReportGenerator.execute_agent_do_end`
落盘挂到步骤上，供 verify 阶段 dom_assert 读取。
"""

from collections import Counter
from dataclasses import dataclass
import json

from AutoTest.common.logger import logger
from AutoTest.common.protocols.device_protocol import DeviceProtocol
from AutoTest.execution.perception.dom_observation import parse_layout

# 需要即时取证的工具（点击/手势类：动作反馈常为瞬时 toast/dialog，
# 与 tool_builder.XPATH_CACHE_TOOLS 语义不同，属动作生效性验证，故独立维护）
PROBE_TOOLS = frozenset({"click", "double_click", "long_click", "drag", "swipe", "pinch_in", "pinch_out"})

# 结论中最多展示的变化节点数，防止整屏滚动时结论过长挤占上下文
_MAX_SHOWN_NODES = 3

# 无变化时的中性结论：不引导模型判定"点击失败"，避免诱发纠正性重试
_NO_CHANGE_TEXT = "动作后页面无可见变化（部分操作无即时反馈，可结合当前页面状态判断是否需重试）"


def _iter_signatures(root: dict):
    """DFS 遍历布局树（文档序），产出节点签名 (type, text, bounds)。"""
    stack = [root]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        attrs = node.get("attributes", {})
        yield (attrs.get("type", ""), attrs.get("text", ""), attrs.get("bounds", ""))
        # 逆序压栈保证弹出顺序为文档序（首个子节点先产出）
        stack.extend(reversed([child for child in node.get("children", []) if isinstance(child, dict)]))


def _describe(signature: tuple[str, str, str]) -> str:
    """节点签名转可读描述：[Type]'文本'（无文本时仅类型）。"""
    node_type, text, _ = signature
    label = node_type or "Node"
    return f"[{label}]'{text}'" if text else f"[{label}]"


def _summarize(signatures: list[tuple[str, str, str]]) -> str:
    """汇总变化节点：有文本的优先展示，最多 _MAX_SHOWN_NODES 个。"""
    with_text = [s for s in signatures if s[1]]
    shown = (with_text or signatures)[:_MAX_SHOWN_NODES]
    desc = "、".join(_describe(s) for s in shown)
    hidden = len(signatures) - len(shown)
    return f"{desc}（另有 {hidden} 个）" if hidden > 0 else desc


def diff_layout_roots(before: dict, after: dict) -> str:
    """对比前后布局树，产出结构化结论（新增/消失/无变化）。"""
    before_sigs = Counter(_iter_signatures(before))
    after_sigs = Counter(_iter_signatures(after))
    appeared = list((after_sigs - before_sigs).elements())
    disappeared = list((before_sigs - after_sigs).elements())

    if not appeared and not disappeared:
        return _NO_CHANGE_TEXT

    parts = []
    if appeared:
        parts.append(f"出现新元素: {_summarize(appeared)}")
    if disappeared:
        parts.append(f"元素消失: {_summarize(disappeared)}")
    return f"动作后页面已变化（{'；'.join(parts)}）"


@dataclass
class ProbeResult:
    """动作后取证证据：diff 结论 + 取证快照本体（供报告落盘）。"""

    conclusion: str
    layout_data: str = ""
    screenshot_base64: str = ""


def probe_after_action(device: DeviceProtocol, before_layout: str | None, tool_name: str) -> ProbeResult | None:
    """动作类工具执行后立刻取证，返回 diff 结论与证据快照。

    Returns:
        ProbeResult；以下情况返回 None（不拼结论，不影响主流程）：
        非动作类工具 / before 快照不可用 / 取证或解析异常 / after 快照不可用。
    """
    if tool_name not in PROBE_TOOLS:
        return None
    before_root = parse_layout(before_layout or "")
    if before_root is None:
        return None
    try:
        after = device.get_screenshot(save_to_report=False)
    except Exception as e:  # 取证失败不阻断工具主流程
        logger.warning(f"[PostActionProbe] 动作后取证失败: tool={tool_name}, error={e}")
        return None
    after_layout = getattr(after, "layout_data", None) or ""
    after_root = parse_layout(after_layout)
    if after_root is None:
        return None
    return ProbeResult(
        conclusion=diff_layout_roots(before_root, after_root),
        layout_data=after_layout,
        screenshot_base64=getattr(after, "base64_data", "") or "",
    )


def append_probe_to_envelope(envelope: str, probe: str) -> str:
    """把取证结论以 post_action_check 字段并入工具产出 JSON（非 JSON 原样返回）。"""
    try:
        payload = json.loads(envelope)
    except json.JSONDecodeError:
        return envelope
    if not isinstance(payload, dict):
        return envelope
    payload["post_action_check"] = probe
    return json.dumps(payload, ensure_ascii=False)
