"""
PromptService 单元测试

测试提示词管理服务的 CRUD 操作、默认管理、边界情况。
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pathlib import Path
from services.prompt_service import PromptService
from models.prompt_models import CreatePromptRequest, UpdatePromptRequest


class PromptServiceTestBase(unittest.TestCase):

    def setUp(self):
        self.tmp_path = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp_path, ignore_errors=True)

    def _make_service(self) -> PromptService:
        service = PromptService.__new__(PromptService)
        service.prompts_dir = self.tmp_path
        service.prompts_dir.mkdir(parents=True, exist_ok=True)
        return service


class TestPromptServiceInit(PromptServiceTestBase):

    def test_directory_created(self):
        service = self._make_service()
        self.assertTrue(self.tmp_path.exists())

    def test_empty_directory(self):
        service = self._make_service()
        self.assertEqual(service.list(), [])


class TestPromptServiceList(PromptServiceTestBase):

    def test_list_empty(self):
        service = self._make_service()
        self.assertEqual(service.list(), [])

    def test_list_all(self):
        service = self._make_service()
        service.create(CreatePromptRequest(name="a", category="case", content="c1"))
        service.create(CreatePromptRequest(name="b", category="task", content="c2"))
        self.assertEqual(len(service.list()), 2)

    def test_list_filter_by_category(self):
        service = self._make_service()
        service.create(CreatePromptRequest(name="a", category="case", content="c1"))
        service.create(CreatePromptRequest(name="b", category="task", content="c2"))
        service.create(CreatePromptRequest(name="c", category="case", content="c3"))
        result = service.list(category="case")
        self.assertEqual(len(result), 2)
        self.assertTrue(all(p.category == "case" for p in result))


class TestPromptServiceCreate(PromptServiceTestBase):

    def test_create_success(self):
        service = self._make_service()
        request = CreatePromptRequest(name="测试", category="case", content="内容")
        result = service.create(request)
        self.assertEqual(result.name, "测试")
        self.assertEqual(result.category, "case")
        self.assertTrue(len(result.id) > 0)

    def test_create_as_default(self):
        service = self._make_service()
        request = CreatePromptRequest(name="默认", category="task", content="内容", is_default=True)
        result = service.create(request)
        self.assertTrue(result.is_default)

    def test_create_clears_existing_default(self):
        service = self._make_service()
        old = service.create(CreatePromptRequest(name="旧默认", category="case", content="旧", is_default=True))
        new = service.create(CreatePromptRequest(name="新默认", category="case", content="新", is_default=True))
        old_check = service.get(old.id)
        self.assertFalse(old_check.is_default)
        self.assertTrue(new.is_default)


class TestPromptServiceUpdate(PromptServiceTestBase):

    def test_update_name(self):
        service = self._make_service()
        created = service.create(CreatePromptRequest(name="旧名", category="case", content="内容"))
        result = service.update(created.id, UpdatePromptRequest(name="新名"))
        self.assertEqual(result.name, "新名")

    def test_update_content(self):
        service = self._make_service()
        created = service.create(CreatePromptRequest(name="名", category="case", content="旧"))
        result = service.update(created.id, UpdatePromptRequest(content="新"))
        self.assertEqual(result.content, "新")

    def test_update_nonexistent(self):
        service = self._make_service()
        result = service.update("bad-id", UpdatePromptRequest(name="x"))
        self.assertIsNone(result)


class TestPromptServiceDelete(PromptServiceTestBase):

    def test_delete_existing(self):
        service = self._make_service()
        created = service.create(CreatePromptRequest(name="test", category="case", content="c"))
        self.assertTrue(service.delete(created.id))
        self.assertIsNone(service.get(created.id))

    def test_delete_nonexistent(self):
        service = self._make_service()
        self.assertFalse(service.delete("bad-id"))


class TestPromptServiceSetDefault(PromptServiceTestBase):

    def test_set_default_success(self):
        service = self._make_service()
        created = service.create(CreatePromptRequest(name="test", category="case", content="c"))
        result = service.set_default(created.id)
        self.assertTrue(result.is_default)

    def test_set_default_clears_previous(self):
        service = self._make_service()
        p1 = service.create(CreatePromptRequest(name="p1", category="case", content="c1", is_default=True))
        p2 = service.create(CreatePromptRequest(name="p2", category="case", content="c2"))
        service.set_default(p2.id)
        self.assertFalse(service.get(p1.id).is_default)
        self.assertTrue(service.get(p2.id).is_default)

    def test_set_default_nonexistent(self):
        service = self._make_service()
        result = service.set_default("bad-id")
        self.assertIsNone(result)


class TestPromptServiceGetDefaultContent(PromptServiceTestBase):

    def test_get_default_content_exists(self):
        service = self._make_service()
        service.create(CreatePromptRequest(name="默认", category="case", content="默认内容", is_default=True))
        self.assertEqual(service.get_default_content("case"), "默认内容")

    def test_get_default_content_not_exists(self):
        service = self._make_service()
        service.create(CreatePromptRequest(name="非默认", category="case", content="内容"))
        self.assertIsNone(service.get_default_content("case"))

    def test_get_default_content_empty(self):
        service = self._make_service()
        self.assertIsNone(service.get_default_content("case"))


class TestPromptServiceEdgeCases(PromptServiceTestBase):

    def test_corrupted_markdown_file(self):
        # 创建一个无效的 markdown 文件
        bad_file = self.tmp_path / "bad-id.md"
        bad_file.write_text("not valid markdown", encoding="utf-8")
        service = self._make_service()
        prompts = service.list()
        # 应该能解析，但字段可能为空
        self.assertEqual(len(prompts), 1)

    def test_empty_directory(self):
        service = self._make_service()
        self.assertEqual(service.list(), [])


if __name__ == "__main__":
    unittest.main()
