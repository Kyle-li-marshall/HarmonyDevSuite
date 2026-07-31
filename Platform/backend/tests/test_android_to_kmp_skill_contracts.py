from __future__ import annotations

import copy
import importlib.util
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import jsonschema
import yaml


ROOT = Path(__file__).resolve().parents[3]
ORCHESTRATOR = ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator"
VALIDATOR_PATH = ORCHESTRATOR / "scripts/validate_migration_artifacts.py"
LEDGER_UPGRADER_PATH = ORCHESTRATOR / "scripts/upgrade_implementation_ledger.py"
CHECK_RUNNER_PATH = ORCHESTRATOR / "scripts/run_validation_check.py"


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_migration_artifacts", VALIDATOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load validator: {VALIDATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_ledger_upgrader_module():
    spec = importlib.util.spec_from_file_location("upgrade_implementation_ledger", LEDGER_UPGRADER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load ledger upgrader: {LEDGER_UPGRADER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def valid_contract() -> dict:
    return {
        "schemaVersion": "3.0",
        "scope": {
            "mode": "incremental",
            "entries": ["app/src/main/java/example/AccountsFragment.kt"],
            "required": ["accounts-list"],
            "supporting": ["accounts-repository"],
            "boundaries": ["account-detail"],
            "outOfScope": ["detail-body"],
        },
        "sourceManifest": {
            "revision": {
                "kind": "working_tree",
                "value": "test-fixture",
            },
            "entryEvidenceIds": ["src.accounts.load"],
            "reachableEvidenceIds": ["src.accounts.load"],
            "closureEdges": [],
            "unresolvedReferences": [],
        },
        "sourceEvidence": [
            {
                "id": "src.accounts.load",
                "path": "app/src/main/java/example/AccountsFragment.kt",
                "kind": "kotlin",
                "sha256": "0" * 64,
                "symbol": "onRefresh",
            }
        ],
        "targetCapabilities": {
            "modules": ["composeApp"],
            "sourceSets": ["commonMain", "androidMain", "ohosMain", "commonTest"],
            "requiredTargets": ["android", "ohosArm64"],
            "buildCommands": {
                "android": "./gradlew :composeApp:compileDebugKotlinAndroid",
                "ohosArm64": "./gradlew :composeApp:compileKotlinOhosArm64",
            },
            "resourceSystem": "compose-resources",
            "navigationSystem": "existing-target-navigation",
            "executionMatrix": [
                {
                    "target": target,
                    "compile": {
                        "required": True,
                        "availability": "executable",
                        "command": command,
                        "evidenceKind": "build-log",
                        "blocker": None,
                    },
                    "package": {
                        "required": False,
                        "availability": "not_applicable",
                        "command": None,
                        "evidenceKind": "artifact",
                        "blocker": None,
                    },
                    "install": {
                        "required": False,
                        "availability": "not_applicable",
                        "command": None,
                        "evidenceKind": "device-log",
                        "blocker": None,
                    },
                    "runtime": {
                        "required": False,
                        "availability": "not_applicable",
                        "command": None,
                        "evidenceKind": "runtime-log",
                        "blocker": None,
                    },
                }
                for target, command in {
                    "android": "./gradlew :composeApp:compileDebugKotlinAndroid",
                    "ohosArm64": "./gradlew :composeApp:compileKotlinOhosArm64",
                }.items()
            ],
        },
        "uiContract": {
            "uiScope": "required",
            "screens": [
                {
                    "id": "accounts",
                    "name": "Accounts",
                    "kind": "fragment",
                    "sourceEvidenceIds": ["src.accounts.load"],
                    "root": {
                        "id": "accounts.root",
                        "name": "accountsRoot",
                        "nodeKind": "container",
                        "viewClass": "SwipeRefreshLayout",
                        "analysisStatus": "expanded",
                        "source": {
                            "primaryEvidenceId": "src.accounts.load",
                            "supportingEvidenceIds": [],
                            "origin": "code",
                            "selector": "AccountsFragment",
                            "addedByEvidenceId": None,
                        },
                        "initialVisibility": "visible",
                        "layout": {
                            "kind": "vertical",
                            "scrollable": False,
                            "size": {
                                "width": {"mode": "match_parent", "value": None},
                                "height": {"mode": "match_parent", "value": None},
                                "constraints": [],
                            },
                            "rawAttrs": {},
                            "resolvedAttrs": {},
                        },
                        "presentation": {
                            "purpose": "Displays account content",
                            "appearance": "Refreshable account list",
                            "resourceRefs": ["res.accounts.title"],
                        },
                        "bindings": [
                            {
                                "id": "binding.accounts.items",
                                "targetProperty": "items",
                                "sourceRef": "accounts",
                                "sourceEvidenceIds": ["src.accounts.load"],
                                "transform": None,
                            }
                        ],
                        "events": [],
                        "stateEffectIds": [],
                        "capabilities": {},
                        "children": [
                            {
                                "id": "accounts.refresh",
                                "name": "refreshGesture",
                                "nodeKind": "virtual",
                                "viewClass": "RefreshGesture",
                                "analysisStatus": "leaf",
                                "source": {
                                    "primaryEvidenceId": "src.accounts.load",
                                    "supportingEvidenceIds": [],
                                    "origin": "code",
                                    "selector": "onRefresh",
                                    "addedByEvidenceId": None,
                                },
                                "initialVisibility": "visible",
                                "layout": {
                                    "kind": "leaf",
                                    "scrollable": False,
                                    "size": {
                                        "width": {"mode": "runtime", "value": None},
                                        "height": {"mode": "runtime", "value": None},
                                        "constraints": [],
                                    },
                                    "rawAttrs": {},
                                    "resolvedAttrs": {},
                                },
                                "presentation": {
                                    "purpose": "Reloads accounts",
                                    "appearance": "",
                                    "resourceRefs": [],
                                },
                                "bindings": [],
                                "events": [
                                    {
                                        "id": "event.accounts.refresh",
                                        "trigger": "refresh",
                                        "handlerEvidenceIds": ["src.accounts.load"],
                                        "behaviorContractId": "behavior.accounts.load",
                                    }
                                ],
                                "stateEffectIds": [],
                                "capabilities": {},
                                "children": [],
                            }
                        ],
                    },
                    "attachments": [],
                    "stateMachineIds": ["state.accounts"],
                    "navigationIds": [],
                    "acceptanceIds": ["ac.accounts.load"],
                }
            ],
            "stateMachines": [
                {
                    "id": "state.accounts",
                    "screenId": "accounts",
                    "initialStateId": "accounts.loading",
                    "states": [
                        {
                            "id": f"accounts.{state}",
                            "effects": [],
                            "sourceEvidenceIds": ["src.accounts.load"],
                        }
                        for state in ("loading", "content", "empty", "error")
                    ],
                    "transitions": [],
                }
            ],
            "resources": [
                {
                    "id": "res.accounts.title",
                    "kind": "string",
                    "sourceRef": "string/accounts_title",
                    "sourceEvidenceIds": ["src.accounts.load"],
                    "usageNodeIds": ["accounts.root"],
                    "targetPolicy": "compose_resource",
                }
            ],
            "navigation": [],
            "layoutClosure": [],
            "criticalLayoutContracts": [],
        },
        "behaviorContracts": [
            {
                "id": "behavior.accounts.load",
                "kind": "data_load",
                "sourceEvidenceIds": ["src.accounts.load"],
                "trigger": {
                    "kind": "screen-entry",
                    "sourceNodeId": "accounts.root",
                },
                "execution": {
                    "mode": "suspend",
                    "threading": "viewModelScope with repository dispatcher",
                    "cancellation": "cancel with ViewModel scope",
                    "ordering": "loading before terminal state",
                    "retryPolicy": "manual refresh retries the load",
                    "sourceEvidenceIds": ["src.accounts.load"],
                },
                "inputs": [],
                "callEdges": [
                    {
                        "id": "call.accounts.load",
                        "fromEvidenceId": "src.accounts.load",
                        "toEvidenceId": "src.accounts.load",
                        "kind": "self-contained fixture flow",
                    }
                ],
                "dataFlows": [],
                "outcomes": [
                    {
                        "id": "outcome.accounts.content",
                        "condition": {
                            "kind": "success",
                            "expression": None,
                            "sourceEvidenceIds": ["src.accounts.load"],
                        },
                        "effects": [
                            {
                                "id": "effect.accounts.content",
                                "kind": "state_mutation",
                                "targetKind": "state",
                                "targetId": "accounts.content",
                                "operation": "replace",
                                "valueRef": "AccountsState.Content",
                                "sourceEvidenceIds": ["src.accounts.load"],
                            }
                        ],
                    }
                ],
                "acceptanceIds": ["ac.accounts.load"],
            }
        ],
        "dependencyDecisions": [
            {
                "id": "dep.retrofit",
                "dependency": "Retrofit",
                "sourceEvidenceIds": ["src.accounts.load"],
                "compatibility": "android_only",
                "decision": "replace_with_foundation_library",
                "reason": "The target already provides a verified KMP HTTP client",
                "alternativesChecked": [
                    {
                        "kind": "foundation_library",
                        "candidate": "target KMP HTTP client",
                        "outcome": "selected",
                        "evidence": "composeApp/build.gradle.kts",
                    }
                ],
                "acceptanceIds": ["ac.accounts.load", "ac.harmony.network"],
            }
        ],
        "platformContracts": [
            {
                "target": "ohosArm64",
                "host": "harmonyApp",
                "manifestPath": "harmonyApp/entry/src/main/module.json5",
                "capabilities": ["network"],
                "permissions": [
                    {
                        "capability": "network",
                        "name": "ohos.permission.INTERNET",
                        "declaration": "manifest",
                        "runtimePrompt": False,
                    }
                ],
                "windowPolicy": {
                    "mode": "fit_system_bars",
                    "systemBars": ["status", "navigation"],
                    "insetOwnership": "cmp-root",
                    "imePolicy": "resize",
                    "transitions": [],
                },
                "runtimeChecks": ["network-smoke", "window-insets"],
                "acceptanceIds": ["ac.harmony.network", "ac.harmony.window"],
            }
        ],
        "platformCapabilityDecisions": [
            {
                "id": "cap.ohos.network",
                "target": "ohosArm64",
                "capability": "network",
                "sourceEvidenceIds": ["src.accounts.load"],
                "acceptanceIds": ["ac.harmony.network"],
                "selectedRoute": "kmp_library",
                "alternativesChecked": [
                    {
                        "route": "kmp_library",
                        "candidate": "verified target HTTP client",
                        "outcome": "selected",
                        "evidence": "composeApp/build.gradle.kts",
                    }
                ],
                "sdkEvidence": {
                    "sdkVersion": "CPF-KMP-CMP 0.3.0",
                    "surface": "Ktor client on ohosArm64",
                    "symbols": ["io.ktor.client.HttpClient"],
                    "evidence": "composeApp/build.gradle.kts and resolved dependency metadata",
                },
                "implementationPlan": {
                    "commonBoundary": "AccountsRepository",
                    "ohosImplementation": "OhosHttpClientFactory",
                    "productionBinding": "AccountsRepository->KtorAccountsRepository->OhosHttpClientFactory",
                    "generatedSurfaces": [
                        "composeApp/src/ohosMain/kotlin/network/OhosHttpClientFactory.kt"
                    ],
                    "errorAndLifecycleSemantics": "Propagate transport errors and close the client with the application scope",
                },
                "runtimeChecks": ["network-smoke"],
                "runtimeVerificationRequired": True,
            }
        ],
        "slices": [
            {
                "id": "slice.accounts.load",
                "dependsOn": [],
                "acceptanceIds": ["ac.accounts.load", "ac.harmony.network", "ac.harmony.window"],
                "gates": ["common-test", "android-compile", "ohos-compile"],
            }
        ],
        "acceptanceItems": [
            {
                "id": "ac.accounts.load",
                "kind": "behavior",
                "subjectRefs": [
                    {"kind": "behavior", "id": "behavior.accounts.load"},
                    {"kind": "screen", "id": "accounts"},
                ],
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": [
                    {
                        "id": "check-spec.accounts.load",
                        "kind": "integration-test",
                        "oracle": {"type": "assertion", "expected": True},
                        "requiredTargets": ["android", "ohosArm64"],
                        "evidenceRequired": ["command", "exit_code", "test_report"],
                    }
                ],
            },
            {
                "id": "ac.harmony.network",
                "kind": "platform-host",
                "subjectRefs": [
                    {"kind": "platform", "id": "cap.ohos.network"},
                ],
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": [
                    {
                        "id": "check-spec.harmony.network",
                        "kind": "network-smoke",
                        "oracle": {"type": "runtime_probe", "expected": "success"},
                        "requiredTargets": ["ohosArm64"],
                        "evidenceRequired": ["command", "exit_code", "runtime_trace"],
                    }
                ],
            },
            {
                "id": "ac.harmony.window",
                "kind": "platform-host",
                "subjectRefs": [
                    {"kind": "build_target", "id": "ohosArm64"},
                ],
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": [
                    {
                        "id": "check-spec.harmony.window",
                        "kind": "window-insets",
                        "oracle": {"type": "runtime_probe", "expected": "content reachable"},
                        "requiredTargets": ["ohosArm64"],
                        "evidenceRequired": ["command", "exit_code", "runtime_trace"],
                    }
                ],
            },
        ],
    }


def render_root(contract: dict) -> dict:
    return contract["uiContract"]["screens"][0]["root"]


def add_source_evidence(contract: dict, item: dict) -> None:
    item.setdefault("sha256", "0" * 64)
    contract["sourceEvidence"].append(item)
    contract["sourceManifest"]["reachableEvidenceIds"].append(item["id"])


def ui_resource(
    resource_id: str,
    kind: str,
    source_ref: str,
    source_evidence_ids: list[str],
) -> dict:
    return {
        "id": resource_id,
        "kind": kind,
        "sourceRef": source_ref,
        "sourceEvidenceIds": source_evidence_ids,
        "usageNodeIds": ["accounts.root"],
        "targetPolicy": (
            "compose_structure" if kind == "layout" else "compose_resource"
        ),
    }


def acceptance_check(check_id: str, kind: str, target: str = "ohosArm64") -> dict:
    return {
        "id": check_id,
        "kind": kind,
        "oracle": {"type": "runtime_probe", "expected": "success"},
        "requiredTargets": [target],
        "evidenceRequired": ["command", "exit_code", "runtime_trace"],
    }


def materialize_non_layout_evidence(contract: dict, source_root: Path) -> None:
    for item in contract["sourceEvidence"]:
        path = source_root / item["path"]
        if path.exists() or "/res/layout/" in f"/{item['path']}":
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("// test source\n", encoding="utf-8")


def sync_source_hashes(contract: dict, source_root: Path) -> None:
    for item in contract["sourceEvidence"]:
        item["sha256"] = hashlib.sha256(
            (source_root / item["path"]).read_bytes()
        ).hexdigest()


