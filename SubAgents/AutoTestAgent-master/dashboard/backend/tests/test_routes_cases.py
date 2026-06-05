"""
用例路由集成测试

测试 /api/cases 相关端点的 HTTP 行为，包括查询、域名列表、应用列表、执行历史等。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from unittest.mock import patch
from _test_app_helper import create_test_client


class TestListCases(unittest.TestCase):
    """GET /api/cases — 查询用例列表"""

    def test_list_cases_empty(self):
        """无用例文件时应返回空列表"""
        client, _ = create_test_client(["cases"])
        with patch("routes.cases.RESOURCES_CASES_DIR") as mock_dir:
            mock_dir.glob.return_value = []
            resp = client.get("/api/cases")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.json(), list)

    def test_list_cases_with_domain_filter(self):
        """带域名过滤参数应正常返回"""
        client, _ = create_test_client(["cases"])
        resp = client.get("/api/cases?domain=AICoding")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.json(), list)


class TestListDomains(unittest.TestCase):
    """GET /api/cases/domains — 获取域名列表"""

    def test_returns_valid_domains(self):
        """应返回预定义的域名列表"""
        client, _ = create_test_client(["cases"])
        resp = client.get("/api/cases/domains")
        self.assertEqual(resp.status_code, 200)
        domains = resp.json()
        self.assertIsInstance(domains, list)
        self.assertIn("AICoding", domains)
        self.assertIn("SimpleTest", domains)


class TestListApps(unittest.TestCase):
    """GET /api/cases/apps — 获取应用列表"""

    def test_list_apps_no_files(self):
        """无用例文件时应返回空列表"""
        client, _ = create_test_client(["cases"])
        with patch("routes.cases.RESOURCES_CASES_DIR") as mock_dir:
            mock_dir.glob.return_value = []
            resp = client.get("/api/cases/apps")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])


class TestCasesExecutionHistory(unittest.TestCase):
    """GET /api/cases/history — 获取用例执行历史"""

    def test_history_empty(self):
        """无执行数据时应返回空字典"""
        client, _ = create_test_client(["cases"])
        resp = client.get("/api/cases/history")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {})


class TestGetAnnotation(unittest.TestCase):
    """GET /api/cases/{case_uuid}/annotation — 获取用例标注"""

    def test_get_annotation_nonexistent(self):
        """不存在的标注应返回空对象"""
        client, _ = create_test_client(["cases"])
        resp = client.get("/api/cases/some-uuid-123/annotation")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {})


class TestCreateCase(unittest.TestCase):
    """POST /api/cases — 创建用例"""

    def test_create_case_invalid_domain_returns_400(self):
        """无效域名应返回 400"""
        client, _ = create_test_client(["cases"])
        resp = client.post("/api/cases", json={
            "app_name": "测试App",
            "bundle_name": "com.test.app",
            "original_content": "测试内容",
            "test_steps": "1. 打开应用",
            "domain": "InvalidDomain",
        })
        self.assertEqual(resp.status_code, 400)


class TestBatchDeleteCases(unittest.TestCase):
    """DELETE /api/cases/batch — 批量删除用例"""

    def test_batch_delete_empty_items(self):
        """空列表应正常返回"""
        client, _ = create_test_client(["cases"])
        resp = client.request(
            "DELETE",
            "/api/cases/batch",
            json={"items": []},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["deleted"], [])


if __name__ == "__main__":
    unittest.main()
