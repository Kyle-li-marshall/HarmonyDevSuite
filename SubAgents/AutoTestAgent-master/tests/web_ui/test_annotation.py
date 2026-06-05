"""
用例标注功能测试

测试 save_annotation 函数和 PUT /api/cases/{uuid}/annotation API
"""
import asyncio
import json
import sys
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))


class TestSaveAnnotation:
    """save_annotation 函数测试"""

    @pytest.fixture
    def temp_annotations_file(self):
        """创建临时标注文件并 mock constants"""
        temp_dir = tempfile.mkdtemp()
        annotations_file = Path(temp_dir) / "case_annotations.json"

        with patch('constants.ANNOTATIONS_FILE', annotations_file):
            yield annotations_file

        shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_save_annotation_returns_dict(self, temp_annotations_file):
        """测试 save_annotation 返回 dict 而非 coroutine"""
        from utils.report_utils import save_annotation

        annotation = {
            "human_result": "PASS",
            "accuracy": "accurate",
            "note": "测试通过"
        }

        result = await save_annotation("test-uuid-123", annotation)

        assert isinstance(result, dict), "返回值应该是 dict，不是 coroutine"
        assert "annotated_at" in result, "返回值应包含 annotated_at 字段"
        assert result["human_result"] == "PASS"
        assert result["accuracy"] == "accurate"
        assert result["note"] == "测试通过"

    @pytest.mark.asyncio
    async def test_save_annotation_persists_data(self, temp_annotations_file):
        """测试 save_annotation 正确持久化数据"""
        from utils.report_utils import save_annotation, load_annotations

        annotation = {
            "human_result": "FAIL",
            "accuracy": "inaccurate",
            "note": "自动化结果不准确"
        }

        await save_annotation("test-uuid-456", annotation)

        loaded = load_annotations()
        assert "test-uuid-456" in loaded
        assert loaded["test-uuid-456"]["human_result"] == "FAIL"
        assert loaded["test-uuid-456"]["accuracy"] == "inaccurate"
        assert "annotated_at" in loaded["test-uuid-456"]

    @pytest.mark.asyncio
    async def test_save_annotation_empty_note(self, temp_annotations_file):
        """测试 save_annotation 处理空备注"""
        from utils.report_utils import save_annotation

        annotation = {
            "human_result": "PASS",
            "accuracy": "accurate",
            "note": ""
        }

        result = await save_annotation("test-uuid-empty", annotation)

        assert isinstance(result, dict)
        assert result["note"] == ""

    @pytest.mark.asyncio
    async def test_save_annotation_updates_existing(self, temp_annotations_file):
        """测试 save_annotation 更新已有标注"""
        from utils.report_utils import save_annotation, load_annotations

        annotation1 = {
            "human_result": "PASS",
            "accuracy": "unconfirmed",
            "note": "初始标注"
        }
        await save_annotation("test-uuid-update", annotation1)

        annotation2 = {
            "human_result": "FAIL",
            "accuracy": "inaccurate",
            "note": "更新后的标注"
        }
        await save_annotation("test-uuid-update", annotation2)

        loaded = load_annotations()
        assert loaded["test-uuid-update"]["human_result"] == "FAIL"
        assert loaded["test-uuid-update"]["note"] == "更新后的标注"

    @pytest.mark.asyncio
    async def test_save_annotation_concurrent_saves(self, temp_annotations_file):
        """测试并发保存不会导致数据丢失"""
        from utils.report_utils import save_annotation, load_annotations

        async def save_task(uuid: str, note: str):
            annotation = {
                "human_result": "PASS",
                "accuracy": "accurate",
                "note": note
            }
            return await save_annotation(uuid, annotation)

        tasks = [
            save_task(f"uuid-{i}", f"备注 {i}")
            for i in range(10)
        ]
        results = await asyncio.gather(*tasks)

        assert len(results) == 10
        for result in results:
            assert isinstance(result, dict)
            assert "annotated_at" in result

        loaded = load_annotations()
        assert len(loaded) == 10

    @pytest.mark.asyncio
    async def test_save_annotation_is_async_function(self, temp_annotations_file):
        """测试 save_annotation 是 async 函数"""
        import inspect
        from utils.report_utils import save_annotation

        assert inspect.iscoroutinefunction(save_annotation), \
            "save_annotation 应该是 async 函数"


