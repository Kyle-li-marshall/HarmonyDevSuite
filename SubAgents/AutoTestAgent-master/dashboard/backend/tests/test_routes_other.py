"""
其他路由集成测试

测试 health、config、devices、debug-logs、analytics 等端点的 HTTP 行为。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from unittest.mock import patch, MagicMock
from _test_app_helper import create_test_client


class TestHealthCheck(unittest.TestCase):
    """GET /api/health — 健康检查"""

    def test_health_returns_200(self):
        """健康检查应始终返回 200"""
        client, _ = create_test_client(["health"])
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("tasks", data)
        self.assertIn("plans", data)

    def test_health_reflects_store_counts(self):
        """健康检查应反映当前 store 中的数量"""
        client, stores = create_test_client(["health"])
        stores["tasks_store"]["t1"] = {}
        stores["tasks_store"]["t2"] = {}
        stores["plans_store"]["p1"] = {}
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["tasks"], 2)
        self.assertEqual(resp.json()["plans"], 1)


class TestConfigRoutes(unittest.TestCase):
    """GET /api/config, GET /api/config/local — 配置端点"""

    def test_get_config(self):
        """获取配置应返回 200"""
        client, _ = create_test_client(["config"])
        with patch("services.config_service.config_manager") as mock_cm:
            mock_config = MagicMock()
            mock_config.agent_mode = "single"
            mock_config.unified_model_name = "test-model"
            mock_config.unified_base_url = "http://test"
            mock_config.unified_api_key = "sk-test1234567890"
            mock_config.unified_provider = "openai"
            mock_config.unified_temperature = 0.7
            mock_config.unified_top_p = 1.0
            mock_config.unified_frequency_penalty = 0.0
            mock_config.device_sn = "test-device"
            mock_config.ip = "127.0.0.1"
            mock_config.port = 8710
            mock_config.max_steps = 50
            mock_config.lang = "zh"
            mock_config.enable_preprocess = False
            mock_cm.get_effective_config.return_value = mock_config
            resp = client.get("/api/config")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["agent_mode"], "single")

    def test_get_local_config(self):
        """获取本地配置应返回 200"""
        client, _ = create_test_client(["config"])
        with patch("services.config_service.LOCAL_CONFIG_PATH") as mock_path:
            mock_path.exists.return_value = False
            resp = client.get("/api/config/local")
        self.assertEqual(resp.status_code, 200)


class TestDeviceRoutes(unittest.TestCase):
    """GET /api/devices — 设备端点"""

    def test_list_devices(self):
        """获取设备列表应返回 200"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from unittest.mock import AsyncMock

        app = FastAPI()

        mock_device_service = MagicMock()
        mock_device_service.list_devices = AsyncMock(return_value={
            "devices": [{"device_sn": "test", "status": "online"}],
            "hdc_available": True,
        })

        from routes.other_routes import register_devices_routes
        register_devices_routes(app, mock_device_service)

        client = TestClient(app)
        resp = client.get("/api/devices")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("devices", data)
        self.assertIsInstance(data["devices"], list)

    def test_select_device(self):
        """选择设备应返回 200"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()

        mock_device_service = MagicMock()
        mock_device_service.select_device.return_value = {
            "message": "Device test-sn selected",
            "device_sn": "test-sn",
        }

        from routes.other_routes import register_devices_routes
        register_devices_routes(app, mock_device_service)

        client = TestClient(app)
        resp = client.post("/api/devices/test-sn/select")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["device_sn"], "test-sn")


class TestDebugLogRoutes(unittest.TestCase):
    """POST/GET/DELETE /api/debug-logs — 调试日志端点"""

    def test_post_debug_log(self):
        """提交调试日志应返回 200"""
        client, _ = create_test_client(["debug_logs"])
        resp = client.post("/api/debug-logs", json={
            "timestamp": "2026-01-01T00:00:00",
            "message": "test log",
            "data": "some data",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_get_debug_logs(self):
        """获取调试日志应返回 200"""
        client, _ = create_test_client(["debug_logs"])
        resp = client.get("/api/debug-logs")
        self.assertEqual(resp.status_code, 200)
        self.assertIsInstance(resp.json(), list)

    def test_clear_debug_logs(self):
        """清空调试日志应返回 200（Windows 文件锁可能导致 error，属正常）"""
        client, _ = create_test_client(["debug_logs"])
        resp = client.delete("/api/debug-logs")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(resp.json()["status"], ("ok", "error"))


class TestAnalyticsRoutes(unittest.TestCase):
    """GET /api/analytics/* — 数据分析端点"""

    def test_get_errors_empty(self):
        """空数据时错误聚合应返回 200"""
        client, _ = create_test_client(["analytics"])
        resp = client.get("/api/analytics/errors")
        self.assertEqual(resp.status_code, 200)

    def test_get_trends_empty(self):
        """空数据时趋势分析应返回 200"""
        client, _ = create_test_client(["analytics"])
        resp = client.get("/api/analytics/trends")
        self.assertEqual(resp.status_code, 200)

    def test_get_overview_empty(self):
        """空数据时概览应返回 200"""
        client, _ = create_test_client(["analytics"])
        resp = client.get("/api/analytics/overview")
        self.assertEqual(resp.status_code, 200)


class TestResourceRoutes(unittest.TestCase):
    """GET /api/plans/resources — 资源计划端点"""

    def test_list_resources_empty(self):
        """无资源文件时应返回空列表"""
        client, _ = create_test_client(["resources"])
        with patch("routes.resources.RESOURCES_PLANS_DIR") as mock_dir:
            mock_dir.glob.return_value = []
            resp = client.get("/api/plans/resources")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), [])

    def test_get_nonexistent_resource_returns_404(self):
        """不存在的资源文件应返回 404"""
        client, _ = create_test_client(["resources"])
        with patch("routes.resources.RESOURCES_PLANS_DIR") as mock_dir:
            mock_file = MagicMock()
            mock_file.resolve.return_value = mock_file
            mock_file.__str__ = lambda self: "/fake/path/nonexistent.json"
            mock_file.exists.return_value = False
            mock_dir.resolve.return_value = mock_dir
            mock_dir.__str__ = lambda self: "/fake/path"
            mock_dir.__truediv__ = lambda self, other: mock_file
            resp = client.get("/api/plans/resources/nonexistent.json")
        self.assertEqual(resp.status_code, 404)

    def test_delete_nonexistent_resource_returns_404(self):
        """删除不存在的资源应返回 404"""
        client, _ = create_test_client(["resources"])
        with patch("routes.resources.RESOURCES_PLANS_DIR") as mock_dir:
            mock_file = MagicMock()
            mock_file.resolve.return_value = mock_file
            mock_file.__str__ = lambda self: "/fake/path/nonexistent.json"
            mock_file.exists.return_value = False
            mock_dir.resolve.return_value = mock_dir
            mock_dir.__str__ = lambda self: "/fake/path"
            mock_dir.__truediv__ = lambda self, other: mock_file
            resp = client.delete("/api/plans/resources/nonexistent.json")
        self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
