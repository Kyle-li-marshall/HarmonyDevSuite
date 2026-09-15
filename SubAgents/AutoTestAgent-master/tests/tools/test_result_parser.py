"""mcp_tools.result_parser 输出解析测试。"""

from AutoTest.execution.tools.mcp_tools import result_parser


class TestParseV2Output:
    def test_success_marker(self):
        out = "[SUCCESS] 操作完成"
        r = result_parser.parse_v2_output(out)
        assert r["success"] is True
        assert r["result"] == "操作完成"

    def test_failure_marker(self):
        out = "[FAILURE] 元素未找到"
        r = result_parser.parse_v2_output(out)
        assert r["success"] is False
        assert "元素未找到" in r["failure_reason"]
        assert r["replan_required"] is True

    def test_failure_with_failed_step(self):
        out = "[FAILURE] 未找到\n[FAILED_STEP] step3"
        r = result_parser.parse_v2_output(out)
        assert r["success"] is False
        assert r["failed_step"] == "step3"

    def test_step_history_extracted(self):
        out = "[STEP] single"
        r = result_parser.parse_v2_output(out)
        assert r["history"] == ["single"]

    def test_plain_text_no_markers(self):
        out = "just text"
        r = result_parser.parse_v2_output(out)
        assert r["success"] is True
        assert r["result"] == "just text"


class TestDetectFailure:
    def test_success_json(self):
        result = '{"success": true, "result": "ok"}'
        is_fail, reason, step = result_parser.detect_failure(result)
        assert is_fail is False

    def test_failure_json(self):
        result = '{"success": false, "failure_reason": "未找到按钮", "failed_step": "s1"}'
        is_fail, reason, step = result_parser.detect_failure(result)
        assert is_fail is True
        assert reason == "未找到按钮"
        assert step == "s1"

    def test_failure_keyword_in_text(self):
        is_fail, reason, _ = result_parser.detect_failure("操作失败，无法继续")
        assert is_fail is True
        assert "失败" in reason

    def test_v2_failure_format(self):
        is_fail, reason, _ = result_parser.detect_failure("[FAILURE] 元素不存在")
        assert is_fail is True
        assert "不存在" in reason

    def test_no_failure(self):
        is_fail, _, _ = result_parser.detect_failure("操作成功完成")
        assert is_fail is False
