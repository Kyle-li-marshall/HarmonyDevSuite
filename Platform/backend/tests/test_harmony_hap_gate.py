from __future__ import annotations

import os
import sys
import tempfile
import unittest
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import NodeStatus, Pipeline, PipelineNode, TaskExecution, TaskStatus
from services.pipeline_service import PipelineService
from services.hdc_service import HdcError, HdcResolution


class HarmonyHapGateTests(unittest.TestCase):
    @patch("services.pipeline_service.install_hap")
    @patch("services.pipeline_service.list_targets", return_value=["device-a"])
    @patch(
        "services.pipeline_service.resolve_hdc",
        return_value=HdcResolution(Path("/sdk/hdc"), "configured_hdc"),
    )
    def test_failed_install_writes_hdc_error_to_packaging_log(
        self, _resolve, _targets, install
    ):
        install.side_effect = HdcError(
            "HAP installation failed (9568423) for device device-a: signing profile unauthorized"
        )
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp) / "target"
            output_root = Path(tmp) / "output"
            hap = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default" / "entry.hap"
            hap.parent.mkdir(parents=True)
            hap.write_bytes(b"hap")
            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(nodes=[]),
                android_project_path=str(Path(tmp) / "android"),
                target_project_path=str(target_root),
                assets_output_path=str(output_root),
                started_at=datetime.now() - timedelta(seconds=1),
            )
            service = PipelineService(Path(tmp) / "data")

            installed, detail = asyncio.run(
                service._install_current_harmony_hap(task.id, task, None)
            )
            log = (output_root / "hap_packaging" / "hap-packaging.log").read_text()

        self.assertFalse(installed)
        self.assertIn("9568423", detail)
        self.assertIn("9568423", log)
        self.assertIn("device=device-a", log)

    def test_hap_gate_installs_existing_current_hap(self):
        installed = []
        generated = []

        class InstallingPipelineService(PipelineService):
            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                generated.append(task_id)
                return True, "republished"

            async def _install_current_harmony_hap(self, task_id, task, validate_node):
                installed.extend(self._current_harmony_haps(Path(task.target_project_path), task.started_at.timestamp()))
                return True, "installed"

        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            hap = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default" / "entry.hap"
            hap.parent.mkdir(parents=True)
            hap.write_bytes(b"hap")
            validate_node = PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team", description="")
            task = TaskExecution(
                id="task-test", scenario_id="incremental-android-to-kmp", status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[validate_node]), android_project_path=str(target_root / "android"),
                target_project_path=str(target_root), started_at=datetime.now() - timedelta(seconds=1),
            )
            service = InstallingPipelineService(Path(tmp) / "data")
            service._tasks[task.id] = task
            result = asyncio.run(service._enforce_harmony_hap_packaging_gate(task.id, task))

        self.assertTrue(result)
        self.assertEqual([task.id], generated)
        self.assertEqual([hap], installed)

    def test_incremental_kmp_validate_requires_current_hap_when_harmony_app_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            harmony_outputs = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default"
            harmony_outputs.mkdir(parents=True)
            stale_hap = harmony_outputs / "entry-default-signed.hap"
            stale_hap.write_bytes(b"old hap")
            old_time = (datetime.now() - timedelta(days=2)).timestamp()
            os.utime(stale_hap, (old_time, old_time))
            task_started_at = datetime.now()

            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            skill="kmp-test-validator-team",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=task_started_at,
            )

            failure = PipelineService._harmony_hap_packaging_gate_failure(task)

        self.assertIsNotNone(failure)
        self.assertIn("no current .hap", failure)

    def test_incremental_kmp_validate_allows_current_hap(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            harmony_outputs = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default"
            harmony_outputs.mkdir(parents=True)
            current_hap = harmony_outputs / "entry-default-signed.hap"
            current_hap.write_bytes(b"new hap")
            task_started_at = datetime.now() - timedelta(seconds=1)

            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                pipeline=Pipeline(
                    nodes=[
                        PipelineNode(
                            id="validate",
                            name="代码验证",
                            skill="kmp-test-validator-team",
                            description="",
                        )
                    ]
                ),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=task_started_at,
            )

            failure = PipelineService._harmony_hap_packaging_gate_failure(task)

        self.assertIsNone(failure)

    def test_hap_gate_generates_hap_before_failing_pipeline(self):
        class GeneratingPipelineService(PipelineService):
            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                target_root = Path(task.target_project_path)
                hap_path = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default" / "entry-default-signed.hap"
                hap_path.parent.mkdir(parents=True, exist_ok=True)
                hap_path.write_bytes(b"generated hap")
                return True, str(hap_path)

            async def _install_current_harmony_hap(self, task_id, task, validate_node):
                return True, "mock installed"

        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            (target_root / "harmonyApp").mkdir()
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
                description="",
                status=NodeStatus.COMPLETED,
                started_at=datetime.now() - timedelta(minutes=1),
            )
            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[validate_node]),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now() - timedelta(minutes=2),
            )
            service = GeneratingPipelineService(Path(tmp) / "data")
            service._tasks[task.id] = task

            result = asyncio.run(service._enforce_harmony_hap_packaging_gate(task.id, task))

        self.assertTrue(result)
        self.assertEqual(NodeStatus.COMPLETED, validate_node.status)
        self.assertEqual(TaskStatus.RUNNING, task.status)
        self.assertTrue(any("Generated current HAP" in line for line in validate_node.stdout_lines))

    def test_hap_gate_marks_validate_and_task_failed_when_generation_fails(self):
        class FailingPipelineService(PipelineService):
            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                return False, "mock packaging failure"

        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            (target_root / "harmonyApp").mkdir()
            validate_node = PipelineNode(
                id="validate",
                name="代码验证",
                skill="kmp-test-validator-team",
                description="",
                status=NodeStatus.COMPLETED,
                started_at=datetime.now() - timedelta(minutes=1),
            )
            task = TaskExecution(
                id="task-test",
                scenario_id="incremental-android-to-kmp",
                status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[validate_node]),
                android_project_path=str(target_root / "android"),
                target_project_path=str(target_root),
                started_at=datetime.now() - timedelta(minutes=2),
            )
            service = FailingPipelineService(Path(tmp) / "data")
            service._tasks[task.id] = task

            result = asyncio.run(service._enforce_harmony_hap_packaging_gate(task.id, task))

        self.assertFalse(result)
        self.assertEqual(NodeStatus.FAILED, validate_node.status)
        self.assertEqual(TaskStatus.FAILED, task.status)
        self.assertTrue(any("[hap-gate]" in line for line in validate_node.stdout_lines))

    def test_hap_gate_fails_task_when_installation_fails(self):
        class FailingInstallPipelineService(PipelineService):
            async def _generate_harmony_hap_package(self, task_id, task, validate_node):
                return True, "republished"

            async def _install_current_harmony_hap(self, task_id, task, validate_node):
                return False, "no online HarmonyOS device is connected"

        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            hap = target_root / "harmonyApp" / "entry" / "build" / "default" / "outputs" / "default" / "entry.hap"
            hap.parent.mkdir(parents=True)
            hap.write_bytes(b"hap")
            validate_node = PipelineNode(id="validate", name="代码验证", skill="kmp-test-validator-team", description="")
            task = TaskExecution(
                id="task-test", scenario_id="incremental-android-to-kmp", status=TaskStatus.RUNNING,
                pipeline=Pipeline(nodes=[validate_node]), android_project_path=str(target_root / "android"),
                target_project_path=str(target_root), started_at=datetime.now() - timedelta(seconds=1),
            )
            service = FailingInstallPipelineService(Path(tmp) / "data")
            service._tasks[task.id] = task
            result = asyncio.run(service._enforce_harmony_hap_packaging_gate(task.id, task))

        self.assertFalse(result)
        self.assertEqual(NodeStatus.FAILED, validate_node.status)
        self.assertEqual(TaskStatus.FAILED, task.status)
        self.assertIn("no online HarmonyOS device", validate_node.error_message)


if __name__ == "__main__":
    unittest.main()
