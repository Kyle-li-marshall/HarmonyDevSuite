"""verify 断言工具测试：结果解析、图片加载与 dom_assert（黑屏降级验证）。"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from AutoTest.execution.verify.assert_common import (
    _call_vision_model,
    _load_image_base64,
    _parse_verification_result,
)
from AutoTest.execution.verify.image_asserts import dom_assert

# 含根 + 2 子节点的布局树
_LAYOUT = json.dumps(
    {
        "attributes": {},
        "children": [
            {"attributes": {"text": "标题"}, "children": []},
            {"attributes": {"text": "按钮A"}, "children": []},
        ],
    }
)


class TestParseVerificationResult:
    def test_first_line_pass(self):
        assert _parse_verification_result("通过") is True

    def test_first_line_pass_pascal(self):
        assert _parse_verification_result("PASS") is True

    def test_first_line_fail(self):
        assert _parse_verification_result("失败") is False

    def test_first_line_fail_pascal(self):
        assert _parse_verification_result("FAIL") is False

    def test_conclusion_format_pass(self):
        assert _parse_verification_result("结论：通过\n界面正常") is True

    def test_conclusion_format_fail(self):
        assert _parse_verification_result("结论: 失败\n元素不存在") is False

    def test_empty_text(self):
        assert _parse_verification_result("") is False

    def test_none_returns_false(self):
        assert _parse_verification_result(None) is False

    def test_ambiguous_first_line_falls_through(self):
        # 第一行同时含通过和失败，走后续策略
        assert _parse_verification_result("通过但部分失败") is False

    def test_prefix_pass(self):
        # 前缀同时含"通过"与"失败"时歧义，走关键词计数；仅含通过则返回 True
        assert _parse_verification_result("验证通过，界面显示正确") is True

    def test_checkmark_pass(self):
        assert _parse_verification_result("✓ 验证通过") is True

    def test_fail_keyword_in_text(self):
        assert _parse_verification_result("元素未找到，验证失败") is False


class TestLoadImageBase64:
    def test_missing_file_returns_empty(self):
        assert _load_image_base64("nonexistent_path.png") == ""

    def test_empty_path_returns_empty(self):
        assert _load_image_base64("") == ""

    def test_loads_file_content(self, tmp_path):
        p = tmp_path / "img.png"
        p.write_bytes(b"\x89PNG")
        result = _load_image_base64(str(p))
        assert result != ""
        assert result == "iVBORw=="


class TestCallVisionModelUsage:
    def test_reports_model_usage(self):
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="结论：通过"))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )
        report = MagicMock()
        client = MagicMock()
        client.chat.completions.create.return_value = response
        with patch("AutoTest.execution.verify.assert_common._create_client") as mock_create_client:
            mock_create_client.return_value = (client, "test-model")
            passed, summary = _call_vision_model(MagicMock(), "sys", "user", [], report=report)

        assert passed is True
        assert summary == "结论：通过"
        report.token_usage.assert_called_once_with(
            usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
            source="Verify",
        )

    def test_missing_usage_does_not_report(self):
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="结论：通过"))],
            usage=None,
        )
        report = MagicMock()
        client = MagicMock()
        client.chat.completions.create.return_value = response
        with patch("AutoTest.execution.verify.assert_common._create_client") as mock_create_client:
            mock_create_client.return_value = (client, "test-model")
            _call_vision_model(MagicMock(), "sys", "user", [], report=report)

        report.token_usage.assert_not_called()


class TestDomAssert:
    """dom_assert：黑屏步骤的 DOM 布局降级验证。"""

    def _write_layout(self, tmp_path, name: str, layout: str = _LAYOUT) -> str:
        p = tmp_path / name
        p.write_text(layout, encoding="utf-8")
        return str(p)

    def test_valid_layout_calls_model_with_dom_text(self, tmp_path):
        dom_path = self._write_layout(tmp_path, "layout_1.json")
        with patch(
            "AutoTest.execution.verify.image_asserts._call_vision_model",
            return_value=(True, "结论：通过"),
        ) as mock_call:
            passed, summary = dom_assert("验证标题展示", [dom_path])
        assert passed is True
        assert summary == "结论：通过"
        _config, _system, user_prompt, images = mock_call.call_args.args
        assert images == []  # 纯文本验证，不带图
        assert "标题" in user_prompt  # 布局文本已注入
        assert "验证标题展示" in user_prompt

    def test_multiple_layouts_ordered(self, tmp_path):
        # 多布局（前后对比语义）：两个文件的布局文本都进入 prompt，且按顺序
        dom1 = self._write_layout(tmp_path, "layout_1.json")
        dom2 = self._write_layout(tmp_path, "layout_2.json")
        with patch(
            "AutoTest.execution.verify.image_asserts._call_vision_model",
            return_value=(False, "结论：失败"),
        ) as mock_call:
            dom_assert("验证前后变化", [dom1, dom2])
        _config, _system, user_prompt, _images = mock_call.call_args.args
        assert "布局1" in user_prompt
        assert "布局2" in user_prompt
        assert user_prompt.index("布局1") < user_prompt.index("布局2")

    def test_missing_file_fails_honestly(self):
        passed, summary = dom_assert("验证标题展示", ["nonexistent.json"])
        assert passed is False
        assert "无可用DOM布局" in summary

    def test_invalid_layout_fails_honestly(self, tmp_path):
        dom_path = self._write_layout(tmp_path, "bad.json", layout="not-a-json")
        passed, summary = dom_assert("验证标题展示", [dom_path])
        assert passed is False
        assert "无可用DOM布局" in summary

    def test_partial_usable_layouts_still_verify(self, tmp_path):
        # 部分布局可用（另一个缺失）→ 仍用可用的验证
        good = self._write_layout(tmp_path, "good.json")
        with patch(
            "AutoTest.execution.verify.image_asserts._call_vision_model",
            return_value=(True, "结论：通过"),
        ) as mock_call:
            passed, _ = dom_assert("验证标题展示", [good, "missing.json"])
        assert passed is True
        assert mock_call.call_count == 1
