from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


SCRIPT = Path(__file__).resolve().parents[1] / "migration_loop.py"


class MigrationLoopTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.target = Path(self.temporary.name)
        self.migration_dir = self.target / ".a2c/kmp-migration"
        self.migration_dir.mkdir(parents=True)
        self.contract = {
            "schemaVersion": "3.0",
            "migrationTopology": {
                "orderedSliceIds": ["slice.one", "slice.two", "slice.three"],
                "layers": [["slice.one", "slice.three"], ["slice.two"]],
                "cycles": [],
            },
            "slices": [
                {
                    "id": "slice.one",
                    "dependsOn": [],
                    "acceptanceIds": ["acc.one"],
                    "gates": [{"command": "check-one"}],
                },
                {
                    "id": "slice.two",
                    "dependsOn": ["slice.one"],
                    "acceptanceIds": ["acc.two"],
                    "gates": [{"command": "check-two"}],
                },
                {
                    "id": "slice.three",
                    "dependsOn": [],
                    "acceptanceIds": ["acc.three"],
                    "gates": [{"command": "check-three"}],
                },
            ],
            "acceptanceItems": [
                {
                    "id": "acc.one",
                    "kind": "build",
                    "subjectRefs": [{"kind": "build_target", "id": "android"}],
                    "sourceEvidenceIds": ["src.one"],
                    "validation": [
                        {
                            "id": "check.acc.one",
                            "kind": "build",
                            "command": "test-one",
                            "oracle": {"type": "exit_code", "expected": 0},
                            "requiredTargets": ["android"],
                            "evidenceRequired": ["command", "exit_code", "log"],
                        }
                    ],
                },
                {
                    "id": "acc.two",
                    "kind": "build",
                    "subjectRefs": [{"kind": "build_target", "id": "android"}],
                    "sourceEvidenceIds": ["src.two"],
                    "validation": [
                        {
                            "id": "check.acc.two",
                            "kind": "build",
                            "command": "test-two",
                            "oracle": {"type": "exit_code", "expected": 0},
                            "requiredTargets": ["android"],
                            "evidenceRequired": ["command", "exit_code", "log"],
                        }
                    ],
                },
                {
                    "id": "acc.three",
                    "kind": "build",
                    "subjectRefs": [{"kind": "build_target", "id": "android"}],
                    "sourceEvidenceIds": ["src.three"],
                    "validation": [
                        {
                            "id": "check.acc.three",
                            "kind": "build",
                            "command": "test-three",
                            "oracle": {"type": "exit_code", "expected": 0},
                            "requiredTargets": ["android"],
                            "evidenceRequired": ["command", "exit_code", "log"],
                        }
                    ],
                },
            ],
        }
        self.contract_path = self.migration_dir / "migration_contract.json"
        self.write_json(self.contract_path, self.contract)
        self.validator_path = self.target / "fixture_artifact_validator.py"
        self.validator_path.write_text(
            "raise SystemExit(0)\n",
            encoding="utf-8",
        )
        self.ledger_path = self.migration_dir / "implementation_ledger.json"
        self.write_json(
            self.ledger_path,
            {
                "entries": [
                    {
                        "acceptanceId": "acc.one",
                        "sliceId": "slice.one",
                        "status": "not_started",
                    },
                    {
                        "acceptanceId": "acc.two",
                        "sliceId": "slice.two",
                        "status": "not_started",
                    },
                    {
                        "acceptanceId": "acc.three",
                        "sliceId": "slice.three",
                        "status": "not_started",
                    },
                ]
            },
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    @staticmethod
    def write_json(path: Path, document: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

    @staticmethod
    def read_json(path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8"))

    def append_ui_coverage(
        self,
        result: dict[str, Any],
        *,
        subject_id: str,
        coverage_refs: list[str],
    ) -> None:
        check = result["checks"][0]
        log_path = self.migration_dir / check["logPath"]
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(
                "A2C_UI_COVERAGE "
                + json.dumps(
                    {
                        "subjectId": subject_id,
                        "coverageRefs": coverage_refs,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        check["logSha256"] = hashlib.sha256(log_path.read_bytes()).hexdigest()

    def run_loop(self, *arguments: str) -> dict[str, Any]:
        process = self.run_loop_raw(*arguments)
        if process.returncode != 0:
            self.fail(
                f"loop command failed ({process.returncode}): "
                f"{process.stderr}\n{process.stdout}"
            )
        return json.loads(process.stdout)

    def run_loop_raw(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--target",
                str(self.target),
                *arguments,
            ],
            text=True,
            capture_output=True,
            check=False,
        )

    def set_ledger_status(self, acceptance_id: str, status: str) -> None:
        ledger = self.read_json(self.ledger_path)
        for entry in ledger["entries"]:
            if entry["acceptanceId"] == acceptance_id:
                entry["status"] = status
                break
        self.write_json(self.ledger_path, ledger)

    def slice_result(
        self,
        *,
        verdict: str,
        statuses: dict[str, str],
        failure_signature: str | None = None,
        blockers: list[dict[str, Any]] | None = None,
        proofs: list[dict[str, Any]] | None = None,
    ) -> Path:
        state = self.read_json(self.migration_dir / "execution_state.json")
        slice_id = state["activeSliceId"]
        path = (
            self.migration_dir
            / "slice-validation-results"
            / f"{slice_id}-r{state['revision']}.json"
        )
        checks: list[dict[str, Any]] = []
        check_ids_by_acceptance: dict[str, list[str]] = {}
        acceptance_by_id = {
            item["id"]: item for item in self.contract["acceptanceItems"]
        }
        for acceptance_id, status in statuses.items():
            check_ids: list[str] = []
            acceptance = acceptance_by_id[acceptance_id]
            behavior_ids = [
                ref["id"]
                for ref in acceptance.get("subjectRefs", [])
                if ref.get("kind") == "behavior"
            ]
            layout_ids = list(acceptance.get("layoutContractIds", []))
            for spec in acceptance["validation"]:
                for target in spec["requiredTargets"]:
                    check_id = f"run:{acceptance_id}:{spec['id']}:{target}"
                    check_ids.append(check_id)
                    log_path = (
                        self.migration_dir
                        / "logs"
                        / f"{check_id.replace(':', '_')}.log"
                    )
                    log_path.parent.mkdir(parents=True, exist_ok=True)
                    exit_code = 0 if status == "PASS" else 1 if status == "FAIL" else None
                    executed = status != "BLOCKED"
                    log_path.write_text(
                        f"check={check_id}\nexecuted={executed}\nexitCode={exit_code}\n",
                        encoding="utf-8",
                    )
                    check = {
                        "id": check_id,
                        "acceptanceIds": [acceptance_id],
                        "acceptanceCheckIds": [spec["id"]],
                        "kind": spec["kind"],
                        "command": spec.get("command", f"run {spec['id']}"),
                        "cwd": str(self.target),
                        "target": target,
                        "executionPhase": "compile",
                        "executed": executed,
                        "exitCode": exit_code,
                        "logPath": log_path.relative_to(self.migration_dir).as_posix(),
                        "logSha256": hashlib.sha256(log_path.read_bytes()).hexdigest(),
                    }
                    if behavior_ids:
                        check["behaviorContractIds"] = behavior_ids
                    if layout_ids:
                        check["layoutContractIds"] = layout_ids
                    checks.append(check)
            check_ids_by_acceptance[acceptance_id] = check_ids
        result = {
            "schemaVersion": "1.1",
            "contractRef": state["contractRef"],
            "stateRevision": state["revision"],
            "sliceId": slice_id,
            "verdict": verdict,
            "acceptanceResults": [
                {
                    "acceptanceId": acceptance_id,
                    "status": status,
                    "checkIds": check_ids_by_acceptance[acceptance_id],
                    "responsibleLayer": (
                        "environment" if status == "BLOCKED" else "logic"
                    ),
                    "rerunCommands": [f"rerun:{acceptance_id}"],
                }
                for acceptance_id, status in statuses.items()
            ],
            "checks": checks,
            "proofs": proofs or [],
            "externalBlockers": blockers or [],
            "failureSignature": failure_signature,
        }
        self.write_json(path, result)
        return path

    def initialize(self, max_attempts: int = 3) -> dict[str, Any]:
        return self.run_loop(
            "init",
            "--max-attempts",
            str(max_attempts),
            "--artifact-validator",
            str(self.validator_path),
        )

    def request_validation(self) -> dict[str, Any]:
        return self.run_loop(
            "request-validation",
            "--artifact-validator",
            str(self.validator_path),
        )

    def request_final_validation(self) -> dict[str, Any]:
        return self.run_loop("request-final-validation")

    def approve_active(self) -> dict[str, Any]:
        state = self.read_json(self.migration_dir / "execution_state.json")
        slice_id = state["activeSliceId"]
        acceptance_ids = next(
            item["acceptanceIds"]
            for item in self.contract["slices"]
            if item["id"] == slice_id
        )
        for acceptance_id in acceptance_ids:
            self.set_ledger_status(acceptance_id, "implemented")
        self.request_validation()
        path = self.slice_result(
            verdict="APPROVE",
            statuses={acceptance_id: "PASS" for acceptance_id in acceptance_ids},
        )
        return self.run_loop("verify-current", "--result", str(path))

    def complete_all_slices(self) -> None:
        result = self.initialize()
        self.assertEqual(result["result"], "WORK_READY")
        while result["result"] == "WORK_READY":
            result = self.approve_active()
        self.assertEqual(result["result"], "FINAL_READY")

    def test_repeated_failure_requires_replan_without_advancing(self) -> None:
        result = self.initialize(max_attempts=2)
        self.assertEqual(result["activeSliceId"], "slice.one")

        self.set_ledger_status("acc.one", "partial")
        self.request_validation()
        first = self.slice_result(
            verdict="REJECT",
            statuses={"acc.one": "FAIL"},
            failure_signature="same-failure",
        )
        result = self.run_loop("verify-current", "--result", str(first))
        self.assertEqual(result["result"], "WORK_READY")
        self.assertEqual(result["activeSliceId"], "slice.one")

        self.request_validation()
        second = self.slice_result(
            verdict="REJECT",
            statuses={"acc.one": "FAIL"},
            failure_signature="same-failure",
        )
        result = self.run_loop("verify-current", "--result", str(second))
        self.assertEqual(result["result"], "NEEDS_REPLAN")
        self.assertEqual(result["activeSliceId"], "slice.one")

        result = self.run_loop(
            "replan",
            "--strategy",
            "replace the rejected repository binding with a source-backed adapter",
        )
        self.assertEqual(result["result"], "WORK_READY")
        self.assertEqual(result["activeSliceId"], "slice.one")

    def test_stale_work_packet_is_rejected(self) -> None:
        self.initialize()
        packet_path = self.migration_dir / "work_packet.json"
        packet = self.read_json(packet_path)
        packet["stateRevision"] -= 1
        self.write_json(packet_path, packet)
        process = self.run_loop_raw("resume")
        self.assertEqual(process.returncode, 2)
        self.assertIn("work packet is stale", process.stderr)

    def test_status_reports_mapping_states_without_treating_not_started_as_blocked(self) -> None:
        self.initialize()
        ledger = self.read_json(self.ledger_path)
        ledger.update({
            "uiNodeMappings": [
                {"status": "not_started"},
                {"status": "not_started"},
                {"status": "partial"},
            ],
            "behaviorMappings": [{"status": "partial"}],
            "layoutMappings": [{"status": "implemented"}],
            "platformImplementations": [{"status": "blocked"}],
        })
        self.write_json(self.ledger_path, ledger)

        status = self.run_loop("status")

        self.assertEqual(
            {
                "not_started": 2,
                "partial": 1,
                "blocked": 0,
                "implemented": 0,
            },
            status["mappingCounts"]["uiNodeMappings"],
        )
        self.assertEqual(
            1,
            status["mappingCounts"]["platformImplementations"]["blocked"],
        )

    def test_work_packet_projects_required_check_target_matrix(self) -> None:
        self.contract["acceptanceItems"][0]["validation"][0]["requiredTargets"] = [
            "android",
            "ohosArm64",
        ]
        self.write_json(self.contract_path, self.contract)

        self.initialize()
        packet = self.read_json(self.migration_dir / "work_packet.json")

        self.assertEqual(
            [
                {
                    "acceptanceId": "acc.one",
                    "acceptanceCheckId": "check.acc.one",
                    "kind": "build",
                    "target": "android",
                },
                {
                    "acceptanceId": "acc.one",
                    "acceptanceCheckId": "check.acc.one",
                    "kind": "build",
                    "target": "ohosArm64",
                },
            ],
            packet["requiredChecks"],
        )

    def test_legacy_work_packet_without_required_checks_remains_resumable(self) -> None:
        self.initialize()
        packet_path = self.migration_dir / "work_packet.json"
        packet = self.read_json(packet_path)
        packet.pop("requiredChecks")
        self.write_json(packet_path, packet)

        result = self.run_loop("resume")

        self.assertEqual("WORK_READY", result["result"])

    def test_slice_approve_rejects_wrong_required_target(self) -> None:
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        result = self.read_json(result_path)
        result["checks"][0]["target"] = "ohosArm64"
        self.write_json(result_path, result)

        process = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual(2, process.returncode)
        self.assertIn("kind/target does not match", process.stderr)

    def test_slice_approve_rejects_tampered_raw_log(self) -> None:
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        result = self.read_json(result_path)
        log_path = self.migration_dir / result["checks"][0]["logPath"]
        log_path.write_text("tampered after validation\n", encoding="utf-8")

        process = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual(2, process.returncode)
        self.assertIn("does not match the raw log", process.stderr)

    def test_legacy_unverifiable_slice_result_requires_rerun(self) -> None:
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        result = self.read_json(result_path)
        result["schemaVersion"] = "1.0"
        self.write_json(result_path, result)

        process = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual(2, process.returncode)
        self.assertIn("legacy evidence-only results must be rerun", process.stderr)

    def test_behavior_pass_requires_complete_scoped_proof(self) -> None:
        self.contract["behaviorContracts"] = [
            {
                "id": "behavior.one",
                "knowledgeTags": [],
                "inputs": [{"name": "query"}],
                "callEdges": [{"id": "edge.load"}],
                "dataFlows": [{"id": "flow.result"}],
                "outcomes": [
                    {
                        "id": "outcome.success",
                        "effects": [{"id": "effect.render"}],
                    }
                ],
            }
        ]
        acceptance = self.contract["acceptanceItems"][0]
        acceptance["kind"] = "behavior"
        acceptance["subjectRefs"] = [{"kind": "behavior", "id": "behavior.one"}]
        acceptance["validation"][0]["kind"] = "integration-test"
        acceptance["validation"][0]["oracle"] = {
            "type": "assertion",
            "expected": True,
        }
        self.contract["slices"][0]["behaviorContractIds"] = ["behavior.one"]
        self.write_json(self.contract_path, self.contract)
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )

        missing = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual(2, missing.returncode)
        self.assertIn("requires a scoped behavior proof", missing.stderr)

        result = self.read_json(result_path)
        result["proofs"] = [
            {
                "type": "behavior",
                "subjectId": "behavior.one",
                "coverageRefs": [
                    "trigger",
                    "execution",
                    "input:query",
                    "callEdge:edge.load",
                    "dataFlow:flow.result",
                    "outcome:outcome.success",
                    "effect:effect.render",
                ],
                "checkIds": [result["checks"][0]["id"]],
            }
        ]
        self.write_json(result_path, result)

        approved = self.run_loop(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual("WORK_READY", approved["result"])

    def test_build_receipt_cannot_substitute_for_ui_proof(self) -> None:
        acceptance = self.contract["acceptanceItems"][0]
        acceptance["kind"] = "ui"
        acceptance["subjectRefs"] = [{"kind": "screen", "id": "screen.one"}]
        self.write_json(self.contract_path, self.contract)
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        missing = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual(2, missing.returncode)
        self.assertIn("requires a scoped ui proof", missing.stderr)

        result = self.read_json(result_path)
        result["proofs"] = [
            {
                "type": "ui",
                "subjectId": "screen.one",
                "coverageRefs": ["screen:screen.one"],
                "checkIds": [result["checks"][0]["id"]],
            }
        ]
        self.write_json(result_path, result)

        process = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual(2, process.returncode)
        self.assertIn(
            "must reference only ui-structure or ui-runtime checks",
            process.stderr,
        )

    def test_ui_and_layout_pass_require_scoped_proofs(self) -> None:
        acceptance = self.contract["acceptanceItems"][0]
        acceptance["kind"] = "ui"
        acceptance["subjectRefs"] = [{"kind": "screen", "id": "screen.one"}]
        acceptance["layoutContractIds"] = ["layout.one"]
        acceptance["validation"][0]["kind"] = "ui-structure"
        acceptance["validation"][0]["oracle"] = {
            "type": "node_properties",
            "expected": {"screen-root": True},
        }
        self.contract["uiContract"] = {
            "screens": [
                {
                    "id": "screen.one",
                    "root": {
                        "id": "node.one",
                        "bindings": [{"id": "binding.one"}],
                        "children": [],
                    },
                    "attachments": [],
                }
            ],
            "resources": [
                {
                    "id": "resource.one",
                    "targetPolicy": "compose_resource",
                    "usageNodeIds": ["node.one"],
                }
            ],
        }
        self.write_json(self.contract_path, self.contract)
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        missing = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual(2, missing.returncode)
        self.assertIn("requires a scoped", missing.stderr)

        result = self.read_json(result_path)
        check_id = result["checks"][0]["id"]
        result["proofs"] = [
            {
                "type": "ui",
                "subjectId": "screen.one",
                "coverageRefs": ["screen:screen.one", "node:node.one"],
                "checkIds": [check_id],
            },
            {
                "type": "layout",
                "subjectId": "layout.one",
                "coverageRefs": ["topology", "scroll-owner"],
                "checkIds": [check_id],
            },
        ]
        self.write_json(result_path, result)

        no_observed_structure = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual(2, no_observed_structure.returncode)
        self.assertIn(
            "UI evidence log does not close observed coverage",
            no_observed_structure.stderr,
        )

        self.append_ui_coverage(
            result,
            subject_id="screen.one",
            coverage_refs=["screen:screen.one", "node:node.one"],
        )
        self.write_json(result_path, result)

        approved = self.run_loop(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual("WORK_READY", approved["result"])

    def test_platform_pass_requires_scoped_runtime_proof(self) -> None:
        acceptance = self.contract["acceptanceItems"][0]
        acceptance["kind"] = "platform-host"
        acceptance["subjectRefs"] = [{"kind": "platform", "id": "cap.one"}]
        acceptance["validation"][0]["kind"] = "network-smoke"
        acceptance["validation"][0]["oracle"] = {
            "type": "runtime_probe",
            "expected": "success",
        }
        self.write_json(self.contract_path, self.contract)
        self.initialize()
        self.set_ledger_status("acc.one", "implemented")
        self.request_validation()
        result_path = self.slice_result(
            verdict="APPROVE",
            statuses={"acc.one": "PASS"},
        )
        missing = self.run_loop_raw(
            "verify-current",
            "--result",
            str(result_path),
        )
        self.assertEqual(2, missing.returncode)
        self.assertIn("requires a scoped platform proof", missing.stderr)

        result = self.read_json(result_path)
        result["proofs"] = [
            {
                "type": "platform",
                "subjectId": "cap.one",
                "coverageRefs": ["runtime-route", "observable-response"],
                "checkIds": [result["checks"][0]["id"]],
            }
        ]
        self.write_json(result_path, result)

        approved = self.run_loop(
            "verify-current",
            "--result",
            str(result_path),
        )

        self.assertEqual("WORK_READY", approved["result"])

    def test_work_packet_routes_only_active_slice_knowledge(self) -> None:
        self.contract["behaviorContracts"] = [
            {
                "id": "behavior.one",
                "knowledgeTags": ["flow-delivery", "coroutine-lifecycle"],
            },
            {
                "id": "behavior.two",
                "knowledgeTags": ["rxjava-to-flow"],
            },
        ]
        self.contract["slices"][0]["behaviorContractIds"] = ["behavior.one"]
        self.contract["slices"][0]["knowledgeTags"] = [
            "kmp-boundaries",
            "coroutine-test-determinism",
        ]
        self.contract["slices"][1]["behaviorContractIds"] = ["behavior.two"]
        self.write_json(self.contract_path, self.contract)

        self.initialize()
        packet = self.read_json(self.migration_dir / "work_packet.json")

        self.assertEqual(
            [
                "coroutine-lifecycle",
                "coroutine-test-determinism",
                "flow-delivery",
                "kmp-boundaries",
            ],
            [item["id"] for item in packet["knowledgeRefs"]],
        )
        self.assertNotIn(
            "rxjava-to-flow",
            [item["id"] for item in packet["knowledgeRefs"]],
        )
        flow_ref = next(
            item for item in packet["knowledgeRefs"]
            if item["id"] == "flow-delivery"
        )
        self.assertEqual("migration/flow-delivery.md", flow_ref["path"])
        self.assertEqual(["behavior:behavior.one"], flow_ref["reasonRefs"])

    def test_legacy_work_packet_without_knowledge_refs_remains_resumable(self) -> None:
        self.initialize()
        packet_path = self.migration_dir / "work_packet.json"
        packet = self.read_json(packet_path)
        packet.pop("knowledgeRefs")
        self.write_json(packet_path, packet)

        result = self.run_loop("resume")

        self.assertEqual("WORK_READY", result["result"])
        self.assertEqual("slice.one", result["activeSliceId"])

    def test_unsupported_contract_knowledge_tag_is_rejected(self) -> None:
        self.contract["slices"][0]["knowledgeTags"] = ["use-channel-everywhere"]
        self.write_json(self.contract_path, self.contract)

        process = self.run_loop_raw(
            "init",
            "--artifact-validator",
            str(self.validator_path),
        )

        self.assertEqual(2, process.returncode)
        self.assertIn("unsupported knowledge tags", process.stderr)

    def test_default_semantic_validator_rejects_invalid_contract_fixture(self) -> None:
        process = self.run_loop_raw("init")
        self.assertEqual(process.returncode, 2)
        self.assertIn("contract semantic validation failed", process.stderr)
        self.assertFalse((self.migration_dir / "execution_state.json").exists())

    def test_external_blocker_continues_independent_slice(self) -> None:
        self.initialize()
        self.set_ledger_status("acc.one", "blocked")
        self.request_validation()
        blocker = {
            "acceptanceId": "acc.one",
            "kind": "missing_artifact",
            "reason": "required native artifact is unavailable",
            "evidence": ["probe.log: artifact not found"],
            "unblockCondition": "publish the required artifact",
            "resumeCommands": ["probe-native-artifact"],
        }
        blocked_result = self.slice_result(
            verdict="BLOCKED",
            statuses={"acc.one": "BLOCKED"},
            blockers=[blocker],
        )
        result = self.run_loop(
            "verify-current",
            "--result",
            str(blocked_result),
        )
        self.assertEqual(result["result"], "WORK_READY")
        self.assertEqual(result["activeSliceId"], "slice.three")

        result = self.approve_active()
        self.assertEqual(result["result"], "WAITING_EXTERNAL")
        finalize = self.run_loop("can-finalize")
        self.assertEqual(finalize["result"], "WAITING_EXTERNAL")
        resumed = self.run_loop(
            "resume-external",
            "--slice",
            "slice.one",
            "--evidence",
            "artifact registry probe now resolves the required artifact",
        )
        self.assertEqual(resumed["result"], "WORK_READY")
        self.assertEqual(resumed["activeSliceId"], "slice.one")
        state = self.read_json(self.migration_dir / "execution_state.json")
        slice_one = next(
            item for item in state["sliceStates"] if item["sliceId"] == "slice.one"
        )
        self.assertEqual(slice_one["status"], "in_progress")
        self.assertEqual(slice_one["externalBlockers"], [])
        self.assertEqual(state["externalResumeHistory"][-1]["scope"], "slice")
        packet = self.read_json(self.migration_dir / "work_packet.json")
        self.assertEqual(packet["phase"], "remediation")
        self.assertEqual(packet["acceptanceIds"], ["acc.one"])

    def test_final_external_blocker_can_return_to_final_validation(self) -> None:
        self.complete_all_slices()
        self.request_final_validation()
        final = {
            "finalStatus": "BLOCKED",
            "acceptanceResults": [
                {
                    "acceptanceId": acceptance_id,
                    "status": "BLOCKED" if acceptance_id == "acc.one" else "PASS",
                    "evidenceIds": [f"final:{acceptance_id}"],
                    "ownerSlice": owner,
                }
                for acceptance_id, owner in (
                    ("acc.one", "slice.one"),
                    ("acc.two", "slice.two"),
                    ("acc.three", "slice.three"),
                )
            ],
        }
        final_path = self.migration_dir / "validation_result.json"
        self.write_json(final_path, final)
        blocked = self.run_loop(
            "apply-final-result",
            "--result",
            str(final_path),
            "--artifact-validator",
            str(self.validator_path),
        )
        self.assertEqual(blocked["result"], "WAITING_EXTERNAL")
        resumed = self.run_loop(
            "resume-external",
            "--final",
            "--evidence",
            "device and signing service are now available",
        )
        self.assertEqual(resumed["result"], "FINAL_READY")
        requested = self.request_final_validation()
        self.assertEqual(requested["result"], "FINAL_VALIDATION_REQUIRED")
        state = self.read_json(self.migration_dir / "execution_state.json")
        self.assertEqual(state["externalResumeHistory"][-1]["scope"], "final")

    def test_final_pass_is_only_complete_transition(self) -> None:
        self.complete_all_slices()
        requested = self.request_final_validation()
        self.assertEqual(requested["result"], "FINAL_VALIDATION_REQUIRED")
        resumed = self.run_loop("resume")
        self.assertEqual(resumed["result"], "FINAL_VALIDATION_REQUIRED")
        final = {
            "finalStatus": "PASS",
            "acceptanceResults": [
                {
                    "acceptanceId": acceptance_id,
                    "status": "PASS",
                    "evidenceIds": [f"final:{acceptance_id}"],
                    "ownerSlice": owner,
                }
                for acceptance_id, owner in (
                    ("acc.one", "slice.one"),
                    ("acc.two", "slice.two"),
                    ("acc.three", "slice.three"),
                )
            ],
        }
        final_path = self.migration_dir / "validation_result.json"
        self.write_json(final_path, final)
        result = self.run_loop(
            "apply-final-result",
            "--result",
            str(final_path),
            "--artifact-validator",
            str(self.validator_path),
        )
        self.assertEqual(result["result"], "COMPLETE")
        status = self.run_loop("status")
        self.assertEqual(status["workflowStatus"], "complete")

    def test_final_failure_reopens_owner_and_invalidates_dependents(self) -> None:
        self.complete_all_slices()
        requested = self.request_final_validation()
        self.assertEqual(requested["result"], "FINAL_VALIDATION_REQUIRED")
        final = {
            "finalStatus": "FAIL",
            "acceptanceResults": [
                {
                    "acceptanceId": "acc.one",
                    "status": "FAIL",
                    "evidenceIds": ["final:acc.one"],
                    "ownerSlice": "slice.one",
                },
                {
                    "acceptanceId": "acc.two",
                    "status": "PASS",
                    "evidenceIds": ["final:acc.two"],
                    "ownerSlice": "slice.two",
                },
                {
                    "acceptanceId": "acc.three",
                    "status": "PASS",
                    "evidenceIds": ["final:acc.three"],
                    "ownerSlice": "slice.three",
                },
            ],
        }
        final_path = self.migration_dir / "validation_result.json"
        self.write_json(final_path, final)
        result = self.run_loop(
            "apply-final-result",
            "--result",
            str(final_path),
            "--artifact-validator",
            str(self.validator_path),
        )
        self.assertEqual(result["result"], "WORK_READY")
        self.assertEqual(result["activeSliceId"], "slice.one")
        state = self.read_json(self.migration_dir / "execution_state.json")
        states = {item["sliceId"]: item["status"] for item in state["sliceStates"]}
        self.assertEqual(states["slice.one"], "in_progress")
        self.assertEqual(states["slice.two"], "not_started")
        self.assertEqual(states["slice.three"], "implemented")


if __name__ == "__main__":
    unittest.main()
