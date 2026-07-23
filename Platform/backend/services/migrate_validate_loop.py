from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.models import TaskExecution


class ValidationGapReportMissing(FileNotFoundError):
    pass


class ValidationGapReportInvalid(ValueError):
    pass


class ValidationGapIssue(BaseModel):
    id: str
    type: str
    severity: str
    contractRef: str = ""
    sourceRef: str = ""
    targetRef: str = ""
    evidence: str = ""
    expected: str = ""
    actual: str = ""
    suggestedFixScope: list[str] = Field(default_factory=list)
    rerunRequired: list[str] = Field(default_factory=list)
    responsibleLayer: str = ""

    @field_validator("suggestedFixScope", "rerunRequired", mode="before")
    @classmethod
    def normalize_string_list(cls, value: Any) -> list[str]:
        if value is None or isinstance(value, bool):
            return []
        if isinstance(value, str):
            stripped = value.strip()
            return [stripped] if stripped else []
        if isinstance(value, list):
            return [str(item) for item in value if item is not None and not isinstance(item, bool)]
        return [str(value)]


class ValidationGapReport(BaseModel):
    model_config = ConfigDict(extra="allow")

    schemaVersion: int = 1
    taskId: str = ""
    round: int = 1
    verdict: str
    scope: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] | str = Field(default_factory=dict)
    blockingIssues: list[ValidationGapIssue] = Field(default_factory=list)
    acceptedDifferences: list[dict[str, Any]] = Field(default_factory=list)
    artifactRefs: dict[str, str | list[str]] = Field(default_factory=dict)

    @field_validator("scope", mode="before")
    @classmethod
    def normalize_scope(cls, value: Any) -> dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, str):
            return {"description": value}
        return value

    @field_validator("acceptedDifferences", mode="before")
    @classmethod
    def normalize_accepted_differences(cls, value: Any) -> list[dict[str, Any]]:
        if value is None or isinstance(value, bool):
            return []
        items = value if isinstance(value, list) else [value]
        normalized: list[dict[str, Any]] = []
        for item in items:
            if item is None or isinstance(item, bool):
                continue
            if isinstance(item, dict):
                normalized.append(item)
                continue
            description = str(item).strip()
            if description:
                normalized.append({"description": description})
        return normalized

    @field_validator("artifactRefs", mode="before")
    @classmethod
    def normalize_artifact_refs(cls, value: Any) -> dict[str, str | list[str]]:
        """Accept both one-path and many-path artifact references from agents."""
        if not isinstance(value, dict):
            return {}
        normalized: dict[str, str | list[str]] = {}
        for raw_key, raw_ref in value.items():
            key = str(raw_key).strip()
            if not key or raw_ref is None or isinstance(raw_ref, bool):
                continue
            if isinstance(raw_ref, list):
                refs = [
                    str(item).strip()
                    for item in raw_ref
                    if item is not None and not isinstance(item, bool) and str(item).strip()
                ]
                if refs:
                    normalized[key] = refs
                continue
            ref = str(raw_ref).strip()
            if ref:
                normalized[key] = ref
        return normalized


class MigrationFixRequest(BaseModel):
    schemaVersion: int = 1
    round: int
    inputGapReport: str
    blockingIssues: list[ValidationGapIssue] = Field(default_factory=list)
    scope: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class LoopDecision:
    action: str
    reason: str = ""


