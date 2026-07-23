from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[3]
ORCHESTRATOR = ROOT / "Skills/android-to-kmp/kmp-migration-orchestrator"
VALIDATOR_PATH = ORCHESTRATOR / "scripts/validate_migration_artifacts.py"
LEDGER_UPGRADER_PATH = ORCHESTRATOR / "scripts/upgrade_implementation_ledger.py"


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
        "schemaVersion": "2.0",
        "scope": {
            "mode": "incremental",
            "entries": ["app/src/main/java/example/AccountsFragment.kt"],
            "required": ["accounts-list"],
            "supporting": ["accounts-repository"],
            "boundaries": ["account-detail"],
            "outOfScope": ["detail-body"],
        },
        "sourceEvidence": [
            {
                "id": "src.accounts.load",
                "path": "app/src/main/java/example/AccountsFragment.kt",
                "kind": "kotlin",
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
        },
        "uiContract": {
            "uiScope": "required",
            "screens": ["accounts"],
            "renderTree": {"id": "accounts.root", "type": "SwipeRefreshLayout", "children": []},
            "stateMatrix": ["loading", "content", "empty", "error"],
            "resources": ["string/accounts_title"],
            "bindings": ["accounts.items->accounts.list"],
            "events": ["refresh", "retry", "account-click"],
            "navigation": ["account-click->account-detail(accountId)"],
            "criticalLayoutContracts": [],
        },
        "behaviorContracts": [
            {
                "id": "behavior.accounts.load",
                "trigger": "screen-entry",
                "sourceEvidenceIds": ["src.accounts.load"],
                "expectedState": "content|empty|error",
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
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": ["common-test", "android-compile", "ohos-compile"],
            },
            {
                "id": "ac.harmony.network",
                "kind": "platform-host",
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": ["network-smoke"],
            },
            {
                "id": "ac.harmony.window",
                "kind": "platform-host",
                "sourceEvidenceIds": ["src.accounts.load"],
                "validation": ["window-insets"],
            },
        ],
    }


def valid_ledger() -> dict:
    return {
        "schemaVersion": "2.0",
        "contractRef": "migration_contract.json",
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
            }
        ],
    }


