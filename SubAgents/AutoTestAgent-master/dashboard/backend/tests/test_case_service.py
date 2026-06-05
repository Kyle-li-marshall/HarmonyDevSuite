"""
CaseService 单元测试

测试用例管理服务的核心方法：创建、查询、更新用例。
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

# 添加 dashboard/backend 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# 添加项目根目录到路径（用于导入 AutoTest）
from pathlib import Path
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from unittest.mock import patch
from pathlib import Path

from services.case_service import CaseService
from models.case_models import CaseRequest, UpdateCaseRequest


class TestCaseServiceCreateCase(unittest.TestCase):
    """测试 create_case 方法：创建测试用例并写入对应 domain 的 JSON 文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_create_case_success(self):
        """正常创建用例，应写入到对应 domain 文件"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()

        request = CaseRequest(
            app_name="测试App",
            bundle_name="com.test.app",
            original_content="打开应用",
            test_steps="1. 打开应用",
            domain="SimpleTest",
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.create_case(request)

        self.assertEqual(result["app_name"], "测试App")
        self.assertEqual(result["domain"], "SimpleTest")
        self.assertEqual(result["_source"], "simpletest")
        self.assertEqual(result["_index"], 0)
        self.assertIn("uuid", result)

        saved_file = cases_dir / "simpletest.json"
        self.assertTrue(saved_file.exists())
        with open(saved_file, "r", encoding="utf-8") as f:
            cases = json.load(f)
        self.assertEqual(len(cases), 1)

    def test_create_case_appends_to_existing_file(self):
        """向已有用例文件追加新用例"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()
        existing = [{"uuid": "old-uuid", "app_name": "旧App"}]
        with open(cases_dir / "simpletest.json", "w", encoding="utf-8") as f:
            json.dump(existing, f)

        request = CaseRequest(
            app_name="新App",
            bundle_name="com.new.app",
            original_content="新内容",
            test_steps="新步骤",
            domain="SimpleTest",
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.create_case(request)

        self.assertEqual(result["_index"], 1)
        with open(cases_dir / "simpletest.json", "r", encoding="utf-8") as f:
            cases = json.load(f)
        self.assertEqual(len(cases), 2)

    def test_create_case_invalid_domain_raises(self):
        """使用无效 domain 应抛出 ValueError"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()

        request = CaseRequest(
            app_name="App",
            bundle_name="com.app",
            original_content="内容",
            test_steps="步骤",
            domain="InvalidDomain",
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            with self.assertRaisesRegex(ValueError, "Invalid domain"):
                service.create_case(request)


class TestCaseServiceListCases(unittest.TestCase):
    """测试 list_cases 方法：查询用例列表，支持按 domain/app_name 过滤"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def _setup_cases(self, cases_dir: Path):
        """辅助方法：创建测试用例文件"""
        cases_dir.mkdir(parents=True, exist_ok=True)
        simpletest_cases = [
            {"uuid": "u1", "app_name": "App1", "domain": "SimpleTest", "test_steps": "step1"},
            {"uuid": "u2", "app_name": "App2", "domain": "SimpleTest", "test_steps": "step2"},
        ]
        with open(cases_dir / "simpletest.json", "w", encoding="utf-8") as f:
            json.dump(simpletest_cases, f)

        douyin_cases = [
            {"uuid": "u3", "app_name": "抖音", "domain": "抖音", "test_steps": "step3"},
        ]
        with open(cases_dir / "douyin.json", "w", encoding="utf-8") as f:
            json.dump(douyin_cases, f)

    def test_list_all_cases(self):
        """不传过滤参数时返回所有用例"""
        cases_dir = self.tmp_path / "cases"
        self._setup_cases(cases_dir)

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.list_cases()

        self.assertEqual(len(result), 3)

    def test_list_cases_filter_by_domain(self):
        """按 domain 过滤用例"""
        cases_dir = self.tmp_path / "cases"
        self._setup_cases(cases_dir)

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.list_cases(domain="SimpleTest")

        self.assertEqual(len(result), 2)
        self.assertTrue(all(c["domain"] == "SimpleTest" for c in result))

    def test_list_cases_filter_by_app_name(self):
        """按 app_name 过滤用例"""
        cases_dir = self.tmp_path / "cases"
        self._setup_cases(cases_dir)

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.list_cases(app_name="抖音")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["app_name"], "抖音")

    def test_list_cases_empty_dir(self):
        """空目录应返回空列表"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir):
            service = CaseService()
            result = service.list_cases()

        self.assertEqual(result, [])


class TestCaseServiceUpdateCase(unittest.TestCase):
    """测试 update_case 方法：更新指定用例并同步到计划文件"""

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def test_update_case_success(self):
        """正常更新用例，字段应被替换"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()
        plans_dir = self.tmp_path / "plans"
        plans_dir.mkdir()

        original = [
            {"uuid": "u1", "app_name": "旧App", "bundle_name": "com.old", "original_content": "旧", "test_steps": "旧步骤", "domain": "SimpleTest"},
        ]
        with open(cases_dir / "simpletest.json", "w", encoding="utf-8") as f:
            json.dump(original, f)

        request = UpdateCaseRequest(
            app_name="新App",
            bundle_name="com.new",
            original_content="新内容",
            test_steps="新步骤",
            domain="SimpleTest",
            _source="simpletest",
            _index=0,
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir), \
             patch("services.case_service.RESOURCES_PLANS_DIR", plans_dir):
            service = CaseService()
            result = service.update_case(request)

        self.assertEqual(result["app_name"], "新App")
        self.assertEqual(result["uuid"], "u1")

    def test_update_case_file_not_found(self):
        """更新不存在的文件应抛出 ValueError"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()
        plans_dir = self.tmp_path / "plans"
        plans_dir.mkdir()

        request = UpdateCaseRequest(
            app_name="App",
            bundle_name="com.app",
            original_content="内容",
            test_steps="步骤",
            domain="SimpleTest",
            _source="nonexistent",
            _index=0,
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir), \
             patch("services.case_service.RESOURCES_PLANS_DIR", plans_dir):
            service = CaseService()
            with self.assertRaisesRegex(ValueError, "Case file not found"):
                service.update_case(request)

    def test_update_case_index_out_of_range(self):
        """索引超出范围应抛出 ValueError"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()
        plans_dir = self.tmp_path / "plans"
        plans_dir.mkdir()

        with open(cases_dir / "simpletest.json", "w", encoding="utf-8") as f:
            json.dump([{"uuid": "u1", "app_name": "App"}], f)

        request = UpdateCaseRequest(
            app_name="App",
            bundle_name="com.app",
            original_content="内容",
            test_steps="步骤",
            domain="SimpleTest",
            _source="simpletest",
            _index=99,
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir), \
             patch("services.case_service.RESOURCES_PLANS_DIR", plans_dir):
            service = CaseService()
            with self.assertRaisesRegex(ValueError, "Case not found"):
                service.update_case(request)

    def test_update_case_invalid_source_name(self):
        """非法 source 名称（路径穿越）应被拒绝"""
        cases_dir = self.tmp_path / "cases"
        cases_dir.mkdir()
        plans_dir = self.tmp_path / "plans"
        plans_dir.mkdir()

        request = UpdateCaseRequest(
            app_name="App",
            bundle_name="com.app",
            original_content="内容",
            test_steps="步骤",
            domain="SimpleTest",
            _source="../etc/passwd",
            _index=0,
        )

        with patch("services.case_service.RESOURCES_CASES_DIR", cases_dir), \
             patch("services.case_service.RESOURCES_PLANS_DIR", plans_dir):
            service = CaseService()
            with self.assertRaisesRegex(ValueError, "Invalid source"):
                service.update_case(request)


if __name__ == "__main__":
    unittest.main()
