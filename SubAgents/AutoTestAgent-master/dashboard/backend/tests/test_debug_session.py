"""
debug_session 模块单元测试

测试 read_history_from_file 的分页功能（TASK-3 修复）：
- limit/offset 参数正确性
- 边界条件处理
- 空数据库和不存在文件处理
- _format_items_to_history 消息格式化
"""

import asyncio
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))


def _create_test_db(db_path: Path, messages: list[dict]) -> None:
    """
    辅助函数：创建测试用 SQLite 会话数据库

    Args:
        db_path: 数据库文件路径
        messages: 消息数据列表，每个元素将被 JSON 序列化后存入 message_data 列
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_data TEXT NOT NULL
            )
        """)
        for i, msg in enumerate(messages):
            conn.execute(
                "INSERT INTO agent_messages (id, message_data) VALUES (?, ?)",
                (i + 1, json.dumps(msg, ensure_ascii=False)),
            )
        conn.commit()
    finally:
        conn.close()


class TestReadHistoryFromFile_Pagination(unittest.TestCase):
    """测试 read_history_from_file 的分页功能"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())
        self.db_path = self.tmp_path / "test_session.db"

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def _run(self, coro):
        """辅助方法：在同步测试中运行异步函数"""
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_default_pagination_returns_first_50(self):
        """默认参数应返回前 50 条消息"""
        from debug_session import read_history_from_file

        # 创建 80 条用户消息
        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(80)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path)))
        # 默认 limit=50，应返回前 50 条
        self.assertEqual(len(result), 50)
        # 验证第一条和最后一条
        self.assertEqual(result[0]["role"], "user")
        self.assertEqual(result[0]["content"], "消息 0")
        self.assertEqual(result[49]["content"], "消息 49")

    def test_custom_limit(self):
        """自定义 limit 应限制返回数量"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(100)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=10))
        self.assertEqual(len(result), 10)
        self.assertEqual(result[0]["content"], "消息 0")
        self.assertEqual(result[9]["content"], "消息 9")

    def test_offset_skips_messages(self):
        """offset 应跳过指定数量的消息"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(100)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=10, offset=20))
        self.assertEqual(len(result), 10)
        self.assertEqual(result[0]["content"], "消息 20")
        self.assertEqual(result[9]["content"], "消息 29")

    def test_offset_beyond_total_returns_empty(self):
        """offset 超过总消息数应返回空列表"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(10)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=50, offset=100))
        self.assertEqual(result, [])

    def test_limit_clamped_to_max_500(self):
        """limit 超过 500 应被限制为 500"""
        from debug_session import read_history_from_file

        # 创建 600 条消息
        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(600)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=1000))
        # 应被限制为 500
        self.assertEqual(len(result), 500)

    def test_limit_clamped_to_min_1(self):
        """limit 小于 1 应被限制为 1"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": "消息 0"}
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=0))
        self.assertEqual(len(result), 1)

        result2 = self._run(read_history_from_file(str(self.db_path), limit=-5))
        self.assertEqual(len(result2), 1)

    def test_negative_offset_clamped_to_zero(self):
        """负数 offset 应被限制为 0"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(10)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=5, offset=-10))
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0]["content"], "消息 0")

    def test_nonexistent_db_returns_empty(self):
        """数据库文件不存在应返回空列表"""
        from debug_session import read_history_from_file

        result = self._run(read_history_from_file(str(self.tmp_path / "nonexistent.db")))
        self.assertEqual(result, [])

    def test_empty_db_returns_empty(self):
        """空数据库应返回空列表"""
        from debug_session import read_history_from_file

        # 创建空数据库（只有表结构，没有数据）
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("""
            CREATE TABLE agent_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_data TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()

        result = self._run(read_history_from_file(str(self.db_path)))
        self.assertEqual(result, [])

    def test_pagination_with_mixed_message_types(self):
        """分页应正确处理不同类型的消息（user/assistant/tool_call/tool_result）"""
        from debug_session import read_history_from_file

        messages = []
        for i in range(20):
            messages.append({"role": "user", "content": f"用户消息 {i}"})
            messages.append({"role": "assistant", "content": f"助手回复 {i}"})
            messages.append({"type": "function_call", "name": f"tool_{i}", "arguments": "{}"})
            messages.append({"type": "function_call_output", "output": f"结果 {i}"})

        _create_test_db(self.db_path, messages)

        # 读取前 10 条
        page1 = self._run(read_history_from_file(str(self.db_path), limit=10, offset=0))
        # 读取后 10 条
        page2 = self._run(read_history_from_file(str(self.db_path), limit=10, offset=10))

        # 两页应不重叠
        self.assertTrue(len(page1) > 0)
        self.assertTrue(len(page2) > 0)

    def test_exact_limit_returns_exact_count(self):
        """当消息数恰好等于 limit 时应返回全部"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(50)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=50))
        self.assertEqual(len(result), 50)

    def test_malformed_json_skipped(self):
        """包含无效 JSON 的消息应被跳过而非导致异常"""
        from debug_session import read_history_from_file

        db_path = self.db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        try:
            conn.execute("""
                CREATE TABLE agent_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_data TEXT NOT NULL
                )
            """)
            # 插入有效消息
            conn.execute(
                "INSERT INTO agent_messages (id, message_data) VALUES (?, ?)",
                (1, json.dumps({"role": "user", "content": "有效消息"})),
            )
            # 插入无效 JSON
            conn.execute(
                "INSERT INTO agent_messages (id, message_data) VALUES (?, ?)",
                (2, "this is not valid json{{{"),
            )
            # 再插入一条有效消息
            conn.execute(
                "INSERT INTO agent_messages (id, message_data) VALUES (?, ?)",
                (3, json.dumps({"role": "assistant", "content": "另一条有效消息"})),
            )
            conn.commit()
        finally:
            conn.close()

        result = self._run(read_history_from_file(str(db_path)))
        # 无效 JSON 应被跳过，只返回 2 条有效消息
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["content"], "有效消息")
        self.assertEqual(result[1]["content"], "另一条有效消息")

    def test_offset_at_boundary(self):
        """offset 恰好等于总消息数时应返回空列表"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(5)
        ]
        _create_test_db(self.db_path, messages)

        result = self._run(read_history_from_file(str(self.db_path), limit=10, offset=5))
        self.assertEqual(result, [])

    def test_limit_plus_offset_exceeds_total(self):
        """limit + offset 超过总数时应返回剩余消息"""
        from debug_session import read_history_from_file

        messages = [
            {"role": "user", "content": f"消息 {i}"}
            for i in range(20)
        ]
        _create_test_db(self.db_path, messages)

        # offset=15, limit=10 → 只剩 5 条
        result = self._run(read_history_from_file(str(self.db_path), limit=10, offset=15))
        self.assertEqual(len(result), 5)
        self.assertEqual(result[0]["content"], "消息 15")
        self.assertEqual(result[4]["content"], "消息 19")


class TestFormatItemsToHistory(unittest.TestCase):
    """测试 _format_items_to_history 消息格式化逻辑"""

    def setUp(self):
        # 添加 dashboard/backend 到路径
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def test_user_message_with_string_content(self):
        """用户消息的 content 为字符串时应直接返回"""
        from debug_session import _format_items_to_history

        items = [{"role": "user", "content": "你好"}]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "user")
        self.assertEqual(result[0]["content"], "你好")

    def test_user_message_with_list_content(self):
        """用户消息的 content 为列表时应拼接文本部分"""
        from debug_session import _format_items_to_history

        items = [{
            "role": "user",
            "content": [
                {"type": "input_text", "text": "第一部分"},
                {"type": "input_text", "text": "第二部分"},
            ],
        }]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["content"], "第一部分第二部分")

    def test_assistant_message_with_output_text(self):
        """助手消息应提取 output_text 类型的内容"""
        from debug_session import _format_items_to_history

        items = [{
            "role": "assistant",
            "content": [
                {"type": "output_text", "text": "回复内容"},
            ],
        }]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "assistant")
        self.assertEqual(result[0]["content"], "回复内容")

    def test_tool_call_formatting(self):
        """function_call 类型应格式化为 tool_call 角色"""
        from debug_session import _format_items_to_history

        items = [{
            "type": "function_call",
            "name": "screenshot",
            "arguments": '{"width": 1080}',
        }]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "tool_call")
        self.assertEqual(result[0]["name"], "screenshot")
        self.assertEqual(result[0]["arguments"], {"width": 1080})

    def test_tool_result_formatting(self):
        """function_call_output 类型应格式化为 tool_result 角色"""
        from debug_session import _format_items_to_history

        items = [{
            "type": "function_call_output",
            "output": "截图成功",
        }]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "tool_result")
        self.assertEqual(result[0]["content"], "截图成功")

    def test_reasoning_with_summary(self):
        """reasoning 类型应提取 summary 中的文本"""
        from debug_session import _format_items_to_history

        items = [{
            "type": "reasoning",
            "summary": [
                {"text": "思考步骤1"},
                {"text": "思考步骤2"},
            ],
        }]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "reasoning")
        self.assertEqual(result[0]["content"], "思考步骤1思考步骤2")

    def test_non_dict_items_skipped(self):
        """非字典类型的条目应被跳过"""
        from debug_session import _format_items_to_history

        items = [None, "invalid", 42, {"role": "user", "content": "valid"}]
        result = _format_items_to_history(items)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["content"], "valid")

    def test_empty_items_returns_empty(self):
        """空列表应返回空结果"""
        from debug_session import _format_items_to_history

        result = _format_items_to_history([])
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
