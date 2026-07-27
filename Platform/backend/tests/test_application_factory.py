"""Step 7 tests: application factory and dependency injection.

Covers ARCH-02: routes should get services via FastAPI Depends(),
not via `from main import`. create_app assembles the app with
ApplicationContainer, and two app instances must not share state.
"""
from __future__ import annotations

import asyncio
import sys
import os
import subprocess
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
            self.assertIsNotNone(c.scenario_catalog)
            self.assertIsNotNone(c.workflow_engine)
            self.assertIsNotNone(c.task_repository)
            self.assertIsNotNone(c.task_directory)
            self.assertIsNotNone(c.runtime_registry)
            self.assertIsNotNone(c.agent_executor)
            self.assertIsNotNone(c.command_runner)
            self.assertIsNotNone(c.agent_adapter_registry)
            self.assertIs(c.pipeline_service.task_repository, c.task_repository)
            self.assertIs(c.pipeline_service.runtime_registry, c.runtime_registry)
            self.assertIs(c.task_supervisor.runtime_registry, c.runtime_registry)

    def test_health_endpoint_exists(self):
        from application import create_app, ApplicationContainer
        from version import get_version
        with tempfile.TemporaryDirectory() as tmp:
            c = ApplicationContainer(Path(tmp) / "data")
            app = create_app(c)
            routes = [r.path for r in app.routes if hasattr(r, "path")]
            self.assertIn("/api/health", routes)
            self.assertIn("/api/session", routes)
            self.assertEqual(app.version, get_version())
            health_route = next(
                route
                for route in app.routes
                if getattr(route, "path", None) == "/api/health"
            )
            self.assertEqual(
                asyncio.run(health_route.endpoint()),
                {"status": "ok", "version": get_version()},
            )

    def test_backward_compat_singletons_in_main(self):
        import main
        self.assertTrue(hasattr(main, "app"))
        self.assertTrue(hasattr(main, "pipeline_service"))
        self.assertTrue(hasattr(main, "test_execution_service"))
        self.assertTrue(hasattr(main, "scenario_service"))
        self.assertTrue(hasattr(main, "session_token_store"))
        self.assertTrue(hasattr(main, "task_supervisor"))

    def test_app_containers_do_not_share_configuration_or_adapters(self):
        from application import ApplicationContainer, ApplicationSettings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings1 = ApplicationSettings.defaults(root / "one")
            settings2 = ApplicationSettings.defaults(root / "two")
            first = ApplicationContainer(settings1)
            second = ApplicationContainer(settings2)
            self.assertNotEqual(
                first.settings.session_token_path,
                second.settings.session_token_path,
            )
            self.assertIsNot(
                first.agent_adapter_registry,
                second.agent_adapter_registry,
            )
            self.assertIsNot(
                first.agent_adapter_registry.get("opencode"),
                second.agent_adapter_registry.get("opencode"),
            )

    def test_importing_routes_has_no_filesystem_or_process_side_effects(self):
        route_modules = sorted(
            path.stem
            for path in (BACKEND_ROOT / "routes").glob("*.py")
            if path.stem != "__init__"
        )
        script = "\n".join(
            [
                "import asyncio, importlib, pathlib, subprocess",
                "def forbidden(*args, **kwargs):",
                "    raise AssertionError('route import caused a side effect')",
                "pathlib.Path.mkdir = forbidden",
                "subprocess.Popen = forbidden",
                "asyncio.create_task = forbidden",
                f"modules = {route_modules!r}",
                "for name in modules:",
                "    importlib.import_module('routes.' + name)",
            ]
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BACKEND_ROOT)
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            env=env,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