class MigrateValidateLoopService:
    FAILURE_REPORT_START: ClassVar[str] = "<!-- platform-failure-summary:start -->"
    FAILURE_REPORT_END: ClassVar[str] = "<!-- platform-failure-summary:end -->"

    FULL_KMP_SCENARIO_IDS: ClassVar[frozenset[str]] = frozenset({
        "full-migration-android-to-kmp",
        "full-migration-android-to-kmp-validate-loop",
    })

    def __init__(self, report_language: str = "en"):
        self.report_language = "en" if str(report_language).lower().startswith("en") else "zh"

    REQUIRED_PHASE_ARTIFACTS: ClassVar[dict[str, list[str]]] = {
        "migration_contract": ["migration_contract.json"],
        "implementation_ledger": ["implementation_ledger.json"],
        "validation_result": ["validation_result.json"],
    }

    ARTIFACT_REF_KEYS: ClassVar[set[str]] = {
        "uiTree",
        "uiParityMatrix",
        "logicBehaviorContract",
        "resourceParityMatrix",
        "validationReport",
    }

    INCOMPLETE_CODE_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(r"\bStubRepository\b"),
        re.compile(r"\b(?:class|object)\s+\w*Noop\w*\b", re.IGNORECASE),
        re.compile(r"\b\w*Noop\w*\s*\(", re.IGNORECASE),
        re.compile(r"\bTODO\s*\("),
        re.compile(r"\bTODO\b"),
        re.compile(
            r"\bfun\s+createPlatform\w*\s*\([^)]*\)\s*(?::\s*[^=\n]+)?=\s*null\b",
            re.DOTALL,
        ),
        re.compile(
            r"\bclass\s+\w*(?:Settings|Preferences|Store|Persistence)\w*"
            r"[\s\S]{0,2000}\bmutableMapOf\s*\(",
        ),
        re.compile(
            r"\b(?:override\s+)?fun\s+(?:navigate|back|open\w*Settings|openSendMessage|"
            r"openAudioDevices|openDebug|connect|disconnect|send\w*|publish\w*|"
            r"subscribe\w*|startCapture|stopCapture)\s*\([^)]*\)"
            r"\s*\{\s*(?://[^\n]*\s*)?\}",
            re.DOTALL,
        ),
        re.compile(
            r"\b(?:override\s+)?fun\s+(?:setMicrophoneEnabled|setCameraEnabled|"
            r"startCapture|stopCapture|connect|disconnect|publish\w*|subscribe\w*)"
            r"\s*\([^)]*\)\s*\{\s*(?:this\.)?\w+\s*=\s*(?:true|false|\w+)\s*;?\s*\}",
            re.DOTALL,
        ),
        re.compile(
            r"\b(?:override\s+)?fun\s+on(?:ReadData|AudioData|VideoFrame|Frame|Message)"
            r"\s*\([^)]*\)\s*\{\s*(?://[^\n]*\s*)?\}",
            re.DOTALL,
        ),
        re.compile(
            r"(?:\breturn\b|=)\s*(?:[\w.]+\.)?\w*Response\s*\("
            r"[^)]*\bcode\s*=\s*[\"']404[\"']",
            re.DOTALL,
        ),
    ]

    SCANNABLE_SOURCE_SUFFIXES: ClassVar[set[str]] = {
        ".kt", ".kts", ".ets", ".c", ".cc", ".cpp", ".h", ".hpp", ".def",
    }
    PRODUCTION_CHANGE_SUFFIXES: ClassVar[set[str]] = SCANNABLE_SOURCE_SUFFIXES | {
        ".gradle", ".json5", ".properties", ".sh", ".toml", ".xml",
    }
    PRODUCTION_CHANGE_FILENAMES: ClassVar[set[str]] = {
        "CMakeLists.txt",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
    }

    PRODUCTION_PLATFORM_ROUTES: ClassVar[set[str]] = {
        "reuse_existing", "kmp_library", "ohos_capi", "arkts_bridge", "hybrid_capi_arkts",
    }

    VALIDATION_EVIDENCE_KINDS: ClassVar[dict[str, set[str]]] = {
        "common-test": {"test", "common-test", "unit-test", "integration-test"},
        "ui-runtime": {"ui-runtime", "runtime-ui", "ui-interaction", "runtime-smoke", "device-runtime"},
        "screenshot": {"screenshot", "visual", "visual-test", "image-diff", "runtime-smoke"},
        "device-launch": {"device-launch", "device-runtime", "runtime-smoke"},
        "persistence-smoke": {"persistence-smoke", "device-runtime", "runtime-smoke"},
        "network-smoke": {"network-smoke", "device-runtime", "runtime-smoke"},
        "window-insets": {"window-insets", "ui-runtime", "runtime-ui", "runtime-smoke"},
    }

    UNAVAILABLE_BINDING_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(r"\bNotImplementedError\s*\("),
        re.compile(r"\bUnsupportedOperationException\s*\("),
        re.compile(r"\bclass\s+Blocked\w*(?:Repository|Service|Adapter)\b"),
    ]

    ENVIRONMENT_ISSUE_TYPES: ClassVar[set[str]] = {
        "environment",
        "environment_blocker",
        "environment_prerequisite",
        "external_dependency",
        "external_dependency_blocker",
        "external_prerequisite",
        "contract_authorized_dependency_blocker",
        "device",
        "device_unavailable",
        "hdc",
        "signing",
        "tooling",
    }

    ENVIRONMENT_FAILURE_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(pattern, re.IGNORECASE)
        for pattern in (
            r"\bmissing\s+hvigorw(?:\.js)?\b",
            r"\bdeveco(?:\s+studio|\s+sdk|\s+home)?\b.*\b(?:missing|not found|unavailable)\b",
            r"\b(?:missing|not found|unavailable)\b.*\bdeveco\b",
            r"\bdebug signing preparation failed\b",
            r"\b(?:signing source|certificate|keystore|profile)\b.*\b(?:missing|not found|invalid|unavailable)\b",
            r"\b(?:missing|not found|unavailable)\b.*\b(?:signing source|certificate|keystore|profile)\b",
            r"\bhdc\b.*\b(?:missing|not found|unavailable|no device|offline)\b",
            r"\bno (?:online )?(?:harmonyos )?device\b",
            r"\bdevice authorization failed\b",
            r"\bmissing\b.*\b(?:harmonyos|openharmony)\s+sdk\b",
        )
    ]

    IGNORED_SCAN_DIRS: ClassVar[set[str]] = {
        ".git",
        ".gradle",
        ".cxx",
        ".hvigor",
        ".idea",
        ".kotlin",
        "build",
        "node_modules",
        "oh_modules",
        "test_pipeline_outputs",
    }

    @staticmethod
    def round_root(artifact_root: Path, round_num: int) -> Path:
        return artifact_root / "loops" / "migrate-validate" / f"round-{round_num}"

    def load_gap_report(self, round_root: Path) -> ValidationGapReport:
        path = round_root / "validation_gap_report.json"
        if not path.is_file():
            raise ValidationGapReportMissing(str(path))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("validation gap report must be a JSON object")
            data = self._normalize_legacy_gap_payload(data)
            report = ValidationGapReport.model_validate(data)
            expected_round = self._round_number_from_path(round_root)
            if expected_round is not None and report.round != expected_round:
                raise ValueError(
                    f"report round {report.round} does not match directory round {expected_round}"
                )
            return self._validate_operational_report(report)
        except ValidationGapReportMissing:
            raise
        except Exception as exc:
            raise ValidationGapReportInvalid(f"{path}: {exc}") from exc

    def write_gap_report_artifacts(self, report: ValidationGapReport, round_root: Path) -> tuple[Path, Path]:
        round_root.mkdir(parents=True, exist_ok=True)
        json_path = round_root / "validation_gap_report.json"
        md_path = round_root / "validation_gap_report.md"
        json_path.write_text(
            json.dumps(report.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        md_path.write_text(self.render_gap_report_markdown(report), encoding="utf-8")
        return json_path, md_path

    def write_failure_migration_report(
        self,
        task: TaskExecution,
        artifact_root: Path,
        failure_reason: str = "",
    ) -> Path:
        """Always leave a human-readable handoff report when a KMP task fails.

        The summary is synthesized from canonical artifacts and loop state, so it
        does not depend on an agent reaching its final response. If a migration
        node already wrote a detailed report, keep that content below the
        platform-owned failure summary.
        """
        report_path = artifact_root / "reports" / "migration-report.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        existing = report_path.read_text(encoding="utf-8", errors="replace") if report_path.is_file() else ""
        if self.FAILURE_REPORT_START in existing and self.FAILURE_REPORT_END in existing:
            existing = existing.split(self.FAILURE_REPORT_END, 1)[1].lstrip("\n")
            for heading in ("## 迁移阶段原始明细", "## Original Migration Detail"):
                if existing.startswith(heading):
                    existing = existing[len(heading):].lstrip("\n")
                    break

        summary = self.render_failure_migration_report(task, artifact_root, failure_reason)
        if existing.strip():
            detail_heading = "## 迁移阶段原始明细" if self.report_language == "zh" else "## Original Migration Detail"
            summary = f"{summary}\n{detail_heading}\n\n{existing.strip()}\n"
        report_path.write_text(summary, encoding="utf-8")
        return report_path

    def render_failure_migration_report(
        self,
        task: TaskExecution,
        artifact_root: Path,
        failure_reason: str = "",
    ) -> str:
        zh = self.report_language == "zh"
        ledger = self._read_json(artifact_root / "implementation_ledger.json")
        validation = self._read_json(artifact_root / "validation_result.json")
        contract = self._read_json(artifact_root / "migration_contract.json")
        entries = ledger.get("entries", []) if isinstance(ledger, dict) else []
        entries = [item for item in entries if isinstance(item, dict)]

        done_statuses = {"implemented", "reused_existing", "completed", "pass", "passed"}
        partial_statuses = {"partial", "partially_implemented", "in_progress"}
        blocked_statuses = {"blocked", "failed", "not_implemented", "missing"}
        done = [item for item in entries if str(item.get("status", "")).strip().lower() in done_statuses]
        partial = [item for item in entries if str(item.get("status", "")).strip().lower() in partial_statuses]
        ledger_blocked = [item for item in entries if str(item.get("status", "")).strip().lower() in blocked_statuses]

        round_rows, issue_history, latest_issues = self._failure_report_loop_history(artifact_root)
        blocker_rows: list[dict[str, str]] = []
        seen_blockers: set[str] = set()
        for entry in ledger_blocked:
            key = str(entry.get("acceptanceId") or entry.get("sliceId") or "ledger-blocked")
            seen_blockers.add(key)
            blocker_rows.append({
                "id": key,
                "type": str(entry.get("blockerType") or entry.get("status") or "blocked"),
                "rounds": "ledger",
                "detail": self._entry_detail(entry),
            })
        for issue in latest_issues:
            key = str(issue.get("id") or issue.get("gapId") or issue.get("contractRef") or "validation-gap")
            history = issue_history.get(key, {"rounds": []})
            issue_type = str(issue.get("type") or "validation_gap")
            rounds = ", ".join(str(item) for item in history["rounds"])
            if key in seen_blockers:
                continue
            seen_blockers.add(key)
            blocker_rows.append({
                "id": key,
                "type": issue_type,
                "rounds": rounds,
                "detail": self._issue_detail(issue),
            })

        code_gaps: list[dict[str, Any]] = []
        for issue in latest_issues:
            try:
                model = ValidationGapIssue.model_validate(issue)
            except Exception:
                model = None
            if model is None or not self.is_environment_issue(model):
                code_gaps.append(issue)

        validation_status = (
            str(validation.get("finalStatus") or validation.get("status") or "not-generated")
            if isinstance(validation, dict)
            else "not-generated"
        )
        acceptance_results = validation.get("acceptanceResults", []) if isinstance(validation, dict) else []
        checks = validation.get("checks", []) if isinstance(validation, dict) else []
        contract_count = self._contract_acceptance_count(contract)
        generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
        reason = str(failure_reason or "unknown failure").strip()

        title = "# 迁移状态报告（失败交接）" if zh else "# Migration Status Report (Failure Handoff)"
        lines = [
            self.FAILURE_REPORT_START,
            title,
            "",
            ("> 本报告由平台根据迁移契约、实现台账、验证结果和各轮 loop 产物自动生成；即使 Agent 异常退出也会保留。"
             if zh else
             "> This report is generated by the platform from canonical migration and loop artifacts, even if the agent exits unexpectedly."),
            "",
            f"- {'任务' if zh else 'Task'}: `{task.id}`",
            f"- {'状态' if zh else 'Status'}: `FAILED`",
            f"- {'生成时间' if zh else 'Generated at'}: `{generated_at}`",
            f"- {'失败原因' if zh else 'Failure reason'}: {self._md_cell(reason)}",
            "",
            "## 迁移概览" if zh else "## Migration Overview",
            "",
            f"- {'契约验收项' if zh else 'Contract acceptance items'}: `{contract_count if contract_count is not None else 'unknown'}`",
            f"- {'实现台账项' if zh else 'Ledger entries'}: `{len(entries)}`",
            f"- {'已完成' if zh else 'Completed'}: `{len(done)}`",
            f"- {'部分完成' if zh else 'Partial'}: `{len(partial)}`",
            f"- {'台账阻塞' if zh else 'Ledger blocked'}: `{len(ledger_blocked)}`",
            f"- {'验证状态' if zh else 'Validation status'}: `{validation_status}`",
            f"- {'验证验收结果' if zh else 'Validation acceptance results'}: `{len(acceptance_results) if isinstance(acceptance_results, list) else 0}`",
            "",
        ]
        lines.extend(self._render_entry_table("已完成迁移" if zh else "Completed Migration", done, zh))
        lines.extend(self._render_entry_table("部分完成" if zh else "Partially Completed", partial, zh))

        lines.extend(["## 持续阻塞" if zh else "## Persistent Blockers", ""])
        if blocker_rows:
            lines.append("| ID | 类型 | 出现位置/轮次 | 影响或证据 |" if zh else "| ID | Type | Seen in | Impact or evidence |")
            lines.append("|---|---|---|---|")
            for item in blocker_rows:
                lines.append(
                    f"| {self._md_cell(item['id'])} | {self._md_cell(item['type'])} | "
                    f"{self._md_cell(item['rounds'])} | {self._md_cell(item['detail'])} |"
                )
        else:
            lines.append("未从现有产物识别到明确阻塞项；请结合失败原因和日志继续排查。" if zh else "No explicit blocker was found in the available artifacts; inspect the failure reason and logs.")
        lines.append("")

        lines.extend(["## 当前仍需代码修复" if zh else "## Remaining Code Fixes", ""])
        if code_gaps:
            for issue in code_gaps:
                issue_id = issue.get("id") or issue.get("gapId") or "unknown"
                lines.append(f"- `{issue_id}`: {self._md_cell(self._issue_detail(issue))}")
        else:
            lines.append("无已结构化记录的代码缺口。" if zh else "No structured code-owned gap is recorded.")
        lines.append("")

        lines.extend(["## 验证与构建" if zh else "## Validation and Build", ""])
        if isinstance(checks, list) and checks:
            lines.append("| 检查项 | 状态 | 命令/日志 |" if zh else "| Check | Status | Command/log |")
            lines.append("|---|---|---|")
            for check in checks:
                if not isinstance(check, dict):
                    continue
                executed = check.get("executed")
                exit_code = check.get("exitCode")
                status = check.get("status") or (
                    "PASS"
                    if executed is True and exit_code == 0
                    else "FAIL"
                    if executed is True and exit_code is not None
                    else "UNKNOWN"
                    if executed is True
                    else "NOT_RUN"
                )
                evidence = check.get("logPath") or check.get("command") or check.get("evidence") or "-"
                lines.append(f"| {self._md_cell(check.get('id') or check.get('kind') or 'check')} | {self._md_cell(status)} | {self._md_cell(evidence)} |")
        else:
            lines.append("未生成结构化验证检查结果。" if zh else "No structured validation checks were generated.")
        lines.append("")

        lines.extend(["## Loop 处理记录" if zh else "## Loop History", ""])
        if round_rows:
            lines.append("| 轮次 | 状态 | 阶段/结论 | 错误 |" if zh else "| Round | Status | Phase/verdict | Error |")
            lines.append("|---|---|---|---|")
            for row in round_rows:
                lines.append(
                    f"| {row['round']} | {self._md_cell(row['status'])} | {self._md_cell(row['phase'])} | {self._md_cell(row['error'])} |"
                )
        else:
            lines.append("尚无可读取的 loop 轮次产物。" if zh else "No readable loop round artifacts are available.")
        lines.append("")

        lines.extend([
            "## 关键产物" if zh else "## Key Artifacts",
            "",
            "- `migration_contract.json`",
            "- `implementation_ledger.json`",
            "- `validation_result.json`",
            "- `loops/migrate-validate/round-*/validation_gap_report.md`",
            "- `loops/migrate-validate/round-*/round-state.json`",
            "",
            self.FAILURE_REPORT_END,
            "",
        ])
        return "\n".join(lines)

    def _failure_report_loop_history(
        self,
        artifact_root: Path,
    ) -> tuple[list[dict[str, str]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
        loop_root = artifact_root / "loops" / "migrate-validate"
        round_dirs = sorted(
            (path for path in loop_root.glob("round-*") if path.is_dir()),
            key=lambda path: self._round_number_from_path(path) or 0,
        ) if loop_root.is_dir() else []
        rows: list[dict[str, str]] = []
        issue_history: dict[str, dict[str, Any]] = {}
        latest_issues: list[dict[str, Any]] = []
        for round_dir in round_dirs:
            round_num = self._round_number_from_path(round_dir) or 0
            state = self._read_json(round_dir / "round-state.json")
            state = state if isinstance(state, dict) else {}
            raw_gap = self._read_json(round_dir / "validation_gap_report.json")
            raw_gap = self._normalize_legacy_gap_payload(raw_gap) if isinstance(raw_gap, dict) else {}
            issues = raw_gap.get("blockingIssues", [])
            issues = [item for item in issues if isinstance(item, dict)] if isinstance(issues, list) else []
            if raw_gap:
                latest_issues = issues
            for issue in issues:
                key = str(issue.get("id") or issue.get("gapId") or issue.get("contractRef") or f"round-{round_num}-gap")
                history = issue_history.setdefault(key, {"issue": issue, "rounds": []})
                history["issue"] = issue
                history["rounds"].append(round_num)
            phase = state.get("phase") or state.get("decision") or raw_gap.get("verdict") or "-"
            error = state.get("error") or state.get("reason") or "-"
            rows.append({
                "round": str(round_num),
                "status": str(state.get("status") or raw_gap.get("verdict") or "unknown"),
                "phase": str(phase),
                "error": str(error),
            })
        return rows, issue_history, latest_issues

    def _render_entry_table(self, heading: str, entries: list[dict[str, Any]], zh: bool) -> list[str]:
        lines = [f"## {heading}", ""]
        if not entries:
            lines.extend(["无。" if zh else "None.", ""])
            return lines
        lines.append("| 验收项 | 切片 | 状态 | 目标/生产绑定 |" if zh else "| Acceptance | Slice | Status | Target/production binding |")
        lines.append("|---|---|---|---|")
        for entry in entries:
            lines.append(
                f"| {self._md_cell(entry.get('acceptanceId') or '-')} | "
                f"{self._md_cell(entry.get('sliceId') or '-')} | "
                f"{self._md_cell(entry.get('status') or '-')} | "
                f"{self._md_cell(self._entry_detail(entry))} |"
            )
        lines.append("")
        return lines

    @staticmethod
    def _contract_acceptance_count(contract: Any) -> int | None:
        if not isinstance(contract, dict):
            return None
        for key in ("acceptanceCriteria", "acceptanceItems", "acceptance", "slices"):
            value = contract.get(key)
            if isinstance(value, list):
                return len(value)
        return None

    @staticmethod
    def _entry_detail(entry: dict[str, Any]) -> str:
        target_parts: list[str] = []
        targets = entry.get("targets", [])
        if isinstance(targets, list):
            for target in targets[:4]:
                if isinstance(target, dict):
                    target_parts.append(str(target.get("file") or target.get("symbol") or target))
                else:
                    target_parts.append(str(target))
        wiring = entry.get("productionWiring")
        if isinstance(wiring, dict):
            binding = wiring.get("binding") or wiring.get("implementationKind")
            if binding:
                target_parts.append(str(binding))
        for key in ("blocker", "reason", "notes"):
            if entry.get(key):
                target_parts.append(str(entry[key]))
        return "; ".join(target_parts) or "-"

    @staticmethod
    def _issue_detail(issue: dict[str, Any]) -> str:
        parts = [issue.get(key) for key in ("actual", "evidence", "expected", "targetRef", "contractRef")]
        return "; ".join(str(part) for part in parts if part not in (None, "")) or "-"

    @staticmethod
    def _md_cell(value: Any) -> str:
        if value in (None, ""):
            return "-"
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")

    def render_gap_report_markdown(self, report: ValidationGapReport) -> str:
        data = report.model_dump()
        zh = self.report_language == "zh"
        lines = [
            "# 验证差距报告" if zh else "# Validation Gap Report",
            "",
            f"- {'任务' if zh else 'Task'}: `{report.taskId or '-'}`",
            f"- {'轮次' if zh else 'Round'}: `{report.round}`",
            f"- {'结论' if zh else 'Verdict'}: `{report.verdict}`",
            "",
            "## 摘要" if zh else "## Summary",
            "",
            self._format_markdown_value(report.summary) or "-",
            "",
        ]
        build_results = data.get("buildResults")
        if isinstance(build_results, dict) and build_results:
            lines.extend(["## 构建结果" if zh else "## Build Results", ""])
            for key, value in build_results.items():
                lines.append(f"- `{key}`: {self._format_inline(value)}")
            lines.append("")

        if report.blockingIssues:
            lines.extend(["## 阻断问题" if zh else "## Blocking Issues", ""])
            for issue in report.blockingIssues:
                lines.extend([
                    f"### {issue.id} ({issue.severity})",
                    "",
                    f"- {'类型' if zh else 'Type'}: `{issue.type}`",
                    f"- {'契约' if zh else 'Contract'}: {self._format_inline(issue.contractRef)}",
                    f"- {'源端' if zh else 'Source'}: {self._format_inline(issue.sourceRef)}",
                    f"- {'目标端' if zh else 'Target'}: {self._format_inline(issue.targetRef)}",
                    f"- {'证据' if zh else 'Evidence'}: {self._format_inline(issue.evidence)}",
                    f"- {'预期' if zh else 'Expected'}: {self._format_inline(issue.expected)}",
                    f"- {'实际' if zh else 'Actual'}: {self._format_inline(issue.actual)}",
                    f"- {'需要重新运行' if zh else 'Rerun Required'}: {', '.join(f'`{item}`' for item in issue.rerunRequired) or '-'}",
                    "",
                ])
        else:
            lines.extend(["## 阻断问题" if zh else "## Blocking Issues", "", "无。" if zh else "None.", ""])

        if report.acceptedDifferences:
            lines.extend(["## 已接受差异" if zh else "## Accepted Differences", ""])
            for item in report.acceptedDifferences:
                lines.append(f"- {self._format_inline(item)}")
            lines.append("")

        feature_checks = data.get("featureParityChecks")
        if isinstance(feature_checks, list) and feature_checks:
            lines.extend(["## 功能一致性检查" if zh else "## Feature Parity Checks", ""])
            for item in feature_checks:
                if isinstance(item, dict):
                    name = item.get("featureKey") or item.get("id") or item.get("name") or "feature"
                    status = item.get("status") or item.get("verdict") or "-"
                    evidence = item.get("evidence") or item.get("summary") or ""
                    lines.append(f"- `{name}`: {status}{f' — {evidence}' if evidence else ''}")
                else:
                    lines.append(f"- {self._format_inline(item)}")
            lines.append("")

        refs = report.artifactRefs or {}
        if refs:
            lines.extend(["## 产物引用" if zh else "## Artifact References", ""])
            for key, value in refs.items():
                if isinstance(value, list):
                    lines.append(f"- `{key}`:")
                    lines.extend(f"  - `{item}`" for item in value)
                else:
                    lines.append(f"- `{key}`: `{value}`")
            lines.append("")

        lines.extend([
            "---",
            "",
            "机器可读源文件：`validation_gap_report.json`" if zh else "Machine-readable source: `validation_gap_report.json`",
            "",
        ])
        return "\n".join(lines)

    def decide(self, report: ValidationGapReport, round_num: int, max_rounds: int) -> LoopDecision:
        verdict = (report.verdict or "").strip().upper()
        if verdict == "PASSED":
            return LoopDecision("continue")
        if verdict == "NEEDS_MIGRATION_FIX":
            if not self.repairable_issues(report):
                return LoopDecision("block", "validation has no code-owned issue that the migration node can repair")
            if round_num < max_rounds:
                return LoopDecision("rerun_migrate", f"validation gaps require migration fix round {round_num + 1}")
            return LoopDecision(
                "complete_partial",
                "remediation_exhausted: remaining gaps are preserved for report and resume",
            )
        if verdict == "BLOCKED":
            repairable = self.repairable_issues(report)
            if repairable:
                if round_num < max_rounds:
                    return LoopDecision(
                        "rerun_migrate",
                        f"code-owned gaps remain alongside unavailable runtime checks; migration fix round {round_num + 1}",
                    )
                return LoopDecision(
                    "complete_partial",
                    "remediation_exhausted: code-owned gaps are preserved for report and resume",
                )
            return LoopDecision(
                "continue",
                "completed_with_unverified_runtime: environment-only checks are recorded in validation",
            )
        if verdict == "FAILED":
            return LoopDecision("fail", "validation failed")
        return LoopDecision("fail", f"validation_gap_report_invalid_verdict: {report.verdict}")

    def write_fix_request(self, report: ValidationGapReport, next_round_root: Path) -> Path:
        repairable_issues = [
            self._normalize_contract_route_revision_issue(issue)
            for issue in self.repairable_issues(report)
        ]
        if not repairable_issues:
            raise ValidationGapReportInvalid(
                "cannot create migration_fix_request.json without code-owned blockingIssues"
            )
        next_round_root.mkdir(parents=True, exist_ok=True)
        path = next_round_root / "migration_fix_request.json"
        request = MigrationFixRequest(
            round=report.round + 1,
            inputGapReport=str(next_round_root.parent / f"round-{report.round}" / "validation_gap_report.json"),
            blockingIssues=repairable_issues,
            scope=report.scope,
        )
        path.write_text(json.dumps(request.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    @staticmethod
    def _normalize_contract_route_revision_issue(
        issue: ValidationGapIssue,
    ) -> ValidationGapIssue:
        text = " ".join([
            issue.type,
            issue.contractRef,
            issue.evidence,
            issue.expected,
            " ".join(issue.suggestedFixScope),
        ]).lower()
        references_contract = (
            "migration_contract.json" in text
            or "platformcapabilitydecisions" in text
        )
        route_mismatch = any(token in text for token in (
            "route-label",
            "route label",
            "selectedroute",
            "selected route",
            "re-route",
            "reroute",
        ))
        if not references_contract or not route_mismatch:
            return issue
        return issue.model_copy(update={
            "type": "contract_route_revision_required",
            "responsibleLayer": "contract target-route reconciliation",
        })

    @classmethod
    def is_environment_issue(cls, issue: ValidationGapIssue) -> bool:
        issue_type = (issue.type or "").strip().lower()
        if issue_type in cls.ENVIRONMENT_ISSUE_TYPES or issue_type.startswith("environment_"):
            return True
        layer = (issue.responsibleLayer or "").strip().lower()
        if layer in {"environment", "tooling", "device", "signing"}:
            return True
        text = " ".join([
            issue.type,
            issue.responsibleLayer,
            issue.evidence,
            issue.expected,
            issue.actual,
            " ".join(issue.suggestedFixScope),
        ])
        return cls.is_external_environment_failure(text)

    @classmethod
    def is_external_environment_failure(cls, detail: str) -> bool:
        text = str(detail or "")
        return any(pattern.search(text) for pattern in cls.ENVIRONMENT_FAILURE_PATTERNS)

    @classmethod
    def repairable_issues(cls, report: ValidationGapReport) -> list[ValidationGapIssue]:
        return [
            issue for issue in report.blockingIssues
            if not cls.is_environment_issue(issue)
        ]

    @classmethod
    def _normalize_legacy_gap_payload(cls, data: dict[str, Any]) -> dict[str, Any]:
        """Convert validator gap aliases into canonical loop issues.

        Validators have emitted actionable evidence under both `gaps` and
        `gapSummary`, while the control plane consumes `blockingIssues`.
        Normalize those aliases at the boundary so a repairable report cannot
        terminate the loop only because its issue-array key differs.
        """
        normalized = dict(data)
        blocking = normalized.get("blockingIssues")
        if blocking:
            normalized.pop("gaps", None)
            normalized.pop("gapSummary", None)
            return normalized

        legacy: list[Any] | None = None
        for alias in ("gaps", "gapSummary"):
            candidate = normalized.get(alias)
            if isinstance(candidate, list) and candidate:
                legacy = candidate
                break
        if legacy is None:
            return normalized

        def as_text(value: Any) -> str:
            if value is None:
                return ""
            if isinstance(value, str):
                return value
            if isinstance(value, (list, tuple, set)):
                return ", ".join(as_text(item) for item in value if item is not None)
            if isinstance(value, dict):
                return json.dumps(value, ensure_ascii=False, sort_keys=True)
            return str(value)

        issues: list[dict[str, Any]] = []
        for index, raw in enumerate(legacy, 1):
            if not isinstance(raw, dict):
                continue
            layer = as_text(raw.get("responsibleLayer"))
            evidence = as_text(
                raw.get("evidence")
                or raw.get("userImpact")
                or raw.get("actual")
                or ""
            )
            issue_type = as_text(raw.get("type"))
            environment = (
                issue_type.strip().lower() in cls.ENVIRONMENT_ISSUE_TYPES
                or cls.is_external_environment_failure(f"{issue_type} {layer} {evidence}")
                or layer.strip().lower() in {"environment", "tooling", "device", "signing"}
            )
            contract_ref = (
                raw.get("contractRef")
                or raw.get("contractRefs")
                or raw.get("acceptanceIds")
                or ""
            )
            rerun_required = raw.get("rerunRequired")
            if rerun_required is None:
                rerun_required = [] if environment else ["migrate", "validate"]
            issues.append({
                "id": as_text(raw.get("id") or raw.get("gapId") or f"LEGACY-{index:03d}"),
                "type": (
                    issue_type
                    or ("environment_prerequisite" if environment else "migration_gap")
                ),
                "severity": as_text(raw.get("severity") or "blocker"),
                "contractRef": as_text(contract_ref),
                "sourceRef": as_text(raw.get("sourceRef")),
                "targetRef": as_text(raw.get("targetRef")),
                "evidence": evidence,
                "expected": as_text(raw.get("expected")),
                "actual": as_text(raw.get("actual") or evidence),
                "suggestedFixScope": raw.get("suggestedFixScope") or [],
                "rerunRequired": rerun_required,
                "responsibleLayer": layer,
            })
        normalized["blockingIssues"] = issues
        normalized.pop("gaps", None)
        normalized.pop("gapSummary", None)
        return normalized

    @classmethod
    def _validate_operational_report(
        cls,
        report: ValidationGapReport,
    ) -> ValidationGapReport:
        verdict = (report.verdict or "").strip().upper()
        allowed = {"PASSED", "NEEDS_MIGRATION_FIX", "BLOCKED", "FAILED"}
        if verdict not in allowed:
            raise ValueError(f"unsupported verdict: {report.verdict}")
        if verdict == "PASSED" and report.blockingIssues:
            raise ValueError("PASSED report must not contain blockingIssues")
        if verdict in {"NEEDS_MIGRATION_FIX", "BLOCKED"} and not report.blockingIssues:
            raise ValueError(f"{verdict} report must contain non-empty blockingIssues")
        if verdict == "BLOCKED" and cls.repairable_issues(report):
            return report.model_copy(update={"verdict": "NEEDS_MIGRATION_FIX"})
        if verdict == "NEEDS_MIGRATION_FIX" and not cls.repairable_issues(report):
            return report.model_copy(update={"verdict": "BLOCKED"})
        if report.verdict != verdict:
            return report.model_copy(update={"verdict": verdict})
        return report

    @staticmethod
    def _round_number_from_path(round_root: Path) -> int | None:
        match = re.fullmatch(r"round-(\d+)", round_root.name)
        return int(match.group(1)) if match else None

    def required_phase_artifact_blockers(self, artifact_root: Path) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        for group, candidates in self.REQUIRED_PHASE_ARTIFACTS.items():
            if any((artifact_root / candidate).is_file() for candidate in candidates):
                continue
            blockers.append(
                ValidationGapIssue(
                    id=f"missing-{group.replace('_', '-')}",
                    type="missing_contract",
                    severity="blocker",
                    contractRef=group,
                    evidence=f"Required artifact not found under {artifact_root}",
                    rerunRequired=["diff-analyze", "validate"],
                )
            )
        return blockers

    def deterministic_blockers(
        self,
        task: TaskExecution,
        artifact_root: Path,
        report: ValidationGapReport,
    ) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        blockers.extend(self._artifact_ref_blockers(artifact_root, report))
        blockers.extend(self._target_ref_blockers(Path(task.target_project_path).expanduser(), report))
        blockers.extend(
            self._implementation_ledger_target_blockers(
                Path(task.target_project_path).expanduser(),
                artifact_root,
            )
        )
        blockers.extend(
            self._platform_implementation_blockers(
                Path(task.target_project_path).expanduser(),
                artifact_root,
                task.scenario_id,
            )
        )
        blockers.extend(
            self._acceptance_evidence_type_blockers(
                artifact_root,
                task.scenario_id,
            )
        )
        blockers.extend(self._placeholder_blockers(Path(task.target_project_path).expanduser(), artifact_root))
        blockers.extend(self._unavailable_binding_blockers(Path(task.target_project_path).expanduser(), artifact_root))
        blockers.extend(self._phase2_status_blockers(artifact_root, report))
        return self._dedupe_issues(blockers)

    def with_deterministic_blockers(
        self,
        task: TaskExecution,
        artifact_root: Path,
        report: ValidationGapReport,
    ) -> ValidationGapReport:
        blockers = self.required_phase_artifact_blockers(artifact_root)
        blockers.extend(self.deterministic_blockers(task, artifact_root, report))
        if not blockers:
            return report
        merged = self._dedupe_issues([*report.blockingIssues, *blockers])
        verdict = (
            "NEEDS_MIGRATION_FIX"
            if any(not self.is_environment_issue(issue) for issue in merged)
            else report.verdict
        )
        return report.model_copy(update={"verdict": verdict, "blockingIssues": merged})

    @classmethod
    def production_source_snapshot(cls, target_root: Path) -> dict[str, str]:
        """Hash production sources so remediation cannot be closed by artifact-only edits."""
        if not target_root.exists():
            return {}
        snapshot: dict[str, str] = {}
        for path in sorted(target_root.rglob("*")):
            if (
                not path.is_file()
                or (
                    path.suffix.lower() not in cls.PRODUCTION_CHANGE_SUFFIXES
                    and path.name not in cls.PRODUCTION_CHANGE_FILENAMES
                )
            ):
                continue
            relative = path.relative_to(target_root)
            lowered_parts = {part.lower() for part in relative.parts}
            if any(part in cls.IGNORED_SCAN_DIRS for part in relative.parts):
                continue
            if any(
                part == "test"
                or part.endswith("test")
                or part in {"androidtest", "commontest", "ohostest", "iostest"}
                for part in lowered_parts
            ):
                continue
            try:
                snapshot[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                continue
        return snapshot

    @staticmethod
    def changed_production_sources(
        before: dict[str, str],
        after: dict[str, str],
    ) -> list[str]:
        return sorted(
            path
            for path in set(before) | set(after)
            if before.get(path) != after.get(path)
        )

    @classmethod
    def fix_request_requires_production_change(cls, fix_request_path: Path) -> bool:
        payload = cls._read_json(fix_request_path)
        if not isinstance(payload, dict):
            return False
        report_only_types = {
            "artifact_contract",
            "missing_contract",
            "report_target_mismatch",
            "ledger_evidence_mismatch",
            "acceptance_evidence_mismatch",
            "validation_report_contract",
        }
        for raw_issue in payload.get("blockingIssues", []):
            if not isinstance(raw_issue, dict):
                continue
            try:
                issue = ValidationGapIssue.model_validate(raw_issue)
            except Exception:
                continue
            if not cls.is_environment_issue(issue) and issue.type not in report_only_types:
                return True
        return False

    def _artifact_ref_blockers(self, artifact_root: Path, report: ValidationGapReport) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        for key, raw_ref in (report.artifactRefs or {}).items():
            if key not in self.ARTIFACT_REF_KEYS or not raw_ref:
                continue
            raw_paths = raw_ref if isinstance(raw_ref, list) else [raw_ref]
            for index, raw_path in enumerate(raw_paths, start=1):
                path = self._resolve_artifact_ref(artifact_root, raw_path)
                if path.is_file():
                    continue
                suffix = f"-{index}" if len(raw_paths) > 1 else ""
                blockers.append(
                    ValidationGapIssue(
                        id=f"missing-artifact-ref-{self._slug(key)}{suffix}",
                        type="missing_contract",
                        severity="blocker",
                        contractRef=key,
                        evidence=f"Artifact reference does not exist: {raw_path}",
                        rerunRequired=["validate"],
                    )
                )
        return blockers

    def _platform_implementation_blockers(
        self,
        target_root: Path,
        artifact_root: Path,
        scenario_id: str,
    ) -> list[ValidationGapIssue]:
        contract = self._read_json(artifact_root / "migration_contract.json")
        ledger = self._read_json(artifact_root / "implementation_ledger.json")
        if not isinstance(contract, dict) or not isinstance(ledger, dict):
            return []
        implementations = {
            item.get("capabilityDecisionId"): item
            for item in ledger.get("platformImplementations", [])
            if isinstance(item, dict) and item.get("capabilityDecisionId")
        }
        migrate_node = (
            "migrate"
            if scenario_id in self.FULL_KMP_SCENARIO_IDS
            else "incremental-migrate"
        )
        blockers: list[ValidationGapIssue] = []
        for decision in contract.get("platformCapabilityDecisions", []):
            if not isinstance(decision, dict):
                continue
            route = str(decision.get("selectedRoute") or "")
            if route not in self.PRODUCTION_PLATFORM_ROUTES:
                continue
            decision_id = str(decision.get("id") or "unknown-platform-capability")
            implementation = implementations.get(decision_id)
            layer = {
                "ohos_capi": "harmony-capi",
                "arkts_bridge": "harmony-arkts-bridge",
                "hybrid_capi_arkts": "harmony-production-binding",
            }.get(route, "harmony-production-binding")
            target_refs: list[str] = []
            if isinstance(implementation, dict):
                for target in implementation.get("targets", []):
                    if isinstance(target, str):
                        target_refs.append(target)
                    elif isinstance(target, dict) and isinstance(target.get("file"), str):
                        target_refs.append(target["file"])
            missing = [
                ref for ref in target_refs
                if not self._resolve_target_ref(target_root, ref).exists()
            ]
            route_mismatch = not isinstance(implementation, dict) or (
                implementation.get("status") != "implemented"
                or implementation.get("route") != route
            )
            lower_targets = [ref.lower() for ref in target_refs]
            missing_arkts = (
                route in {"arkts_bridge", "hybrid_capi_arkts"}
                and not any(ref.endswith(".ets") for ref in lower_targets)
            )
            native_suffixes = (".c", ".cc", ".cpp", ".h", ".hpp", ".def")
            missing_capi = (
                route in {"ohos_capi", "hybrid_capi_arkts"}
                and not any(ref.endswith(native_suffixes) for ref in lower_targets)
            )
            if not (route_mismatch or not target_refs or missing or missing_arkts or missing_capi):
                continue
            problems: list[str] = []
            if route_mismatch:
                problems.append("missing or route/status-mismatched platformImplementations entry")
            if not target_refs:
                problems.append("no production target files")
            if missing:
                problems.append("declared target files do not exist")
            if missing_arkts:
                problems.append("no real ArkTS .ets bridge/host implementation")
            if missing_capi:
                problems.append("no native/CInterop linkage surface (.c/.h/.def)")
            blockers.append(
                ValidationGapIssue(
                    id=f"platform-implementation-incomplete-{self._slug(decision_id)}",
                    type="platform_capability_incomplete",
                    severity="blocker",
                    contractRef=decision_id,
                    targetRef=", ".join((missing or target_refs)[:5]),
                    evidence=f"Selected Harmony route {route} is incomplete: {', '.join(problems)}",
                    expected="A real route-matching Harmony production implementation with existing target files and runtime binding",
                    actual="; ".join(problems),
                    suggestedFixScope=(missing or target_refs)[:5],
                    rerunRequired=[migrate_node, "validate"],
                    responsibleLayer=layer,
                )
            )
        return blockers

    def _acceptance_evidence_type_blockers(
        self,
        artifact_root: Path,
        scenario_id: str,
    ) -> list[ValidationGapIssue]:
        """Reject PASS claims backed only by generic build/static evidence.

        A validation check must both match the requested execution kind and
        explicitly name the exact contract validation clause (or its stable
        acceptance/index reference). This prevents one broad Gradle invocation
        from being attached to many unrelated UI and behavior acceptances.
        """
        contract = self._read_json(artifact_root / "migration_contract.json")
        result = self._read_json(artifact_root / "validation_result.json")
        if not isinstance(contract, dict) or not isinstance(result, dict):
            return []

        checks = {
            str(item.get("id")): item
            for item in result.get("checks") or []
            if isinstance(item, dict) and item.get("id")
        }
        results = {
            str(item.get("acceptanceId")): item
            for item in result.get("acceptanceResults") or []
            if isinstance(item, dict) and item.get("acceptanceId")
        }
        migrate_node = (
            "migrate"
            if scenario_id in self.FULL_KMP_SCENARIO_IDS
            else "incremental-migrate"
        )
        blockers: list[ValidationGapIssue] = []
        for acceptance in contract.get("acceptanceItems") or []:
            if not isinstance(acceptance, dict):
                continue
            acceptance_id = str(acceptance.get("id") or "")
            acceptance_result = results.get(acceptance_id)
            if not acceptance_id or not isinstance(acceptance_result, dict):
                continue
            if str(acceptance_result.get("status") or "").strip().upper() != "PASS":
                continue

            evidence_checks: list[dict[str, Any]] = []
            for evidence_id in acceptance_result.get("evidenceIds") or []:
                check = checks.get(str(evidence_id))
                if not isinstance(check, dict):
                    continue
                if (
                    check.get("executed") is True
                    and check.get("exitCode") == 0
                    and acceptance_id in (check.get("acceptanceIds") or [])
                ):
                    evidence_checks.append(check)

            uncovered: list[str] = []
            for index, raw_clause in enumerate(acceptance.get("validation") or []):
                clause = str(raw_clause).strip()
                if ":" not in clause:
                    continue
                category = clause.split(":", 1)[0].strip().lower()
                allowed_kinds = self.VALIDATION_EVIDENCE_KINDS.get(category)
                if not allowed_kinds:
                    continue
                validation_ref = f"{acceptance_id}#validation[{index}]"
                covered = any(
                    self._check_covers_validation_clause(
                        check,
                        category,
                        allowed_kinds,
                        clause,
                        validation_ref,
                    )
                    for check in evidence_checks
                )
                if not covered:
                    uncovered.append(clause)

            if not uncovered:
                continue
            actual_checks = [
                f"{item.get('id')}:{item.get('kind')}"
                for item in evidence_checks
            ]
            blockers.append(
                ValidationGapIssue(
                    id=f"acceptance-evidence-type-mismatch-{self._slug(acceptance_id)}",
                    type="acceptance_evidence_mismatch",
                    severity="blocker",
                    contractRef=acceptance_id,
                    evidence=(
                        "PASS lacks clause-matched executed evidence for: "
                        + " | ".join(uncovered[:5])
                    ),
                    expected=(
                        "Each typed validation clause is covered by an executed, passing check "
                        "whose kind matches the clause and whose validationRefs or "
                        "validationClauses explicitly names that exact contract requirement"
                    ),
                    actual=(
                        ", ".join(actual_checks)
                        if actual_checks
                        else "No executed PASS evidence check is linked to this acceptance item"
                    ),
                    suggestedFixScope=[
                        "Add or execute targeted common tests, device UI interactions, or screenshots",
                        "Record exact validationRefs/validationClauses on the supporting check",
                    ],
                    rerunRequired=[migrate_node, "validate"],
                    responsibleLayer="validation-evidence",
                )
            )
        return blockers

    @staticmethod
    def _check_covers_validation_clause(
        check: dict[str, Any],
        category: str,
        allowed_kinds: set[str],
        clause: str,
        validation_ref: str,
    ) -> bool:
        kind = str(check.get("kind") or "").strip().lower()
        kind_matches = (
            kind in allowed_kinds
            or any(token in kind for token in allowed_kinds if len(token) >= 4)
        )
        if not kind_matches:
            return False
        if category == "screenshot":
            log_path = str(check.get("logPath") or "").lower()
            has_image_evidence = log_path.endswith(
                (".png", ".jpg", ".jpeg", ".webp", ".bmp")
            ) or any(token in kind for token in ("screenshot", "visual", "image"))
            if not has_image_evidence:
                return False
        refs = check.get("validationRefs") or []
        clauses = check.get("validationClauses") or check.get("coveredValidation") or []
        if isinstance(refs, str):
            refs = [refs]
        if isinstance(clauses, str):
            clauses = [clauses]
        return validation_ref in refs or clause in clauses

    def _target_ref_blockers(self, target_root: Path, report: ValidationGapReport) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        for issue in report.blockingIssues:
            raw_ref = (issue.targetRef or "").strip()
            if not raw_ref or not self._looks_like_path(raw_ref):
                continue
            path = self._resolve_target_ref(target_root, raw_ref)
            if path.is_file() or path.is_dir():
                continue
            blockers.append(
                ValidationGapIssue(
                    id=f"missing-target-ref-{self._slug(issue.id)}",
                    type="report_target_mismatch",
                    severity="blocker",
                    targetRef=raw_ref,
                    evidence=f"Validation issue references missing target path: {raw_ref}",
                    rerunRequired=["validate"],
                )
            )
        return blockers

    def _implementation_ledger_target_blockers(
        self,
        target_root: Path,
        artifact_root: Path,
    ) -> list[ValidationGapIssue]:
        ledger = self._read_json(artifact_root / "implementation_ledger.json")
        if not isinstance(ledger, dict):
            return []
        blockers: list[ValidationGapIssue] = []
        for index, entry in enumerate(ledger.get("entries") or [], 1):
            if not isinstance(entry, dict):
                continue
            if str(entry.get("status") or "").strip().lower() != "implemented":
                continue
            acceptance_id = str(
                entry.get("acceptanceId")
                or entry.get("id")
                or f"entry-{index}"
            )
            raw_targets = entry.get("targets") or []
            target_refs: list[str] = []
            if isinstance(raw_targets, list):
                for target in raw_targets:
                    if isinstance(target, str):
                        target_refs.append(target)
                    elif isinstance(target, dict) and isinstance(target.get("file"), str):
                        target_refs.append(target["file"])
            if not target_refs:
                blockers.append(
                    ValidationGapIssue(
                        id=f"ledger-target-missing-{self._slug(acceptance_id)}",
                        type="ledger_evidence_mismatch",
                        severity="blocker",
                        contractRef=acceptance_id,
                        evidence="Ledger marks the acceptance item implemented but declares no target file",
                        expected="At least one existing target implementation file",
                        actual="targets is empty",
                        rerunRequired=["migrate", "validate"],
                    )
                )
                continue
            missing = []
            for ref in target_refs:
                resolved = self._resolve_target_ref(target_root, ref)
                if not resolved.is_file() and not resolved.is_dir():
                    missing.append(ref)
            if missing:
                blockers.append(
                    ValidationGapIssue(
                        id=f"ledger-target-missing-{self._slug(acceptance_id)}",
                        type="ledger_evidence_mismatch",
                        severity="blocker",
                        contractRef=acceptance_id,
                        targetRef=", ".join(missing[:5]),
                        evidence=(
                            "Ledger marks the acceptance item implemented but target files are missing: "
                            + ", ".join(missing[:5])
                        ),
                        expected="Every implemented ledger target resolves to a file or directory inside the current target project",
                        actual="One or more declared target files do not exist",
                        suggestedFixScope=missing[:5],
                        rerunRequired=["migrate", "validate"],
                    )
                )
            if len(blockers) >= 20:
                break
        return blockers

    def _placeholder_blockers(self, target_root: Path, artifact_root: Path | None = None) -> list[ValidationGapIssue]:
        if not target_root.exists():
            return []
        findings: list[str] = []
        for path in self._placeholder_scan_paths(target_root, artifact_root):
            if any(part in self.IGNORED_SCAN_DIRS for part in path.parts):
                continue
            lowered_parts = {part.lower() for part in path.parts}
            if "test" in lowered_parts or any(part.endswith("test") for part in lowered_parts):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if any(pattern.search(text) for pattern in self.INCOMPLETE_CODE_PATTERNS):
                try:
                    findings.append(path.relative_to(target_root).as_posix())
                except ValueError:
                    findings.append(str(path))
            if len(findings) >= 20:
                break
        if not findings:
            return []
        return [
            ValidationGapIssue(
                id="placeholder-data-in-target",
                type="placeholder_data",
                severity="blocker",
                targetRef=", ".join(findings[:5]),
                evidence=f"Target code still contains incomplete placeholder patterns: {', '.join(findings[:5])}",
                rerunRequired=["incremental-migrate", "validate"],
            )
        ]

    def _placeholder_scan_paths(self, target_root: Path, artifact_root: Path | None) -> list[Path]:
        scoped_paths = self._scope_target_paths(artifact_root)
        if not scoped_paths:
            return sorted(
                path for path in target_root.rglob("*")
                if path.is_file() and path.suffix.lower() in self.SCANNABLE_SOURCE_SUFFIXES
            )

        paths: list[Path] = []
        seen: set[str] = set()
        for raw_path in scoped_paths:
            path = self._resolve_target_ref(target_root, raw_path)
            try:
                resolved = path.resolve()
                resolved.relative_to(target_root.resolve())
            except Exception:
                continue
            candidates = (
                [resolved]
                if resolved.is_file()
                else sorted(resolved.rglob("*"))
                if resolved.is_dir()
                else []
            )
            for candidate in candidates:
                if (
                    not candidate.is_file()
                    or candidate.suffix.lower() not in self.SCANNABLE_SOURCE_SUFFIXES
                ):
                    continue
                key = str(candidate)
                if key in seen:
                    continue
                seen.add(key)
                paths.append(candidate)
        return paths

    def _unavailable_binding_blockers(
        self,
        target_root: Path,
        artifact_root: Path | None = None,
    ) -> list[ValidationGapIssue]:
        if not target_root.exists():
            return []
        findings: list[str] = []
        for path in self._placeholder_scan_paths(target_root, artifact_root):
            lowered_parts = {part.lower() for part in path.parts}
            if "test" in lowered_parts or any(part.endswith("test") for part in lowered_parts):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if not any(pattern.search(text) for pattern in self.UNAVAILABLE_BINDING_PATTERNS):
                continue
            try:
                findings.append(path.relative_to(target_root).as_posix())
            except ValueError:
                findings.append(str(path))
            if len(findings) >= 20:
                break
        if not findings:
            return []
        return [
            ValidationGapIssue(
                id="production-unavailable-binding",
                type="production_unavailable_binding",
                severity="blocker",
                targetRef=", ".join(findings[:5]),
                evidence=(
                    "Production target code contains an always-unavailable repository/service/adapter binding: "
                    + ", ".join(findings[:5])
                ),
                expected=(
                    "Use real production wiring or a contract-owned source_derived_fallback behind the "
                    "repository/use-case replacement boundary"
                ),
                actual="The default migrated path can deterministically surface a technical unavailable error",
                suggestedFixScope=findings[:5],
                rerunRequired=["incremental-migrate", "validate"],
            )
        ]

    def _scope_target_paths(self, artifact_root: Path | None) -> list[str]:
        if artifact_root is None:
            return []
        paths: list[str] = []
        scope = self._read_json(artifact_root / "nodes" / "preflight" / "scope_binding.json")
        raw_items = scope.get("targetProjectFiles", []) if isinstance(scope, dict) else []
        if isinstance(raw_items, list):
            for item in raw_items:
                if isinstance(item, str):
                    paths.append(item)
                elif isinstance(item, dict) and isinstance(item.get("path"), str):
                    paths.append(item["path"])

        ledger = self._read_json(artifact_root / "implementation_ledger.json")
        if isinstance(ledger, dict):
            for entry in ledger.get("entries", []):
                if not isinstance(entry, dict):
                    continue
                for target in entry.get("targets", []):
                    if isinstance(target, str):
                        paths.append(target)
                    elif isinstance(target, dict) and isinstance(target.get("file"), str):
                        paths.append(target["file"])
            for implementation in ledger.get("platformImplementations", []):
                if not isinstance(implementation, dict):
                    continue
                for target in implementation.get("targets", []):
                    if isinstance(target, str):
                        paths.append(target)
                    elif isinstance(target, dict) and isinstance(target.get("file"), str):
                        paths.append(target["file"])
        return list(dict.fromkeys(paths))

    def _phase2_status_blockers(self, artifact_root: Path, report: ValidationGapReport) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        if not report.acceptedDifferences:
            logic_status_path = artifact_root / "nodes" / "phase2" / "logic_fill_status.json"
            logic_status = self._read_json(logic_status_path)
            raw_status = str((logic_status or {}).get("status") or "").strip().upper()
            if raw_status and raw_status != "COMPLETE":
                blockers.append(
                    ValidationGapIssue(
                        id="logic-fill-incomplete",
                        type="logic_incomplete",
                        severity="blocker",
                        contractRef="nodes/phase2/logic_fill_status.json",
                        evidence=f"logic_fill_status.json status is {raw_status}, not COMPLETE",
                        rerunRequired=["incremental-migrate", "validate"],
                    )
                )

            resource_status_path = artifact_root / "nodes" / "phase2" / "resource_fill_status.json"
            resource_status = self._read_json(resource_status_path)
            missing_resources = (resource_status or {}).get("missing_resources") or []
            if missing_resources:
                blockers.append(
                    ValidationGapIssue(
                        id="resource-fill-missing",
                        type="missing_resource",
                        severity="blocker",
                        contractRef="nodes/phase2/resource_fill_status.json",
                        evidence=f"resource_fill_status.json has missing_resources: {missing_resources}",
                        rerunRequired=["incremental-migrate", "validate"],
                    )
                )
        return blockers

    @staticmethod
    def _resolve_artifact_ref(artifact_root: Path, raw_path: str) -> Path:
        path = Path(raw_path).expanduser()
        if path.is_absolute():
            return path
        return artifact_root / raw_path

    @staticmethod
    def _resolve_target_ref(target_root: Path, raw_ref: str) -> Path:
        ref = raw_ref.split("#", 1)[0].strip()
        match = re.match(r"^(.*):(\d+)(?::\d+)?$", ref)
        if match:
            ref = match.group(1)
        path = Path(ref).expanduser()
        if path.is_absolute():
            return path
        return target_root / ref

    @staticmethod
    def _looks_like_path(value: str) -> bool:
        return "/" in value or value.endswith((".kt", ".java", ".kts", ".xml", ".json", ".md"))

    @staticmethod
    def _read_json(path: Path) -> Any:
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    @staticmethod
    def _format_markdown_value(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            lines: list[str] = []
            for key, item in value.items():
                lines.append(f"- `{key}`: {MigrateValidateLoopService._format_inline(item)}")
            return "\n".join(lines)
        if isinstance(value, list):
            return "\n".join(f"- {MigrateValidateLoopService._format_inline(item)}" for item in value)
        return str(value)

    @staticmethod
    def _format_inline(value: Any) -> str:
        if value in (None, ""):
            return "-"
        if isinstance(value, str):
            return value
        return f"`{json.dumps(value, ensure_ascii=False)}`"

    @staticmethod
    def _slug(value: str) -> str:
        return re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower() or "unknown"

    @staticmethod
    def _dedupe_issues(issues: list[ValidationGapIssue]) -> list[ValidationGapIssue]:
        seen: set[str] = set()
        result: list[ValidationGapIssue] = []
        for issue in issues:
            key = issue.id
            if key in seen:
                continue
            seen.add(key)
            result.append(issue)
        return result
