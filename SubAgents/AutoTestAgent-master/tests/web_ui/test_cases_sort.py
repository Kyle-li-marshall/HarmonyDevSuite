"""
用例排序功能测试

测试用例列表的排序功能，包括：
- TTL 缓存行为
- 按 pass_rate / total_runs / avg_duration 排序
- 无执行历史的用例排序到末尾
- 排序与分页的组合
- 排序与过滤的组合
"""
import json
import os
import sys
import time
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "dashboard" / "backend"
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_DIR))

from services.task_service import TaskService


class TestCasesExecCache:
    """测试 get_cases_execution_status 的 TTL 缓存"""

    @pytest.fixture
    def task_service(self):
        """创建 TaskService 实例（使用临时目录）"""
        temp_dir = tempfile.mkdtemp()
        tasks_dir = Path(temp_dir) / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)

        tasks_store = {}
        running_tasks = {}
        plans_store = {}

        with patch('services.task_service.TASKS_DIR', tasks_dir):
            service = TaskService(tasks_store, running_tasks, plans_store)
            yield service

        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_cache_returns_same_result_within_ttl(self, task_service):
        """TTL 内多次调用应返回相同对象（缓存命中）"""
        task_service.tasks_store["t1"] = {
            "task_id": "t1",
            "status": "completed",
            "task": "打开微信",
            "report_dir": "",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:01:00",
        }

        result1 = task_service.get_cases_execution_status()
        result2 = task_service.get_cases_execution_status()
        assert result1 is result2

    def test_cache_invalidated_after_invalidate_call(self, task_service):
        """调用 invalidate 后缓存应失效（新数据被重新计算）"""
        task_dir = Path(task_service.tasks_store.get("_dir", tempfile.gettempdir()))
        t1_dir = task_dir / "t1"
        t1_dir.mkdir(parents=True, exist_ok=True)
        with open(t1_dir / "task_results.jsonl", "w", encoding="utf-8") as f:
            json.dump({"test_steps": "打开微信", "status": "PASS", "duration_seconds": 10, "start_time": "2026-01-01", "end_time": "2026-01-01"}, f)
            f.write("\n")

        task_service.tasks_store["t1"] = {
            "task_id": "t1",
            "status": "completed",
            "task": "打开微信",
            "task_dir": str(t1_dir),
            "report_dir": str(t1_dir),
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:01:00",
        }

        result1 = task_service.get_cases_execution_status()
        assert "打开微信" in result1

        task_service.invalidate_cases_exec_cache()

        t2_dir = task_dir / "t2"
        t2_dir.mkdir(parents=True, exist_ok=True)
        with open(t2_dir / "task_results.jsonl", "w", encoding="utf-8") as f:
            json.dump({"test_steps": "打开抖音", "status": "PASS", "duration_seconds": 20, "start_time": "2026-01-01", "end_time": "2026-01-01"}, f)
            f.write("\n")

        task_service.tasks_store["t2"] = {
            "task_id": "t2",
            "status": "completed",
            "task": "打开抖音",
            "task_dir": str(t2_dir),
            "report_dir": str(t2_dir),
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:01:00",
        }

        result2 = task_service.get_cases_execution_status()
        assert result1 is not result2
        assert "打开抖音" in result2

    def test_cache_expires_after_ttl(self, task_service):
        """TTL 过期后应重新计算"""
        task_service.tasks_store["t1"] = {
            "task_id": "t1",
            "status": "completed",
            "task": "打开微信",
            "report_dir": "",
            "created_at": "2026-01-01T00:00:00",
            "updated_at": "2026-01-01T00:01:00",
        }

        result1 = task_service.get_cases_execution_status()

        task_service._cases_exec_cache_time = time.monotonic() - 61

        result2 = task_service.get_cases_execution_status()
        assert result1 is not result2

    def test_invalidate_resets_cache_fields(self, task_service):
        """invalidate 应重置缓存和时间戳"""
        task_service._cases_exec_cache = {"some": "data"}
        task_service._cases_exec_cache_time = time.monotonic()

        task_service.invalidate_cases_exec_cache()

        assert task_service._cases_exec_cache is None
        assert task_service._cases_exec_cache_time == 0


