from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from routes import devices
from services.task_runtime_registry import TaskRuntimeRegistry
from utils.task_supervisor import TaskSupervisor


class _ClosableResource:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class EdgeRuntimeOwnershipTests(unittest.TestCase):
    def test_runtime_resources_are_container_local_and_closed(self):
        first = TaskRuntimeRegistry()
        second = TaskRuntimeRegistry()
        first_resource = first.get_or_create_resource(
            "device:registry",
            _ClosableResource,
        )
        second_resource = second.get_or_create_resource(
            "device:registry",
            _ClosableResource,
        )

        self.assertIsNot(first_resource, second_resource)
        first.close_resources()
        self.assertTrue(first_resource.closed)
        self.assertFalse(second_resource.closed)

    def test_screenshot_process_is_registered_and_reaped(self):
        supervisor = TaskSupervisor(TaskRuntimeRegistry())
        session = devices.ScreencastSession(
            "device-a",
            "snapshot_display",
            supervisor,
        )
        process = SimpleNamespace(pid=991234, returncode=0)
        process.wait = lambda timeout=None: 0
        process.kill = lambda: None

        with (
            patch.object(devices, "_find_hdc_path", return_value="/sdk/hdc"),
            patch.object(devices.subprocess, "Popen", return_value=process),
        ):
            started = session._popen_hdc(["hdc", "list", "targets"])

        managed = supervisor.list_managed("device-screencast-device-a")
        self.assertIs(started, process)
        self.assertEqual(1, len(managed))
        self.assertEqual("device", managed[0].owner)
        self.assertEqual({"device_sn": "device-a"}, managed[0].metadata)

        self.assertEqual(0, session._wait_proc(process))
        self.assertEqual(
            [],
            supervisor.list_managed("device-screencast-device-a"),
        )

    def test_vibe_router_has_no_parallel_pid_or_port_tables(self):
        source = (
            Path(__file__).resolve().parents[1] / "routes" / "tasks.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("_vibe_pids", source)
        self.assertNotIn("_vibe_ports", source)
        self.assertNotIn("_vibe_agent_types", source)
        self.assertNotIn("AgentRunner(", source)


if __name__ == "__main__":
    unittest.main()
