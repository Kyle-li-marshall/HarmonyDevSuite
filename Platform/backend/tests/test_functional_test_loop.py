from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.functional_test_loop import FunctionalTestLoopService


class FunctionalTestLoopServiceTests(unittest.TestCase):
    def _write_results(self, root: Path, cases: list[dict]) -> Path:
        reports = root / "reports"
        reports.mkdir(parents=True)
        (reports / "task_results.jsonl").write_text(
            "\n".join(json.dumps(case, ensure_ascii=False) for case in cases) + "\n",
            encoding="utf-8",
        )
        return reports

    def test_zero_exit_with_failed_case_requires_functional_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = self._write_results(
                Path(tmp),
                [{"uuid": "INT001", "status": "FAIL", "reason": "页面错误"}],
            )
            result = FunctionalTestLoopService().evaluate_execution(reports, 0)

        self.assertEqual("FUNCTIONAL_FAILURE", result.status)
        self.assertEqual(["INT001"], result.failed_case_ids)

    def test_passed_report_is_passed(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = self._write_results(Path(tmp), [{"uuid": "INT001", "status": "PASS"}])
            result = FunctionalTestLoopService().evaluate_execution(reports, 0)
        self.assertEqual("PASSED", result.status)

    def test_nonzero_exit_is_infrastructure_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = self._write_results(Path(tmp), [{"uuid": "INT001", "status": "FAIL"}])
            result = FunctionalTestLoopService().evaluate_execution(reports, 2)
        self.assertEqual("INFRA_FAILURE", result.status)

    def test_missing_results_are_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = FunctionalTestLoopService().evaluate_execution(Path(tmp), 0)
        self.assertEqual("INCOMPLETE", result.status)

    def test_unknown_case_result_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = self._write_results(Path(tmp), [{"uuid": "INT001", "status": "UNKNOWN"}])
            result = FunctionalTestLoopService().evaluate_execution(reports, 0)
        self.assertEqual("INCOMPLETE", result.status)

    def test_failed_case_triggers_fix_when_another_case_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = self._write_results(
                Path(tmp),
                [
                    {"uuid": "INT001", "status": "FAIL", "reason": "页面错误"},
                    {"uuid": "INT002", "status": "UNKNOWN", "reason": "无法确定执行状态"},
                ],
            )
            result = FunctionalTestLoopService().evaluate_execution(reports, 0)

        self.assertEqual("FUNCTIONAL_FAILURE", result.status)
        self.assertEqual(["INT001"], result.failed_case_ids)

    def test_round_artifacts_keep_failed_cases_in_impact_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = self._write_results(
                root,
                [{"uuid": "INT001", "status": "FAIL", "reason": "页面错误"}],
            )
            service = FunctionalTestLoopService()
            result = service.evaluate_execution(reports, 0)
            round_root = service.write_round_artifacts(root / ".a2c" / "kmp-migration", 1, result)
            request = json.loads((round_root / "functional_fix_request.json").read_text())
            plan = json.loads((round_root / "impact_test_plan.json").read_text())

        self.assertEqual("product_defect", request["failedCases"][0]["failureType"])
        self.assertEqual(["INT001"], plan["selectedCaseIds"])


if __name__ == "__main__":
    unittest.main()