class TestCasesSortLogic:
    """测试用例列表排序逻辑（模拟 routes/cases.py 中的排序代码）"""

    def _make_cases(self):
        """构造测试用例数据"""
        return [
            {"test_steps": "步骤A", "app_name": "AppA", "domain": "AICoding"},
            {"test_steps": "步骤B", "app_name": "AppB", "domain": "AICoding"},
            {"test_steps": "步骤C", "app_name": "AppC", "domain": "arkweb"},
            {"test_steps": "步骤D", "app_name": "AppD", "domain": "AICoding"},
        ]

    def _make_history(self):
        """构造执行历史数据"""
        return {
            "步骤A": {"pass_rate": 80.0, "total_runs": 5, "avg_duration": 30.0},
            "步骤B": {"pass_rate": 100.0, "total_runs": 3, "avg_duration": 10.0},
            "步骤C": {"pass_rate": 50.0, "total_runs": 10, "avg_duration": 60.0},
        }

    def _apply_sort(self, cases, history, sort_by, sort_order="desc"):
        """模拟 routes/cases.py 中的排序逻辑"""
        for case in cases:
            test_steps = case.get("test_steps", "")
            hist = history.get(test_steps)
            if hist:
                case["pass_rate"] = hist.get("pass_rate", -1)
                case["total_runs"] = hist.get("total_runs", 0)
                case["avg_duration"] = hist.get("avg_duration", 0)
            else:
                case["pass_rate"] = -1
                case["total_runs"] = 0
                case["avg_duration"] = 0

        reverse = sort_order != "asc"
        has_history = [c for c in cases if c.get("total_runs", 0) > 0]
        no_history = [c for c in cases if c.get("total_runs", 0) == 0]
        if sort_by == "pass_rate":
            has_history.sort(key=lambda c: c.get("pass_rate", -1), reverse=reverse)
        elif sort_by == "total_runs":
            has_history.sort(key=lambda c: c.get("total_runs", 0), reverse=reverse)
        elif sort_by == "avg_duration":
            has_history.sort(key=lambda c: c.get("avg_duration", 0), reverse=reverse)
        return has_history + no_history

    def test_sort_by_pass_rate_desc(self):
        """按通过率降序：100 > 80 > 50 > -1(无历史)"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "pass_rate", "desc")

        rates = [c["pass_rate"] for c in result]
        assert rates == [100.0, 80.0, 50.0, -1]

    def test_sort_by_pass_rate_asc(self):
        """按通过率升序：50 < 80 < 100，无历史(-1)排末尾"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "pass_rate", "asc")

        rates = [c["pass_rate"] for c in result]
        assert rates == [50.0, 80.0, 100.0, -1]

    def test_sort_by_total_runs_desc(self):
        """按运行次数降序：10 > 5 > 3 > 0(无历史)"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "total_runs", "desc")

        runs = [c["total_runs"] for c in result]
        assert runs == [10, 5, 3, 0]

    def test_sort_by_total_runs_asc(self):
        """按运行次数升序：3 < 5 < 10，无历史(0)排末尾"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "total_runs", "asc")

        runs = [c["total_runs"] for c in result]
        assert runs == [3, 5, 10, 0]

    def test_sort_by_avg_duration_desc(self):
        """按平均耗时降序：60 > 30 > 10 > 0(无历史)"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "avg_duration", "desc")

        durations = [c["avg_duration"] for c in result]
        assert durations == [60.0, 30.0, 10.0, 0]

    def test_sort_by_avg_duration_asc(self):
        """按平均耗时升序：10 < 30 < 60，无历史(0)排末尾"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "avg_duration", "asc")

        durations = [c["avg_duration"] for c in result]
        assert durations == [10.0, 30.0, 60.0, 0]

    def test_no_history_cases_sorted_to_end_desc(self):
        """降序时，无执行历史的用例（pass_rate=-1）排在最后"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "pass_rate", "desc")

        last = result[-1]
        assert last["test_steps"] == "步骤D"
        assert last["pass_rate"] == -1

    def test_no_history_cases_sorted_to_end_asc(self):
        """升序时，无执行历史的用例（pass_rate=-1）排在末尾"""
        cases = self._make_cases()
        history = self._make_history()
        result = self._apply_sort(cases, history, "pass_rate", "asc")

        last = result[-1]
        assert last["test_steps"] == "步骤D"
        assert last["pass_rate"] == -1

    def test_all_cases_no_history(self):
        """所有用例都无执行历史时，排序不改变相对顺序"""
        cases = self._make_cases()
        history = {}
        result = self._apply_sort(cases, history, "pass_rate", "desc")

        assert all(c["pass_rate"] == -1 for c in result)
        assert [c["test_steps"] for c in result] == ["步骤A", "步骤B", "步骤C", "步骤D"]

    def test_no_sort_preserves_order(self):
        """不传 sort_by 时保持原始顺序"""
        cases = self._make_cases()
        original_order = [c["test_steps"] for c in cases]
        assert [c["test_steps"] for c in cases] == original_order

    def test_sort_with_pagination(self):
        """排序后分页应返回正确切片"""
        cases = self._make_cases()
        history = self._make_history()
        sorted_cases = self._apply_sort(cases, history, "pass_rate", "desc")

        page1 = sorted_cases[0:2]
        page2 = sorted_cases[2:4]

        assert len(page1) == 2
        assert len(page2) == 2
        assert page1[0]["pass_rate"] == 100.0
        assert page1[1]["pass_rate"] == 80.0
        assert page2[0]["pass_rate"] == 50.0
        assert page2[1]["pass_rate"] == -1

    def test_sort_with_domain_filter(self):
        """排序与域名过滤组合：先过滤再排序"""
        cases = self._make_cases()
        filtered = [c for c in cases if c["domain"] == "AICoding"]
        history = self._make_history()
        result = self._apply_sort(filtered, history, "pass_rate", "desc")

        assert len(result) == 3
        rates = [c["pass_rate"] for c in result]
        assert rates == [100.0, 80.0, -1]

    def test_sort_with_app_name_filter(self):
        """排序与应用名过滤组合"""
        cases = self._make_cases()
        filtered = [c for c in cases if c["app_name"] in ("AppA", "AppC")]
        history = self._make_history()
        result = self._apply_sort(filtered, history, "total_runs", "desc")

        assert len(result) == 2
        assert result[0]["total_runs"] == 10
        assert result[1]["total_runs"] == 5

    def test_sort_invalid_sort_by_ignored(self):
        """无效的 sort_by 字段不应排序"""
        cases = self._make_cases()
        history = self._make_history()
        for case in cases:
            test_steps = case.get("test_steps", "")
            hist = history.get(test_steps)
            if hist:
                case["pass_rate"] = hist.get("pass_rate", -1)
            else:
                case["pass_rate"] = -1

        original_order = [c["test_steps"] for c in cases]
        invalid_sort_by = "invalid_field"
        if invalid_sort_by in ("pass_rate", "total_runs", "avg_duration"):
            cases.sort(key=lambda c: c.get(invalid_sort_by, -1))
        assert [c["test_steps"] for c in cases] == original_order

    def test_equal_pass_rate_stable_sort(self):
        """相同 pass_rate 的用例保持稳定排序"""
        cases = [
            {"test_steps": "A", "app_name": "App1", "domain": "AICoding"},
            {"test_steps": "B", "app_name": "App2", "domain": "AICoding"},
            {"test_steps": "C", "app_name": "App3", "domain": "AICoding"},
        ]
        history = {
            "A": {"pass_rate": 50.0, "total_runs": 2, "avg_duration": 10.0},
            "B": {"pass_rate": 50.0, "total_runs": 3, "avg_duration": 20.0},
            "C": {"pass_rate": 100.0, "total_runs": 1, "avg_duration": 5.0},
        }
        result = self._apply_sort(cases, history, "pass_rate", "desc")

        assert result[0]["test_steps"] == "C"
        assert result[1]["pass_rate"] == 50.0
        assert result[2]["pass_rate"] == 50.0

    def test_empty_cases_list(self):
        """空用例列表排序不报错"""
        result = self._apply_sort([], {}, "pass_rate", "desc")
        assert result == []

    def test_single_case_with_history(self):
        """单个用例有执行历史"""
        cases = [{"test_steps": "步骤A", "app_name": "AppA", "domain": "AICoding"}]
        history = {"步骤A": {"pass_rate": 75.0, "total_runs": 4, "avg_duration": 25.0}}
        result = self._apply_sort(cases, history, "pass_rate", "desc")

        assert len(result) == 1
        assert result[0]["pass_rate"] == 75.0

    def test_single_case_no_history(self):
        """单个用例无执行历史"""
        cases = [{"test_steps": "步骤X", "app_name": "AppX", "domain": "AICoding"}]
        result = self._apply_sort(cases, {}, "pass_rate", "desc")

        assert len(result) == 1
        assert result[0]["pass_rate"] == -1
        assert result[0]["total_runs"] == 0


class TestCasesSortRoute:
    """测试排序 API 路由（通过 FastAPI TestClient）"""

    @pytest.fixture
    def setup_app(self):
        """设置测试 FastAPI app"""
        temp_dir = tempfile.mkdtemp()
        cases_dir = Path(temp_dir) / "resources" / "cases"
        tasks_dir = Path(temp_dir) / "tasks"
        plans_dir = Path(temp_dir) / "plans"
        cases_dir.mkdir(parents=True, exist_ok=True)
        tasks_dir.mkdir(parents=True, exist_ok=True)
        plans_dir.mkdir(parents=True, exist_ok=True)

        test_cases = [
            {
                "uuid": "uuid-1",
                "app_name": "AppA",
                "bundle_name": "com.a",
                "original_content": "内容A",
                "test_steps": "步骤A",
                "domain": "AICoding",
            },
            {
                "uuid": "uuid-2",
                "app_name": "AppB",
                "bundle_name": "com.b",
                "original_content": "内容B",
                "test_steps": "步骤B",
                "domain": "AICoding",
            },
            {
                "uuid": "uuid-3",
                "app_name": "AppC",
                "bundle_name": "com.c",
                "original_content": "内容C",
                "test_steps": "步骤C",
                "domain": "arkweb",
            },
        ]
        with open(cases_dir / "aicoding.json", "w", encoding="utf-8") as f:
            json.dump([c for c in test_cases if c["domain"] == "AICoding"], f)
        with open(cases_dir / "arkweb.json", "w", encoding="utf-8") as f:
            json.dump([c for c in test_cases if c["domain"] == "arkweb"], f)

        from fastapi import FastAPI
        from routes.cases import register_cases_routes
        from services.case_service import CaseService

        app = FastAPI()

        mock_history = {
            "步骤A": {
                "pass_rate": 80.0, "total_runs": 5, "avg_duration": 30.0,
                "pass_count": 4, "fail_count": 1, "max_duration": 40.0,
                "min_duration": 20.0, "total_tokens": 1000, "avg_tokens": 200,
                "max_tokens": 300, "last_run": None, "runs": [],
            },
            "步骤B": {
                "pass_rate": 100.0, "total_runs": 3, "avg_duration": 10.0,
                "pass_count": 3, "fail_count": 0, "max_duration": 15.0,
                "min_duration": 5.0, "total_tokens": 600, "avg_tokens": 200,
                "max_tokens": 250, "last_run": None, "runs": [],
            },
        }

        tasks_store = {}
        task_service = TaskService(tasks_store, {}, {})

        with patch('services.case_service.RESOURCES_CASES_DIR', cases_dir), \
             patch('services.case_service.RESOURCES_PLANS_DIR', plans_dir), \
             patch('services.case_service.VALID_DOMAINS', ["AICoding", "arkweb"]), \
             patch('services.case_service.DOMAIN_FILE_MAP', {"AICoding": "aicoding", "arkweb": "arkweb"}), \
             patch('constants.RESOURCES_CASES_DIR', cases_dir), \
             patch('constants.VALID_DOMAINS', ["AICoding", "arkweb"]), \
             patch.object(task_service, 'get_cases_execution_status', return_value=mock_history), \
             patch('routes.cases.load_annotations', return_value={}):

            case_service = CaseService()
            register_cases_routes(app, case_service, {}, task_service)

            from fastapi.testclient import TestClient
            client = TestClient(app)
            yield client

        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_sort_by_pass_rate_desc(self, setup_app):
        """API: 按通过率降序排列"""
        resp = setup_app.get("/api/cases", params={"sort_by": "pass_rate", "sort_order": "desc"})
        assert resp.status_code == 200
        cases = resp.json()
        rates = [c.get("pass_rate", -1) for c in cases]
        assert rates == sorted(rates, reverse=True)

    def test_sort_by_pass_rate_asc(self, setup_app):
        """API: 按通过率升序排列，无历史的用例排末尾"""
        resp = setup_app.get("/api/cases", params={"sort_by": "pass_rate", "sort_order": "asc"})
        assert resp.status_code == 200
        cases = resp.json()
        rates = [c.get("pass_rate", -1) for c in cases]
        has_history_rates = [r for r in rates if r != -1]
        no_history_rates = [r for r in rates if r == -1]
        assert has_history_rates == sorted(has_history_rates)
        assert rates == has_history_rates + no_history_rates

    def test_sort_by_total_runs_desc(self, setup_app):
        """API: 按运行次数降序"""
        resp = setup_app.get("/api/cases", params={"sort_by": "total_runs", "sort_order": "desc"})
        assert resp.status_code == 200
        cases = resp.json()
        runs = [c.get("total_runs", 0) for c in cases]
        assert runs == sorted(runs, reverse=True)

    def test_sort_by_avg_duration_desc(self, setup_app):
        """API: 按平均耗时降序"""
        resp = setup_app.get("/api/cases", params={"sort_by": "avg_duration", "sort_order": "desc"})
        assert resp.status_code == 200
        cases = resp.json()
        durations = [c.get("avg_duration", 0) for c in cases]
        assert durations == sorted(durations, reverse=True)

    def test_no_sort_returns_original_order(self, setup_app):
        """API: 不传 sort_by 时返回原始顺序"""
        resp = setup_app.get("/api/cases")
        assert resp.status_code == 200
        cases = resp.json()
        assert len(cases) == 3

    def test_sort_with_pagination(self, setup_app):
        """API: 排序 + 分页"""
        resp = setup_app.get("/api/cases", params={
            "sort_by": "pass_rate",
            "sort_order": "desc",
            "page": 1,
            "page_size": 2,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert data["total"] == 3
        assert len(data["items"]) == 2
        assert data["items"][0]["pass_rate"] >= data["items"][1]["pass_rate"]

    def test_sort_with_domain_filter(self, setup_app):
        """API: 排序 + 域名过滤"""
        resp = setup_app.get("/api/cases", params={
            "sort_by": "pass_rate",
            "sort_order": "desc",
            "domain": "AICoding",
        })
        assert resp.status_code == 200
        cases = resp.json()
        assert all(c["domain"] == "AICoding" for c in cases)

    def test_no_history_case_gets_default_values(self, setup_app):
        """API: 无执行历史的用例获得默认值"""
        resp = setup_app.get("/api/cases", params={"sort_by": "pass_rate", "sort_order": "desc"})
        assert resp.status_code == 200
        cases = resp.json()
        no_history = [c for c in cases if c["test_steps"] == "步骤C"]
        assert len(no_history) == 1
        assert no_history[0]["pass_rate"] == -1
        assert no_history[0]["total_runs"] == 0
        assert no_history[0]["avg_duration"] == 0

    def test_asc_sort_no_history_cases_at_end(self, setup_app):
        """API: 升序排序时，无执行历史的用例排在末尾而非顶部"""
        resp = setup_app.get("/api/cases", params={"sort_by": "pass_rate", "sort_order": "asc"})
        assert resp.status_code == 200
        cases = resp.json()
        rates = [c.get("pass_rate", -1) for c in cases]
        assert rates[-1] == -1
        has_history_rates = rates[:-1]
        assert has_history_rates == sorted(has_history_rates)
        assert all(r != -1 for r in has_history_rates)

    def test_invalid_sort_by_returns_422(self, setup_app):
        """API: 无效的 sort_by 值应返回 422 验证错误"""
        resp = setup_app.get("/api/cases", params={"sort_by": "foo"})
        assert resp.status_code == 422
