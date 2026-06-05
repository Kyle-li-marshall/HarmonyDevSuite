"""
提示词路由集成测试

测试 /api/analysis-prompts 端点的 CRUD 行为。
"""

import os
import sys
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from pathlib import Path
from _test_app_helper import create_test_client


class PromptRouteTestBase(unittest.TestCase):

    def setUp(self):
        self._tmp_dir = Path(tempfile.mkdtemp())
        self.client, stores = create_test_client(["prompts"])
        self._service = stores["prompt_service"]
        self._service.prompts_dir = self._tmp_dir
        self._service.prompts_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self._tmp_dir, ignore_errors=True)


class TestListPrompts(PromptRouteTestBase):

    def test_list_empty(self):
        resp = self.client.get("/api/analysis-prompts")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])

    def test_list_with_filter(self):
        self.client.post("/api/analysis-prompts", json={"name": "a", "category": "case", "content": "c"})
        self.client.post("/api/analysis-prompts", json={"name": "b", "category": "task", "content": "t"})
        resp = self.client.get("/api/analysis-prompts?category=case")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()), 1)


class TestCreatePrompt(PromptRouteTestBase):

    def test_create_success(self):
        resp = self.client.post("/api/analysis-prompts", json={
            "name": "测试", "category": "case", "content": "内容"
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["name"], "测试")
        self.assertIn("id", data)

    def test_create_invalid_category(self):
        resp = self.client.post("/api/analysis-prompts", json={
            "name": "测试", "category": "invalid", "content": "内容"
        })
        self.assertEqual(resp.status_code, 422)

    def test_create_empty_name(self):
        resp = self.client.post("/api/analysis-prompts", json={
            "name": "", "category": "case", "content": "内容"
        })
        self.assertEqual(resp.status_code, 422)


class TestGetPrompt(PromptRouteTestBase):

    def test_get_success(self):
        create_resp = self.client.post("/api/analysis-prompts", json={
            "name": "测试", "category": "case", "content": "内容"
        })
        prompt_id = create_resp.json()["id"]
        resp = self.client.get(f"/api/analysis-prompts/{prompt_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["name"], "测试")

    def test_get_not_found(self):
        resp = self.client.get("/api/analysis-prompts/nonexistent-id")
        self.assertEqual(resp.status_code, 404)


class TestUpdatePrompt(PromptRouteTestBase):

    def test_update_success(self):
        create_resp = self.client.post("/api/analysis-prompts", json={
            "name": "旧名", "category": "case", "content": "内容"
        })
        prompt_id = create_resp.json()["id"]
        resp = self.client.put(f"/api/analysis-prompts/{prompt_id}", json={"name": "新名"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["name"], "新名")

    def test_update_not_found(self):
        resp = self.client.put("/api/analysis-prompts/bad-id", json={"name": "x"})
        self.assertEqual(resp.status_code, 404)


class TestDeletePrompt(PromptRouteTestBase):

    def test_delete_success(self):
        create_resp = self.client.post("/api/analysis-prompts", json={
            "name": "测试", "category": "case", "content": "内容"
        })
        prompt_id = create_resp.json()["id"]
        resp = self.client.delete(f"/api/analysis-prompts/{prompt_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["deleted"])

    def test_delete_not_found(self):
        resp = self.client.delete("/api/analysis-prompts/bad-id")
        self.assertEqual(resp.status_code, 404)


class TestSetDefault(PromptRouteTestBase):

    def test_set_default_success(self):
        create_resp = self.client.post("/api/analysis-prompts", json={
            "name": "测试", "category": "case", "content": "内容"
        })
        prompt_id = create_resp.json()["id"]
        resp = self.client.put(f"/api/analysis-prompts/{prompt_id}/set-default")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["is_default"])

    def test_set_default_not_found(self):
        resp = self.client.put("/api/analysis-prompts/bad-id/set-default")
        self.assertEqual(resp.status_code, 404)


class TestGetDefaultContent(PromptRouteTestBase):

    def test_get_default_not_found(self):
        resp = self.client.get("/api/analysis-prompts/default/case")
        self.assertEqual(resp.status_code, 404)

    def test_get_default_success(self):
        self.client.post("/api/analysis-prompts", json={
            "name": "默认", "category": "case", "content": "默认内容", "is_default": True
        })
        resp = self.client.get("/api/analysis-prompts/default/case")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["content"], "默认内容")


if __name__ == "__main__":
    unittest.main()
