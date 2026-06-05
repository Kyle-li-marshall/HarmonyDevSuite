"""
PathCache 单元测试

测试路径查找缓存工具的核心功能：
- 缓存命中与未命中
- TTL 过期自动失效
- 手动缓存清除（clear_caches）
- 并发安全性
- 边界条件处理
"""

import json
import os
import shutil
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from utils.path_cache import (
    find_case_dir_by_index,
    find_session_db,
    clear_caches,
    _case_dir_cache,
    _session_db_cache,
    _CACHE_TTL,
)


class TestFindCaseDirByIndex(unittest.TestCase):
    """测试 find_case_dir_by_index：根据执行索引查找用例目录（带缓存）"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())
        clear_caches()

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)
        clear_caches()

    def _create_task_results_jsonl(self, task_dir: Path, entries: list[dict]):
        """辅助方法：创建 task_results.jsonl 文件"""
        task_dir.mkdir(parents=True, exist_ok=True)
        jsonl_file = task_dir / "task_results.jsonl"
        with open(jsonl_file, "w", encoding="utf-8") as f:
            for entry in entries:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def test_cache_miss_then_hit(self):
        """首次调用应执行实际查找（缓存未命中），第二次调用应命中缓存"""
        task_dir = self.tmp_path / "task_001"
        case_dir = self.tmp_path / "task_001" / "000_case1"
        case_dir.mkdir(parents=True)

        self._create_task_results_jsonl(task_dir, [
            {"exec_index": 0, "report_dir": str(case_dir)},
        ])

        # 首次调用：缓存未命中，执行实际查找
        result1 = find_case_dir_by_index(str(task_dir), 0)
        self.assertEqual(result1, str(case_dir))

        # 验证缓存已写入
        cache_key = f"{task_dir}::0"
        self.assertIn(cache_key, _case_dir_cache)

        # 第二次调用：应命中缓存
        result2 = find_case_dir_by_index(str(task_dir), 0)
        self.assertEqual(result2, str(case_dir))

    def test_cache_returns_none_for_missing_index(self):
        """查找不存在的索引应返回 None，且结果应被缓存"""
        task_dir = self.tmp_path / "task_002"
        task_dir.mkdir(parents=True)

        result = find_case_dir_by_index(str(task_dir), 999)
        self.assertIsNone(result)

        # None 结果也应被缓存
        cache_key = f"{task_dir}::999"
        self.assertIn(cache_key, _case_dir_cache)
        cached_result, _ = _case_dir_cache[cache_key]
        self.assertIsNone(cached_result)

    def test_cache_ttl_expiration(self):
        """缓存条目超过 TTL 后应自动失效"""
        task_dir = self.tmp_path / "task_003"
        case_dir = self.tmp_path / "task_003" / "000_case1"
        case_dir.mkdir(parents=True)

        self._create_task_results_jsonl(task_dir, [
            {"exec_index": 0, "report_dir": str(case_dir)},
        ])

        # 首次调用，填充缓存
        result1 = find_case_dir_by_index(str(task_dir), 0)
        self.assertEqual(result1, str(case_dir))

        # 手动修改缓存时间戳，模拟 TTL 过期
        cache_key = f"{task_dir}::0"
        old_result, _ = _case_dir_cache[cache_key]
        _case_dir_cache[cache_key] = (old_result, time.monotonic() - _CACHE_TTL - 1)

        # 删除实际的 case_dir，如果缓存过期则应返回 None
        shutil.rmtree(case_dir)

        # 再次调用：缓存已过期，应重新查找
        # 由于 case_dir 已删除，jsonl 中的 report_dir 不存在
        # 但目录遍历可能通过前缀匹配找到其他目录
        result2 = find_case_dir_by_index(str(task_dir), 0)
        # 缓存应该被更新（时间戳应该比之前新）
        _, new_ts = _case_dir_cache[cache_key]
        self.assertGreater(new_ts, time.monotonic() - 5)  # 刚刚更新的

    def test_clear_caches(self):
        """clear_caches 应清空所有缓存"""
        task_dir = self.tmp_path / "task_004"
        case_dir = self.tmp_path / "task_004" / "000_case1"
        case_dir.mkdir(parents=True)

        self._create_task_results_jsonl(task_dir, [
            {"exec_index": 0, "report_dir": str(case_dir)},
        ])

        # 填充缓存
        find_case_dir_by_index(str(task_dir), 0)
        self.assertTrue(len(_case_dir_cache) > 0)

        # 清除缓存
        clear_caches()
        self.assertEqual(len(_case_dir_cache), 0)
        self.assertEqual(len(_session_db_cache), 0)

    def test_fallback_to_directory_prefix_match(self):
        """当 jsonl 不存在时，应通过目录前缀匹配查找"""
        task_dir = self.tmp_path / "task_005"
        case_dir = task_dir / "001_my_case"
        case_dir.mkdir(parents=True)

        result = find_case_dir_by_index(str(task_dir), 1)
        self.assertEqual(result, str(case_dir))

    def test_different_exec_index_separate_cache_entries(self):
        """不同的 exec_index 应有独立的缓存条目"""
        task_dir = self.tmp_path / "task_006"
        case_dir_0 = task_dir / "000_case_a"
        case_dir_1 = task_dir / "001_case_b"
        case_dir_0.mkdir(parents=True)
        case_dir_1.mkdir(parents=True)

        result0 = find_case_dir_by_index(str(task_dir), 0)
        result1 = find_case_dir_by_index(str(task_dir), 1)

        self.assertEqual(result0, str(case_dir_0))
        self.assertEqual(result1, str(case_dir_1))

        # 两个缓存条目应独立存在
        self.assertIn(f"{task_dir}::0", _case_dir_cache)
        self.assertIn(f"{task_dir}::1", _case_dir_cache)

    def test_concurrent_access_safety(self):
        """多线程并发访问不应导致异常或数据损坏"""
        task_dir = self.tmp_path / "task_007"
        case_dir = task_dir / "000_concurrent_case"
        case_dir.mkdir(parents=True)

        self._create_task_results_jsonl(task_dir, [
            {"exec_index": 0, "report_dir": str(case_dir)},
        ])

        results = []
        errors = []

        def worker():
            try:
                for _ in range(20):
                    r = find_case_dir_by_index(str(task_dir), 0)
                    results.append(r)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # 不应有任何异常
        self.assertEqual(len(errors), 0, f"并发访问产生异常: {errors}")
        # 所有结果应一致
        self.assertTrue(all(r == str(case_dir) for r in results))


class TestFindSessionDb(unittest.TestCase):
    """测试 find_session_db：查找调试会话数据库文件（带缓存）"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())
        clear_caches()

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)
        clear_caches()

    def test_find_db_file(self):
        """应能找到目录下的 debug_session.db 文件"""
        report_dir = self.tmp_path / "report"
        report_dir.mkdir()
        db_file = report_dir / "debug_session.db"
        db_file.write_text("fake db content")

        result = find_session_db(str(report_dir))
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "debug_session.db")

    def test_find_db_in_subdirectory(self):
        """应能通过 rglob 找到子目录中的 db 文件"""
        report_dir = self.tmp_path / "report"
        sub_dir = report_dir / "sub" / "deep"
        sub_dir.mkdir(parents=True)
        db_file = sub_dir / "debug_session.db"
        db_file.write_text("fake db content")

        result = find_session_db(str(report_dir))
        self.assertIsNotNone(result)
        self.assertEqual(result, db_file)

    def test_returns_none_for_missing_db(self):
        """目录中没有 db 文件时应返回 None"""
        report_dir = self.tmp_path / "empty_report"
        report_dir.mkdir()

        result = find_session_db(str(report_dir))
        self.assertIsNone(result)

    def test_returns_none_for_nonexistent_dir(self):
        """目录不存在时应返回 None"""
        result = find_session_db(str(self.tmp_path / "nonexistent"))
        self.assertIsNone(result)

    def test_cache_hit_on_second_call(self):
        """第二次调用应命中缓存"""
        report_dir = self.tmp_path / "report_cached"
        report_dir.mkdir()
        db_file = report_dir / "debug_session.db"
        db_file.write_text("fake db content")

        result1 = find_session_db(str(report_dir))
        self.assertIsNotNone(result1)

        # 验证缓存已写入
        self.assertIn(str(report_dir), _session_db_cache)

        # 删除实际文件，缓存应仍返回旧值
        db_file.unlink()
        result2 = find_session_db(str(report_dir))
        self.assertEqual(result2, result1)  # 缓存命中，返回旧路径

    def test_picks_most_recent_db_when_multiple(self):
        """多个 db 文件时应选择最新修改的"""
        report_dir = self.tmp_path / "report_multi"
        sub1 = report_dir / "sub1"
        sub2 = report_dir / "sub2"
        sub1.mkdir(parents=True)
        sub2.mkdir(parents=True)

        db1 = sub1 / "debug_session.db"
        db2 = sub2 / "debug_session.db"
        db1.write_text("old")
        # 确保 db2 的 mtime 比 db1 新
        time.sleep(0.05)
        db2.write_text("new")

        result = find_session_db(str(report_dir))
        self.assertIsNotNone(result)
        self.assertEqual(result, db2)

    def test_concurrent_access_safety(self):
        """多线程并发访问 find_session_db 不应导致异常"""
        report_dir = self.tmp_path / "report_concurrent"
        report_dir.mkdir()
        db_file = report_dir / "debug_session.db"
        db_file.write_text("fake db content")

        results = []
        errors = []

        def worker():
            try:
                for _ in range(20):
                    r = find_session_db(str(report_dir))
                    results.append(r)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(errors), 0, f"并发访问产生异常: {errors}")
        self.assertTrue(all(r is not None for r in results))


class TestCacheTTLConfiguration(unittest.TestCase):
    """测试缓存 TTL 配置"""

    def test_ttl_is_positive(self):
        """TTL 应为正数"""
        self.assertGreater(_CACHE_TTL, 0)

    def test_ttl_is_reasonable(self):
        """TTL 应在合理范围内（至少 30 秒，最多 600 秒）"""
        self.assertGreaterEqual(_CACHE_TTL, 30)
        self.assertLessEqual(_CACHE_TTL, 600)


if __name__ == "__main__":
    unittest.main()