def valid_ledger() -> dict:
    return {
        "schemaVersion": "3.1",
        "contractSchemaVersion": "3.0",
        "contractRef": "migration_contract.json",
        "uiNodeMappings": [
            {
                "nodeId": "accounts.root",
                "status": "implemented",
                "targets": [{"file": "AccountsScreen.kt", "symbol": "AccountsScreen"}],
                "mappedAttrs": [],
                "resourceMappings": [
                    {
                        "resourceId": "res.accounts.title",
                        "targetRefs": [
                            "composeApp/src/commonMain/composeResources/values/strings.xml",
                            "Res.string.accounts_title",
                        ],
                    }
                ],
                "stateHandling": "state-driven screen root",
                "gateEvidence": ["logs/build/common-test.log"],
                "coveredAcceptanceIds": ["ac.accounts.load"],
                "blockerRefs": [],
            },
            {
                "nodeId": "accounts.refresh",
                "status": "implemented",
                "targets": [{"file": "AccountsScreen.kt", "symbol": "AccountsRefresh"}],
                "mappedAttrs": [],
                "resourceMappings": [],
                "stateHandling": "refresh event delegates to the state holder",
                "gateEvidence": ["logs/build/common-test.log"],
                "coveredAcceptanceIds": ["ac.accounts.load"],
                "blockerRefs": [],
            },
        ],
        "behaviorMappings": [
            {
                "behaviorId": "behavior.accounts.load",
                "status": "implemented",
                "targets": [
                    {
                        "file": "composeApp/src/commonMain/kotlin/accounts/AccountsViewModel.kt",
                        "symbol": "AccountsViewModel.load",
                        "sourceSet": "commonMain",
                    }
                ],
                "triggerTarget": "AccountsViewModel.init/onRefresh",
                "executionTarget": "viewModelScope.launch -> repository dispatcher",
                "inputMappings": [],
                "callEdgeMappings": [
                    {
                        "callEdgeId": "call.accounts.load",
                        "fromTarget": "AccountsViewModel.load",
                        "toTarget": "AccountsRepository.load",
                    }
                ],
                "dataFlowMappings": [],
                "outcomeMappings": [
                    {
                        "outcomeId": "outcome.accounts.content",
                        "targetRef": "AccountsState.Content",
                    }
                ],
                "effectMappings": [
                    {
                        "effectId": "effect.accounts.content",
                        "targetRef": "AccountsState.Content",
                    }
                ],
                "testRefs": [
                    "composeApp/src/commonTest/kotlin/accounts/AccountsViewModelTest.kt"
                ],
                "gateEvidence": ["logs/build/common-test.log"],
                "coveredAcceptanceIds": ["ac.accounts.load"],
                "blockerRefs": [],
            }
        ],
        "layoutMappings": [],
        "platformImplementations": [
            {
                "capabilityDecisionId": "cap.ohos.network",
                "status": "implemented",
                "route": "kmp_library",
                "targets": [
                    {
                        "file": "composeApp/src/ohosMain/kotlin/network/OhosHttpClientFactory.kt",
                        "symbol": "OhosHttpClientFactory",
                        "sourceSet": "ohosMain",
                    }
                ],
                "productionBinding": "AccountsRepository->KtorAccountsRepository->OhosHttpClientFactory",
                "sdkSymbolsUsed": ["io.ktor.client.HttpClient"],
                "testRefs": ["composeApp/src/ohosTest/kotlin/network/NetworkSmokeTest.kt"],
                "gateEvidence": ["logs/runtime/network-smoke.log"],
                "coveredAcceptanceIds": ["ac.harmony.network"],
                "blockerRefs": [],
            }
        ],
        "entries": [
            {
                "acceptanceId": "ac.accounts.load",
                "sliceId": "slice.accounts.load",
                "status": "implemented",
                "targets": [
                    {
                        "file": "composeApp/src/commonMain/kotlin/accounts/AccountsViewModel.kt",
                        "symbol": "AccountsViewModel",
                        "sourceSet": "commonMain",
                    }
                ],
                "productionWiring": {
                    "implementationKind": "production",
                    "binding": "AccountsRepository->KtorAccountsRepository",
                },
                "testRefs": ["composeApp/src/commonTest/kotlin/accounts/AccountsViewModelTest.kt"],
                "gateEvidence": ["logs/build/common-test.log", "logs/build/ohos-compile.log"],
            },
            {
                "acceptanceId": "ac.harmony.network",
                "sliceId": "slice.accounts.load",
                "status": "implemented",
                "targets": [
                    {
                        "file": "composeApp/src/ohosMain/kotlin/network/OhosHttpClientFactory.kt",
                        "symbol": "OhosHttpClientFactory",
                        "sourceSet": "ohosMain",
                    }
                ],
                "productionWiring": {
                    "implementationKind": "production",
                    "binding": "AccountsRepository->KtorAccountsRepository->OhosHttpClientFactory",
                },
                "testRefs": [
                    "composeApp/src/ohosTest/kotlin/network/NetworkSmokeTest.kt"
                ],
                "gateEvidence": ["logs/runtime/network-smoke.log"],
            },
            {
                "acceptanceId": "ac.harmony.window",
                "sliceId": "slice.accounts.load",
                "status": "implemented",
                "targets": [
                    {
                        "file": "harmonyApp/entry/src/main/ets/entryability/EntryAbility.ets",
                        "symbol": "EntryAbility.onWindowStageCreate",
                        "sourceSet": "harmonyApp",
                    }
                ],
                "productionWiring": {
                    "implementationKind": "production",
                    "binding": "EntryAbility->WindowStage->ComposeViewport",
                },
                "testRefs": [
                    "composeApp/src/ohosTest/kotlin/window/WindowInsetsTest.kt"
                ],
                "gateEvidence": ["logs/runtime/window-insets.log"],
            },
        ],
    }


def valid_result() -> dict:
    return {
        "schemaVersion": "3.0",
        "contractSchemaVersion": "3.0",
        "ledgerSchemaVersion": "3.1",
        "contractRef": "migration_contract.json",
        "ledgerRef": "implementation_ledger.json",
        "finalStatus": "PASS",
        "dimensionResults": [
            {
                "dimension": "compile",
                "required": True,
                "status": "PASS",
                "evidenceIds": ["check.compile.android", "check.compile.ohos"],
            },
            {
                "dimension": "runtime",
                "required": True,
                "status": "PASS",
                "evidenceIds": ["check.network-smoke", "check.window-insets"],
            },
            {
                "dimension": "behavior",
                "required": True,
                "status": "PASS",
                "evidenceIds": ["check.common-test", "check.common-test-ohos"],
            },
        ],
        "codeAudits": [
            {
                "nodeId": "accounts.root",
                "status": "PASS",
                "targetFile": "AccountsScreen.kt",
                "targetSymbol": "AccountsScreen",
                "verifiedProperties": [
                    "binding:binding.accounts.items",
                    "resource:res.accounts.title",
                ],
                "evidenceIds": ["check.common-test"],
            },
            {
                "nodeId": "accounts.refresh",
                "status": "PASS",
                "targetFile": "AccountsScreen.kt",
                "targetSymbol": "AccountsRefresh",
                "verifiedProperties": ["event:event.accounts.refresh"],
                "evidenceIds": ["check.common-test"],
            },
        ],
        "behaviorAudits": [
            {
                "behaviorId": "behavior.accounts.load",
                "status": "PASS",
                "targetFiles": [
                    "composeApp/src/commonMain/kotlin/accounts/AccountsViewModel.kt"
                ],
                "targetSymbols": [
                    "AccountsViewModel.load",
                    "AccountsRepository.load",
                ],
                "verifiedTrigger": True,
                "verifiedExecution": True,
                "verifiedInputNames": [],
                "verifiedCallEdgeIds": ["call.accounts.load"],
                "verifiedDataFlowIds": [],
                "verifiedOutcomeIds": ["outcome.accounts.content"],
                "verifiedEffectIds": ["effect.accounts.content"],
                "evidenceIds": ["check.common-test"],
            }
        ],
        "acceptedDifferences": [],
        "layoutResults": [],
        "platformCapabilityResults": [
            {
                "capabilityDecisionId": "cap.ohos.network",
                "status": "PASS",
                "runtimeVerified": True,
                "evidenceIds": ["check.network-smoke"],
            }
        ],
        "checks": [
            {
                "id": "check.common-test",
                "acceptanceIds": ["ac.accounts.load"],
                "acceptanceCheckIds": ["check-spec.accounts.load"],
                "kind": "integration-test",
                "command": "./gradlew :composeApp:allTests",
                "cwd": ".",
                "target": "android",
                "executionPhase": "runtime",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/tests/allTests.log",
                "logSha256": "0" * 64,
                "behaviorContractIds": ["behavior.accounts.load"],
            },
            {
                "id": "check.network-smoke",
                "acceptanceIds": ["ac.harmony.network"],
                "acceptanceCheckIds": ["check-spec.harmony.network"],
                "kind": "network-smoke",
                "command": "hdc shell aa test -b example -m entry_test",
                "cwd": ".",
                "target": "ohosArm64",
                "executionPhase": "runtime",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/runtime/network-smoke.log",
                "logSha256": "0" * 64,
            },
            {
                "id": "check.window-insets",
                "acceptanceIds": ["ac.harmony.window"],
                "acceptanceCheckIds": ["check-spec.harmony.window"],
                "kind": "window-insets",
                "command": "hdc shell aa test -b example -m entry_test -s window-insets",
                "cwd": ".",
                "target": "ohosArm64",
                "executionPhase": "runtime",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/runtime/window-insets.log",
                "logSha256": "0" * 64,
            },
            {
                "id": "check.common-test-ohos",
                "acceptanceIds": ["ac.accounts.load"],
                "acceptanceCheckIds": ["check-spec.accounts.load"],
                "kind": "integration-test",
                "command": "./gradlew :composeApp:ohosArm64Test",
                "cwd": ".",
                "target": "ohosArm64",
                "executionPhase": "runtime",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/tests/ohosArm64Test.log",
                "logSha256": "0" * 64,
                "behaviorContractIds": ["behavior.accounts.load"],
            },
            {
                "id": "check.compile.android",
                "acceptanceIds": [
                    "ac.accounts.load",
                    "ac.harmony.network",
                    "ac.harmony.window",
                ],
                "acceptanceCheckIds": [],
                "kind": "build",
                "command": "./gradlew :composeApp:compileDebugKotlinAndroid",
                "cwd": ".",
                "target": "android",
                "executionPhase": "compile",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/build/android-compile.log",
                "logSha256": "0" * 64,
            },
            {
                "id": "check.compile.ohos",
                "acceptanceIds": [
                    "ac.accounts.load",
                    "ac.harmony.network",
                    "ac.harmony.window",
                ],
                "acceptanceCheckIds": [],
                "kind": "build",
                "command": "./gradlew :composeApp:compileKotlinOhosArm64",
                "cwd": ".",
                "target": "ohosArm64",
                "executionPhase": "compile",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/build/ohos-compile.log",
                "logSha256": "0" * 64,
            },
        ],
        "acceptanceResults": [
            {
                "acceptanceId": "ac.accounts.load",
                "status": "PASS",
                "evidenceIds": ["check.common-test", "check.common-test-ohos"],
                "ownerSlice": "slice.accounts.load",
            },
            {
                "acceptanceId": "ac.harmony.network",
                "status": "PASS",
                "evidenceIds": ["check.network-smoke"],
                "ownerSlice": "slice.accounts.load",
            },
            {
                "acceptanceId": "ac.harmony.window",
                "status": "PASS",
                "evidenceIds": ["check.window-insets"],
                "ownerSlice": "slice.accounts.load",
            },
        ],
    }


def accepted_fixture_contract() -> dict:
    contract = valid_contract()
    contract["dependencyDecisions"] = [
        {
            "id": "dep.newpipe.extractor",
            "dependency": "NewPipeExtractor",
            "sourceEvidenceIds": ["src.accounts.load"],
            "compatibility": "jvm_only",
            "decision": "accepted_fixture",
            "reason": "No verified KMP/OHOS extractor is available in the current scope",
            "allowedBy": "scenario_contract",
            "alternativesChecked": [
                {
                    "kind": "foundation_library",
                    "candidate": "Harmony KMP foundation catalog",
                    "outcome": "unavailable",
                    "evidence": "foundation catalog contains HTTP transport but no extractor",
                },
                {
                    "kind": "bounded_port",
                    "candidate": "Live kiosk extractor subset",
                    "outcome": "out_of_scope",
                    "evidence": "scenario explicitly assesses deterministic repository behavior",
                },
            ],
            "acceptanceIds": ["ac.accounts.load", "ac.harmony.network"],
            "preservedCapabilities": ["models", "pagination", "loading/error/empty states"],
            "missingCapabilities": ["real network requests", "site extraction"],
            "userImpact": "Content is deterministic instead of live",
            "replacementBoundary": "StreamingRepository",
        }
    ]
    platform = contract["platformCapabilityDecisions"][0]
    platform["selectedRoute"] = "blocked"
    platform["alternativesChecked"][0]["outcome"] = "unavailable"
    platform["sdkEvidence"]["symbols"] = []
    platform["runtimeVerificationRequired"] = False
    platform["blocker"] = "The contracted live extractor/network adapter is unavailable"
    platform["userImpact"] = "Live network content is not available in the assessment fixture"
    return contract


def accepted_fixture_ledger() -> dict:
    ledger = valid_ledger()
    ledger["entries"][0]["productionWiring"] = {
        "implementationKind": "accepted_fixture",
        "dependencyDecisionId": "dep.newpipe.extractor",
        "binding": "StreamingRepository->FixtureStreamingRepository",
    }
    ledger["entries"][1].update({
        "status": "blocked",
        "targets": [],
        "testRefs": [],
        "gateEvidence": [],
    })
    ledger["platformImplementations"][0].update({
        "status": "blocked",
        "route": "blocked",
        "targets": [],
        "productionBinding": "blocked by dep.newpipe.extractor",
        "sdkSymbolsUsed": [],
        "testRefs": [],
        "gateEvidence": [],
        "coveredAcceptanceIds": [],
        "blockerRefs": ["decision:cap.ohos.network"],
    })
    return ledger


def accepted_fixture_result() -> dict:
    result = valid_result()
    result["finalStatus"] = "PARTIAL"
    result["checks"] = [
        check for check in result["checks"] if check["kind"] != "network-smoke"
    ]
    result["checks"].append({
        "id": "check.network-blocked",
        "acceptanceIds": ["ac.harmony.network"],
        "acceptanceCheckIds": ["check-spec.harmony.network"],
        "kind": "network-smoke",
        "command": "hdc shell aa test -b example -m entry_test",
        "cwd": ".",
        "target": "ohosArm64",
        "executionPhase": "runtime",
        "executed": False,
        "exitCode": None,
        "logPath": "logs/runtime/network-blocked.log",
        "logSha256": "0" * 64,
    })
    result["platformCapabilityResults"][0] = {
        "capabilityDecisionId": "cap.ohos.network",
        "status": "BLOCKED",
        "runtimeVerified": False,
        "evidenceIds": ["check.network-blocked"],
    }
    result["dimensionResults"][1].update({
        "status": "BLOCKED",
        "evidenceIds": ["check.network-blocked", "check.window-insets"],
    })
    result["acceptanceResults"][1].update({
        "status": "BLOCKED",
        "evidenceIds": ["check.network-blocked"],
    })
    result["acceptedDifferences"] = [
        {
            "dependencyDecisionId": "dep.newpipe.extractor",
            "kind": "accepted_fixture",
            "missingCapabilities": ["real network requests", "site extraction"],
            "userImpact": "Content is deterministic instead of live",
            "notEvaluatedChecks": ["network-smoke"],
            "evidenceIds": ["check.common-test"],
        }
    ]
    return result


def migration_fallback_contract() -> dict:
    contract = valid_contract()
    contract["dependencyDecisions"] = [
        {
            "id": "dep.newpipe.extractor",
            "dependency": "NewPipeExtractor",
            "sourceEvidenceIds": ["src.accounts.load"],
            "compatibility": "jvm_only",
            "decision": "blocked",
            "reason": "No verified KMP/OHOS extractor is available in the current scope",
            "alternativesChecked": [
                {
                    "kind": "foundation_library",
                    "candidate": "Harmony KMP foundation catalog",
                    "outcome": "unavailable",
                    "evidence": "foundation catalog contains HTTP transport but no extractor",
                },
                {
                    "kind": "bounded_port",
                    "candidate": "Live kiosk extractor subset",
                    "outcome": "out_of_scope",
                    "evidence": "the native extractor port is a deferred production adapter",
                },
            ],
            "acceptanceIds": ["ac.accounts.load", "ac.harmony.network"],
            "migrationFallback": {
                "kind": "source_derived",
                "acceptanceIds": ["ac.accounts.load"],
                "sourceEvidenceIds": ["src.accounts.load"],
                "preservedCapabilities": ["models", "loading", "content", "empty", "error", "retry"],
                "missingCapabilities": ["real network requests", "site extraction"],
                "userImpact": "The migrated UI uses source-derived content until the native extractor is available",
                "replacementBoundary": "AccountsRepository",
                "replacementRequired": True,
            },
        }
    ]
    platform = contract["platformCapabilityDecisions"][0]
    platform["selectedRoute"] = "blocked"
    platform["alternativesChecked"][0]["outcome"] = "unavailable"
    platform["sdkEvidence"]["symbols"] = []
    platform["runtimeVerificationRequired"] = False
    platform["blocker"] = "The production extractor/native adapter is unavailable"
    platform["userImpact"] = "Live network content is unavailable until the production adapter is supplied"
    return contract


