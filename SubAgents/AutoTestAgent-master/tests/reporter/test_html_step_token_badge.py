import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest
from AutoTest.reporter.html_template import _format_step_token_badge


class TestFormatStepTokenBadge:
    """_format_step_token_badge 格式化测试"""

    def test_none_returns_empty(self):
        assert _format_step_token_badge(None) == ""

    def test_empty_dict_returns_empty(self):
        assert _format_step_token_badge({}) == ""

    def test_small_total_plain_display(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 0
        })
        assert ">500</span>" in result

    def test_large_total_k_display(self):
        result = _format_step_token_badge({
            "total_tokens": 1500, "input_tokens": 1000,
            "output_tokens": 500, "cached_tokens": 0
        })
        assert ">1.5K</span>" in result

    def test_exactly_1000_shows_k(self):
        result = _format_step_token_badge({
            "total_tokens": 1000, "input_tokens": 600,
            "output_tokens": 400, "cached_tokens": 0
        })
        assert ">1.0K</span>" in result

    def test_tooltip_includes_input_output(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 0
        })
        assert "输入: 300" in result
        assert "输出: 200" in result

    def test_tooltip_excludes_cached_when_zero(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 0
        })
        assert "缓存" not in result

    def test_tooltip_includes_cached_when_positive(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 50
        })
        assert "缓存: 50" in result

    def test_html_structure(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 0
        })
        assert result.startswith('<span class="step-token-badge"')
        assert result.endswith("</span>")
        assert 'title="' in result

    def test_tooltip_separator(self):
        result = _format_step_token_badge({
            "total_tokens": 500, "input_tokens": 300,
            "output_tokens": 200, "cached_tokens": 50
        })
        assert "输入: 300 | 输出: 200 | 缓存: 50" in result

    def test_missing_fields_default_to_zero(self):
        result = _format_step_token_badge({"total_tokens": 100})
        assert "输入: 0" in result
        assert "输出: 0" in result
        assert ">100</span>" in result

    def test_zero_total_tokens(self):
        result = _format_step_token_badge({
            "total_tokens": 0, "input_tokens": 0,
            "output_tokens": 0, "cached_tokens": 0
        })
        assert ">0</span>" in result

    def test_very_large_value(self):
        result = _format_step_token_badge({
            "total_tokens": 123456, "input_tokens": 80000,
            "output_tokens": 43456, "cached_tokens": 10000
        })
        assert ">123.5K</span>" in result
        assert "缓存: 10000" in result
