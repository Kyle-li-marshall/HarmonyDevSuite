from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services import homegraph_service
from utils.task_supervisor import TaskSupervisor


class HomeGraphServiceTests(unittest.TestCase):
    def test_project_root_accepts_android_and_harmonyos_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android = root / "android"
            harmony = root / "harmony"
            invalid = root / "invalid"
            android.mkdir()
            harmony.mkdir()
            invalid.mkdir()
            (android / "settings.gradle.kts").write_text("", encoding="utf-8")
            (harmony / "build-profile.json5").write_text("{}", encoding="utf-8")

            self.assertEqual(
                android.resolve(),
                homegraph_service._project_root(str(android)),
            )
            self.assertEqual(
                harmony.resolve(),
                homegraph_service._project_root(str(harmony)),
            )
            with self.assertRaisesRegex(ValueError, "Android 或 HarmonyOS"):
                homegraph_service._project_root(str(invalid))

    def test_command_process_is_registered_and_reaped_by_supervisor(self):
        supervisor = TaskSupervisor()
        with (
            patch.object(
                homegraph_service,
                "homegraph_command",
                return_value=[sys.executable, "-c", "print('ready')"],
            ),
            patch.object(
                homegraph_service,
                "_project_root",
                return_value=Path("/tmp"),
            ),
        ):
            result = homegraph_service._run(
                [],
                "/tmp",
                5,
                supervisor=supervisor,
                task_id="homegraph-test",
            )

        self.assertEqual(0, result.returncode)
        self.assertEqual("ready\n", result.stdout)
        self.assertEqual([], supervisor.list_managed("homegraph-test"))

    def test_homegraph_enablement_uses_selected_agent_mcp(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "mcp_library.json"
            library.write_text(
                '{"instances":[{"templateId":"homegraph","enabled":true,'
                '"agentType":"deveco-code"}]}',
                encoding="utf-8",
            )

            enabled = homegraph_service.is_homegraph_enabled_for_task(
                "full-migration-android-to-kmp-benchmark",
                "deveco-coder",
                library_path=library,
            )

        self.assertTrue(enabled)

    def test_benchmark_prepare_defers_homegraph_until_checkout(self):
        task = SimpleNamespace(
            pipeline=SimpleNamespace(
                nodes=[
                    SimpleNamespace(execution_mode="benchmark-prepare"),
                    SimpleNamespace(execution_mode=None),
                ]
            )
        )

        self.assertTrue(homegraph_service.task_has_benchmark_prepare(task))

    def test_status_uses_initialized_field_when_command_succeeds(self):
        root = Path("/tmp/android-project")
        command_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"initialized":false,"version":"1.4.1"}',
            stderr="",
        )

        with (
            patch.object(homegraph_service.shutil, "which", return_value="/usr/local/bin/homegraph"),
            patch.object(homegraph_service, "_project_root", return_value=root),
            patch.object(homegraph_service, "_run", return_value=command_result) as run,
        ):
            status = homegraph_service.get_index_status(str(root))

        self.assertFalse(status["indexed"])
        self.assertEqual("not_initialized", status["status"])
        self.assertEqual("尚未建立索引", status["detail"])
        run.assert_called_once_with(["status", "--json", str(root)], str(root), 30)

    def test_status_reports_initialized_project_as_ready(self):
        root = Path("/tmp/android-project")
        command_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"initialized":true,"version":"1.4.1","fileCount":42}',
            stderr="",
        )

        with (
            patch.object(homegraph_service.shutil, "which", return_value="/usr/local/bin/homegraph"),
            patch.object(homegraph_service, "_project_root", return_value=root),
            patch.object(homegraph_service, "_run", return_value=command_result),
        ):
            status = homegraph_service.get_index_status(str(root))

        self.assertTrue(status["indexed"])
        self.assertEqual("ready", status["status"])
        self.assertEqual("索引已就绪", status["detail"])

    def test_update_initializes_when_status_exit_code_is_zero_but_not_initialized(self):
        root = Path("/tmp/android-project")
        status_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"initialized":false,"version":"1.4.1"}',
            stderr="",
        )
        init_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="Index built",
            stderr="",
        )

        with (
            patch.object(homegraph_service.shutil, "which", return_value="/usr/local/bin/homegraph"),
            patch.object(homegraph_service, "_project_root", return_value=root),
            patch.object(homegraph_service, "_run", side_effect=[status_result, init_result]) as run,
        ):
            result = homegraph_service.update_index(str(root))

        self.assertEqual("initialized", result["action"])
        self.assertEqual(
            [
                call(["status", "--json", str(root)], str(root), 30),
                call(["init", "-i", str(root)], str(root), 900),
            ],
            run.call_args_list,
        )

    def test_status_falls_back_to_text_for_non_json_output(self):
        root = Path("/tmp/android-project")
        command_result = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="HomeGraph Status\nNot initialized",
            stderr="",
        )

        with (
            patch.object(homegraph_service.shutil, "which", return_value="/usr/local/bin/homegraph"),
            patch.object(homegraph_service, "_project_root", return_value=root),
            patch.object(homegraph_service, "_run", return_value=command_result),
        ):
            status = homegraph_service.get_index_status(str(root))

        self.assertFalse(status["indexed"])
        self.assertEqual("not_initialized", status["status"])


if __name__ == "__main__":
    unittest.main()