def migration_fallback_ledger() -> dict:
    ledger = valid_ledger()
    ledger["entries"][0]["productionWiring"] = {
        "implementationKind": "source_derived_fallback",
        "dependencyDecisionId": "dep.newpipe.extractor",
        "binding": "AccountsRepository->SourceDerivedAccountsRepository",
    }
    ledger["entries"][0]["productionReadiness"] = "blocked_by_dependency"
    ledger["entries"][1].update({
        "status": "blocked",
        "targets": [],
        "testRefs": [],
        "gateEvidence": [],
    })
    ledger["platformImplementations"][0].update({
        "status": "blocked",
        "route": "blocked",
        "targets": [],
        "productionBinding": "blocked by dep.newpipe.extractor",
        "sdkSymbolsUsed": [],
        "testRefs": [],
        "gateEvidence": [],
        "coveredAcceptanceIds": [],
        "blockerRefs": ["decision:cap.ohos.network"],
    })
    return ledger


def migration_fallback_result() -> dict:
    result = valid_result()
    result["finalStatus"] = "PARTIAL"
    result["checks"] = [
        check for check in result["checks"] if check["kind"] != "network-smoke"
    ]
    result["checks"].append({
        "id": "check.network-blocked",
        "acceptanceIds": ["ac.harmony.network"],
        "acceptanceCheckIds": ["check-spec.harmony.network"],
        "kind": "network-smoke",
        "command": "hdc shell aa test -b example -m entry_test",
        "cwd": ".",
        "target": "ohosArm64",
        "executionPhase": "runtime",
        "executed": False,
        "exitCode": None,
        "logPath": "logs/runtime/network-blocked.log",
        "logSha256": "0" * 64,
    })
    result["platformCapabilityResults"][0] = {
        "capabilityDecisionId": "cap.ohos.network",
        "status": "BLOCKED",
        "runtimeVerified": False,
        "evidenceIds": ["check.network-blocked"],
    }
    result["dimensionResults"][1].update({
        "status": "BLOCKED",
        "evidenceIds": ["check.network-blocked", "check.window-insets"],
    })
    result["acceptanceResults"][1].update({
        "status": "BLOCKED",
        "evidenceIds": ["check.network-blocked"],
    })
    result["migrationFallbacks"] = [
        {
            "dependencyDecisionId": "dep.newpipe.extractor",
            "kind": "source_derived_fallback",
            "missingCapabilities": ["real network requests", "site extraction"],
            "userImpact": "The migrated UI uses source-derived content until the native extractor is available",
            "notEvaluatedChecks": ["network-smoke"],
            "evidenceIds": ["check.common-test"],
            "replacementRequired": True,
        }
    ]
    return result


class MigrationArtifactValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.validator = load_validator_module()

    def test_schema_assets_exist_and_are_valid_json(self):
        for name in (
            "migration_contract.schema.json",
            "implementation_ledger.schema.json",
            "validation_result.schema.json",
        ):
            document = json.loads((ORCHESTRATOR / "assets" / name).read_text(encoding="utf-8"))
            self.assertEqual("https://json-schema.org/draft/2020-12/schema", document["$schema"])

    def test_ledger_schema_enforces_mapping_state_fields(self):
        schema = json.loads(
            (ORCHESTRATOR / "assets/implementation_ledger.schema.json").read_text(
                encoding="utf-8"
            )
        )
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.validate(valid_ledger(), schema)

        invalid = valid_ledger()
        invalid["behaviorMappings"][0].update({
            "status": "partial",
            "coveredAcceptanceIds": [],
        })
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(invalid, schema)

    def test_valid_documents_pass(self):
        self.assertEqual([], self.validator.validate_artifact("contract", valid_contract()))
        self.assertEqual([], self.validator.validate_artifact("ledger", valid_ledger()))
        self.assertEqual([], self.validator.validate_artifact("result", valid_result()))

    def test_in_scope_ui_resource_requires_usage_nodes(self):
        contract = valid_contract()
        contract["uiContract"]["resources"][0]["usageNodeIds"] = []

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any(
                "usageNodeIds must be non-empty for an in-scope UI resource"
                in error
                for error in errors
            ),
            errors,
        )

    def test_compose_resource_requires_concrete_source_ref(self):
        contract = valid_contract()
        contract["uiContract"]["resources"][0].update({
            "kind": "color",
            "sourceRef": "@color/*",
            "targetPolicy": "compose_resource",
        })

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any(
                "sourceRef must name one concrete resource for compose_resource"
                in error
                for error in errors
            ),
            errors,
        )

    def test_implemented_ui_mapping_requires_exact_resource_closure(self):
        contract = valid_contract()
        ledger = valid_ledger()
        ledger["uiNodeMappings"][0]["resourceMappings"] = []

        errors = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )

        self.assertTrue(
            any(
                "resourceMappings must exactly cover contract resources"
                in error
                for error in errors
            ),
            errors,
        )

    def test_target_resource_trace_accepts_real_compose_resource_consumer(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text("<vector />\n", encoding="utf-8")
            packaged_copy = (
                target_root
                / "harmonyApp/entry/src/main/resources/rawfile/"
                "composeResources/example.resources/drawable/stale.xml"
            )
            packaged_copy.parent.mkdir(parents=True)
            packaged_copy.write_text("<shape />\n", encoding="utf-8")
            consumer = target_root / "AccountsScreen.kt"
            consumer.write_text(
                """
                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertEqual([], errors)

    def test_target_resource_trace_rejects_vector_android_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text(
                """
                <vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="24dp"
                    android:height="24dp"
                    android:tint="?attr/colorControlNormal">
                    <path
                        android:fillColor="@color/search_icon"
                        android:pathData="M0,0h24v24h-24z" />
                </vector>
                """,
                encoding="utf-8",
            )
            consumer = target_root / "AccountsScreen.kt"
            consumer.write_text(
                """
                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertTrue(
            any(
                "unsupported Android resource/theme reference" in error
                and "?attr/colorControlNormal" in error
                for error in errors
            ),
            errors,
        )
        self.assertTrue(
            any(
                "unsupported Android resource/theme reference" in error
                and "@color/search_icon" in error
                for error in errors
            ),
            errors,
        )
        self.assertTrue(
            any(re.search(r"ic_search\.xml:\d+", error) for error in errors),
            errors,
        )

    def test_target_resource_trace_rejects_non_vector_drawable_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text(
                """
                <shape xmlns:android="http://schemas.android.com/apk/res/android">
                    <solid android:color="#FFFFFFFF" />
                </shape>
                """,
                encoding="utf-8",
            )
            consumer = target_root / "AccountsScreen.kt"
            consumer.write_text(
                """
                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertTrue(
            any(
                "must be an Android vector, not <shape>" in error
                for error in errors
            ),
            errors,
        )

    def test_target_resource_trace_rejects_character_placeholder(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text("<vector />\n", encoding="utf-8")
            (target_root / "AccountsScreen.kt").write_text(
                'fun AccountsScreen() { Text("▶") }\n',
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertTrue(
            any("text/character placeholder" in error for error in errors),
            errors,
        )

    def test_target_resource_trace_rejects_production_ui_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text("<vector />\n", encoding="utf-8")
            consumer = (
                target_root
                / "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt"
            )
            consumer.parent.mkdir(parents=True)
            consumer.write_text(
                """
                object HomeUiRegistry
                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["targets"] = [
                {
                    "file": "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt",
                    "symbol": "AccountsScreen",
                }
            ]
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertTrue(
            any("self-reporting instrumentation" in error for error in errors),
            errors,
        )

    def test_target_resource_trace_rejects_internal_resource_construction(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text("<vector />\n", encoding="utf-8")
            consumer = (
                target_root
                / "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt"
            )
            consumer.parent.mkdir(parents=True)
            consumer.write_text(
                """
                @file:OptIn(InternalResourceApi::class)

                val ManualSearchIcon = DrawableResource(
                    "drawable:ic_search",
                    setOf(ResourceItem(setOf(), "drawable/ic_search.xml", -1, -1)),
                )

                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["targets"] = [
                {
                    "file": "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt",
                    "symbol": "AccountsScreen",
                }
            ]
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertTrue(
            any(
                "bypasses generated Compose resource accessors" in error
                and "publicResClass = true" in error
                for error in errors
            ),
            errors,
        )

    def test_target_resource_trace_allows_generated_internal_resource_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            target_root = Path(tmp)
            resource_path = (
                target_root
                / "composeApp/src/commonMain/composeResources/drawable/ic_search.xml"
            )
            resource_path.parent.mkdir(parents=True)
            resource_path.write_text("<vector />\n", encoding="utf-8")
            consumer = (
                target_root
                / "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt"
            )
            consumer.parent.mkdir(parents=True)
            consumer.write_text(
                """
                data class ResourceItem(val id: String)

                fun AccountsScreen() {
                    Icon(
                        painter = painterResource(Res.drawable.ic_search),
                        contentDescription = null,
                    )
                }
                """,
                encoding="utf-8",
            )
            generated = (
                target_root
                / "composeApp/build/generated/compose/resourceGenerator/kotlin/"
                "commonResClass/Drawable0.commonMain.kt"
            )
            generated.parent.mkdir(parents=True)
            generated.write_text(
                """
                @OptIn(InternalResourceApi::class)
                val SearchIcon = DrawableResource(
                    "drawable:ic_search",
                    setOf(ResourceItem(setOf(), "drawable/ic_search.xml", -1, -1)),
                )
                """,
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["uiContract"]["resources"][0].update({
                "kind": "drawable",
                "sourceRef": "@drawable/ic_search",
            })
            ledger = valid_ledger()
            ledger["uiNodeMappings"][0]["targets"] = [
                {
                    "file": "composeApp/src/commonMain/kotlin/example/AccountsScreen.kt",
                    "symbol": "AccountsScreen",
                }
            ]
            ledger["uiNodeMappings"][0]["resourceMappings"][0]["targetRefs"] = [
                "composeApp/src/commonMain/composeResources/drawable/ic_search.xml",
                "Res.drawable.ic_search",
            ]

            errors = self.validator.validate_artifact(
                "ledger",
                ledger,
                contract=contract,
                target_root=target_root,
            )

        self.assertEqual([], errors)

    def test_not_started_mappings_are_distinct_from_blocked(self):
        contract = valid_contract()
        ledger = valid_ledger()
        for entry in ledger["entries"]:
            entry["status"] = "not_started"
            entry["targets"] = []
            entry["testRefs"] = []
            entry["gateEvidence"] = []
        for mapping in ledger["uiNodeMappings"]:
            mapping.update({
                "status": "not_started",
                "targets": [],
                "mappedAttrs": [],
                "resourceMappings": [],
                "stateHandling": "",
                "gateEvidence": [],
                "coveredAcceptanceIds": [],
                "blockerRefs": [],
            })
        ledger["behaviorMappings"][0].update({
            "status": "not_started",
            "targets": [],
            "triggerTarget": "",
            "executionTarget": "",
            "inputMappings": [],
            "callEdgeMappings": [],
            "dataFlowMappings": [],
            "outcomeMappings": [],
            "effectMappings": [],
            "testRefs": [],
            "gateEvidence": [],
            "coveredAcceptanceIds": [],
            "blockerRefs": [],
        })
        ledger["platformImplementations"][0].update({
            "status": "not_started",
            "targets": [],
            "productionBinding": "",
            "sdkSymbolsUsed": [],
            "testRefs": [],
            "gateEvidence": [],
            "coveredAcceptanceIds": [],
            "blockerRefs": [],
        })

        self.assertEqual(
            [],
            self.validator.validate_artifact("ledger", ledger, contract=contract),
        )

    def test_partial_mapping_requires_scoped_acceptance_contribution(self):
        contract = valid_contract()
        ledger = valid_ledger()
        mapping = ledger["uiNodeMappings"][0]
        mapping["status"] = "partial"
        mapping["coveredAcceptanceIds"] = []

        errors = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )

        self.assertTrue(
            any("partial mapping requires coveredAcceptanceIds" in error for error in errors),
            errors,
        )

    def test_blocked_mapping_requires_resolvable_decision_or_executed_probe(self):
        contract = migration_fallback_contract()
        ledger = migration_fallback_ledger()
        implementation = ledger["platformImplementations"][0]
        implementation["blockerRefs"] = []

        missing = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )
        self.assertTrue(
            any("blocked mapping requires blockerRefs" in error for error in missing),
            missing,
        )

        implementation["blockerRefs"] = ["decision:missing"]
        unresolved = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )
        self.assertTrue(
            any("does not resolve to a blocked contract decision" in error for error in unresolved),
            unresolved,
        )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            probe_ledger = valid_ledger()
            probe_ledger["entries"][1].update({
                "status": "blocked",
                "targets": [],
                "testRefs": [],
                "gateEvidence": [],
            })
            probe_implementation = probe_ledger["platformImplementations"][0]
            probe_implementation.update({
                "status": "blocked",
                "route": "kmp_library",
                "targets": [],
                "productionBinding": "",
                "sdkSymbolsUsed": [],
                "testRefs": [],
                "gateEvidence": [],
                "coveredAcceptanceIds": [],
                "blockerRefs": ["probe:external-probes/network.json"],
            })
            log_path = root / "logs/probes/network.log"
            log_path.parent.mkdir(parents=True)
            log_path.write_text("network service unavailable\n", encoding="utf-8")
            receipt_path = root / "external-probes/network.json"
            receipt_path.parent.mkdir(parents=True)
            receipt_path.write_text(
                json.dumps({
                    "id": "probe.network",
                    "acceptanceIds": ["ac.harmony.network"],
                    "acceptanceCheckIds": ["check-spec.harmony.network"],
                    "kind": "network-smoke",
                    "command": "probe-network",
                    "cwd": str(root),
                    "target": "ohosArm64",
                    "executionPhase": "runtime",
                    "executed": True,
                    "exitCode": 1,
                    "logPath": "logs/probes/network.log",
                    "logSha256": hashlib.sha256(log_path.read_bytes()).hexdigest(),
                }),
                encoding="utf-8",
            )
            self.assertEqual(
                [],
                self.validator.validate_artifact(
                    "ledger",
                    probe_ledger,
                    contract=valid_contract(),
                    artifact_root=root,
                ),
            )

            log_path.write_text("tampered\n", encoding="utf-8")
            tampered = self.validator.validate_artifact(
                "ledger",
                probe_ledger,
                contract=valid_contract(),
                artifact_root=root,
            )
            self.assertTrue(
                any("probe logSha256 does not match" in error for error in tampered),
                tampered,
            )

    def test_cross_slice_behavior_uses_partial_contributions(self):
        contract = valid_contract()
        new_acceptance = copy.deepcopy(contract["acceptanceItems"][0])
        new_acceptance["id"] = "ac.accounts.refresh"
        new_acceptance["validation"][0]["id"] = "check-spec.accounts.refresh"
        contract["acceptanceItems"].append(new_acceptance)
        contract["behaviorContracts"][0]["acceptanceIds"].append(
            "ac.accounts.refresh"
        )
        contract["slices"].append({
            "id": "slice.accounts.refresh",
            "dependsOn": ["slice.accounts.load"],
            "acceptanceIds": ["ac.accounts.refresh"],
            "gates": ["common-test"],
            "behaviorContractIds": ["behavior.accounts.load"],
        })
        contract["dependencyDecisions"] = [{
            "id": "dep.refresh.external",
            "decision": "blocked",
            "acceptanceIds": ["ac.accounts.refresh"],
        }]

        ledger = valid_ledger()
        new_entry = copy.deepcopy(ledger["entries"][0])
        new_entry.update({
            "acceptanceId": "ac.accounts.refresh",
            "sliceId": "slice.accounts.refresh",
            "status": "not_started",
            "targets": [],
            "testRefs": [],
            "gateEvidence": [],
        })
        ledger["entries"].append(new_entry)
        mapping = ledger["behaviorMappings"][0]
        mapping.update({
            "status": "blocked",
            "coveredAcceptanceIds": [],
            "blockerRefs": ["decision:dep.refresh.external"],
        })

        blocked = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )
        self.assertTrue(
            any("must be partial while only some acceptance contributions exist" in error for error in blocked),
            blocked,
        )

        mapping.update({
            "status": "partial",
            "coveredAcceptanceIds": ["ac.accounts.load"],
        })
        self.assertEqual(
            [],
            self.validator.validate_artifact("ledger", ledger, contract=contract),
        )

    def test_canonical_migration_artifacts_reject_visual_fields(self):
        contract = valid_contract()
        contract["uiContract"]["visualValidationRequired"] = True
        contract_errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("visualValidationRequired is not allowed" in error for error in contract_errors),
            contract_errors,
        )

        result = valid_result()
        result["dimensionResults"].append({
            "dimension": "visual",
            "required": True,
            "status": "PASS",
            "evidenceIds": ["check.common-test"],
        })
        result_errors = self.validator.validate_artifact("result", result)
        self.assertTrue(
            any("dimension is invalid" in error for error in result_errors),
            result_errors,
        )

    def test_contract_v3_rejects_free_text_core_sections(self):
        contract = valid_contract()
        contract["scope"] = "migrate accounts"
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(any("scope must be an object" in error for error in errors), errors)

        contract = valid_contract()
        contract["acceptanceItems"][0]["validation"] = ["looks good"]
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("acceptanceItems[0].validation[0] must be an object" in error for error in errors),
            errors,
        )

        contract = valid_contract()
        contract["behaviorContracts"].append({"id": "behavior.empty"})
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("behaviorContracts[1].kind is required" in error for error in errors),
            errors,
        )

    def test_contract_v3_requires_one_recursive_root_per_screen(self):
        contract = valid_contract()
        contract["uiContract"]["screens"].append({
            "id": "settings",
            "name": "Settings",
            "kind": "fragment",
            "sourceEvidenceIds": ["src.accounts.load"],
            "root": None,
            "attachments": [],
            "stateMachineIds": [],
            "navigationIds": [],
            "acceptanceIds": ["ac.accounts.load"],
        })

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("uiContract.screens[1].root must be a recursive node object" in error for error in errors),
            errors,
        )

    def test_source_manifest_rediscovers_view_binding_layout_omission(self):
        contract = valid_contract()
        with tempfile.TemporaryDirectory() as directory:
            source_root = Path(directory)
            source = source_root / "app/src/main/java/example/AccountsFragment.kt"
            source.parent.mkdir(parents=True)
            source.write_text(
                "class AccountsFragment { val binding = FragmentAccountsBinding.inflate(inflater) }\n",
                encoding="utf-8",
            )
            layout = source_root / "app/src/main/res/layout/fragment_accounts.xml"
            layout.parent.mkdir(parents=True)
            layout.write_text("<FrameLayout />\n", encoding="utf-8")
            sync_source_hashes(contract, source_root)

            errors = self.validator.validate_artifact(
                "contract",
                contract,
                source_root=source_root,
            )

        self.assertTrue(
            any(
                "discovered layout reference @fragment_accounts" in error
                and "is missing sourceEvidence" in error
                for error in errors
            ),
            errors,
        )

    def test_target_execution_matrix_covers_each_phase(self):
        contract = valid_contract()
        del contract["targetCapabilities"]["executionMatrix"][0]["package"]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("executionMatrix[0].package is required" in error for error in errors),
            errors,
        )

    def test_ledger_acceptance_ids_must_exactly_close_the_contract(self):
        contract = valid_contract()
        ledger = valid_ledger()
        ledger["entries"] = ledger["entries"][:1]

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)

        self.assertTrue(
            any("missing ledger acceptanceId: ac.harmony.network" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any("missing ledger acceptanceId: ac.harmony.window" in error for error in errors),
            errors,
        )

        extra = copy.deepcopy(ledger["entries"][0])
        extra["acceptanceId"] = "ac.uncontracted"
        ledger["entries"].append(extra)
        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)
        self.assertTrue(
            any("unknown ledger acceptanceId: ac.uncontracted" in error for error in errors),
            errors,
        )

    def test_contract_rejects_duplicate_slice_and_check_ownership(self):
        contract = valid_contract()
        contract["slices"].append({
            "id": "slice.duplicate",
            "dependsOn": ["slice.accounts.load"],
            "acceptanceIds": ["ac.accounts.load"],
            "gates": ["common-test"],
        })
        contract["acceptanceItems"][1]["validation"][0]["id"] = (
            "check-spec.accounts.load"
        )

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any(
                "acceptance item must belong to exactly one slice: ac.accounts.load"
                in error
                for error in errors
            ),
            errors,
        )
        self.assertTrue(
            any(
                "duplicate validation check id across acceptance items"
                in error
                for error in errors
            ),
            errors,
        )

    def test_result_acceptance_ids_must_exactly_close_the_contract(self):
        contract = valid_contract()
        result = valid_result()
        result["acceptanceResults"] = result["acceptanceResults"][:1]

        errors = self.validator.validate_artifact("result", result, contract=contract)

        self.assertTrue(
            any("missing acceptance result: ac.harmony.network" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any("missing acceptance result: ac.harmony.window" in error for error in errors),
            errors,
        )

        result["acceptanceResults"].append({
            "acceptanceId": "ac.uncontracted",
            "status": "PASS",
            "evidenceIds": ["check.common-test"],
            "ownerSlice": "slice.accounts.load",
        })
        errors = self.validator.validate_artifact("result", result, contract=contract)
        self.assertTrue(
            any("unknown acceptance result: ac.uncontracted" in error for error in errors),
            errors,
        )

    def test_compile_dimension_requires_each_contract_target_command(self):
        contract = valid_contract()
        result = valid_result()
        result["dimensionResults"][0]["evidenceIds"] = []

        errors = self.validator.validate_artifact("result", result, contract=contract)

        self.assertTrue(
            any("missing successful compile evidence for target android" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any("missing successful compile evidence for target ohosArm64" in error for error in errors),
            errors,
        )

        result = valid_result()
        result["checks"][4]["kind"] = "integration-test"
        errors = self.validator.validate_artifact("result", result, contract=contract)
        self.assertTrue(
            any("compile evidence must use kind build" in error for error in errors),
            errors,
        )

    def test_pass_acceptance_requires_its_typed_check_on_each_target(self):
        contract = valid_contract()
        result = valid_result()
        result["acceptanceResults"][0]["evidenceIds"] = ["check.common-test"]

        errors = self.validator.validate_artifact("result", result, contract=contract)

        self.assertTrue(
            any(
                "ac.accounts.load" in error
                and "check-spec.accounts.load" in error
                and "ohosArm64" in error
                for error in errors
            ),
            errors,
        )

        result = valid_result()
        result["checks"][0]["acceptanceCheckIds"] = ["check-spec.harmony.network"]
        errors = self.validator.validate_artifact("result", result, contract=contract)
        self.assertTrue(
            any(
                "check.common-test" in error
                and "does not belong to acceptance ac.accounts.load" in error
                for error in errors
            ),
            errors,
        )

    def test_result_pass_requires_independent_code_audits_and_dimensions(self):
        contract = valid_contract()
        result = valid_result()
        result["codeAudits"] = result["codeAudits"][:1]
        result["dimensionResults"][0]["status"] = "BLOCKED"
        result["dimensionResults"][0]["evidenceIds"] = []

        errors = self.validator.validate_artifact("result", result, contract=contract)

        self.assertTrue(
            any("missing code audit for render node: accounts.refresh" in error for error in errors),
            errors,
        )
        self.assertTrue(
            any("final PASS requires PASS dimension: compile" in error for error in errors),
            errors,
        )

    def test_ui_code_audit_requires_binding_and_resource_coverage(self):
        contract = valid_contract()
        result = valid_result()
        result["codeAudits"][0]["verifiedProperties"] = []

        errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )

        self.assertTrue(
            any(
                "attrs/state/events/bindings/resources" in error
                for error in errors
            ),
            errors,
        )

    def test_logic_requires_behavior_mapping_audit_and_dimension(self):
        contract = valid_contract()
        invalid_contract = copy.deepcopy(contract)
        del invalid_contract["behaviorContracts"][0]["callEdges"][0]["id"]
        contract_errors = self.validator.validate_artifact(
            "contract",
            invalid_contract,
        )
        self.assertTrue(
            any("callEdges[0].id is required" in error for error in contract_errors),
            contract_errors,
        )

        missing_execution_contract = copy.deepcopy(contract)
        del missing_execution_contract["behaviorContracts"][0]["execution"]
        contract_errors = self.validator.validate_artifact(
            "contract",
            missing_execution_contract,
        )
        self.assertTrue(
            any("execution is required" in error for error in contract_errors),
            contract_errors,
        )

        minimal_execution_contract = copy.deepcopy(contract)
        minimal_execution_contract["behaviorContracts"][0]["execution"] = {
            "mode": "suspend",
            "sourceEvidenceIds": ["src.accounts.load"],
        }
        self.assertEqual(
            [],
            self.validator.validate_artifact("contract", minimal_execution_contract),
        )

        ledger = valid_ledger()
        ledger["behaviorMappings"] = []

        ledger_errors = self.validator.validate_artifact(
            "ledger",
            ledger,
            contract=contract,
        )
        self.assertTrue(
            any(
                "missing behavior mapping for contract: behavior.accounts.load" in error
                for error in ledger_errors
            ),
            ledger_errors,
        )

        result = valid_result()
        result["behaviorAudits"][0]["verifiedCallEdgeIds"] = []
        result["behaviorAudits"][0]["verifiedEffectIds"] = []
        result["dimensionResults"] = [
            dimension
            for dimension in result["dimensionResults"]
            if dimension["dimension"] != "behavior"
        ]

        result_errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )
        self.assertTrue(
            any(
                "verifiedCallEdgeIds must exactly cover contract logic" in error
                for error in result_errors
            ),
            result_errors,
        )
        self.assertTrue(
            any(
                "verifiedEffectIds must exactly cover contract logic" in error
                for error in result_errors
            ),
            result_errors,
        )
        self.assertTrue(
            any(
                "behavior dimension to be required and PASS" in error
                for error in result_errors
            ),
            result_errors,
        )

        result = valid_result()
        result["behaviorAudits"][0]["verifiedExecution"] = False
        result_errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )
        self.assertTrue(
            any(
                "verifiedExecution must be true for PASS" in error
                for error in result_errors
            ),
            result_errors,
        )

        result = valid_result()
        result["checks"][0]["behaviorContractIds"] = []
        result_errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )
        self.assertTrue(
            any(
                "PASS requires executed behavior evidence matching" in error
                for error in result_errors
            ),
            result_errors,
        )

        result = valid_result()
        result["checks"][0]["kind"] = "unit-test"
        result_errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )
        self.assertTrue(
            any(
                "PASS requires executed behavior evidence matching" in error
                for error in result_errors
            ),
            result_errors,
        )

        data_contract = valid_contract()
        data_contract["behaviorContracts"][0]["dataFlows"] = [
            {
                "id": "flow.accounts.response",
                "from": "AccountsRepository.load.result",
                "to": "AccountsState.Content.items",
                "transform": "map domain accounts to UI accounts",
                "sourceEvidenceIds": ["src.accounts.load"],
            }
        ]
        data_result = valid_result()
        data_result["behaviorAudits"][0]["verifiedDataFlowIds"] = [
            "flow.accounts.response"
        ]
        data_errors = self.validator.validate_artifact(
            "result",
            data_result,
            contract=data_contract,
        )
        self.assertTrue(
            any(
                "data dimension to be required and PASS" in error
                for error in data_errors
            ),
            data_errors,
        )

        result = valid_result()
        result["behaviorAudits"] = []
        result_errors = self.validator.validate_artifact(
            "result",
            result,
            contract=contract,
        )
        self.assertTrue(
            any(
                "missing behavior audit for contract: behavior.accounts.load" in error
                for error in result_errors
            ),
            result_errors,
        )

    def test_contract_supports_topology_indexed_behavior_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shard_dir = root / "contract-shards"
            shard_dir.mkdir()
            shard_path = shard_dir / "slice.accounts.load.json"
            shard_path.write_text(
                json.dumps({
                    "behaviorContracts": [{
                        "id": "behavior.accounts.load.detail",
                        "sliceId": "slice.accounts.load",
                        "kind": "data_load",
                        "sourceEvidenceIds": ["src.accounts.load"],
                        "trigger": {
                            "kind": "screen-entry",
                            "sourceNodeId": "accounts.root",
                        },
                        "execution": {
                            "mode": "suspend",
                            "threading": "viewModelScope",
                            "cancellation": "cancel with ViewModel scope",
                            "ordering": "load detail after route input",
                            "retryPolicy": None,
                            "sourceEvidenceIds": ["src.accounts.load"],
                        },
                        "inputs": [
                            {
                                "name": "accountId",
                                "type": "String",
                                "sourceRef": "route.accountId",
                            }
                        ],
                        "callEdges": [
                            {
                                "id": "call.accounts.detail",
                                "fromEvidenceId": "src.accounts.load",
                                "toEvidenceId": "src.accounts.load",
                                "kind": "repository-call",
                            }
                        ],
                        "dataFlows": [
                            {
                                "id": "flow.accounts.detail.account-id",
                                "from": "accountId",
                                "to": "AccountsRepository.load.accountId",
                                "transform": None,
                                "sourceEvidenceIds": ["src.accounts.load"],
                            }
                        ],
                        "outcomes": [
                            {
                                "id": "outcome.accounts.detail",
                                "condition": {
                                    "kind": "success",
                                    "expression": None,
                                    "sourceEvidenceIds": ["src.accounts.load"],
                                },
                                "effects": [
                                    {
                                        "id": "effect.accounts.detail.content",
                                        "kind": "state_mutation",
                                        "targetKind": "state",
                                        "targetId": "accounts.content",
                                        "operation": "replace",
                                        "valueRef": "AccountsState.Content",
                                        "sourceEvidenceIds": ["src.accounts.load"],
                                    },
                                ],
                            }
                        ],
                        "acceptanceIds": ["ac.accounts.load"],
                    }]
                }),
                encoding="utf-8",
            )
            contract = valid_contract()
            contract["migrationTopology"] = {
                "orderedSliceIds": ["slice.accounts.load"],
                "layers": [["slice.accounts.load"]],
                "cycles": [],
            }
            contract["contractShards"] = [{
                "id": "shard.accounts.load",
                "path": "contract-shards/slice.accounts.load.json",
                "sliceIds": ["slice.accounts.load"],
            }]

            errors = self.validator.validate_artifact(
                "contract",
                contract,
                artifact_root=root,
            )

        self.assertEqual([], errors)

    def test_contract_rejects_non_topological_slice_order_and_cycles(self):
        contract = valid_contract()
        contract["acceptanceItems"].append({
            "id": "ac.foundation",
            "kind": "behavior",
            "sourceEvidenceIds": ["src.accounts.load"],
            "validation": ["common-test"],
        })
        contract["slices"] = [
            {
                "id": "slice.accounts.load",
                "dependsOn": ["slice.foundation"],
                "acceptanceIds": ["ac.accounts.load", "ac.harmony.network", "ac.harmony.window"],
                "gates": ["common-test"],
            },
            {
                "id": "slice.foundation",
                "dependsOn": ["slice.accounts.load"],
                "acceptanceIds": ["ac.foundation"],
                "gates": ["common-test"],
            },
        ]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("not topological" in error for error in errors), errors)
        self.assertTrue(any("dependency cycle" in error for error in errors), errors)

    def test_contract_requires_target_commands_and_acceptance_source_evidence(self):
        contract = valid_contract()
        contract["targetCapabilities"]["buildCommands"] = {}
        contract["acceptanceItems"][0]["sourceEvidenceIds"] = ["missing-source-id"]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("buildCommands" in error for error in errors), errors)
        self.assertTrue(any("missing-source-id" in error for error in errors), errors)

    def test_contract_rejects_non_semantic_behavior_ui_and_platform_checks(self):
        contract = valid_contract()
        behavior_check = contract["acceptanceItems"][0]["validation"][0]
        behavior_check["kind"] = "build"
        behavior_check["oracle"] = {"type": "exit_code", "expected": 0}

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("behavior requires" in error and "semantic oracle" in error for error in errors),
            errors,
        )

        contract = valid_contract()
        ui_acceptance = contract["acceptanceItems"][0]
        ui_acceptance["kind"] = "ui"
        ui_acceptance["validation"][0]["kind"] = "build"
        ui_acceptance["validation"][0]["oracle"] = {
            "type": "exit_code",
            "expected": 0,
        }

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("UI requires" in error and "semantic oracle" in error for error in errors),
            errors,
        )

        contract = valid_contract()
        network_check = contract["acceptanceItems"][1]["validation"][0]
        network_check["oracle"] = {"type": "exit_code", "expected": 0}

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any(
                "network-smoke" in error
                and "runtime_probe oracle" in error
                for error in errors
            ),
            errors,
        )

    def test_contract_requires_xml_evidence_when_android_layout_is_declared(self):
        contract = valid_contract()
        contract["uiContract"]["resources"].append(
            ui_resource(
                "res.accounts.layout",
                "layout",
                "@layout/fragment_accounts",
                ["src.accounts.load"],
            )
        )

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("no concrete res/layout/*.xml" in error for error in errors), errors)

        add_source_evidence(contract, {
            "id": "src.accounts.strings",
            "path": "app/src/main/res/values/strings.xml",
            "kind": "resource",
        })
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(any("no concrete res/layout/*.xml" in error for error in errors), errors)

        add_source_evidence(contract, {
            "id": "src.accounts.layout",
            "path": "app/src/main/res/layout/fragment_accounts.xml",
            "kind": "layout",
            "symbol": "@layout/fragment_accounts",
        })
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("screen roots/attachments have no node backed by" in error for error in errors),
            errors,
        )

        root = render_root(contract)
        root["source"] = {
            "primaryEvidenceId": "src.accounts.layout",
            "supportingEvidenceIds": ["src.accounts.load"],
            "origin": "xml",
            "selector": "@id/accounts_root",
            "addedByEvidenceId": None,
        }
        contract["uiContract"]["layoutClosure"] = [{
            "evidenceId": "src.accounts.layout",
            "role": "screen_root",
            "discoveredFromEvidenceId": None,
            "renderNodeIds": ["accounts.root"],
            "status": "mapped",
            "reason": "",
        }]
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("rawAttrs must capture source XML layout attributes" in error for error in errors),
            errors,
        )

        render_root(contract)["layout"]["rawAttrs"] = {
            "android:layout_width": "match_parent",
            "android:layout_height": "match_parent",
        }
        self.assertEqual([], self.validator.validate_artifact("contract", contract))

        with tempfile.TemporaryDirectory() as directory:
            source_root = Path(directory)
            layout = source_root / "app/src/main/res/layout/fragment_accounts.xml"
            layout.parent.mkdir(parents=True)
            layout.write_text(
                """<androidx.swiperefreshlayout.widget.SwipeRefreshLayout
                xmlns:android="http://schemas.android.com/apk/res/android"
                android:id="@+id/accounts_root"
                android:layout_width="match_parent"
                android:layout_height="match_parent" />""",
                encoding="utf-8",
            )
            materialize_non_layout_evidence(contract, source_root)
            sync_source_hashes(contract, source_root)
            render_root(contract)["layout"]["rawAttrs"] = {"placeholder": True}
            errors = self.validator.validate_artifact(
                "contract",
                contract,
                source_root=source_root,
            )
            self.assertTrue(any("exactly match source XML attrs" in error for error in errors), errors)

            render_root(contract)["layout"]["rawAttrs"] = {
                "android:layout_width": "match_parent",
                "android:layout_height": "match_parent",
            }
            self.assertEqual(
                [],
                self.validator.validate_artifact(
                    "contract",
                    contract,
                    source_root=source_root,
                ),
            )

    def test_drawable_xml_does_not_declare_android_layout(self):
        contract = valid_contract()
        contract["uiContract"]["resources"].append(
            ui_resource(
                "res.accounts.panel",
                "drawable",
                "@drawable/bg_panel",
                ["src.accounts.load"],
            )
        )
        render_root(contract)["presentation"]["resourceRefs"].append(
            "res.accounts.panel"
        )

        self.assertEqual([], self.validator.validate_artifact("contract", contract))

    def test_layout_closure_rejects_omitted_xml_child(self):
        contract = valid_contract()
        contract["uiContract"]["resources"].append(
            ui_resource(
                "res.accounts.layout",
                "layout",
                "@layout/fragment_accounts",
                ["src.accounts.layout"],
            )
        )
        add_source_evidence(contract, {
            "id": "src.accounts.layout",
            "path": "app/src/main/res/layout/fragment_accounts.xml",
            "kind": "layout",
        })
        root = render_root(contract)
        root["source"] = {
            "primaryEvidenceId": "src.accounts.layout",
            "supportingEvidenceIds": ["src.accounts.load"],
            "origin": "xml",
            "selector": "@id/accounts_root",
            "addedByEvidenceId": None,
        }
        root["layout"]["rawAttrs"] = {
            "android:layout_width": "match_parent",
            "android:layout_height": "match_parent",
        }
        contract["uiContract"]["layoutClosure"] = [{
            "evidenceId": "src.accounts.layout",
            "role": "screen_root",
            "discoveredFromEvidenceId": None,
            "renderNodeIds": ["accounts.root"],
            "status": "mapped",
            "reason": "",
        }]
        with tempfile.TemporaryDirectory() as directory:
            source_root = Path(directory)
            layout = source_root / "app/src/main/res/layout/fragment_accounts.xml"
            layout.parent.mkdir(parents=True)
            layout.write_text(
                """<LinearLayout
                xmlns:android="http://schemas.android.com/apk/res/android"
                android:id="@+id/accounts_root"
                android:layout_width="match_parent"
                android:layout_height="match_parent">
                  <TextView
                    android:id="@+id/accounts_title"
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content" />
                </LinearLayout>""",
                encoding="utf-8",
            )
            materialize_non_layout_evidence(contract, source_root)
            sync_source_hashes(contract, source_root)

            errors = self.validator.validate_artifact(
                "contract",
                contract,
                source_root=source_root,
            )

        self.assertTrue(any("is missing source XML nodes: @id/accounts_title" in error for error in errors), errors)

    def test_mapped_layout_cannot_defer_transitive_include(self):
        contract = valid_contract()
        contract["uiContract"]["resources"].append(
            ui_resource(
                "res.accounts.layout",
                "layout",
                "@layout/fragment_accounts",
                ["src.accounts.layout"],
            )
        )
        add_source_evidence(contract, {
            "id": "src.accounts.layout",
            "path": "app/src/main/res/layout/fragment_accounts.xml",
            "kind": "layout",
        })
        add_source_evidence(contract, {
            "id": "src.accounts.header",
            "path": "app/src/main/res/layout/accounts_header.xml",
            "kind": "layout",
        })
        root = render_root(contract)
        root["source"] = {
            "primaryEvidenceId": "src.accounts.layout",
            "supportingEvidenceIds": ["src.accounts.load"],
            "origin": "xml",
            "selector": "@id/accounts_root",
            "addedByEvidenceId": None,
        }
        root["layout"]["rawAttrs"] = {
            "android:layout_width": "match_parent",
            "android:layout_height": "match_parent",
        }
        include_node = copy.deepcopy(root["children"][0])
        include_node.update({
            "id": "accounts.header.include",
            "name": "include",
            "viewClass": "include",
            "source": {
                "primaryEvidenceId": "src.accounts.layout",
                "supportingEvidenceIds": [],
                "origin": "xml",
                "selector": "/LinearLayout[1]/include[1]",
                "addedByEvidenceId": None,
            },
            "layout": {
                "kind": "leaf",
                "scrollable": False,
                "size": {
                    "width": {"mode": "unknown", "value": None},
                    "height": {"mode": "unknown", "value": None},
                    "constraints": [],
                },
                "rawAttrs": {"layout": "@layout/accounts_header"},
                "resolvedAttrs": {},
            },
            "presentation": {
                "purpose": "include",
                "appearance": "include",
                "resourceRefs": [],
            },
            "bindings": [],
            "events": [],
            "stateEffectIds": [],
            "capabilities": {},
            "children": [],
        })
        root["children"] = [include_node]
        contract["uiContract"]["layoutClosure"] = [
            {
                "evidenceId": "src.accounts.layout",
                "role": "screen_root",
                "discoveredFromEvidenceId": None,
                "renderNodeIds": ["accounts.root", "accounts.header.include"],
                "status": "mapped",
                "reason": "",
            },
            {
                "evidenceId": "src.accounts.header",
                "role": "include",
                "discoveredFromEvidenceId": "src.accounts.layout",
                "renderNodeIds": [],
                "status": "out_of_scope",
                "reason": "deferred include",
            },
        ]

        with tempfile.TemporaryDirectory() as directory:
            source_root = Path(directory)
            main_layout = source_root / "app/src/main/res/layout/fragment_accounts.xml"
            header_layout = source_root / "app/src/main/res/layout/accounts_header.xml"
            main_layout.parent.mkdir(parents=True)
            main_layout.write_text(
                """<LinearLayout
                xmlns:android="http://schemas.android.com/apk/res/android"
                android:id="@+id/accounts_root"
                android:layout_width="match_parent"
                android:layout_height="match_parent">
                  <include layout="@layout/accounts_header" />
                </LinearLayout>""",
                encoding="utf-8",
            )
            header_layout.write_text(
                """<TextView
                xmlns:android="http://schemas.android.com/apk/res/android"
                android:layout_width="match_parent"
                android:layout_height="wrap_content" />""",
                encoding="utf-8",
            )
            materialize_non_layout_evidence(contract, source_root)
            sync_source_hashes(contract, source_root)
            errors = self.validator.validate_artifact(
                "contract",
                contract,
                source_root=source_root,
            )

        self.assertTrue(
            any(
                "includes @layout/accounts_header, but the included layout is not mapped"
                in error
                for error in errors
            ),
            errors,
        )

    def test_contract_requires_structured_source_backed_render_tree(self):
        contract = valid_contract()
        contract["uiContract"]["screens"][0]["root"] = [
            "AccountsScreen",
            "  refreshButton -> onRefresh",
        ]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("recursive node object, not prose or an array" in error for error in errors),
            errors,
        )

    def test_render_tree_capability_references_must_close(self):
        contract = valid_contract()
        root = render_root(contract)
        root["presentation"]["resourceRefs"].append("res.missing")
        root["layout"]["size"]["constraints"].append({
            "kind": "below",
            "targetNodeId": "node.missing",
            "value": None,
        })
        root["capabilities"] = {
            "list": {
                "layoutKind": "single_column",
                "itemSurfaceIds": ["surface.missing.row"],
                "pagination": None,
                "refresh": False,
                "emptyStateId": "state.missing.empty",
            },
            "tabs": {
                "items": [
                    {
                        "id": "tab.accounts",
                        "titleRef": "res.accounts.title",
                        "contentSurfaceId": "surface.missing.tab",
                        "sourceEvidenceIds": ["src.accounts.load"],
                    }
                ],
                "titleSource": "resource",
                "sticky": True,
                "switchMethods": ["click", "swipe"],
            },
        }

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("missing UI resource: res.missing" in error for error in errors), errors)
        self.assertTrue(any("missing render node: node.missing" in error for error in errors), errors)
        self.assertTrue(any("surface.missing.row" in error for error in errors), errors)
        self.assertTrue(any("surface.missing.tab" in error for error in errors), errors)
        self.assertTrue(any("missing UI state: state.missing.empty" in error for error in errors), errors)

        contract = valid_contract()
        render_root(contract)["children"] = ["accounts.refresh"]
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any("uiContract.screens[0].root.children[0] must be an object" in error for error in errors),
            errors,
        )

    def test_render_tree_events_require_existing_behavior_contract(self):
        contract = valid_contract()
        event = render_root(contract)["children"][0]["events"][0]
        event["behaviorContractId"] = "behavior.missing"

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("references missing behavior contract: behavior.missing" in error for error in errors),
            errors,
        )

    def test_ledger_requires_complete_ui_node_mappings(self):
        contract = valid_contract()
        ledger = valid_ledger()
        ledger["uiNodeMappings"] = ledger["uiNodeMappings"][:1]

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)

        self.assertTrue(
            any("missing UI node mapping for render node: accounts.refresh" in error for error in errors),
            errors,
        )

        ledger = valid_ledger()
        render_root(contract)["layout"]["rawAttrs"] = {"android:padding": "16dp"}
        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)
        self.assertTrue(any("mappedAttrs must exactly cover" in error for error in errors), errors)

    def test_critical_layout_contract_requires_source_and_acceptance_closure(self):
        contract = valid_contract()
        contract["uiContract"]["criticalLayoutContracts"] = [
            {
                "id": "layout.accounts.bottom-tabs",
                "screenId": "accounts",
                "kind": "viewport_anchor",
                "subjects": ["accounts.tabs"],
                "sourceEvidenceIds": ["src.accounts.load"],
                "acceptanceIds": ["ac.accounts.load"],
                "targetRequirements": ["tabs stay anchored to the viewport bottom"],
                "forbiddenPatterns": ["tabs as an ordinary child of a vertically scrolling Column"],
                "stateRules": [],
                "variants": [],
            }
        ]
        contract["acceptanceItems"][0]["layoutContractIds"] = ["layout.accounts.bottom-tabs"]
        contract["acceptanceItems"][0]["validation"].append({
            "id": "check-spec.accounts.layout",
            "kind": "ui-structure",
            "oracle": {
                "type": "node_properties",
                "expected": "tabs remain viewport-anchored",
            },
            "requiredTargets": ["android", "ohosArm64"],
            "evidenceRequired": [
                "command",
                "exit_code",
                "semantics_tree",
            ],
        })

        self.assertEqual([], self.validator.validate_artifact("contract", contract))

        contract["acceptanceItems"][0]["layoutContractIds"] = []
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(any("layout.accounts.bottom-tabs" in error and "acceptance" in error for error in errors), errors)

    def test_ledger_requires_one_mapping_per_critical_layout_contract(self):
        contract = valid_contract()
        contract["uiContract"]["criticalLayoutContracts"] = [
            {
                "id": "layout.accounts.bottom-tabs",
                "screenId": "accounts",
                "kind": "viewport_anchor",
                "subjects": ["accounts.tabs"],
                "sourceEvidenceIds": ["src.accounts.load"],
                "acceptanceIds": ["ac.accounts.load"],
                "targetRequirements": ["tabs stay anchored to the viewport bottom"],
                "forbiddenPatterns": [],
                "stateRules": [],
                "variants": [],
            }
        ]
        contract["acceptanceItems"][0]["layoutContractIds"] = ["layout.accounts.bottom-tabs"]
        ledger = valid_ledger()

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)
        self.assertTrue(any("missing layout mapping" in error for error in errors), errors)

        ledger["layoutMappings"] = [
            {
                "layoutContractId": "layout.accounts.bottom-tabs",
                "status": "implemented",
                "targets": [
                    {
                        "file": "composeApp/src/commonMain/kotlin/accounts/AccountsScreen.kt",
                        "symbol": "AccountsScreen",
                        "sourceSet": "commonMain",
                    }
                ],
                "mechanism": "Scaffold bottomBar with content padding reserved once",
                "stateHandling": [],
                "variantHandling": [],
                "scrollHandling": "selected tab content owns vertical scrolling",
                "gateEvidence": ["logs/ui/accounts-layout-audit.log"],
                "coveredAcceptanceIds": ["ac.accounts.load"],
                "blockerRefs": [],
            }
        ]
        self.assertEqual([], self.validator.validate_artifact("ledger", ledger, contract=contract))

    def test_implemented_layout_mapping_must_cover_state_rules_and_variants(self):
        contract = valid_contract()
        contract["uiContract"]["criticalLayoutContracts"] = [
            {
                "id": "layout.accounts.channel-row",
                "screenId": "accounts",
                "kind": "adaptive_variant",
                "subjects": ["channel.avatar", "channel.uploader", "channel.stats"],
                "sourceEvidenceIds": ["src.accounts.load"],
                "acceptanceIds": ["ac.accounts.load"],
                "targetRequirements": ["channel and stats stay in one bounded row"],
                "forbiddenPatterns": ["channel and stats rendered as separate vertical sections"],
                "stateRules": [
                    {
                        "id": "rule.channel.visible",
                        "when": "content is loaded",
                        "result": "channel row is visible",
                        "sourceEvidenceIds": ["src.accounts.load"],
                    }
                ],
                "variants": [
                    {
                        "id": "variant.channel.with-subchannel",
                        "when": "subChannelName is present",
                        "targetRequirements": ["render overlaid subchannel and uploader avatars"],
                        "sourceEvidenceIds": ["src.accounts.load"],
                    }
                ],
            }
        ]
        contract["acceptanceItems"][0]["layoutContractIds"] = ["layout.accounts.channel-row"]
        ledger = valid_ledger()
        ledger["layoutMappings"] = [
            {
                "layoutContractId": "layout.accounts.channel-row",
                "status": "implemented",
                "targets": [{"file": "AccountsScreen.kt", "symbol": "ChannelRow", "sourceSet": "commonMain"}],
                "mechanism": "bounded Row with Box avatar stack and end-aligned stats",
                "stateHandling": [],
                "variantHandling": [],
                "scrollHandling": "row does not own scrolling",
                "gateEvidence": ["logs/ui/channel-row.log"],
                "coveredAcceptanceIds": ["ac.accounts.load"],
                "blockerRefs": [],
            }
        ]

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)
        self.assertTrue(any("rule.channel.visible" in error for error in errors), errors)
        self.assertTrue(any("variant.channel.with-subchannel" in error for error in errors), errors)

        mapping = ledger["layoutMappings"][0]
        mapping["stateHandling"] = [
            {
                "sourceRuleId": "rule.channel.visible",
                "target": "AccountsScreen.kt#ChannelRow",
                "mechanism": "UiState.Content conditional composition",
            }
        ]
        mapping["variantHandling"] = [
            {
                "variantId": "variant.channel.with-subchannel",
                "target": "AccountsScreen.kt#ChannelAvatar",
                "mechanism": "Box with bottom-end secondary avatar",
            }
        ]
        self.assertEqual([], self.validator.validate_artifact("ledger", ledger, contract=contract))

    def test_final_pass_requires_executed_layout_contract_evidence(self):
        contract = valid_contract()
        contract["uiContract"]["criticalLayoutContracts"] = [
            {
                "id": "layout.accounts.bottom-tabs",
                "screenId": "accounts",
                "kind": "viewport_anchor",
                "subjects": ["accounts.tabs"],
                "sourceEvidenceIds": ["src.accounts.load"],
                "acceptanceIds": ["ac.accounts.load"],
                "targetRequirements": ["tabs stay anchored to the viewport bottom"],
                "forbiddenPatterns": [],
                "stateRules": [],
                "variants": [],
            }
        ]
        contract["acceptanceItems"][0]["layoutContractIds"] = ["layout.accounts.bottom-tabs"]
        result = valid_result()

        errors = self.validator.validate_artifact("result", result, contract=contract)
        self.assertTrue(any("layout.accounts.bottom-tabs" in error for error in errors), errors)

        result["checks"].append(
            {
                "id": "check.accounts-layout",
                "acceptanceIds": ["ac.accounts.load"],
                "acceptanceCheckIds": [],
                "layoutContractIds": ["layout.accounts.bottom-tabs"],
                "kind": "ui-structure",
                "command": "./gradlew :composeApp:verifyAccountsLayout",
                "cwd": ".",
                "target": "android",
                "executionPhase": "runtime",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/ui/accounts-layout-audit.log",
                "logSha256": "0" * 64,
            }
        )
        result["layoutResults"] = [
            {
                "layoutContractId": "layout.accounts.bottom-tabs",
                "status": "PASS",
                "evidenceIds": ["check.accounts-layout"],
            }
        ]
        self.assertEqual([], self.validator.validate_artifact("result", result, contract=contract))

    def test_harmony_network_and_window_host_contract_is_required(self):
        contract = valid_contract()
        contract["platformContracts"][0]["permissions"] = []
        contract["platformContracts"][0]["windowPolicy"] = {"mode": "unspecified"}
        contract["platformContracts"][0]["runtimeChecks"] = []

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("ohos.permission.INTERNET" in error for error in errors), errors)
        self.assertTrue(any("windowPolicy" in error for error in errors), errors)
        self.assertTrue(any("network-smoke" in error for error in errors), errors)
        self.assertTrue(any("window-insets" in error for error in errors), errors)

    def test_harmony_capability_requires_one_evidence_backed_route_decision(self):
        contract = valid_contract()
        contract["platformCapabilityDecisions"] = []

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("missing platform capability decision for ohosArm64/network" in error for error in errors),
            errors,
        )

    def test_harmony_capability_accepts_installed_sdk_capi_route(self):
        contract = valid_contract()
        decision = contract["platformCapabilityDecisions"][0]
        decision["selectedRoute"] = "ohos_capi"
        decision["alternativesChecked"][0].update({
            "route": "ohos_capi",
            "candidate": "NetStack native HTTP API",
            "evidence": "${OHOS_SDK}/native/sysroot/usr/include/network/netstack",
        })
        decision["sdkEvidence"].update({
            "surface": "OHOS NetStack native API",
            "symbols": ["OH_Http_Create", "OH_Http_Request"],
            "evidence": "${OHOS_SDK}/native/sysroot/usr/include/network/netstack/net_http.h",
        })
        decision["implementationPlan"].update({
            "ohosImplementation": "NetStackHttpClient",
            "productionBinding": "AccountsRepository->NetStackHttpClient->OH_Http_Request",
            "generatedSurfaces": [
                "composeApp/src/nativeInterop/cinterop/netstack.def",
                "composeApp/src/ohosMain/kotlin/network/NetStackHttpClient.kt",
            ],
        })

        ledger = valid_ledger()
        ledger["platformImplementations"][0].update({
            "route": "ohos_capi",
            "targets": [
                {
                    "file": "composeApp/src/nativeInterop/cinterop/netstack.def",
                    "symbol": "OH_Http_Request",
                    "sourceSet": "ohosArm64Main",
                },
                {
                    "file": "composeApp/src/ohosMain/kotlin/network/NetStackHttpClient.kt",
                    "symbol": "NetStackHttpClient",
                    "sourceSet": "ohosMain",
                },
            ],
            "productionBinding": "AccountsRepository->NetStackHttpClient->OH_Http_Request",
            "sdkSymbolsUsed": ["OH_Http_Create", "OH_Http_Request"],
        })

        self.assertEqual([], self.validator.validate_artifact("contract", contract))
        self.assertEqual(
            [],
            self.validator.validate_artifact("ledger", ledger, contract=contract),
        )

        ledger["platformImplementations"][0]["targets"] = [
            ledger["platformImplementations"][0]["targets"][1]
        ]
        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)
        self.assertTrue(any("CInterop linkage" in error for error in errors), errors)

    def test_harmony_route_rejects_expect_actual_as_the_production_binding(self):
        contract = valid_contract()
        contract["platformCapabilityDecisions"][0]["implementationPlan"][
            "productionBinding"
        ] = "expect/actual"

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("production actual beyond the boundary" in error for error in errors), errors)

    def test_arkts_route_requires_real_ets_implementation_target(self):
        contract = valid_contract()
        decision = contract["platformCapabilityDecisions"][0]
        decision["selectedRoute"] = "arkts_bridge"
        decision["alternativesChecked"][0]["route"] = "arkts_bridge"
        ledger = valid_ledger()
        implementation = ledger["platformImplementations"][0]
        implementation["route"] = "arkts_bridge"

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)

        self.assertTrue(any("ArkTS bridge .ets surface" in error for error in errors), errors)

    def test_final_pass_requires_platform_runtime_verification(self):
        contract = valid_contract()
        result = valid_result()
        result["platformCapabilityResults"][0]["runtimeVerified"] = False
        result["checks"][1]["executed"] = False
        result["checks"][1]["exitCode"] = None

        errors = self.validator.validate_artifact("result", result, contract=contract)

        self.assertTrue(any("runtime verification" in error for error in errors), errors)
        self.assertTrue(any("zero-exit runtime check" in error for error in errors), errors)

    def test_harmony_fullscreen_requires_source_backed_enter_exit_transitions(self):
        contract = valid_contract()
        policy = contract["platformContracts"][0]["windowPolicy"]
        policy["fullscreenSupport"] = True

        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(any("fullscreenSupport is ambiguous" in error for error in errors), errors)

        policy.pop("fullscreenSupport")
        policy["transitions"] = [
            {
                "phase": "enter",
                "trigger": "player_enter_fullscreen",
                "layoutFullScreen": True,
                "visibleSystemBars": [],
                "orientation": "landscape",
                "sourceEvidenceIds": ["src.accounts.load"],
            },
            {
                "phase": "exit",
                "trigger": "player_exit_fullscreen",
                "layoutFullScreen": False,
                "visibleSystemBars": ["status", "navigation"],
                "orientation": "restore",
                "sourceEvidenceIds": ["src.accounts.load"],
            },
        ]
        contract["platformContracts"][0]["runtimeChecks"].append("window-fullscreen-transition")
        contract["acceptanceItems"][2]["validation"].append(
            acceptance_check(
                "check-spec.harmony.fullscreen",
                "window-fullscreen-transition",
            )
        )

        self.assertEqual([], self.validator.validate_artifact("contract", contract))

    def test_harmony_fullscreen_rejects_missing_restore_or_runtime_check(self):
        contract = valid_contract()
        contract["platformContracts"][0]["windowPolicy"]["transitions"] = [
            {
                "phase": "enter",
                "trigger": "player_enter_fullscreen",
                "layoutFullScreen": True,
                "visibleSystemBars": [],
                "orientation": "landscape",
                "sourceEvidenceIds": ["src.accounts.load"],
            }
        ]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("both enter and exit" in error for error in errors), errors)
        self.assertTrue(any("window-fullscreen-transition" in error for error in errors), errors)

    def test_final_pass_requires_executed_harmony_fullscreen_transition(self):
        contract = valid_contract()
        contract["platformContracts"][0]["windowPolicy"]["transitions"] = [
            {
                "phase": "enter",
                "trigger": "player_enter_fullscreen",
                "layoutFullScreen": True,
                "visibleSystemBars": [],
                "orientation": "landscape",
                "sourceEvidenceIds": ["src.accounts.load"],
            },
            {
                "phase": "exit",
                "trigger": "player_exit_fullscreen",
                "layoutFullScreen": False,
                "visibleSystemBars": ["status", "navigation"],
                "orientation": "restore",
                "sourceEvidenceIds": ["src.accounts.load"],
            },
        ]
        contract["platformContracts"][0]["runtimeChecks"].append("window-fullscreen-transition")
        contract["acceptanceItems"][2]["validation"].append(
            acceptance_check(
                "check-spec.harmony.fullscreen",
                "window-fullscreen-transition",
            )
        )

        errors = self.validator.validate_artifact("result", valid_result(), contract=contract)

        self.assertTrue(any("requires an executed window-fullscreen-transition" in error for error in errors), errors)

    def test_implemented_ledger_rejects_production_stub_and_missing_tests(self):
        ledger = valid_ledger()
        ledger["entries"][0]["productionWiring"] = {
            "implementationKind": "stub",
            "binding": "AccountsRepository->StubAccountsRepository",
        }
        ledger["entries"][0]["testRefs"] = []

        errors = self.validator.validate_artifact("ledger", ledger)

        self.assertTrue(any("production" in error.lower() and "stub" in error.lower() for error in errors), errors)
        self.assertTrue(any("testRefs" in error for error in errors), errors)

    def test_contract_accepts_only_evidence_backed_fixture_fallback(self):
        contract = accepted_fixture_contract()
        self.assertEqual([], self.validator.validate_artifact("contract", contract))

        contract["dependencyDecisions"][0]["alternativesChecked"][0]["outcome"] = "available"
        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("available alternative" in error for error in errors), errors)

    def test_contract_rejects_fixture_without_explicit_reporting_fields(self):
        contract = accepted_fixture_contract()
        decision = contract["dependencyDecisions"][0]
        decision.pop("missingCapabilities")
        decision.pop("userImpact")

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("missingCapabilities" in error for error in errors), errors)
        self.assertTrue(any("userImpact" in error for error in errors), errors)

    def test_authorized_fixture_ledger_passes_with_sibling_contract(self):
        completed = self._run_bundle_cli(
            contract=accepted_fixture_contract(),
            ledger=accepted_fixture_ledger(),
            result=accepted_fixture_result(),
            kind="ledger",
        )

        self.assertEqual(0, completed.returncode, completed.stdout + completed.stderr)

    def test_unapproved_fixture_ledger_is_rejected(self):
        completed = self._run_bundle_cli(
            contract=valid_contract(),
            ledger=accepted_fixture_ledger(),
            result=valid_result(),
            kind="ledger",
        )

        self.assertNotEqual(0, completed.returncode)
        self.assertIn("not authorized", completed.stdout)

    def test_source_derived_migration_fallback_keeps_ui_renderable_but_not_production_ready(self):
        contract = migration_fallback_contract()
        ledger = migration_fallback_ledger()
        result = migration_fallback_result()

        self.assertEqual([], self.validator.validate_artifact("contract", contract))
        self.assertEqual([], self.validator.validate_artifact("ledger", ledger, contract=contract))
        self.assertEqual(
            [],
            self.validator.validate_artifact("result", result, contract=contract, ledger=ledger),
        )

    def test_source_derived_migration_fallback_requires_explicit_binding_and_readiness(self):
        contract = migration_fallback_contract()
        ledger = migration_fallback_ledger()
        ledger["entries"][0].pop("productionReadiness")
        ledger["entries"][0]["productionWiring"]["binding"] = (
            "AccountsRepository->BlockedRepository(NotImplementedError)"
        )

        errors = self.validator.validate_artifact("ledger", ledger, contract=contract)

        self.assertTrue(any("productionReadiness" in error for error in errors), errors)
        self.assertTrue(any("technical unavailable" in error for error in errors), errors)

    def test_source_derived_migration_fallback_cannot_claim_platform_host_capability(self):
        contract = migration_fallback_contract()
        contract["dependencyDecisions"][0]["migrationFallback"]["acceptanceIds"].append(
            "ac.harmony.network"
        )

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(any("cannot cover platform-host" in error for error in errors), errors)

    def test_source_derived_migration_fallback_cannot_be_reported_as_final_pass(self):
        contract = migration_fallback_contract()
        ledger = migration_fallback_ledger()
        result = migration_fallback_result()
        result["finalStatus"] = "PASS"

        errors = self.validator.validate_artifact("result", result, contract=contract, ledger=ledger)

        self.assertTrue(any("source-derived migration fallback" in error for error in errors), errors)

    def test_pass_requires_fixture_difference_and_rejects_fake_network_smoke(self):
        accepted_result = self._run_bundle_cli(
            contract=accepted_fixture_contract(),
            ledger=accepted_fixture_ledger(),
            result=accepted_fixture_result(),
            kind="result",
        )
        self.assertEqual(0, accepted_result.returncode, accepted_result.stdout + accepted_result.stderr)

        inconsistent = accepted_fixture_result()
        inconsistent["acceptedDifferences"][0]["missingCapabilities"] = ["different capability"]
        inconsistent_report = self._run_bundle_cli(
            contract=accepted_fixture_contract(),
            ledger=accepted_fixture_ledger(),
            result=inconsistent,
            kind="result",
        )
        self.assertNotEqual(0, inconsistent_report.returncode)
        self.assertIn("must match the contract", inconsistent_report.stdout)

        result = accepted_fixture_result()
        result["acceptedDifferences"] = []
        missing_report = self._run_bundle_cli(
            contract=accepted_fixture_contract(),
            ledger=accepted_fixture_ledger(),
            result=result,
            kind="result",
        )
        self.assertNotEqual(0, missing_report.returncode)
        self.assertIn("accepted difference", missing_report.stdout)

        result = accepted_fixture_result()
        result["checks"].append({
            "id": "check.network-smoke",
            "acceptanceIds": ["ac.harmony.network"],
            "kind": "network-smoke",
            "command": "curl https://example.invalid",
            "executed": True,
            "exitCode": 0,
            "logPath": "logs/network-smoke.log",
            "logSha256": "0" * 64,
        })
        false_network = self._run_bundle_cli(
            contract=accepted_fixture_contract(),
            ledger=accepted_fixture_ledger(),
            result=result,
            kind="result",
        )
        self.assertNotEqual(0, false_network.returncode)
        self.assertIn("notEvaluatedChecks", false_network.stdout)

    def test_pass_rejects_unexecuted_or_failed_evidence(self):
        result = valid_result()
        result["checks"][0]["executed"] = False
        result["checks"][0]["exitCode"] = None

        errors = self.validator.validate_artifact("result", result)

        self.assertTrue(any("PASS" in error and "executed" in error for error in errors), errors)

    def test_bundle_rejects_missing_command_logs(self):
        completed = self._run_bundle_cli(
            contract=valid_contract(),
            ledger=valid_ledger(),
            result=valid_result(),
            kind="result",
            materialize_logs=False,
        )

        self.assertNotEqual(0, completed.returncode)
        self.assertIn("logPath does not exist", completed.stdout)

    def test_check_runner_records_command_exit_and_log_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log_path = root / "logs/check.log"
            output_path = root / "checks/check.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(CHECK_RUNNER_PATH),
                    "--id",
                    "check.runner",
                    "--acceptance-id",
                    "ac.accounts.load",
                    "--acceptance-check-id",
                    "check-spec.accounts.load",
                    "--kind",
                    "integration-test",
                    "--target",
                    "android",
                    "--phase",
                    "runtime",
                    "--cwd",
                    str(root),
                    "--artifact-root",
                    str(root),
                    "--log",
                    "logs/check.log",
                    "--output",
                    "checks/check.json",
                    "--",
                    sys.executable,
                    "-c",
                    "print('runner-ok')",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            check = json.loads(output_path.read_text(encoding="utf-8"))
            actual_digest = hashlib.sha256(log_path.read_bytes()).hexdigest()

        self.assertEqual(0, completed.returncode, completed.stdout + completed.stderr)
        self.assertTrue(check["executed"])
        self.assertEqual(0, check["exitCode"])
        self.assertEqual("android", check["target"])
        self.assertEqual(actual_digest, check["logSha256"])

    def test_status_values_match_the_canonical_schemas(self):
        ledger = valid_ledger()
        ledger["entries"][0]["status"] = "done"
        result = valid_result()
        result["finalStatus"] = "PASSED"

        self.assertTrue(any("status" in error for error in self.validator.validate_artifact("ledger", ledger)))
        self.assertTrue(any("finalStatus" in error for error in self.validator.validate_artifact("result", result)))

    def test_reviewed_knowledge_tags_require_source_backed_execution_semantics(self):
        contract = valid_contract()
        behavior = contract["behaviorContracts"][0]
        behavior["knowledgeTags"] = [
            "flow-delivery",
            "coroutine-lifecycle",
            "retry-backpressure",
        ]
        behavior["execution"].update(
            {
                "scopeOwner": "AccountsViewModel lifecycle",
                "delivery": "state",
                "inactiveSubscriberPolicy": "replay",
                "replayCount": 1,
                "backpressure": "latest refresh cancels the replaceable read",
                "callbackCleanup": "not applicable",
            }
        )
        contract["slices"][0]["behaviorContractIds"] = [behavior["id"]]
        contract["slices"][0]["knowledgeTags"] = [
            "kmp-boundaries",
            "coroutine-test-determinism",
        ]

        self.assertEqual(
            [],
            self.validator.validate_artifact("contract", contract),
        )

        behavior["execution"].pop("inactiveSubscriberPolicy")
        errors = self.validator.validate_artifact("contract", contract)
        self.assertTrue(
            any(
                "inactiveSubscriberPolicy is required for knowledge tag flow-delivery"
                in error
                for error in errors
            ),
            errors,
        )

    def test_unknown_migration_knowledge_tag_is_rejected(self):
        contract = valid_contract()
        contract["slices"][0]["knowledgeTags"] = ["always-use-channel"]

        errors = self.validator.validate_artifact("contract", contract)

        self.assertTrue(
            any("unsupported tag: always-use-channel" in error for error in errors),
            errors,
        )

    def test_cli_returns_nonzero_for_invalid_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            document = valid_ledger()
            document["entries"][0]["productionWiring"]["implementationKind"] = "fake"
            path.write_text(json.dumps(document), encoding="utf-8")

            completed = subprocess.run(
                [sys.executable, str(VALIDATOR_PATH), "--kind", "ledger", str(path)],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertNotEqual(0, completed.returncode)
        self.assertIn("fake", completed.stdout.lower())

    def _run_bundle_cli(
        self,
        *,
        contract: dict,
        ledger: dict,
        result: dict,
        kind: str,
        materialize_logs: bool = True,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = copy.deepcopy(result)
            if materialize_logs:
                for check in result.get("checks", []):
                    if not isinstance(check, dict) or not check.get("logPath"):
                        continue
                    log_path = root / check["logPath"]
                    log_path.parent.mkdir(parents=True, exist_ok=True)
                    log_path.write_text(
                        f"{check.get('id', 'check')} evidence\n",
                        encoding="utf-8",
                    )
                    check["logSha256"] = hashlib.sha256(
                        log_path.read_bytes()
                    ).hexdigest()
            paths = {
                "contract": root / "migration_contract.json",
                "ledger": root / "implementation_ledger.json",
                "result": root / "validation_result.json",
            }
            paths["contract"].write_text(json.dumps(contract), encoding="utf-8")
            paths["ledger"].write_text(json.dumps(ledger), encoding="utf-8")
            paths["result"].write_text(json.dumps(result), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(VALIDATOR_PATH), "--kind", kind, str(paths[kind])],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_legacy_ledger_upgrade_uses_v3_and_downgrades_unproven_implementation(self):
        upgrader = load_ledger_upgrader_module()
        legacy = {
            "schemaVersion": "1.0",
            "acceptanceItems": [
                {
                    "id": "ac.accounts.load",
                    "slice": "slice.accounts.load",
                    "status": "implemented",
                    "targetFiles": ["composeApp/src/commonMain/Accounts.kt"],
                    "targetSymbols": ["AccountsViewModel"],
                    "sourceSet": "commonMain",
                    "productionWiring": {
                        "implementationKind": "sample",
                        "binding": "AccountsRepository->SampleAccountsRepository",
                    },
                    "tests": [],
                    "gateLogs": ["logs/build/android.log"],
                }
            ],
        }

        upgraded = upgrader.upgrade_ledger_document(legacy, valid_contract())

        self.assertEqual("3.1", upgraded["schemaVersion"])
        self.assertEqual("3.0", upgraded["contractSchemaVersion"])
        self.assertEqual("migration_contract.json", upgraded["contractRef"])
        self.assertEqual("partial", upgraded["entries"][0]["status"])
        self.assertEqual("sample", upgraded["entries"][0]["productionWiring"]["implementationKind"])
        self.assertEqual([], self.validator.validate_artifact("ledger", upgraded))

    def test_v2_ledger_upgrade_preserves_existing_mappings(self):
        upgrader = load_ledger_upgrader_module()
        ledger = valid_ledger()
        ledger["schemaVersion"] = "2.0"
        ledger["contractSchemaVersion"] = "2.0"
        original_node_mappings = copy.deepcopy(ledger["uiNodeMappings"])
        original_entries = copy.deepcopy(ledger["entries"])

        upgraded = upgrader.upgrade_ledger_document(ledger, valid_contract())

        self.assertEqual("3.1", upgraded["schemaVersion"])
        self.assertEqual("3.0", upgraded["contractSchemaVersion"])
        self.assertEqual(original_node_mappings, upgraded["uiNodeMappings"])
        self.assertEqual(original_entries, upgraded["entries"])

    def test_ledger_upgrade_reclassifies_unproven_blocked_mapping_as_not_started(self):
        upgrader = load_ledger_upgrader_module()
        ledger = valid_ledger()
        mapping = ledger["uiNodeMappings"][0]
        mapping["status"] = "blocked"
        mapping.pop("coveredAcceptanceIds")
        mapping.pop("blockerRefs")
        ledger["entries"][0]["productionWiring"]["note"] = "legacy non-canonical note"

        upgraded = upgrader.upgrade_ledger_document(ledger, valid_contract())
        upgraded_mapping = upgraded["uiNodeMappings"][0]

        self.assertEqual("not_started", upgraded_mapping["status"])
        self.assertEqual([], upgraded_mapping["coveredAcceptanceIds"])
        self.assertEqual([], upgraded_mapping["blockerRefs"])
        self.assertEqual([], upgraded_mapping["targets"])
        self.assertEqual("", upgraded_mapping["stateHandling"])
        self.assertNotIn(
            "note",
            upgraded["entries"][0]["productionWiring"],
        )
        schema = json.loads(
            (ORCHESTRATOR / "assets/implementation_ledger.schema.json").read_text(
                encoding="utf-8"
            )
        )
        jsonschema.validate(upgraded, schema)
        self.assertEqual(
            [],
            self.validator.validate_artifact(
                "ledger",
                upgraded,
                contract=valid_contract(),
            ),
        )


class SkillStructureTests(unittest.TestCase):
    def test_visual_alignment_is_a_standalone_scenario(self):
        config_root = ROOT / "Platform/backend/config"
        catalog = yaml.safe_load(
            (config_root / "scenarios.yaml").read_text(encoding="utf-8")
        )
        scenarios = [
            yaml.safe_load(path.read_text(encoding="utf-8"))["scenario"]
            for pattern in catalog["includes"]
            for path in sorted(config_root.glob(pattern))
        ]
        by_id = {scenario["id"]: scenario for scenario in scenarios}

        for scenario_id in (
            "full-migration-android-to-kmp",
            "full-migration-android-to-kmp-validate-loop",
        ):
            skills = {
                node.get("agent", {}).get("skill")
                for node in by_id[scenario_id]["pipeline"]["nodes"]
            }
            self.assertNotIn("kmp-ui-visual-aligner-node", skills)

        visual_nodes = by_id["kmp-ui-visual-align-debug"]["pipeline"]["nodes"]
        self.assertEqual(1, len(visual_nodes))
        self.assertEqual(
            "${workflow.inputs.ui-visual-align_skill}",
            visual_nodes[0]["agent"]["skill"],
        )
        visual_inputs = by_id["kmp-ui-visual-align-debug"]["pipeline"]["inputs"]
        self.assertEqual(
            "kmp-ui-visual-aligner-node",
            visual_inputs["ui-visual-align_skill"]["default"],
        )

    def test_v2_team_skills_have_one_authoritative_role_set(self):
        teams = {
            "android-project-analyst-team": {
                "source-closure-analyzer",
                "target-capability-analyzer",
                "behavior-contract-analyzer",
                "migration-slice-planner",
            },
            "android-to-kmp-migrator-team": {
                "dependency-resolver",
                "logic-implementer",
                "ui-implementer",
                "slice-gate",
            },
            "kmp-test-validator-team": {
                "contract-checker",
                "static-migration-auditor",
                "build-test-runner",
                "ui-evidence-runner",
                "gap-router",
            },
        }

        for team_name, expected_roles in teams.items():
            with self.subTest(team=team_name):
                root = ROOT / "Skills/android-to-kmp" / team_name
                skill = (root / "SKILL.md").read_text(encoding="utf-8")
                frontmatter = yaml.safe_load(skill.split("---", 2)[1])
                packaged_roles = {path.stem for path in (root / "roles").glob("*.md")}

                self.assertEqual({"name", "description"}, set(frontmatter))
                self.assertEqual(expected_roles, packaged_roles)
                for role_id in expected_roles:
                    self.assertIn(f"`{role_id}`", skill)
                for required_file in ("workflow.md", "bind.md", "dependencies.yaml"):
                    self.assertTrue((root / required_file).is_file(), required_file)
                self.assertFalse((root / "MIGRATION.md").exists(), "MIGRATION.md")

                for required_section in ("## Workflow", "## Roles", "## Files"):
                    self.assertIn(required_section, skill)
                workflow = (root / "workflow.md").read_text(encoding="utf-8")
                for required_section in (
                    "## Overview",
                    "## Detailed Steps",
                    "## Acceptance Criteria",
                    "```mermaid",
                ):
                    self.assertIn(required_section, workflow)

                bind = (root / "bind.md").read_text(encoding="utf-8")
                for required_section in (
                    "## Resource Constraints",
                    "## Behavioral Constraints",
                    "## Failure Handling",
                ):
                    self.assertIn(required_section, bind)

                dependencies = yaml.safe_load(
                    (root / "dependencies.yaml").read_text(encoding="utf-8")
                )
                self.assertIn("skills", dependencies)
                self.assertIn("tools", dependencies)
                dependency_tool_names = [
                    tool["name"] for tool in dependencies["tools"]
                ]
                self.assertEqual(
                    len(dependency_tool_names),
                    len(set(dependency_tool_names)),
                )

                for role_file in (root / "roles").glob("*.md"):
                    role = role_file.read_text(encoding="utf-8")
                    for required_section in (
                        "## Identity",
                        "## Success Criteria",
                        "## Boundary",
                        "## Output Schema",
                        "## Inline Persona for Teammate",
                    ):
                        self.assertIn(required_section, role, role_file.name)
                    self.assertIn('> *"', role, role_file.name)
                    self.assertIn("**Forbidden**", role, role_file.name)
                    self.assertIn("**Mandatory**", role, role_file.name)

    def test_validator_package_has_no_mutating_remediation_role(self):
        root = ROOT / "Skills/android-to-kmp/kmp-test-validator-team"
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (root / "SKILL.md", root / "workflow.md", *(root / "roles").glob("*.md"))
        )

        for forbidden in (
            "remediator",
            "Route to remediator",
            "Apply targeted fixes",
            "edits KMP target files",
        ):
            self.assertNotIn(forbidden, combined)
        self.assertIn("implementation node owns fixes", combined)

    def test_analyst_skill_requires_explicit_full_or_selected_scope_mode(self):
        root = ROOT / "Skills/android-to-kmp/android-project-analyst-team"
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        workflow = (root / "workflow.md").read_text(encoding="utf-8")
        source_role = (root / "roles/source-closure-analyzer.md").read_text(encoding="utf-8")

        for phrase in (
            "scope_mode=full_project",
            "scope_mode=selected_feature",
            "missing or unsupported `scope_mode` as BLOCKED",
            "absence of an existing Compose implementation is migration work",
            "every included Gradle module",
        ):
            self.assertIn(phrase, skill + workflow + source_role)
        self.assertIn("Set `migration_contract.json.scope.mode` to `full_project`", skill)
        self.assertIn("Set `migration_contract.json.scope.mode` to `selected_feature`", skill)

    def test_analyst_skill_compiles_one_source_backed_migration_contract(self):
        root = ROOT / "Skills/android-to-kmp/android-project-analyst-team"
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        workflow = (root / "workflow.md").read_text(encoding="utf-8")

        for phrase in (
            "migration_contract.json",
            "source-closure-analyzer",
            "target-capability-analyzer",
            "behavior-contract-analyzer",
            "migration-slice-planner",
            "validate_migration_artifacts.py",
        ):
            self.assertIn(phrase, skill + workflow)
        self.assertNotIn("7-role", skill)
        self.assertNotIn("node-results/", workflow)

    def test_analyst_skill_has_bounded_roles_and_xml_runtime_analysis_reference(self):
        root = ROOT / "Skills/android-to-kmp/android-project-analyst-team"
        required = (
            "roles/source-closure-analyzer.md",
            "roles/target-capability-analyzer.md",
            "roles/behavior-contract-analyzer.md",
            "roles/migration-slice-planner.md",
            "references/android-xml-analysis.md",
        )
        for relative in required:
            self.assertTrue((root / relative).is_file(), relative)
        reference = (root / "references/android-xml-analysis.md").read_text(encoding="utf-8")
        for phrase in (
            "ViewHolder",
            "runtime mutation",
            "Compose Multiplatform Resources",
            "kmp-ui-visual-aligner-node",
        ):
            self.assertIn(phrase, reference)
        combined = (
            (root / "SKILL.md").read_text(encoding="utf-8")
            + (root / "workflow.md").read_text(encoding="utf-8")
            + (root / "roles/source-closure-analyzer.md").read_text(encoding="utf-8")
            + (root / "roles/behavior-contract-analyzer.md").read_text(encoding="utf-8")
            + reference
            + (
                ROOT
                / "Skills/android-to-kmp/kmp-migration-orchestrator/references/ui-tree-handoff.md"
            ).read_text(encoding="utf-8")
            + (root / "dependencies.yaml").read_text(encoding="utf-8")
        )
        for phrase in (
            "analysis seeds",
            "delivery boundary",
            "HomeGraph",
            "concrete layout XML",
            "does not prove which panel owns the view",
            "Expand the UI skeleton top down",
            "Map UI nodes to logic chains bottom up",
            "behaviorContractId",
            "Do not use file creation time",
        ):
            self.assertIn(phrase, combined)

    def test_migrator_implements_contract_as_production_vertical_slices(self):
        root = ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team"
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        workflow = (root / "workflow.md").read_text(encoding="utf-8")
        combined = skill + workflow

        for phrase in (
            "migration_contract.json",
            "implementation_ledger.json",
            "foundation",
            "data/domain",
            "state",
            "CMP UI/resources",
            "integration",
            "slice gate",
            "validate_migration_artifacts.py",
        ):
            self.assertIn(phrase, combined)
        self.assertNotIn("fixture-backed state holder or mock repository", combined)
        self.assertNotIn("PRD coverage", combined)
        for phrase in (
            "source_derived_fallback",
            "productionReadiness: blocked_by_dependency",
            "BlockedRepository",
            "primary technical unavailable/error screen",
        ):
            self.assertIn(phrase, combined)

    def test_migrator_has_xml_mapping_production_wiring_and_slice_gate_rules(self):
        root = ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team"
        required = (
            "roles/slice-gate.md",
            "references/xml-to-cmp-mapping.md",
            "references/coordinator-appbar-to-cmp.md",
            "references/production-wiring-policy.md",
        )
        for relative in required:
            self.assertTrue((root / relative).is_file(), relative)

        mapping = (root / "references/xml-to-cmp-mapping.md").read_text(encoding="utf-8")
        policy = (root / "references/production-wiring-policy.md").read_text(encoding="utf-8")
        resource_role = (root / "roles/dependency-resolver.md").read_text(encoding="utf-8")
        for phrase in ("Compose Multiplatform Resources", "ViewHolder", "semantics", "ohosMain"):
            self.assertIn(phrase, mapping)
        for phrase in ("single vertical scroll owner", "bounded constraints", "LazyColumn", "HorizontalPager"):
            self.assertIn(phrase, mapping)
        for phrase in ("criticalLayoutContracts", "skeleton", "viewport_anchor", "overlay", "fixed height"):
            self.assertIn(phrase, mapping)
        for phrase in ("Stub", "test fake", "production source set", "placeholder screen"):
            self.assertIn(phrase, policy)
        for phrase in (
            "on-demand resource-conversion Subagent",
            "Resource closure",
            "ohosArm64",
            "publicResClass = true",
            "InternalResourceApi",
        ):
            self.assertIn(phrase, resource_role)
        for phrase in (
            "composeResources/files",
            "Res.getUri",
            "SVG",
            "DrawableResource",
            "ResourceItem",
        ):
            self.assertIn(phrase, mapping)

        coordinator = (root / "references/coordinator-appbar-to-cmp.md").read_text(encoding="utf-8")
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        for phrase in (
            "CoordinatorLayout",
            "AppBarLayout",
            "TopAppBarScrollBehavior",
            "NestedScrollConnection",
            "HorizontalPager",
            "bottomBar",
            "BottomSheetBehavior",
            "criticalLayoutContracts",
            "layoutMappings",
            "ui-structure",
            "OHOS",
        ):
            self.assertIn(phrase, coordinator)
        self.assertIn("references/coordinator-appbar-to-cmp.md", skill)

    def test_validator_is_read_only_and_emits_machine_evidence_result(self):
        root = ROOT / "Skills/android-to-kmp/kmp-test-validator-team"
        skill = (root / "SKILL.md").read_text(encoding="utf-8")
        workflow = (root / "workflow.md").read_text(encoding="utf-8")
        combined = skill + workflow

        for phrase in (
            "migration_contract.json",
            "implementation_ledger.json",
            "validation_result.json",
            "contract-checker",
            "static-migration-auditor",
            "ui-evidence-runner",
            "read-only",
            "validate_migration_artifacts.py",
        ):
            self.assertIn(phrase, combined)
        self.assertNotIn("Apply targeted fixes", combined)
        self.assertNotIn("new test files", combined)

    def test_validator_roles_separate_static_runtime_and_gap_routing(self):
        root = ROOT / "Skills/android-to-kmp/kmp-test-validator-team"
        required = (
            "roles/contract-checker.md",
            "roles/static-migration-auditor.md",
            "roles/ui-evidence-runner.md",
            "roles/gap-router.md",
        )
        for relative in required:
            self.assertTrue((root / relative).is_file(), relative)
        gap_router = (root / "roles/gap-router.md").read_text(encoding="utf-8")
        for phrase in ("does not edit", "acceptanceId", "responsible layer", "rerun commands"):
            self.assertIn(phrase, gap_router)

    def test_skills_define_explicit_accepted_fixture_protocol(self):
        roots = (
            ROOT / "Skills/android-to-kmp/android-project-analyst-team",
            ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team",
            ROOT / "Skills/android-to-kmp/kmp-test-validator-team",
        )
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for root in roots
            for path in (root / "SKILL.md", root / "workflow.md")
        )
        for phrase in (
            "accepted_fixture",
            "alternativesChecked",
            "missingCapabilities",
            "userImpact",
            "dependencyDecisionId",
            "notEvaluatedChecks",
        ):
            self.assertIn(phrase, combined)

    def test_skills_define_source_derived_incremental_fallback_protocol(self):
        roots = (
            ROOT / "Skills/android-to-kmp/android-project-analyst-team",
            ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team",
            ROOT / "Skills/android-to-kmp/kmp-test-validator-team",
        )
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for root in roots
            for path in (root / "SKILL.md", root / "workflow.md")
        )
        for phrase in (
            "migrationFallback",
            "source_derived_fallback",
            "productionReadiness: blocked_by_dependency",
            "replacementRequired",
            "BlockedRepository",
            "NEEDS_MIGRATION_FIX",
        ):
            self.assertIn(phrase, combined)

    def test_skills_define_behavioral_fixture_runtime_and_reporting_policy(self):
        roots = (
            ROOT / "Skills/android-to-kmp/android-project-analyst-team",
            ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team",
            ROOT / "Skills/android-to-kmp/kmp-test-validator-team",
        )
        combined = "\n".join(
            path.read_text(encoding="utf-8")
            for root in roots
            for path in (root / "SKILL.md", root / "workflow.md")
        )
        production_policy = (
            ROOT
            / "Skills/android-to-kmp/android-to-kmp-migrator-team/references/production-wiring-policy.md"
        ).read_text(encoding="utf-8")

        for phrase in (
            "behavior-preserving fixture",
            "scenario_contract",
            "user_instruction",
            "replacementBoundary",
            "primary technical unavailable/error screen",
            "notEvaluatedChecks",
        ):
            self.assertIn(phrase, combined)
        self.assertIn(
            "CMP UI -> state holder -> repository interface -> accepted fixture",
            production_policy,
        )
        self.assertIn("debug/assessment-only", production_policy)

    def test_orchestrator_is_a_shared_contract_owner_not_a_duplicate_pipeline(self):
        root = ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator"
        skill = (root / "SKILL.md").read_text(encoding="utf-8")

        for phrase in (
            "shared contract owner",
            "migration_contract.json",
            "implementation_ledger.json",
            "validation_result.json",
            "compatibility projection",
            "PARTIAL",
        ):
            self.assertIn(phrase, skill)
        self.assertNotIn("single user-facing entry point", skill)
        self.assertNotIn("reference_kmp_project_path", skill)

    def test_active_orchestrator_references_use_only_three_canonical_fact_sources(self):
        root = ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator/references"
        for name in (
            "artifact-contract.md",
            "phase-gates.md",
            "gate-enforcement.md",
            "ui-tree-handoff.md",
            "parity-contract.md",
        ):
            content = (root / name).read_text(encoding="utf-8")
            self.assertIn("migration_contract.json", content, name)
            self.assertNotIn("ui_tree.json` is required", content, name)
            self.assertNotIn("ui_parity_matrix.json` is required", content, name)
            self.assertNotIn("logic_behavior_contract.json` is required", content, name)

    def test_harmony_host_runtime_contract_covers_permissions_and_system_bars(self):
        migrator = ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team"
        validator = ROOT / "Skills/android-to-kmp/kmp-test-validator-team"
        reference = migrator / "references/harmony-host-runtime-contract.md"

        self.assertTrue(reference.is_file())
        combined = (
            reference.read_text(encoding="utf-8")
            + (migrator / "SKILL.md").read_text(encoding="utf-8")
            + (validator / "SKILL.md").read_text(encoding="utf-8")
        )
        for phrase in (
            "ohos.permission.INTERNET",
            "module.json5",
            "windowPolicy",
            "fit_system_bars",
            "edge_to_edge",
            "navigation bar",
            "network-smoke",
            "window-insets",
            "setWindowLayoutFullScreen",
            "setWindowSystemBarEnable",
            "window-fullscreen-transition",
        ):
            self.assertIn(phrase, combined)

    def test_mpcore_back_navigation_is_a_portable_conditional_capability(self):
        analyst = ROOT / "Skills/android-to-kmp/android-project-analyst-team"
        migrator = ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team"
        validator = ROOT / "Skills/android-to-kmp/kmp-test-validator-team"
        orchestrator = ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator"
        reference = migrator / "references/mpcore-back-navigation.md"

        self.assertTrue(reference.is_file())
        reference_text = reference.read_text(encoding="utf-8")
        combined = "\n".join(
            (
                (analyst / "SKILL.md").read_text(encoding="utf-8"),
                (migrator / "SKILL.md").read_text(encoding="utf-8"),
                (validator / "SKILL.md").read_text(encoding="utf-8"),
                (orchestrator / "SKILL.md").read_text(encoding="utf-8"),
                reference_text,
            )
        )

        for phrase in (
            "system.navigation.back",
            "reuse_existing",
            "ArkUIViewController.onBackPress",
            "Compose.onBackPressed",
            "BackHandler",
            "single-dispatch",
            "root",
            "overlay",
            "NEEDS_MIGRATION_FIX",
        ):
            self.assertIn(phrase, combined)
        self.assertIn("references/mpcore-back-navigation.md", (migrator / "SKILL.md").read_text(encoding="utf-8"))
        self.assertNotIn("AndroidStudioProjects/", reference_text)
        self.assertNotIn("/Users/", reference_text)

    def test_reviewed_migration_knowledge_is_conditional_and_complete(self):
        root = (
            ROOT
            / "Skills/android-to-kmp/android-to-kmp-migrator-team"
            / "references/migration-knowledge"
        )
        index = json.loads((root / "index.json").read_text(encoding="utf-8"))
        expected = {
            "flow-delivery",
            "coroutine-lifecycle",
            "retry-backpressure",
            "kmp-boundaries",
            "coroutine-test-determinism",
            "ui-screenshot-determinism",
            "rxjava-to-flow",
        }

        self.assertEqual(expected, {item["id"] for item in index["entries"]})
        for item in index["entries"]:
            reference = root / item["file"]
            self.assertTrue(reference.is_file(), item["id"])
            content = reference.read_text(encoding="utf-8")
            self.assertIn("Use this reference only", content)
            self.assertNotIn("WorkManager job", content)

        orchestrator = (
            ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator/SKILL.md"
        ).read_text(encoding="utf-8")
        migrator = (
            ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team/SKILL.md"
        ).read_text(encoding="utf-8")
        validator = (
            ROOT / "Skills/android-to-kmp/kmp-test-validator-team/SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("work_packet.knowledgeRefs", orchestrator)
        self.assertIn("work_packet.json.knowledgeRefs", migrator)
        self.assertIn("work_packet.json.knowledgeRefs", validator)
        self.assertIn("cannot add acceptance criteria", validator)

    def test_sqldelight_ohos_cookbook_prevents_redundant_sqlite_linkage(self):
        migrator = ROOT / "Skills/android-to-kmp/android-to-kmp-migrator-team"
        cookbook = (
            migrator
            / "references/foundation-api-knowledge/cookbook/sqldelight-native-driver.md"
        ).read_text(encoding="utf-8")
        catalog = (
            migrator / "references/harmonyos-kmp-foundation-libraries.md"
        ).read_text(encoding="utf-8")

        for phrase in (
            "linkSqlite.set(false)",
            "staticLibraries.ohos_arm64 = libsqlite3.a libz.a libclang_rt.builtins.a",
            "unable to find library -lsqlite3",
            "linkDebugSharedOhosArm64",
            "llvm-nm",
            "llvm-readobj",
            "NeededLibraries",
            "does not contain `libsqlite3.so`",
            "empty or dummy `libsqlite3.a`",
            "compileKotlinOhosArm64",
            "extendedConfig.basePath",
            "not `ohosX64`",
        ):
            self.assertIn(phrase, cookbook)

        self.assertIn("read its indexed cookbook", catalog)
        self.assertIn("do not create a dummy archive", catalog)
        self.assertNotIn("/Users/", cookbook)
        self.assertNotIn("AndroidStudioProjects/", cookbook)


if __name__ == "__main__":
    unittest.main()