class TestAnnotationAPI:
    """标注 API 测试"""

    @pytest.fixture
    def temp_dir(self):
        """创建临时目录并 mock constants"""
        temp_dir = tempfile.mkdtemp()
        cases_dir = Path(temp_dir) / "resources" / "cases"
        cases_dir.mkdir(parents=True, exist_ok=True)
        annotations_file = cases_dir / "case_annotations.json"

        with patch('constants.ANNOTATIONS_FILE', annotations_file):
            with patch('constants.RESOURCES_CASES_DIR', cases_dir):
                yield temp_dir, annotations_file

        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_put_annotation_returns_dict(self, temp_dir):
        """测试 PUT /api/cases/{uuid}/annotation 返回 dict"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        response = client.put(
            "/api/cases/test-uuid-api/annotation",
            json={
                "human_result": "PASS",
                "accuracy": "accurate",
                "note": "API 测试"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict), "API 应返回 dict，不是字符串"
        assert "annotated_at" in data, "API 返回应包含 annotated_at"
        assert data["human_result"] == "PASS"

    def test_put_annotation_with_empty_note(self, temp_dir):
        """测试 PUT /api/cases/{uuid}/annotation 处理空备注"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        response = client.put(
            "/api/cases/test-uuid-empty-note/annotation",
            json={
                "human_result": "FAIL",
                "accuracy": "inaccurate",
                "note": ""
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert data["note"] == ""

    def test_get_annotation_after_save(self, temp_dir):
        """测试保存后能正确获取标注"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        client.put(
            "/api/cases/test-uuid-get/annotation",
            json={
                "human_result": "PASS",
                "accuracy": "accurate",
                "note": "获取测试"
            }
        )

        response = client.get("/api/cases/test-uuid-get/annotation")
        assert response.status_code == 200
        data = response.json()
        assert data["human_result"] == "PASS"
        assert data["note"] == "获取测试"

    def test_get_annotation_not_found(self, temp_dir):
        """测试获取不存在的标注返回空对象"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        response = client.get("/api/cases/non-existent-uuid/annotation")
        assert response.status_code == 200
        assert response.json() == {}

    def test_put_annotation_invalid_human_result(self, temp_dir):
        """测试 PUT 无效 human_result 返回 422"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        response = client.put(
            "/api/cases/test-uuid-invalid/annotation",
            json={
                "human_result": "INVALID",
                "accuracy": "accurate",
                "note": "无效结果"
            }
        )

        assert response.status_code == 422

    def test_put_annotation_missing_required_field(self, temp_dir):
        """测试 PUT 缺少必填字段返回 422"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        response = client.put(
            "/api/cases/test-uuid-missing/annotation",
            json={
                "accuracy": "accurate",
                "note": "缺少 human_result"
            }
        )

        assert response.status_code == 422


class TestAnnotationIntegration:
    """标注功能集成测试"""

    @pytest.fixture
    def temp_dir(self):
        """创建临时目录并 mock constants"""
        temp_dir = tempfile.mkdtemp()
        cases_dir = Path(temp_dir) / "resources" / "cases"
        cases_dir.mkdir(parents=True, exist_ok=True)
        annotations_file = cases_dir / "case_annotations.json"

        with patch('constants.ANNOTATIONS_FILE', annotations_file):
            with patch('constants.RESOURCES_CASES_DIR', cases_dir):
                yield temp_dir, annotations_file

        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_annotation_flow_save_and_retrieve(self, temp_dir):
        """测试完整的标注流程：保存 -> 获取 -> 更新 -> 获取"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)
        uuid = "integration-test-uuid"

        save_resp = client.put(
            f"/api/cases/{uuid}/annotation",
            json={
                "human_result": "PASS",
                "accuracy": "unconfirmed",
                "note": "初始标注"
            }
        )
        assert save_resp.status_code == 200
        assert "annotated_at" in save_resp.json()

        get_resp = client.get(f"/api/cases/{uuid}/annotation")
        assert get_resp.status_code == 200
        assert get_resp.json()["note"] == "初始标注"

        update_resp = client.put(
            f"/api/cases/{uuid}/annotation",
            json={
                "human_result": "FAIL",
                "accuracy": "inaccurate",
                "note": "更新后的标注"
            }
        )
        assert update_resp.status_code == 200

        get_resp2 = client.get(f"/api/cases/{uuid}/annotation")
        assert get_resp2.status_code == 200
        assert get_resp2.json()["human_result"] == "FAIL"
        assert get_resp2.json()["note"] == "更新后的标注"

    def test_multiple_annotations_isolated(self, temp_dir):
        """测试多个用例的标注相互隔离"""
        from fastapi.testclient import TestClient
        from main import app

        _, annotations_file = temp_dir
        client = TestClient(app)

        for i in range(5):
            client.put(
                f"/api/cases/uuid-{i}/annotation",
                json={
                    "human_result": "PASS" if i % 2 == 0 else "FAIL",
                    "accuracy": "accurate",
                    "note": f"用例 {i} 的标注"
                }
            )

        for i in range(5):
            resp = client.get(f"/api/cases/uuid-{i}/annotation")
            assert resp.status_code == 200
            data = resp.json()
            expected_result = "PASS" if i % 2 == 0 else "FAIL"
            assert data["human_result"] == expected_result
            assert data["note"] == f"用例 {i} 的标注"
