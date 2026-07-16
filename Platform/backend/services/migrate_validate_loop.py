from __future__ import annotations

import json
import re
from dataclasses import dataclass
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
    artifactRefs: dict[str, str] = Field(default_factory=dict)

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
        re.compile(r"\bTODO\s*\("),
        re.compile(r"\bTODO\b"),
    ]

    UNAVAILABLE_BINDING_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(r"\bNotImplementedError\s*\("),
        re.compile(r"\bUnsupportedOperationException\s*\("),
        re.compile(r"\bclass\s+Blocked\w*(?:Repository|Service|Adapter)\b"),
    ]

    IGNORED_SCAN_DIRS: ClassVar[set[str]] = {
        ".git",
        ".gradle",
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
            return ValidationGapReport.model_validate(data)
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
            if round_num < max_rounds:
                return LoopDecision("rerun_migrate", f"validation gaps require migration fix round {round_num + 1}")
            return LoopDecision("fail", "remediation_exhausted: validation gaps remain after max rounds")
        if verdict == "BLOCKED":
            return LoopDecision("block", "validation blocked")
        if verdict == "FAILED":
            return LoopDecision("fail", "validation failed")
        return LoopDecision("fail", f"validation_gap_report_invalid_verdict: {report.verdict}")

    def write_fix_request(self, report: ValidationGapReport, next_round_root: Path) -> Path:
        next_round_root.mkdir(parents=True, exist_ok=True)
        path = next_round_root / "migration_fix_request.json"
        request = MigrationFixRequest(
            round=report.round + 1,
            inputGapReport=str(next_round_root.parent / f"round-{report.round}" / "validation_gap_report.json"),
            blockingIssues=report.blockingIssues,
            scope=report.scope,
        )
        path.write_text(json.dumps(request.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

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
        verdict = report.verdict
        if any(issue.type == "production_unavailable_binding" for issue in blockers):
            verdict = "NEEDS_MIGRATION_FIX"
        elif verdict.strip().upper() == "PASSED":
            verdict = "NEEDS_MIGRATION_FIX"
        return report.model_copy(update={"verdict": verdict, "blockingIssues": merged})

    def _artifact_ref_blockers(self, artifact_root: Path, report: ValidationGapReport) -> list[ValidationGapIssue]:
        blockers: list[ValidationGapIssue] = []
        for key, raw_path in (report.artifactRefs or {}).items():
            if key not in self.ARTIFACT_REF_KEYS or not raw_path:
                continue
            path = self._resolve_artifact_ref(artifact_root, raw_path)
            if path.is_file():
                continue
            blockers.append(
                ValidationGapIssue(
                    id=f"missing-artifact-ref-{self._slug(key)}",
                    type="missing_contract",
                    severity="blocker",
                    contractRef=key,
                    evidence=f"Artifact reference does not exist: {raw_path}",
                    rerunRequired=["validate"],
                )
            )
        return blockers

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

    def _placeholder_blockers(self, target_root: Path, artifact_root: Path | None = None) -> list[ValidationGapIssue]:
        if not target_root.exists():
            return []
        findings: list[str] = []
        for path in self._placeholder_scan_paths(target_root, artifact_root):
            if any(part in self.IGNORED_SCAN_DIRS for part in path.parts):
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
            return sorted(target_root.rglob("*.kt"))

        paths: list[Path] = []
        seen: set[str] = set()
        for raw_path in scoped_paths:
            path = self._resolve_target_ref(target_root, raw_path)
            try:
                resolved = path.resolve()
                resolved.relative_to(target_root.resolve())
            except Exception:
                continue
            candidates = [resolved] if resolved.is_file() else sorted(resolved.rglob("*.kt")) if resolved.is_dir() else []
            for candidate in candidates:
                if candidate.suffix != ".kt":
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
