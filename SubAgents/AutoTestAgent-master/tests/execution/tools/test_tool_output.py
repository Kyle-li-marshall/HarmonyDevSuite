"""tools.mcp_tools.tool_output 统一工具产出格式测试。"""

import json

from AutoTest.execution.tools.mcp_tools.tool_output import (
    build_tool_output,
    merge_tool_envelope,
    parse_tool_output,
)


class TestBuildToolOutput:
    def test_success_with_extra(self):
        result = json.loads(build_tool_output("tap", message="ok", normalized=[1, 2]))
        assert result == {"success": True, "action": "tap", "message": "ok", "normalized": [1, 2]}

    def test_failure_with_error(self):
        result = json.loads(build_tool_output("launch_app", success=False, error="failed"))
        assert result["success"] is False
        assert result["action"] == "launch_app"
        assert result["error"] == "failed"
        assert "message" not in result

    def test_chinese_not_escaped(self):
        result = build_tool_output("tap", message="点击成功")
        assert "点击成功" in result


class TestParseToolOutput:
    def test_parses_unified_json(self):
        payload = parse_tool_output('{"success": true, "action": "tap"}')
        assert payload == {"success": True, "action": "tap"}

    def test_plain_text_returns_none(self):
        assert parse_tool_output("plain text") is None

    def test_json_without_success_returns_none(self):
        assert parse_tool_output('{"action": "tap"}') is None

    def test_non_string_returns_none(self):
        assert parse_tool_output({"success": True}) is None


class TestMergeToolEnvelope:
    def test_passthrough_unified_payload(self):
        inner = build_tool_output("tap", message="ok", normalized=[1, 2])
        result = json.loads(merge_tool_envelope("tap", inner, True))
        assert result["success"] is True
        assert result["action"] == "tap"
        assert result["normalized"] == [1, 2]

    def test_inner_failure_wins(self):
        inner = build_tool_output("launch_app", success=False, error="failed")
        result = json.loads(merge_tool_envelope("launch_app", inner, True))
        assert result["success"] is False
        assert result["error"] == "failed"

    def test_executor_failure_wins_on_inner_success(self):
        inner = build_tool_output("tap", message="ok")
        result = json.loads(merge_tool_envelope("tap", inner, False))
        assert result["success"] is False
        # 失败但内层无 error 时，补充原始产出作为 error
        assert result["error"] == inner

    def test_plain_text_wrapped(self):
        result = json.loads(merge_tool_envelope("click", "done", True))
        assert result == {"success": True, "action": "click", "output": "done"}

    def test_plain_text_failure_gets_error(self):
        result = json.loads(merge_tool_envelope("click", "boom", False))
        assert result["success"] is False
        assert result["error"] == "boom"

    def test_payload_without_action_gets_name(self):
        # run_skill_script 透传 script_runner 的 {"success", "output"} 格式
        inner = json.dumps({"success": True, "output": "script done"}, ensure_ascii=False)
        result = json.loads(merge_tool_envelope("run_skill_script", inner, True))
        assert result["action"] == "run_skill_script"
        assert result["output"] == "script done"
