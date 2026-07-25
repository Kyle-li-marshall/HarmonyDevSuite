"""Step 5 output ownership tests: new tasks must keep all outputs inside
data/tasks/<id>/, not in external target/test_pipeline_outputs/<id>.

Covers Item 2 of the step 5 finalization audit: BenchmarkScoreService
and PipelineService production write paths must use task.assets_output_path
as the canonical output root. Legacy tasks with empty assets_output_path
fall back to target/test_pipeline_outputs/<id>.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import (
    Pipeline, PipelineNode, TaskExecution, TaskStatus,
)
from services.pipeline_service import PipelineService
from services.benchmark_score_service import BenchmarkScoreService


def _svc(tmp):
    return PipelineService(Path(tmp) / "data")

def _scenario(sid="test-scenario"):
    from models.models import Scenario
    return Scenario(id=sid, name=sid, icon="t", color="#000", description="t",
                    category="t", pipeline=Pipeline(nodes=[PipelineNode(id="n1", name="n1")]))

def _mock_ss(s):
    class M:
        def __init__(self, s):
            self._s = s
        def get_scenario(self, sid): return self._s if sid == self._s.id else None
    return M(s)

def _req(sid="test-scenario", target=None, custom_prompt=None):
    from models.models import TaskRequest
    return TaskRequest(scenario_id=sid, android_project_path="/tmp/src",
                       target_project_path=target or f"/tmp/tgt-{uuid4()}",
                       custom_prompt=custom_prompt)


class TestOutputOwnership(unittest.TestCase):

    def test_new_task_no_external_test_pipeline_outputs(self):
        """create_task / create_custom_task must not create
        target/test_pipeline_outputs/<id> for new tasks."""
        from models.models import CustomTaskRequest
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            req = _req(target=f"/tmp/tgt-{uuid4()}")
            task = svc.create_task(req, _mock_ss(_scenario()))
            self.assertFalse(
                Path(req.target_project_path, "test_pipeline_outputs", task.id).exists()
            )
            req2 = CustomTaskRequest(android_project_path="/tmp/src",
                                     target_project_path=f"/tmp/tgt2-{uuid4()}",
                                     nodes=[PipelineNode(id="n1", name="n1")])
            task2 = svc.create_custom_task(req2)
            self.assertFalse(
                Path(req2.target_project_path, "test_pipeline_outputs", task2.id).exists()
            )
            ext = Path(tmp) / "ext-fid"
            ext.mkdir()
            req3 = _req(sid="eval-ui-fidelity",
                        custom_prompt=f"WORKSPACE_PATH:{ext}")
            s = _scenario("eval-ui-fidelity")
            task3 = svc.create_task(req3, _mock_ss(s))
            self.assertFalse((ext / task3.id).exists())
            self.assertFalse(
                Path(req3.target_project_path, "test_pipeline_outputs", task3.id).exists()
            )

    def test_benchmark_score_uses_canonical_assets_path(self):
        bss = BenchmarkScoreService.__new__(BenchmarkScoreService)
        task = TaskExecution(
            id="task-bench", scenario_id="s", scenario_name="s",
            status=TaskStatus.CREATED,
            pipeline=Pipeline(nodes=[PipelineNode(id="n1", name="n1")]),
            android_project_path="/tmp/src", target_project_path="/tmp/tgt",
            assets_output_path="/tmp/canonical/workspace",
        )
        target_root = Path("/tmp/tgt")
        d = bss._evaluation_output_dir(task, target_root)
        self.assertEqual(d, Path("/tmp/canonical/workspace/benchmark_score"))
        task.assets_output_path = None
        d = bss._evaluation_output_dir(task, target_root)
        self.assertEqual(d, target_root / "test_pipeline_outputs" / "task-bench" / "benchmark_score")

    def test_benchmark_prepare_preserves_canonical_assets_path(self):
        """prepare_task_workspace must not overwrite existing canonical assets_output_path.
        Runs the full prepare path with a minimal real zip template and precise mocks;
        no catch-Exception, deterministic completion.
        """
        import zipfile as _zipfile
        from services.benchmark_score_service import BenchmarkScoreService
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            zip_path = tmp_p / "template.zip"
            with _zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("target_project/.gitkeep", "")
            suite_path = tmp_p / "suite.yaml"
            suite_path.write_text("id: test\n", encoding="utf-8")
            canonical = tmp_p / "canonical" / "workspace"
            canonical.mkdir(parents=True)
            task = TaskExecution(
                id="task-prep", scenario_id="s", scenario_name="s",
                status=TaskStatus.CREATED,
                pipeline=Pipeline(nodes=[PipelineNode(id="n1", name="n1")]),
                android_project_path="/tmp/src", target_project_path="/tmp/tgt",
                assets_output_path=str(canonical),
            )
            original_aop = task.assets_output_path
            bss = BenchmarkScoreService.__new__(BenchmarkScoreService)
            bss._default_suite_path = lambda: suite_path
            bss._default_workspace_root = lambda: tmp_p / "bench_runs"
            def _fake_clone(repository, destination):
                Path(destination).mkdir(parents=True, exist_ok=True)
                (Path(destination) / ".git").mkdir(exist_ok=True)
                return "abc123"
            bss._clone_repository = _fake_clone
            bss._checkout_matches = lambda repository, destination: True
            bss._load_yaml = lambda path: {
                "id": "test",
                "default_target_template": {"zip_path": str(zip_path)},
            }
            bss._resolve_benchmark = lambda sp, bid: (
                {"source": {"repo": "dummy", "commit": "main"}},
                sp,
            )
            bss._benchmark_context = lambda cp: (
                suite_path, "test-bench",
                {"id": "test", "default_target_template": {"zip_path": str(zip_path)}},
                {"source": {"repo": "dummy", "commit": "main"}},
            )
            bss.materialize_benchmark_scope_selection = lambda t, b: []

            logs, result = bss.prepare_task_workspace(task)

            self.assertEqual(task.assets_output_path, original_aop,
                             "canonical assets_output_path must not be overwritten")
            self.assertEqual(result["output_dir"], original_aop)
            self.assertTrue(canonical.exists())
            self.assertFalse(
                (tmp_p / "target_project" / "test_pipeline_outputs" / "task-prep").exists(),
                "must not create external test_pipeline_outputs when canonical is set",
            )

    def test_create_failure_no_external_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _svc(tmp)
            with patch.object(svc, "_persist_task", side_effect=OSError):
                with self.assertRaises(OSError):
                    svc.create_task(_req(target=f"/tmp/tgt-{uuid4()}"),
                                    _mock_ss(_scenario()))
            self.assertEqual(len(svc._tasks), 0)
            self.assertEqual(len(svc._stdout_buffers), 0)

    def test_resolve_task_output_dir_canonical_vs_legacy(self):
        """_resolve_task_output_dir: canonical when provided, legacy fallback when None."""
        from services.test_execution_service import TestExecutionService
        tes = TestExecutionService()
        canonical = "/tmp/canonical/workspace"
        android = "/tmp/android-project"
        tid = "task-resolve"
        # Canonical provided
        self.assertEqual(tes._resolve_task_output_dir(tid, android, canonical), Path(canonical))
        # Legacy: android_path/test_pipeline_outputs/<id>
        self.assertEqual(
            tes._resolve_task_output_dir(tid, android, None),
            (Path(android) / "test_pipeline_outputs" / tid).resolve(),
        )
        # Legacy: path already ends with task_id
        self.assertEqual(
            tes._resolve_task_output_dir(tid, f"/tmp/{tid}", None),
            Path(f"/tmp/{tid}").resolve(),
        )
        # Legacy: empty android_path -> data fallback
        self.assertEqual(
            tes._resolve_task_output_dir(tid, "", None),
            Path("data", "test_execution_runs", tid).resolve(),
        )

    def test_find_intents_file_canonical_priority(self):
        """_find_intents_file must search canonical before legacy and archive."""
        from services.test_execution_service import TestExecutionService
        import json as _json
        with tempfile.TemporaryDirectory() as tmp:
            tes = TestExecutionService()
            canonical = Path(tmp) / "canonical" / "workspace"
            legacy = Path(tmp) / "legacy-project"
            tid = "task-intents"
            # Place intents in both canonical and legacy; canonical must win
            canon_file = canonical / ".a2c" / "kmp-migration" / "testcase-gen" / "test_intents.json"
            canon_file.parent.mkdir(parents=True)
            canon_file.write_text(_json.dumps({"statistics": {"total": 5}}), encoding="utf-8")
            legacy_file = legacy / "test_pipeline_outputs" / tid / "testcase-gen" / "test_intents.json"
            legacy_file.parent.mkdir(parents=True)
            legacy_file.write_text(_json.dumps({"statistics": {"total": 99}}), encoding="utf-8")
            found = tes._find_intents_file(tid, str(legacy), task_output_path=str(canonical))
            self.assertIsNotNone(found)
            self.assertTrue(str(found).startswith(str(canonical)))
            # Without canonical, legacy is found
            found_legacy = tes._find_intents_file(tid, str(legacy))
            self.assertIsNotNone(found_legacy)
            self.assertTrue(str(found_legacy).startswith(str(legacy)))

    def test_start_execution_from_testcases_writes_to_canonical(self):
        """start_execution_from_testcases must write testcases/reports under canonical.
        _run_batch is mocked deterministically — no real subprocess, no try/except.
        """
        from services.test_execution_service import TestExecutionService
        from datetime import datetime as _dt
        import asyncio as _asyncio

        async def _mock_run_batch(self_inner, task_id, *args, **kwargs):
            rec = self_inner._executions.get(task_id, {})
            rec["status"] = "completed"
            rec["ended_at"] = _dt.now().isoformat()
            ev = self_inner._completion_events.get(task_id)
            if ev:
                ev.set()

        with tempfile.TemporaryDirectory() as tmp:
            tes = TestExecutionService()
            canonical = Path(tmp) / "canonical" / "workspace"
            canonical.mkdir(parents=True)
            android = str(Path(tmp) / "android-project")
            tid = "task-from-tc"

            async def _run():
                with patch.object(TestExecutionService, "_run_batch", _mock_run_batch):
                    result = await tes.start_execution_from_testcases(
                        task_id=tid,
                        android_path=android,
                        single_test_case="Open the app and check login",
                        task_output_path=str(canonical),
                        device_sn_override="dummy",
                    )
                ev = tes.get_completion_event(tid)
                if ev:
                    await _asyncio.wait_for(ev.wait(), timeout=2.0)
                return result

            result = _asyncio.run(_run())
            self.assertEqual(result["status"], "started")
            te_dir = canonical / "test_execution"
            self.assertTrue(te_dir.exists())
            self.assertTrue(any(te_dir.rglob("testcases.jsonl")))
            self.assertFalse(
                (Path(android) / "test_pipeline_outputs" / tid).exists(),
                "must not create external test_pipeline_outputs",
            )
            # Clean up class-level dicts to prevent cross-test leakage
            tes._executions.pop(tid, None)
            tes._completion_events.pop(tid, None)

    def test_report_helpers_read_from_canonical(self):
        """list_reports must read from canonical when task_output_path is provided."""
        from services.test_execution_service import TestExecutionService
        import json as _json
        with tempfile.TemporaryDirectory() as tmp:
            tes = TestExecutionService()
            canonical = Path(tmp) / "canonical" / "workspace"
            android = "/tmp/android-project"
            tid = "task-reports"
            # Place a report under canonical
            reports_base = canonical / "test_execution" / "reports" / "2025-01-01_00-00-00"
            reports_base.mkdir(parents=True)
            (reports_base / "summary.json").write_text(
                _json.dumps({"total_cases": 3, "pass_count": 2, "fail_count": 1, "status": "completed"}),
                encoding="utf-8",
            )
            (reports_base / "task_results.jsonl").write_text("", encoding="utf-8")
            reports = tes.list_reports(tid, android, task_output_path=str(canonical))
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["exec_id"], "2025-01-01_00-00-00")
            external = Path(android) / "test_pipeline_outputs" / tid
            self.assertFalse(external.exists())


if __name__ == "__main__":
    unittest.main()
