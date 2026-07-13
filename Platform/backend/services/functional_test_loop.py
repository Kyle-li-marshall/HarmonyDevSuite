from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


class FunctionalExecutionResult(BaseModel):
    status: Literal["PASSED", "FUNCTIONAL_FAILURE", "INFRA_FAILURE", "INCOMPLETE"]
    failed_case_ids: list[str] = Field(default_factory=list)
    cases: list[dict[str, Any]] = Field(default_factory=list)
    reason: str = ""
    reports_dir: str = ""


class FunctionalTestLoopService:
    def load_case_results(self, reports_dir: Path) -> list[dict[str, Any]]:
        path = reports_dir / "task_results.jsonl"
        if not path.is_file():
            return []
        cases: list[dict[str, Any]] = []
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            if not raw_line.strip():
                continue
            try:
                value = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                cases.append(value)
        return cases

    def evaluate_execution(self, reports_dir: Path, return_code: int) -> FunctionalExecutionResult:
        cases = self.load_case_results(reports_dir)
        if return_code != 0:
            return FunctionalExecutionResult(
                status="INFRA_FAILURE",
                cases=cases,
                reason=f"AutoTest exited with code {return_code}",
                reports_dir=str(reports_dir),
            )
        if not cases:
            return FunctionalExecutionResult(
                status="INCOMPLETE",
                reason="task_results.jsonl is missing or empty",
                reports_dir=str(reports_dir),
            )
        failed = [
            str(case.get("uuid") or case.get("id") or "").strip()
            for case in cases
            if str(case.get("status") or "").upper() == "FAIL"
        ]
        failed = [case_id for case_id in failed if case_id]
        incomplete = [
            case for case in cases
            if str(case.get("status") or "").upper() not in {"PASS", "FAIL"}
        ]
        if failed:
            return FunctionalExecutionResult(
                status="FUNCTIONAL_FAILURE",
                failed_case_ids=list(dict.fromkeys(failed)),
                cases=cases,
                reason=(
                    f"{len(failed)} case(s) failed; "
                    f"{len(incomplete)} unknown case(s) deferred"
                    if incomplete
                    else f"{len(failed)} case(s) failed"
                ),
                reports_dir=str(reports_dir),
            )
        if incomplete:
            return FunctionalExecutionResult(
                status="INCOMPLETE",
                failed_case_ids=failed,
                cases=cases,
                reason="one or more test cases have no final PASS/FAIL result",
                reports_dir=str(reports_dir),
            )
        return FunctionalExecutionResult(
            status="PASSED",
            cases=cases,
            reports_dir=str(reports_dir),
        )

    @staticmethod
    def round_root(artifact_root: Path, round_num: int) -> Path:
        return artifact_root / "loops" / "functional-test" / f"round-{round_num}"

    @staticmethod
    def _write_json(path: Path, value: dict[str, Any]) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_round_artifacts(
        self,
        artifact_root: Path,
        round_num: int,
        result: FunctionalExecutionResult,
    ) -> Path:
        root = self.round_root(artifact_root, round_num)
        root.mkdir(parents=True, exist_ok=True)
        failed_cases = []
        for case in result.cases:
            case_id = str(case.get("uuid") or case.get("id") or "").strip()
            if case_id not in result.failed_case_ids:
                continue
            failed_cases.append({
                "caseId": case_id,
                "failureType": "product_defect",
                "reason": str(case.get("reason") or ""),
                "caseName": str(case.get("case_name") or ""),
                "reportDir": str(case.get("report_dir") or ""),
            })
        gap_report = {
            "schemaVersion": 1,
            "round": round_num,
            "verdict": "NEEDS_FUNCTIONAL_FIX",
            "failedCases": failed_cases,
            "sourceReportsDir": result.reports_dir,
        }
        self._write_json(root / "functional_test_gap_report.json", gap_report)
        self._write_json(root / "functional_fix_request.json", gap_report)
        self._write_json(root / "impact_test_plan.json", {
            "schemaVersion": 1,
            "round": round_num,
            "selectedCaseIds": result.failed_case_ids,
            "reason": "failed cases are mandatory for selective regression",
        })
        return root

    def load_impact_case_ids(self, round_root: Path) -> list[str]:
        data = json.loads((round_root / "impact_test_plan.json").read_text(encoding="utf-8"))
        return list(dict.fromkeys(str(value) for value in data.get("selectedCaseIds", []) if value))
