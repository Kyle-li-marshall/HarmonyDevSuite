"""Step 7 tests: application factory and dependency injection.

Covers ARCH-02: routes should get services via FastAPI Depends(),
not via `from main import`. create_app assembles the app with
ApplicationContainer, and two app instances must not share state.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


class TestApplicationFactory(unittest.TestCase):

    def test_create_app_returns_fastapi_app(self):
        from application import create_app, ApplicationContainer
        with tempfile.TemporaryDirectory() as tmp:
            container = ApplicationContainer(Path(tmp) / "data")
            app = create_app(container)
            self.assertIsNotNone(app)
            self.assertEqual(app.title, "FLOW - Full-Link-Optimal-Workflow")

    def test_two_app_instances_have_separate_containers(self):
        from application import create_app, ApplicationContainer
        with tempfile.TemporaryDirectory() as tmp:
            c1 = ApplicationContainer(Path(tmp) / "data1")
            c2 = ApplicationContainer(Path(tmp) / "data2")
            app1 = create_app(c1)
            app2 = create_app(c2)
            self.assertIsNot(app1.state.container, app2.state.container)
            self.assertIsNot(
                app1.state.container.pipeline_service,
                app2.state.container.pipeline_service,
            )
            self.assertEqual(len(app1.state.container.pipeline_service._tasks), 0)
            self.assertEqual(len(app2.state.container.pipeline_service._tasks), 0)
            app1.state.container.pipeline_service._tasks["t1"] = "ghost"
            self.assertNotIn("t1", app2.state.container.pipeline_service._tasks)

    def test_container_holds_all_services(self):
        from application import ApplicationContainer
        with tempfile.TemporaryDirectory() as tmp:
            c = ApplicationContainer(Path(tmp) / "data")
            self.assertIsNotNone(c.pipeline_service)
            self.assertIsNotNone(c.test_execution_service)
            self.assertIsNotNone(c.scenario_service)
            self.assertIsNotNone(c.session_token_store)
            self.assertIsNotNone(c.task_supervisor)

    def test_health_endpoint_exists(self):
        from application import create_app, ApplicationContainer
        with tempfile.TemporaryDirectory() as tmp:
            c = ApplicationContainer(Path(tmp) / "data")
            app = create_app(c)
            routes = [r.path for r in app.routes if hasattr(r, "path")]
            self.assertIn("/api/health", routes)
            self.assertIn("/api/session", routes)

    def test_backward_compat_singletons_in_main(self):
        import main
        self.assertTrue(hasattr(main, "app"))
        self.assertTrue(hasattr(main, "pipeline_service"))
        self.assertTrue(hasattr(main, "test_execution_service"))
        self.assertTrue(hasattr(main, "scenario_service"))
        self.assertTrue(hasattr(main, "session_token_store"))
        self.assertTrue(hasattr(main, "task_supervisor"))


if __name__ == "__main__":
    unittest.main()
