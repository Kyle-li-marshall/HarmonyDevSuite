import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest
from AutoTest.single_agent.hooks import SingleAgentHooks


class TestFormatTokenBadge:
    """SingleAgentHooks._format_token_badge 格式化测试"""

    def test_zero_tokens(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 0})
        assert result == "0"

    def test_small_tokens_below_threshold(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 500})
        assert result == "500"

    def test_just_below_threshold(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 999})
        assert result == "999"

    def test_exactly_at_threshold(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 1000})
        assert result == "1.0K"

    def test_above_threshold(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 1500})
        assert result == "1.5K"

    def test_large_value(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 15000})
        assert result == "15.0K"

    def test_very_large_value(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 123456})
        assert result == "123.5K"

    def test_empty_dict_defaults_to_zero(self):
        result = SingleAgentHooks._format_token_badge({})
        assert result == "0"

    def test_missing_total_tokens_key(self):
        result = SingleAgentHooks._format_token_badge({"input_tokens": 100})
        assert result == "0"

    def test_one_token(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 1})
        assert result == "1"

    def test_fractional_k_display(self):
        result = SingleAgentHooks._format_token_badge({"total_tokens": 2300})
        assert result == "2.3K"
