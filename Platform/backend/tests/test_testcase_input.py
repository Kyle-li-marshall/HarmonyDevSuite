from __future__ import annotations

import unittest

from tools.testcase_input import extract_case_name, parse_batch_test_cases


class TestCaseInputTests(unittest.TestCase):
    def test_plain_text_remains_one_case_per_line(self):
        content = "case one\n\ncase two\r\ncase three"

        self.assertEqual(
            parse_batch_test_cases(content),
            ["case one", "case two", "case three"],
        )

    def test_markdown_cases_are_split_by_horizontal_rules(self):
        content = (
            "## 用例描述：会员only顶部提示文案\r\n"
            "\r\n"
            "测试步骤：\r\n"
            "1、启动腾讯视频\r\n"
            "\r\n"
            "---\r\n"
            "\r\n"
            "## 用例描述: 包月单点顶部提示文案\r\n"
            "预期结果：显示提示\r\n"
        )

        cases = parse_batch_test_cases(content)

        self.assertEqual(len(cases), 2)
        self.assertEqual(
            [extract_case_name(case) for case in cases],
            ["会员only顶部提示文案", "包月单点顶部提示文案"],
        )
        self.assertIn("1、启动腾讯视频", cases[0])
        self.assertIn("预期结果：显示提示", cases[1])

    def test_markdown_blocks_without_case_header_are_ignored(self):
        content = (
            "说明文字\n\n---\n\n"
            "## 用例描述：有效用例\n测试步骤：启动应用\n"
        )

        cases = parse_batch_test_cases(content)

        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0], "## 用例描述：有效用例\n测试步骤：启动应用")


if __name__ == "__main__":
    unittest.main()
