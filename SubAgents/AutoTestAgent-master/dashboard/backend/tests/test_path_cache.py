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

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from utils.path_cache import (
    find_case_dir_by_index,
    clear_caches,
    _case_dir_cache,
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