def valid_result() -> dict:
    return {
        "schemaVersion": "2.0",
        "contractRef": "migration_contract.json",
        "ledgerRef": "implementation_ledger.json",
        "finalStatus": "PASS",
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
                "kind": "test",
                "command": "./gradlew :composeApp:allTests",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/tests/allTests.log",
            },
            {
                "id": "check.network-smoke",
                "acceptanceIds": ["ac.harmony.network"],
                "kind": "network-smoke",
                "command": "hdc shell aa test -b example -m entry_test",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/runtime/network-smoke.log",
            },
        ],
        "acceptanceResults": [
            {
                "acceptanceId": "ac.accounts.load",
                "status": "PASS",
                "evidenceIds": ["check.common-test"],
                "ownerSlice": "slice.accounts.load",
            }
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
    ledger["platformImplementations"][0].update({
        "status": "blocked",
        "route": "blocked",
        "targets": [],
        "productionBinding": "blocked by dep.newpipe.extractor",
        "sdkSymbolsUsed": [],
        "testRefs": [],
        "gateEvidence": [],
    })
    return ledger


def accepted_fixture_result() -> dict:
    result = valid_result()
    result["checks"] = [
        check for check in result["checks"] if check["kind"] != "network-smoke"
    ]
    result["platformCapabilityResults"][0] = {
        "capabilityDecisionId": "cap.ohos.network",
        "status": "BLOCKED",
        "runtimeVerified": False,
        "evidenceIds": ["check.common-test"],
    }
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
    ledger["platformImplementations"][0].update({
        "status": "blocked",
        "route": "blocked",
        "targets": [],
        "productionBinding": "blocked by dep.newpipe.extractor",
        "sdkSymbolsUsed": [],
        "testRefs": [],
        "gateEvidence": [],
    })
    return ledger


def migration_fallback_result() -> dict:
    result = valid_result()
    result["finalStatus"] = "PARTIAL"
    result["checks"] = [
        check for check in result["checks"] if check["kind"] != "network-smoke"
    ]
    result["platformCapabilityResults"][0] = {
        "capabilityDecisionId": "cap.ohos.network",
        "status": "BLOCKED",
        "runtimeVerified": False,
        "evidenceIds": ["check.common-test"],
    }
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

    def test_valid_documents_pass(self):
        self.assertEqual([], self.validator.validate_artifact("contract", valid_contract()))
        self.assertEqual([], self.validator.validate_artifact("ledger", valid_ledger()))
        self.assertEqual([], self.validator.validate_artifact("result", valid_result()))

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
                        "sourceEvidenceIds": ["src.accounts.load"],
                        "trigger": "screen-entry",
                        "inputs": ["accountId"],
                        "callEdges": [
                            {
                                "from": "AccountsViewModel.refresh",
                                "to": "AccountsRepository.load",
                            }
                        ],
                        "dataFlows": [
                            {
                                "source": "accountId",
                                "sink": "AccountsRepository.load.accountId",
                            }
                        ],
                        "expectedResult": "loading resolves to content, empty, or error",
                        "validation": ["static-call-chain", "common-test"],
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
                "layoutContractIds": ["layout.accounts.bottom-tabs"],
                "kind": "ui-structure",
                "executed": True,
                "exitCode": 0,
                "logPath": "logs/ui/accounts-layout-audit.log",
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
        contract["acceptanceItems"][2]["validation"].append("window-fullscreen-transition")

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
        contract["acceptanceItems"][2]["validation"].append("window-fullscreen-transition")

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

    def test_status_values_match_the_canonical_schemas(self):
        ledger = valid_ledger()
        ledger["entries"][0]["status"] = "done"
        result = valid_result()
        result["finalStatus"] = "PASSED"

        self.assertTrue(any("status" in error for error in self.validator.validate_artifact("ledger", ledger)))
        self.assertTrue(any("finalStatus" in error for error in self.validator.validate_artifact("result", result)))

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

    def _run_bundle_cli(self, *, contract: dict, ledger: dict, result: dict, kind: str):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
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

    def test_legacy_ledger_upgrade_uses_v2_and_downgrades_unproven_implementation(self):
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

        self.assertEqual("2.0", upgraded["schemaVersion"])
        self.assertEqual("migration_contract.json", upgraded["contractRef"])
        self.assertEqual("partial", upgraded["entries"][0]["status"])
        self.assertEqual("sample", upgraded["entries"][0]["productionWiring"]["implementationKind"])
        self.assertEqual([], self.validator.validate_artifact("ledger", upgraded))


class SkillStructureTests(unittest.TestCase):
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
                declared_roles = {role["id"] for role in frontmatter["roles"]}
                packaged_roles = {path.stem for path in (root / "roles").glob("*.md")}

                self.assertEqual("2.0", frontmatter["version"])
                self.assertEqual("swarm-skill", frontmatter["kind"])
                self.assertEqual(expected_roles, declared_roles)
                self.assertEqual(expected_roles, packaged_roles)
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
                declared_tools = {
                    tool
                    for role in frontmatter["roles"]
                    for tool in role.get("tools", [])
                }
                dependency_tools = {tool["name"] for tool in dependencies["tools"]}
                self.assertLessEqual(declared_tools, dependency_tools)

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
        for phrase in ("ViewHolder", "runtime mutation", "Compose Multiplatform Resources", "baseline screenshot"):
            self.assertIn(phrase, reference)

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
        for phrase in ("Compose Multiplatform Resources", "ViewHolder", "semantics", "ohosMain"):
            self.assertIn(phrase, mapping)
        for phrase in ("single vertical scroll owner", "bounded constraints", "LazyColumn", "HorizontalPager"):
            self.assertIn(phrase, mapping)
        for phrase in ("criticalLayoutContracts", "skeleton", "viewport_anchor", "overlay", "fixed height"):
            self.assertIn(phrase, mapping)
        for phrase in ("Stub", "test fake", "production source set", "placeholder screen"):
            self.assertIn(phrase, policy)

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


if __name__ == "__main__":
    unittest.main()
