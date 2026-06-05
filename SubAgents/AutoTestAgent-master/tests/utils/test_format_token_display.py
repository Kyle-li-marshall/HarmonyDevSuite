import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest
from AutoTest.utils.utils import format_token_display


class TestFormatTokenDisplay:
    """format_token_display 共享工具函数测试"""

    def test_zero(self):
        assert format_token_display(0) == "0"

    def test_one(self):
        assert format_token_display(1) == "1"

    def test_below_threshold(self):
        assert format_token_display(500) == "500"

    def test_just_below_threshold(self):
        assert format_token_display(999) == "999"

    def test_exactly_at_threshold(self):
        assert format_token_display(1000) == "1.0K"

    def test_slightly_above_threshold(self):
        assert format_token_display(1001) == "1.0K"

    def test_rounds_to_one_decimal(self):
        assert format_token_display(1500) == "1.5K"

    def test_rounding_half_up(self):
        assert format_token_display(1550) == "1.6K"

    def test_rounding_down(self):
        assert format_token_display(1540) == "1.5K"

    def test_exact_thousands(self):
        assert format_token_display(2000) == "2.0K"

    def test_large_value(self):
        assert format_token_display(15000) == "15.0K"

    def test_very_large_value(self):
        assert format_token_display(123456) == "123.5K"

    def test_hundred_thousands(self):
        assert format_token_display(100000) == "100.0K"

    def test_2300_tokens(self):
        assert format_token_display(2300) == "2.3K"
