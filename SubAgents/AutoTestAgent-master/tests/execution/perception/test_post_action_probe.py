"""perception.post_action_probe 动作后即时取证测试。

覆盖：布局 diff（新增/消失/无变化/截断）、probe 触发条件与异常静默、
envelope 结论并入。
"""

import json

from AutoTest.execution.perception.post_action_probe import (
    PROBE_TOOLS,
    append_probe_to_envelope,
    diff_layout_roots,
    probe_after_action,
)


def _node(node_type, text="", bounds="[0,0][100,100]", children=None):
    return {"attributes": {"type": node_type, "text": text, "bounds": bounds}, "children": children or []}


def _layout(*nodes):
    return json.dumps(_node("root", children=list(nodes)), ensure_ascii=False)


class _Screenshot:
    def __init__(self, layout, base64=""):
        self.layout_data = layout
        self.base64_data = base64


class _Device:
    """按调用序返回预设 layout，记录取证调用次数。"""

    def __init__(self, *layouts):
        self._layouts = list(layouts)
        self.calls = 0

    def get_screenshot(self, save_to_report=False):
        layout = self._layouts[min(self.calls, len(self._layouts) - 1)]
        self.calls += 1
        return _Screenshot(layout, base64=f"shot-{self.calls}")


class _BrokenDevice:
    def get_screenshot(self, save_to_report=False):
        raise RuntimeError("hdc broken")


BEFORE = _layout(_node("Text", "下载", "[0,800][1216,900]"))
AFTER_TOAST = _layout(
    _node("Text", "下载", "[0,800][1216,900]"),
    _node("Toast", "开始下载", "[400,1300][816,1400]"),
)


class TestDiffLayoutRoots:
    def test_no_change(self):
        assert "无可见变化" in diff_layout_roots(json.loads(BEFORE), json.loads(BEFORE))

    def test_appeared_node_with_text(self):
        conclusion = diff_layout_roots(json.loads(BEFORE), json.loads(AFTER_TOAST))
        assert "已变化" in conclusion
        assert "出现新元素" in conclusion
        assert "[Toast]'开始下载'" in conclusion

    def test_disappeared_node(self):
        after = _layout()
        conclusion = diff_layout_roots(json.loads(BEFORE), json.loads(after))
        assert "元素消失" in conclusion
        assert "[Text]'下载'" in conclusion

    def test_appeared_and_disappeared(self):
        after = _layout(_node("Toast", "已下载"))
        conclusion = diff_layout_roots(json.loads(BEFORE), json.loads(after))
        assert "出现新元素" in conclusion
        assert "元素消失" in conclusion

    def test_textless_nodes_shown_when_no_text_nodes(self):
        # 全部变化节点无文本时回退展示类型签名
        before = _layout(_node("Column", "[0,0][10,10]"))
        after = _layout(_node("Dialog", "[0,0][10,10]"))
        conclusion = diff_layout_roots(json.loads(before), json.loads(after))
        assert "[Dialog]" in conclusion

    def test_truncates_beyond_max_shown(self):
        many = [_node("Text", f"项{i}") for i in range(6)]
        conclusion = diff_layout_roots(json.loads(_layout()), json.loads(_layout(*many)))
        assert "项0" in conclusion
        assert "项5" not in conclusion  # 超出展示上限的折叠为计数
        assert "另有 3 个" in conclusion


class TestProbeAfterAction:
    def test_non_probe_tool_skips_screenshot(self):
        device = _Device(AFTER_TOAST)
        assert probe_after_action(device, BEFORE, "input_text") is None
        assert device.calls == 0

    def test_probe_tool_in_set(self):
        assert "click" in PROBE_TOOLS
        assert "swipe" in PROBE_TOOLS

    def test_before_unavailable_returns_none(self):
        device = _Device(AFTER_TOAST)
        assert probe_after_action(device, None, "click") is None
        assert probe_after_action(device, "", "click") is None
        assert probe_after_action(device, "not-json", "click") is None
        assert device.calls == 0  # before 不可用时直接短路，不浪费取证

    def test_detects_toast(self):
        device = _Device(AFTER_TOAST)
        probe = probe_after_action(device, BEFORE, "click")
        assert probe is not None
        assert "[Toast]'开始下载'" in probe.conclusion

    def test_carries_evidence_body(self):
        # ProbeResult 携带取证快照本体，供报告层落盘（截图+布局）
        device = _Device(AFTER_TOAST)
        probe = probe_after_action(device, BEFORE, "click")
        assert probe is not None
        assert probe.layout_data == AFTER_TOAST
        assert probe.screenshot_base64 == "shot-1"

    def test_after_unavailable_returns_none(self):
        # before 可用但 after dump 为空：无法 diff，不拼结论
        assert probe_after_action(_Device(""), BEFORE, "click") is None

    def test_device_exception_silently_skipped(self):
        # 取证失败不抛异常、不阻断主流程
        assert probe_after_action(_BrokenDevice(), BEFORE, "click") is None

    def test_double_encoded_layout_supported(self):
        # hypium 双层编码布局同样可 diff
        device = _Device(json.dumps(AFTER_TOAST))
        probe = probe_after_action(device, json.dumps(BEFORE), "click")
        assert probe is not None
        assert "开始下载" in probe.conclusion


class TestAppendProbeToEnvelope:
    def test_appends_field(self):
        envelope = json.dumps({"success": True, "action": "click", "message": "tap"}, ensure_ascii=False)
        merged = append_probe_to_envelope(envelope, "动作后页面已变化")
        payload = json.loads(merged)
        assert payload["post_action_check"] == "动作后页面已变化"
        assert payload["message"] == "tap"

    def test_invalid_json_passthrough(self):
        assert append_probe_to_envelope("not-json", "结论") == "not-json"

    def test_non_dict_json_passthrough(self):
        assert append_probe_to_envelope("[1,2]", "结论") == "[1,2]"
