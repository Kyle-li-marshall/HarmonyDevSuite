#!/usr/bin/env python3
"""Validate canonical Android-to-KMP migration artifacts without third-party packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


KINDS = {"contract", "ledger", "result"}
PRODUCTION_PLACEHOLDERS = {"fake", "stub", "fixture", "mock", "placeholder", "noop", "no-op"}
LEDGER_STATUSES = {"not_started", "implemented", "partial", "blocked"}
RESULT_STATUSES = {"PASS", "PARTIAL", "FAIL", "BLOCKED"}
DIMENSION_STATUSES = {"PASS", "FAIL", "BLOCKED", "NOT_REQUIRED"}
VALIDATION_DIMENSIONS = {
    "compile", "package", "install", "runtime", "ui-structure",
    "behavior", "data", "navigation",
}
PLATFORM_ROUTES = {
    "reuse_existing",
    "kmp_library",
    "ohos_capi",
    "arkts_bridge",
    "hybrid_capi_arkts",
    "blocked",
    "out_of_scope",
}
PRODUCTION_PLATFORM_ROUTES = PLATFORM_ROUTES - {"blocked", "out_of_scope"}
MAPPING_STATUSES = {"not_started", "implemented", "partial", "blocked"}
PLATFORM_IMPLEMENTATION_STATUSES = MAPPING_STATUSES
PLATFORM_RESULT_STATUSES = {"PASS", "FAIL", "BLOCKED"}
BOUNDARY_ONLY_BINDINGS = {
    "actual",
    "bridge declaration",
    "expect actual",
    "expect/actual",
    "expect_actual",
    "generated bridge",
    "interface",
}
DEPENDENCY_DECISIONS = {
    "reuse_existing",
    "replace_with_foundation_library",
    "wrap_with_expect_actual",
    "bounded_port",
    "accepted_fixture",
    "out_of_scope",
    "blocked",
}
FIXTURE_AUTHORIZERS = {"scenario_contract", "user_instruction"}
LAYOUT_KINDS = {
    "viewport_anchor",
    "overlay",
    "sibling_constraint",
    "scroll_topology",
    "collapsing_region",
    "adaptive_variant",
    "composite",
}
LAYOUT_STATUSES = MAPPING_STATUSES
LAYOUT_RESULT_STATUSES = {"PASS", "FAIL", "BLOCKED"}
LAYOUT_CHECK_KINDS = {"ui-structure", "ui-runtime"}
RENDER_VISIBILITIES = {"visible", "invisible", "gone", "runtime", "unknown"}
RENDER_NODE_KINDS = {"container", "view", "virtual", "dynamic"}
RENDER_ANALYSIS_STATUSES = {"expanded", "leaf", "dynamic", "blocked"}
RENDER_LAYOUT_KINDS = {"vertical", "horizontal", "stack", "grid", "free", "leaf"}
NODE_SOURCE_ORIGINS = {"xml", "code", "runtime_factory"}
SCREEN_KINDS = {"activity", "fragment", "dialog", "page", "custom_view", "host"}
ATTACHMENT_KINDS = {
    "drawer", "dialog", "menu", "overlay", "pager_page", "list_item", "header", "footer",
}
ACCEPTANCE_KINDS = {"ui", "behavior", "navigation", "data", "platform-host", "build"}
ACCEPTANCE_CHECK_KINDS = {
    "static-code", "unit-test", "integration-test", "build", "package", "install",
    "runtime", "ui-structure", "ui-runtime", "network-smoke",
    "window-insets", "window-fullscreen-transition",
}
ACCEPTANCE_SUBJECT_KINDS = {
    "screen", "surface", "node", "state", "state_effect", "behavior", "navigation",
    "layout", "platform", "resource", "build_target",
}
EXECUTION_PHASES = ("compile", "package", "install", "runtime")
EXECUTION_AVAILABILITIES = {"executable", "blocked", "not_applicable"}
SOURCE_CLOSURE_KINDS = {
    "entry", "code_call", "layout_inflate", "view_binding", "xml_include",
    "navigation", "adapter_item", "dialog", "menu", "resource", "other",
}
UI_EVENT_TRIGGERS = {
    "click", "long_click", "refresh", "scroll", "swipe", "drag",
    "text_change", "submit", "focus", "back", "lifecycle", "custom",
}
UI_RESOURCE_KINDS = {
    "layout", "string", "color", "dimension", "drawable", "font",
    "style", "menu", "animation", "other",
}
UI_RESOURCE_POLICIES = {
    "compose_structure", "compose_resource", "platform_resource", "runtime_value",
    "out_of_scope", "blocked",
}
RUNTIME_POPULATED_VIEW_TOKENS = {
    "gridview",
    "listview",
    "recyclerview",
    "tablayout",
    "viewpager",
}
NAVIGATION_DESTINATION_KINDS = {"screen", "back", "result", "external"}
BEHAVIOR_KINDS = {
    "ui_interaction", "lifecycle", "data_load", "data_mutation",
    "navigation", "platform", "background", "other",
}
BEHAVIOR_EXECUTION_MODES = {
    "synchronous", "suspend", "callback", "stream", "worker", "unknown",
}
MIGRATION_KNOWLEDGE_TAGS = {
    "flow-delivery",
    "coroutine-lifecycle",
    "retry-backpressure",
    "kmp-boundaries",
    "coroutine-test-determinism",
    "ui-screenshot-determinism",
    "rxjava-to-flow",
}
FLOW_DELIVERY_KINDS = {
    "not_applicable", "single_consumer", "broadcast", "state", "queue", "unknown",
}
INACTIVE_SUBSCRIBER_POLICIES = {
    "not_applicable", "drop", "buffer", "replay", "persist", "unknown",
}
BEHAVIOR_EVIDENCE_CHECK_KINDS = {
    "unit-test", "integration-test", "runtime", "ui-runtime",
}
LOGIC_EFFECT_KINDS = {
    "state_mutation", "navigation", "data_write", "platform_call",
    "event_emit", "tracking", "other",
}
ORACLE_TYPES = {
    "exit_code", "assertion", "state", "navigation",
    "node_properties", "runtime_probe",
}
SEMANTIC_ORACLE_TYPES = ORACLE_TYPES - {"exit_code"}
UI_EVIDENCE_CHECK_KINDS = {"ui-structure", "ui-runtime"}
EVIDENCE_REQUIREMENTS = {
    "command", "exit_code", "log", "test_report",
    "semantics_tree", "runtime_trace", "artifact",
}
LAYOUT_CLOSURE_STATUSES = {"mapped", "out_of_scope", "blocked"}
ANDROID_XML_NS = "http://schemas.android.com/apk/res/android"
TOOLS_XML_NS = "http://schemas.android.com/tools"
COMPOSE_RESOURCE_API_TOKENS = {
    "drawable": ("painterResource", ("Icon(", "Image(")),
    "string": ("stringResource", ()),
    "font": ("Font(", ()),
    "color": ("colorResource", ()),
    "dimension": ("dimensionResource", ()),
}
MIGRATION_UI_INSTRUMENTATION_PATTERNS = (
    re.compile(r"\bobject\s+\w*UiRegistry\b"),
    re.compile(r"\bfun\s+\w*UiRef\s*\("),
    re.compile(r"A2C_UI_COVERAGE"),
)
INTERNAL_COMPOSE_RESOURCE_API_PATTERN = re.compile(r"\bInternalResourceApi\b")
DIRECT_COMPOSE_RESOURCE_CONSTRUCTOR_PATTERN = re.compile(
    r"\b(?:DrawableResource|ResourceItem)\s*\("
)
COMPOSE_RESOURCE_IMPORT_PATTERN = re.compile(
    r"^\s*import\s+org\.jetbrains\.compose\.resources\."
    r"(?:\*|DrawableResource|ResourceItem|InternalResourceApi)\s*$",
    re.MULTILINE,
)
CHARACTER_ICON_TEXT_PATTERN = re.compile(
    r"""Text\s*\(\s*(?:text\s*=\s*)?["'][^"']*[←→▶⏸⏪⏩🔍👤＋✓⋮][^"']*["']""",
    re.DOTALL,
)
XML_ATTRIBUTE_RESOURCE_REF_PATTERN = re.compile(
    r"""(?P<attribute>(?:[A-Za-z_][\w.-]*:)?[A-Za-z_][\w.-]*)"""
    r"""\s*=\s*(?P<quote>["'])\s*(?P<reference>[@?][^"']*)""",
    re.MULTILINE,
)


def _require_object(document: Any, name: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(document, dict):
        errors.append(f"{name} must be an object")
        return {}
    return document


def _require_keys(document: dict[str, Any], keys: tuple[str, ...], prefix: str, errors: list[str]) -> None:
    for key in keys:
        if key not in document:
            errors.append(f"{prefix}.{key} is required")


def _reject_unknown_keys(
    document: dict[str, Any],
    allowed: set[str],
    prefix: str,
    errors: list[str],
) -> None:
    for key in sorted(set(document) - allowed):
        errors.append(f"{prefix}.{key} is not allowed")


def _non_empty_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def _validate_string_list(
    value: Any,
    prefix: str,
    errors: list[str],
    *,
    non_empty: bool = False,
) -> list[str]:
    if not isinstance(value, list):
        errors.append(f"{prefix} must be an array")
        return []
    if non_empty and not value:
        errors.append(f"{prefix} must be non-empty")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item:
            errors.append(f"{prefix}[{index}] must be a non-empty string")
        else:
            result.append(item)
    return result


def _validate_knowledge_tags(
    value: Any,
    prefix: str,
    errors: list[str],
) -> list[str]:
    if value is None:
        return []
    tags = _validate_string_list(value, prefix, errors)
    if len(tags) != len(set(tags)):
        errors.append(f"{prefix} must not contain duplicates")
    for tag in tags:
        if tag not in MIGRATION_KNOWLEDGE_TAGS:
            errors.append(f"{prefix} contains unsupported tag: {tag}")
    return tags


def _validate_extended_execution(
    execution: dict[str, Any],
    knowledge_tags: list[str],
    prefix: str,
    errors: list[str],
) -> None:
    for field in (
        "threading",
        "cancellation",
        "ordering",
        "retryPolicy",
        "scopeOwner",
        "backpressure",
        "callbackCleanup",
    ):
        value = execution.get(field)
        if value is not None and (not isinstance(value, str) or not value):
            errors.append(f"{prefix}.{field} must be null or non-empty")
    delivery = execution.get("delivery")
    if delivery is not None and delivery not in FLOW_DELIVERY_KINDS:
        errors.append(f"{prefix}.delivery is invalid")
    inactive_policy = execution.get("inactiveSubscriberPolicy")
    if (
        inactive_policy is not None
        and inactive_policy not in INACTIVE_SUBSCRIBER_POLICIES
    ):
        errors.append(f"{prefix}.inactiveSubscriberPolicy is invalid")
    replay_count = execution.get("replayCount")
    if replay_count is not None and (
        not isinstance(replay_count, int)
        or isinstance(replay_count, bool)
        or replay_count < 0
    ):
        errors.append(f"{prefix}.replayCount must be null or a non-negative integer")

    if "flow-delivery" in knowledge_tags:
        for field in ("delivery", "inactiveSubscriberPolicy"):
            if field not in execution:
                errors.append(
                    f"{prefix}.{field} is required for knowledge tag flow-delivery"
                )
    if "coroutine-lifecycle" in knowledge_tags:
        for field in ("scopeOwner", "cancellation"):
            if field not in execution:
                errors.append(
                    f"{prefix}.{field} is required for knowledge tag coroutine-lifecycle"
                )
    if "retry-backpressure" in knowledge_tags:
        for field in ("retryPolicy", "backpressure"):
            if field not in execution:
                errors.append(
                    f"{prefix}.{field} is required for knowledge tag retry-backpressure"
                )


def _validate_evidence_refs(
    value: Any,
    prefix: str,
    evidence_ids: set[str],
    errors: list[str],
    *,
    non_empty: bool = False,
) -> list[str]:
    refs = _validate_string_list(value, prefix, errors, non_empty=non_empty)
    for evidence_id in refs:
        if evidence_id not in evidence_ids:
            errors.append(f"{prefix} references missing source evidence: {evidence_id}")
    return refs


def _acceptance_validation_kinds(item: dict[str, Any]) -> set[str]:
    kinds: set[str] = set()
    for clause in item.get("validation", []):
        if isinstance(clause, str):
            kinds.add(clause)
        elif isinstance(clause, dict) and isinstance(clause.get("kind"), str):
            kinds.add(clause["kind"])
    return kinds


def _has_acceptance_check(
    item: dict[str, Any],
    *,
    kinds: set[str],
    oracle_types: set[str],
) -> bool:
    return any(
        isinstance(clause, dict)
        and clause.get("kind") in kinds
        and isinstance(clause.get("oracle"), dict)
        and clause["oracle"].get("type") in oracle_types
        for clause in item.get("validation", [])
    )


def _declared_android_layout_assets(resources: Any) -> list[str]:
    assets: list[str] = []
    if not isinstance(resources, list):
        return assets
    for item in resources:
        if isinstance(item, str):
            normalized = item.replace("\\", "/").lower()
            if (
                normalized.startswith("layout/")
                or normalized.startswith("@layout/")
                or re.search(r"(?:^|/)res/layout(?:-[^/]+)?/", normalized)
            ):
                assets.append(item)
            continue
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "")).strip().lower()
        candidates: list[str] = []
        for field in ("path", "sourceAsset", "sourceRef"):
            if isinstance(item.get(field), str):
                candidates.append(item[field])
        if isinstance(item.get("sourceAssets"), list):
            candidates.extend(asset for asset in item["sourceAssets"] if isinstance(asset, str))
        if kind == "layout":
            assets.extend(candidates or [str(item.get("id") or "<declared-layout>")])
            continue
        for candidate in candidates:
            normalized = candidate.replace("\\", "/").lower()
            if (
                normalized.startswith("layout/")
                or normalized.startswith("@layout/")
                or re.search(r"(?:^|/)res/layout(?:-[^/]+)?/", normalized)
            ):
                assets.append(candidate)
    return assets


def _declares_android_layout(resources: Any) -> bool:
    return bool(_declared_android_layout_assets(resources))


def _has_android_layout_evidence(evidence: list[Any]) -> bool:
    for item in evidence:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "")).strip().lower()
        path = str(item.get("path", "")).replace("\\", "/").lower()
        normalized_path = f"/{path.lstrip('/')}"
        if (
            kind in {"layout", "resource", "xml", "android_resource", "android-resource"}
            and path.endswith(".xml")
            and re.search(r"/res/layout(?:-[^/]+)?/", normalized_path)
        ):
            return True
    return False


def _is_layout_evidence(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    kind = str(item.get("kind", "")).strip().lower()
    path = str(item.get("path", "")).replace("\\", "/").lower()
    normalized_path = f"/{path.lstrip('/')}"
    return (
        kind in {"layout", "resource", "xml", "android_resource", "android-resource"}
        and path.endswith(".xml")
        and re.search(r"/res/layout(?:-[^/]+)?/", normalized_path)
    )


def _normalize_xml_name(name: str) -> str:
    if name.startswith(f"{{{ANDROID_XML_NS}}}"):
        return f"android:{name.split('}', 1)[1]}"
    if name.startswith(f"{{{TOOLS_XML_NS}}}"):
        return f"tools:{name.split('}', 1)[1]}"
    if name.startswith("{"):
        return f"app:{name.split('}', 1)[1]}"
    return name


def _normalize_xml_id(value: str) -> str:
    return value.replace("@+id/", "@id/")


def _xml_tag_name(tag: str) -> str:
    return tag.split("}", 1)[-1].rsplit(".", 1)[-1]


def _resolve_source_xml(source_root: Path, evidence_path: str) -> Path:
    root = source_root.expanduser().resolve()
    candidate = Path(evidence_path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    resolved.relative_to(root)
    return resolved


def _resolve_artifact_path(artifact_root: Path, artifact_path: str) -> Path:
    root = artifact_root.expanduser().resolve()
    candidate = Path(artifact_path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
    resolved.relative_to(root)
    return resolved


def _resolve_target_path(target_root: Path, target_ref: str) -> Path | None:
    root = target_root.expanduser().resolve()
    raw_path = target_ref.split("#", 1)[0].strip()
    if not raw_path or raw_path.startswith("Res."):
        return None
    candidate = Path(raw_path).expanduser()
    try:
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (root / candidate).resolve()
        )
        resolved.relative_to(root)
    except (OSError, ValueError):
        return None
    if resolved.is_file():
        return resolved
    if "/" not in raw_path and "\\" not in raw_path and candidate.suffix:
        matches = [
            item.resolve()
            for item in root.rglob(candidate.name)
            if item.is_file()
        ]
        if len(matches) == 1:
            return matches[0]
    return None


def _contract_ui_resources(
    contract: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    return {
        item["id"]: item
        for item in ui_contract.get("resources", [])
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and item.get("id")
    }


def _resource_name(resource: dict[str, Any]) -> str | None:
    source_ref = resource.get("sourceRef")
    if not isinstance(source_ref, str) or not source_ref:
        return None
    name = source_ref.rsplit("/", 1)[-1].strip()
    return name or None


def _compose_resource_files(
    target_root: Path,
    resource: dict[str, Any],
) -> list[Path]:
    kind = resource.get("kind")
    name = _resource_name(resource)
    if not isinstance(kind, str) or not name:
        return []
    root = target_root.expanduser().resolve()
    candidates = [
        path
        for path in root.rglob("*")
        if path.is_file()
        and "src" in path.parts
        and "composeResources" in path.parts
    ]
    if kind in {"drawable", "font"}:
        directory = "drawable" if kind == "drawable" else "font"
        return [
            path
            for path in candidates
            if path.parent.name == directory and path.stem == name
        ]
    if kind not in {"string", "color", "dimension"}:
        return []
    tag = {"string": "string", "color": "color", "dimension": "dimen"}[kind]
    matches: list[Path] = []
    for path in candidates:
        if path.parent.name != "values" or path.suffix.lower() != ".xml":
            continue
        try:
            root_element = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            continue
        if any(
            _xml_tag_name(element.tag) == tag
            and element.attrib.get("name") == name
            for element in root_element.iter()
        ):
            matches.append(path)
    return matches


def _mapping_target_files(
    mapping: dict[str, Any],
    target_root: Path,
) -> list[Path]:
    files: list[Path] = []
    for target in mapping.get("targets", []):
        target_ref: str | None = None
        if isinstance(target, dict) and isinstance(target.get("file"), str):
            target_ref = target["file"]
        elif isinstance(target, str):
            target_ref = target
        if not target_ref:
            continue
        resolved = _resolve_target_path(target_root, target_ref)
        if resolved is not None and resolved not in files:
            files.append(resolved)
    return files


def _validate_no_production_ui_registry(
    target_root: Path,
    errors: list[str],
) -> None:
    root = target_root.expanduser().resolve()
    for path in _production_kotlin_files(root):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(pattern.search(source) for pattern in MIGRATION_UI_INSTRUMENTATION_PATTERNS):
            errors.append(
                "production source contains migration UI self-reporting instrumentation: "
                + str(path.relative_to(root))
            )


def _production_kotlin_files(target_root: Path) -> list[Path]:
    root = target_root.expanduser().resolve()
    result: list[Path] = []
    for path in root.rglob("*.kt"):
        normalized = path.as_posix()
        if (
            "/src/" not in normalized
            or "build" in path.parts
            or not any(
            segment == "main"
            or (segment.endswith("Main") and not segment.endswith("Test"))
            for segment in path.parts
            )
        ):
            continue
        result.append(path)
    return result


def _validate_no_internal_compose_resource_api(
    target_root: Path,
    errors: list[str],
) -> None:
    root = target_root.expanduser().resolve()
    for path in _production_kotlin_files(root):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        uses_internal_api = bool(
            INTERNAL_COMPOSE_RESOURCE_API_PATTERN.search(source)
        )
        constructs_compose_resource = bool(
            DIRECT_COMPOSE_RESOURCE_CONSTRUCTOR_PATTERN.search(source)
            and (
                COMPOSE_RESOURCE_IMPORT_PATTERN.search(source)
                or "org.jetbrains.compose.resources.DrawableResource(" in source
                or "org.jetbrains.compose.resources.ResourceItem(" in source
            )
        )
        if uses_internal_api or constructs_compose_resource:
            errors.append(
                "production source bypasses generated Compose resource accessors with "
                "InternalResourceApi or direct DrawableResource/ResourceItem construction: "
                f"{path.relative_to(root)}; use generated Res accessors and configure "
                "compose.resources { publicResClass = true } for cross-module access"
            )


def _validate_compose_vector_xml(
    target_root: Path,
    errors: list[str],
) -> None:
    root = target_root.expanduser().resolve()
    for path in root.rglob("*.xml"):
        if (
            "composeResources" not in path.parts
            or path.parent.name != "drawable"
            or "build" in path.parts
            or "rawfile" in path.parts
        ):
            continue
        relative_path = path.relative_to(root)
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
            document_root = ET.fromstring(source)
        except (OSError, ET.ParseError) as exc:
            errors.append(
                f"Compose drawable XML is malformed: {relative_path}: {exc}"
            )
            continue
        root_tag = _xml_tag_name(document_root.tag)
        if root_tag != "vector":
            errors.append(
                "Compose drawable XML must be an Android vector, not "
                f"<{root_tag}>: {relative_path}"
            )
            continue
        for match in XML_ATTRIBUTE_RESOURCE_REF_PATTERN.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            errors.append(
                "Compose vector XML contains unsupported Android resource/theme "
                f"reference: {relative_path}:{line} "
                f"{match.group('attribute')}={match.group('reference')}"
            )


def _validate_target_ui_resources(
    ledger: dict[str, Any],
    contract: dict[str, Any] | None,
    target_root: Path,
    errors: list[str],
) -> None:
    resources = _contract_ui_resources(contract)
    root = target_root.expanduser().resolve()
    _validate_no_production_ui_registry(root, errors)
    _validate_no_internal_compose_resource_api(root, errors)
    _validate_compose_vector_xml(root, errors)
    if not resources:
        return
    for mapping_index, mapping in enumerate(ledger.get("uiNodeMappings", [])):
        if not isinstance(mapping, dict) or mapping.get("status") != "implemented":
            continue
        consumer_files = _mapping_target_files(mapping, root)
        consumer_source = ""
        for path in consumer_files:
            try:
                consumer_source += "\n" + path.read_text(
                    encoding="utf-8",
                    errors="replace",
                )
            except OSError:
                continue
        for resource_index, resource_mapping in enumerate(
            mapping.get("resourceMappings", [])
        ):
            if not isinstance(resource_mapping, dict):
                continue
            resource_id = resource_mapping.get("resourceId")
            resource = resources.get(resource_id)
            if not isinstance(resource, dict):
                continue
            if resource.get("targetPolicy") != "compose_resource":
                continue
            prefix = (
                f"uiNodeMappings[{mapping_index}]."
                f"resourceMappings[{resource_index}]"
            )
            target_refs = [
                item
                for item in resource_mapping.get("targetRefs", [])
                if isinstance(item, str)
            ]
            if any(
                re.search(r"(?:UiRegistry|UiRef|#\w*Resource\s*\()", item)
                for item in target_refs
            ):
                errors.append(
                    f"{prefix}.targetRefs cannot use UI registry/self-reporting "
                    f"as resource evidence"
                )
            resource_files = _compose_resource_files(root, resource)
            if not resource_files:
                errors.append(
                    f"{prefix} has no real Compose resource file for "
                    f"{resource.get('kind')} {resource.get('sourceRef')}"
                )
                continue
            resolved_refs = {
                resolved
                for item in target_refs
                if (resolved := _resolve_target_path(root, item)) is not None
            }
            if not any(path.resolve() in resolved_refs for path in resource_files):
                errors.append(
                    f"{prefix}.targetRefs must cite the real Compose resource file"
                )
            kind = resource.get("kind")
            name = _resource_name(resource)
            if not isinstance(kind, str) or not name:
                continue
            accessor_kind = "dimen" if kind == "dimension" else kind
            accessor = f"Res.{accessor_kind}.{name}"
            if accessor not in target_refs:
                errors.append(
                    f"{prefix}.targetRefs must cite generated accessor {accessor}"
                )
            if not consumer_files:
                errors.append(
                    f"uiNodeMappings[{mapping_index}].targets must resolve to a "
                    f"real consumer file for {resource_id}"
                )
                continue
            if accessor not in consumer_source:
                errors.append(
                    f"uiNodeMappings[{mapping_index}] does not consume {accessor}"
                )
            required_api = COMPOSE_RESOURCE_API_TOKENS.get(kind)
            if required_api is not None:
                primary_api, container_apis = required_api
                if primary_api not in consumer_source:
                    errors.append(
                        f"uiNodeMappings[{mapping_index}] must consume {resource_id} "
                        f"through {primary_api}"
                    )
                if container_apis and not any(
                    token in consumer_source for token in container_apis
                ):
                    errors.append(
                        f"uiNodeMappings[{mapping_index}] must render {resource_id} "
                        "through Icon or Image"
                    )
            placeholder_pattern = re.compile(
                r"""Text\s*\([^)]*["'][^"']*(?:%s|%s)[^"']*["']"""
                % (re.escape(str(resource_id)), re.escape(name)),
                re.DOTALL,
            )
            if placeholder_pattern.search(consumer_source) or (
                kind == "drawable"
                and CHARACTER_ICON_TEXT_PATTERN.search(consumer_source)
            ):
                errors.append(
                    f"uiNodeMappings[{mapping_index}] renders text/character "
                    f"placeholder for drawable resource {resource_id}"
                )


def _layout_xml_index(path: Path) -> tuple[dict[str, dict[str, Any]], str | None]:
    root = ET.parse(path).getroot()
    while _xml_tag_name(root.tag) == "layout":
        candidates = [
            child for child in root
            if _xml_tag_name(child.tag) not in {"data", "variable", "import"}
        ]
        if not candidates:
            return {}, None
        root = candidates[0]

    selectors: dict[str, dict[str, Any]] = {}

    def visit(element: ET.Element, path_selector: str, parent_canonical: str | None) -> None:
        raw_attrs = {
            _normalize_xml_name(key): value
            for key, value in element.attrib.items()
            if _normalize_xml_name(key) != "android:id"
            and not _normalize_xml_name(key).startswith("tools:")
        }
        raw_id = element.attrib.get(f"{{{ANDROID_XML_NS}}}id")
        canonical = _normalize_xml_id(raw_id) if raw_id else path_selector
        record = {
            "canonical": canonical,
            "tag": _xml_tag_name(element.tag),
            "attrs": raw_attrs,
            "parent": parent_canonical,
        }
        selectors[canonical] = record
        selectors[path_selector] = record
        if raw_id:
            selectors[_normalize_xml_id(raw_id)] = record

        sibling_counts: dict[str, int] = {}
        for child in element:
            child_tag = _xml_tag_name(child.tag)
            if child_tag in {"data", "variable", "import"}:
                continue
            sibling_counts[child_tag] = sibling_counts.get(child_tag, 0) + 1
            visit(
                child,
                f"{path_selector}/{child_tag}[{sibling_counts[child_tag]}]",
                canonical,
            )

    root_tag = _xml_tag_name(root.tag)
    visit(root, f"/{root_tag}[1]", None)
    root_record = selectors.get(f"/{root_tag}[1]")
    return selectors, root_record["canonical"] if root_record else None


def _normalize_android_resource_ref(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    ref = value.strip().replace("\\", "/")
    if not ref or ref.startswith(("@android:", "@+id/", "@id/", "@layout/", "?")):
        return None
    if ref.startswith("@"):
        ref = ref[1:]
    if ref.startswith("res/"):
        ref = ref[4:]
    match = re.search(
        r"(?:^|/)(anim(?:ator)?|array|color|dimen|drawable|font|menu|mipmap|plurals|raw|string|style)"
        r"(?:-[^/]+)?/([^/]+?)(?:\.[^./]+)?$",
        ref,
    )
    if match:
        kind, name = match.groups()
        if kind in {"anim", "animator"}:
            kind = "animation"
        return f"{kind}/{name}"
    if re.fullmatch(
        r"(?:animation|array|color|dimen|drawable|font|menu|mipmap|plurals|raw|string|style)"
        r"/[^/]+",
        ref,
    ):
        return ref
    return None


def _layout_xml_resource_refs(path: Path) -> tuple[set[str], set[str]]:
    root = ET.parse(path).getroot()
    layout_refs: set[str] = set()
    resource_refs: set[str] = set()
    for element in root.iter():
        for raw_value in element.attrib.values():
            value = str(raw_value).strip()
            if value.startswith("@layout/"):
                layout_refs.add(value.removeprefix("@layout/"))
                continue
            normalized = _normalize_android_resource_ref(value)
            if normalized:
                resource_refs.add(normalized)
    return layout_refs, resource_refs


def _camel_to_snake(value: str) -> str:
    first = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", value)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", first).lower()


def _discover_layout_references(path: Path) -> set[str]:
    references: set[str] = set()
    suffix = path.suffix.lower()
    if suffix in {".kt", ".java"}:
        text = path.read_text(encoding="utf-8", errors="ignore")
        references.update(re.findall(r"\bR\.layout\.([A-Za-z0-9_]+)", text))
        for binding_name in re.findall(r"\b([A-Z][A-Za-z0-9]+)Binding\b", text):
            references.add(_camel_to_snake(binding_name))
        return references
    if suffix != ".xml" or not re.search(
        r"/res/layout(?:-[^/]+)?/", f"/{path.as_posix().lstrip('/')}"
    ):
        return references
    root = ET.parse(path).getroot()
    for element in root.iter():
        for raw_value in element.attrib.values():
            match = re.fullmatch(r"@layout/([A-Za-z0-9_]+)", raw_value)
            if match:
                references.add(match.group(1))
    return references


def _validate_discovered_layout_closure(
    source_root: Path,
    scope: dict[str, Any],
    evidence_by_id: dict[str, dict[str, Any]],
    source_manifest: dict[str, Any],
    errors: list[str],
) -> None:
    root = source_root.expanduser().resolve()
    evidence_id_by_path = {
        str(item.get("path", "")).replace("\\", "/"): evidence_id
        for evidence_id, item in evidence_by_id.items()
        if isinstance(item.get("path"), str)
    }
    evidence_path_by_id = {
        evidence_id: str(item.get("path", "")).replace("\\", "/")
        for evidence_id, item in evidence_by_id.items()
    }
    layout_paths_by_name: dict[str, list[Path]] = {}
    for path in root.rglob("*.xml"):
        if path.parent.name == "layout" or path.parent.name.startswith("layout-"):
            layout_paths_by_name.setdefault(path.stem, []).append(path)

    seed_paths: set[Path] = set()
    for entry in scope.get("entries", []):
        if not isinstance(entry, str):
            continue
        try:
            entry_path = _resolve_source_xml(root, entry)
        except ValueError:
            errors.append(f"scope.entries path escapes source root: {entry}")
            continue
        if entry_path.is_file():
            seed_paths.add(entry_path)
            relative = entry_path.relative_to(root).as_posix()
            if relative not in evidence_id_by_path:
                errors.append(
                    f"scope entry file is missing from sourceEvidence: {relative}"
                )
        elif entry_path.is_dir():
            normalized = f"{entry_path.relative_to(root).as_posix().rstrip('/')}/"
            if not any(path.startswith(normalized) for path in evidence_id_by_path):
                errors.append(
                    f"scope entry directory has no sourceEvidence coverage: {entry}"
                )
        else:
            errors.append(f"scope entry does not exist under source root: {entry}")

    for evidence_id, item in evidence_by_id.items():
        raw_path = item.get("path")
        if not isinstance(raw_path, str):
            continue
        try:
            path = _resolve_source_xml(root, raw_path)
        except ValueError:
            continue
        if path.is_file() and path.suffix.lower() in {".kt", ".java", ".xml"}:
            seed_paths.add(path)

    closure_edges = {
        (edge.get("fromEvidenceId"), edge.get("toEvidenceId"))
        for edge in source_manifest.get("closureEdges", [])
        if isinstance(edge, dict)
    }
    for source_path in sorted(seed_paths):
        try:
            layout_refs = _discover_layout_references(source_path)
        except (OSError, ET.ParseError):
            continue
        relative_source = source_path.relative_to(root).as_posix()
        source_evidence_id = evidence_id_by_path.get(relative_source)
        if source_evidence_id is None:
            continue
        for layout_name in sorted(layout_refs):
            candidates = layout_paths_by_name.get(layout_name, [])
            for layout_path in candidates:
                relative_layout = layout_path.relative_to(root).as_posix()
                target_evidence_id = evidence_id_by_path.get(relative_layout)
                if target_evidence_id is None:
                    errors.append(
                        f"discovered layout reference @{layout_name} from {relative_source} "
                        f"is missing sourceEvidence for {relative_layout}"
                    )
                    continue
                if (source_evidence_id, target_evidence_id) not in closure_edges:
                    errors.append(
                        f"sourceManifest.closureEdges is missing discovered layout edge "
                        f"{source_evidence_id} -> {target_evidence_id}"
                    )
                if target_evidence_id not in source_manifest.get("reachableEvidenceIds", []):
                    errors.append(
                        f"discovered layout evidence is not reachable: {target_evidence_id}"
                    )


def _validate_render_tree(
    render_tree: Any,
    evidence_by_id: dict[str, dict[str, Any]],
    errors: list[str],
    source_root: Path | None = None,
    *,
    root_prefix: str = "uiContract.screens[].root",
    node_ids: set[str] | None = None,
    stats: dict[str, Any] | None = None,
) -> tuple[set[str], dict[str, Any]]:
    behavior_refs: set[str] = set()
    if stats is None:
        stats = {
            "nodes": 0,
            "layout_backed_nodes": 0,
            "layout_backed_nodes_with_attrs": 0,
            "nodes_by_id": {},
            "parent_by_id": {},
            "layout_nodes_by_evidence": {},
            "state_effect_refs": set(),
            "surface_refs": [],
            "resource_refs": [],
            "constraint_node_refs": [],
            "empty_state_refs": [],
        }
    if not isinstance(render_tree, dict):
        errors.append(f"{root_prefix} must be a recursive node object, not prose or an array")
        return behavior_refs, stats

    if node_ids is None:
        node_ids = set()

    def visit(node: Any, prefix: str, parent_id: str | None = None) -> None:
        if not isinstance(node, dict):
            errors.append(f"{prefix} must be an object")
            return
        stats["nodes"] += 1
        _require_keys(
            node,
            (
                "id", "name", "nodeKind", "viewClass", "analysisStatus", "source",
                "initialVisibility", "layout", "presentation", "bindings", "events",
                "stateEffectIds", "capabilities", "children",
            ),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            node,
            {
                "id", "name", "nodeKind", "viewClass", "analysisStatus", "source",
                "initialVisibility", "layout", "presentation", "bindings", "events",
                "stateEffectIds", "capabilities", "children",
            },
            prefix,
            errors,
        )
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif node_id in node_ids:
            errors.append(f"duplicate render tree node id: {node_id}")
        else:
            node_ids.add(node_id)
            stats["nodes_by_id"][node_id] = node
            stats["parent_by_id"][node_id] = parent_id
        for field in ("name", "viewClass"):
            if not isinstance(node.get(field), str) or not node.get(field):
                errors.append(f"{prefix}.{field} must be non-empty")
        if node.get("nodeKind") not in RENDER_NODE_KINDS:
            errors.append(
                f"{prefix}.nodeKind must be one of: {', '.join(sorted(RENDER_NODE_KINDS))}"
            )
        if node.get("analysisStatus") not in RENDER_ANALYSIS_STATUSES:
            errors.append(
                f"{prefix}.analysisStatus must be one of: "
                f"{', '.join(sorted(RENDER_ANALYSIS_STATUSES))}"
            )

        source = _require_object(node.get("source"), f"{prefix}.source", errors)
        _require_keys(
            source,
            (
                "primaryEvidenceId", "supportingEvidenceIds", "origin",
                "selector", "addedByEvidenceId",
            ),
            f"{prefix}.source",
            errors,
        )
        _reject_unknown_keys(
            source,
            {
                "primaryEvidenceId", "supportingEvidenceIds", "origin",
                "selector", "addedByEvidenceId",
            },
            f"{prefix}.source",
            errors,
        )
        primary_evidence_id = source.get("primaryEvidenceId")
        supporting_evidence = _validate_evidence_refs(
            source.get("supportingEvidenceIds"),
            f"{prefix}.source.supportingEvidenceIds",
            set(evidence_by_id),
            errors,
        )
        node_evidence = [
            evidence_id
            for evidence_id in [primary_evidence_id, *supporting_evidence]
            if isinstance(evidence_id, str)
        ]
        if not isinstance(primary_evidence_id, str) or not primary_evidence_id:
            errors.append(f"{prefix}.source.primaryEvidenceId must be non-empty")
        elif primary_evidence_id not in evidence_by_id:
            errors.append(
                f"{prefix}.source.primaryEvidenceId references missing source evidence: "
                f"{primary_evidence_id}"
            )
        if source.get("origin") not in NODE_SOURCE_ORIGINS:
            errors.append(
                f"{prefix}.source.origin must be one of: "
                f"{', '.join(sorted(NODE_SOURCE_ORIGINS))}"
            )
        selector = source.get("selector")
        if not isinstance(selector, str) or not selector:
            errors.append(f"{prefix}.source.selector must be non-empty")
        added_by = source.get("addedByEvidenceId")
        if added_by is not None and added_by not in evidence_by_id:
            errors.append(f"{prefix}.source.addedByEvidenceId references missing source evidence")

        layout = _require_object(node.get("layout"), f"{prefix}.layout", errors)
        _require_keys(
            layout,
            ("kind", "scrollable", "size", "rawAttrs", "resolvedAttrs"),
            f"{prefix}.layout",
            errors,
        )
        _reject_unknown_keys(
            layout,
            {"kind", "scrollable", "size", "rawAttrs", "resolvedAttrs"},
            f"{prefix}.layout",
            errors,
        )
        if layout.get("kind") not in RENDER_LAYOUT_KINDS:
            errors.append(
                f"{prefix}.layout.kind must be one of: "
                f"{', '.join(sorted(RENDER_LAYOUT_KINDS))}"
            )
        if not isinstance(layout.get("scrollable"), bool):
            errors.append(f"{prefix}.layout.scrollable must be boolean")
        size = _require_object(layout.get("size"), f"{prefix}.layout.size", errors)
        _require_keys(
            size, ("width", "height", "constraints"), f"{prefix}.layout.size", errors
        )
        _reject_unknown_keys(
            size,
            {"width", "height", "constraints"},
            f"{prefix}.layout.size",
            errors,
        )
        for dimension in ("width", "height"):
            dimension_prefix = f"{prefix}.layout.size.{dimension}"
            spec = _require_object(size.get(dimension), dimension_prefix, errors)
            _require_keys(spec, ("mode", "value"), dimension_prefix, errors)
            _reject_unknown_keys(spec, {"mode", "value"}, dimension_prefix, errors)
            if spec.get("mode") not in {
                "match_parent", "wrap_content", "fixed", "weight",
                "constraint", "runtime", "unknown",
            }:
                errors.append(f"{dimension_prefix}.mode is invalid")
        constraints = size.get("constraints")
        if not isinstance(constraints, list):
            errors.append(f"{prefix}.layout.size.constraints must be an array")
            constraints = []
        for index, constraint in enumerate(constraints):
            constraint_prefix = f"{prefix}.layout.size.constraints[{index}]"
            if not isinstance(constraint, dict):
                errors.append(f"{constraint_prefix} must be an object")
                continue
            _require_keys(
                constraint,
                ("kind", "targetNodeId", "value"),
                constraint_prefix,
                errors,
            )
            _reject_unknown_keys(
                constraint,
                {"kind", "targetNodeId", "value"},
                constraint_prefix,
                errors,
            )
            if not isinstance(constraint.get("kind"), str) or not constraint.get("kind"):
                errors.append(f"{constraint_prefix}.kind must be non-empty")
            target_node_id = constraint.get("targetNodeId")
            if target_node_id is not None and (
                not isinstance(target_node_id, str) or not target_node_id
            ):
                errors.append(
                    f"{constraint_prefix}.targetNodeId must be null or non-empty"
                )
            elif isinstance(target_node_id, str):
                stats["constraint_node_refs"].append(
                    (constraint_prefix, target_node_id)
                )
            value = constraint.get("value")
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (str, int, float))
                or isinstance(value, str) and not value
            ):
                errors.append(
                    f"{constraint_prefix}.value must be null, a number, or non-empty string"
                )
        attrs = layout.get("rawAttrs")
        if not isinstance(attrs, dict):
            errors.append(f"{prefix}.layout.rawAttrs must be an object")
        if not isinstance(layout.get("resolvedAttrs"), dict):
            errors.append(f"{prefix}.layout.resolvedAttrs must be an object")

        layout_backed = (
            source.get("origin") == "xml"
            and isinstance(primary_evidence_id, str)
            and _is_layout_evidence(evidence_by_id.get(primary_evidence_id))
        )
        if layout_backed:
            stats["layout_backed_nodes"] += 1
            if isinstance(attrs, dict) and attrs:
                stats["layout_backed_nodes_with_attrs"] += 1
            elif source_root is None:
                errors.append(
                    f"{prefix}.layout.rawAttrs must capture source XML layout attributes "
                    "for layout-backed UI nodes"
                )
            if isinstance(node_id, str):
                stats["layout_nodes_by_evidence"].setdefault(
                    primary_evidence_id, []
                ).append(node_id)
            evidence_item = evidence_by_id.get(primary_evidence_id, {})
            if source_root is not None and isinstance(selector, str) and selector:
                try:
                    xml_path = _resolve_source_xml(
                        source_root,
                        str(evidence_item.get("path", "")),
                    )
                    index, _ = _layout_xml_index(xml_path)
                except (OSError, ET.ParseError, ValueError) as exc:
                    errors.append(f"{prefix}.source cannot read source XML: {exc}")
                else:
                    source_record = index.get(selector)
                    if source_record is None:
                        errors.append(
                            f"{prefix}.source.selector does not exist in source XML: {selector}"
                        )
                    elif isinstance(attrs, dict) and attrs != source_record["attrs"]:
                        errors.append(
                            f"{prefix}.layout.rawAttrs must exactly match source XML attrs "
                            f"for {selector}; expected {source_record['attrs']}"
                        )

        if node.get("initialVisibility") not in RENDER_VISIBILITIES:
            errors.append(
                f"{prefix}.initialVisibility must be one of: "
                f"{', '.join(sorted(RENDER_VISIBILITIES))}"
            )
        presentation = _require_object(
            node.get("presentation"), f"{prefix}.presentation", errors
        )
        _require_keys(
            presentation,
            ("purpose", "appearance", "resourceRefs"),
            f"{prefix}.presentation",
            errors,
        )
        _reject_unknown_keys(
            presentation,
            {"purpose", "appearance", "resourceRefs"},
            f"{prefix}.presentation",
            errors,
        )
        for field in ("purpose", "appearance"):
            if not isinstance(presentation.get(field), str):
                errors.append(f"{prefix}.presentation.{field} must be a string")
        for resource_id in _validate_string_list(
            presentation.get("resourceRefs"),
            f"{prefix}.presentation.resourceRefs",
            errors,
        ):
            stats["resource_refs"].append(
                (f"{prefix}.presentation.resourceRefs", resource_id, node_id)
            )

        bindings = node.get("bindings")
        if not isinstance(bindings, list):
            errors.append(f"{prefix}.bindings must be an array")
            bindings = []
        for index, binding in enumerate(bindings):
            binding_prefix = f"{prefix}.bindings[{index}]"
            if not isinstance(binding, dict):
                errors.append(f"{binding_prefix} must be an object")
                continue
            _require_keys(
                binding,
                ("id", "targetProperty", "sourceRef", "sourceEvidenceIds", "transform"),
                binding_prefix,
                errors,
            )
            _reject_unknown_keys(
                binding,
                {"id", "targetProperty", "sourceRef", "sourceEvidenceIds", "transform"},
                binding_prefix,
                errors,
            )
            for field in ("id", "targetProperty", "sourceRef"):
                if not isinstance(binding.get(field), str) or not binding.get(field):
                    errors.append(f"{binding_prefix}.{field} must be non-empty")
            _validate_evidence_refs(
                binding.get("sourceEvidenceIds"),
                f"{binding_prefix}.sourceEvidenceIds",
                set(evidence_by_id),
                errors,
                non_empty=True,
            )
            if binding.get("transform") is not None and (
                not isinstance(binding.get("transform"), str)
                or not binding.get("transform")
            ):
                errors.append(f"{binding_prefix}.transform must be null or non-empty")

        view_class = str(node.get("viewClass") or "").lower()
        runtime_populated = (
            node.get("nodeKind") == "dynamic"
            or node.get("analysisStatus") == "dynamic"
            or any(token in view_class for token in RUNTIME_POPULATED_VIEW_TOKENS)
        )
        if runtime_populated and not bindings and not node.get("capabilities"):
            errors.append(
                f"{prefix} runtime-populated UI must declare bindings or typed capabilities"
            )

        events = node.get("events")
        if not isinstance(events, list):
            errors.append(f"{prefix}.events must be an array")
            events = []
        for index, event in enumerate(events):
            event_prefix = f"{prefix}.events[{index}]"
            if not isinstance(event, dict):
                errors.append(f"{event_prefix} must be an object")
                continue
            _require_keys(
                event,
                ("id", "trigger", "handlerEvidenceIds", "behaviorContractId"),
                event_prefix,
                errors,
            )
            _reject_unknown_keys(
                event,
                {"id", "trigger", "handlerEvidenceIds", "behaviorContractId"},
                event_prefix,
                errors,
            )
            if not isinstance(event.get("id"), str) or not event.get("id"):
                errors.append(f"{event_prefix}.id must be non-empty")
            if not isinstance(event.get("trigger"), str) or not event.get("trigger"):
                errors.append(f"{event_prefix}.trigger must be non-empty")
            elif event.get("trigger") not in UI_EVENT_TRIGGERS:
                errors.append(f"{event_prefix}.trigger is invalid")
            _validate_evidence_refs(
                event.get("handlerEvidenceIds"),
                f"{event_prefix}.handlerEvidenceIds",
                set(evidence_by_id),
                errors,
                non_empty=True,
            )
            behavior_id = event.get("behaviorContractId")
            if not isinstance(behavior_id, str) or not behavior_id:
                errors.append(f"{event_prefix}.behaviorContractId must be non-empty")
            else:
                behavior_refs.add(behavior_id)

        state_effect_ids = _validate_string_list(
            node.get("stateEffectIds"),
            f"{prefix}.stateEffectIds",
            errors,
        )
        stats["state_effect_refs"].update(state_effect_ids)
        capabilities = node.get("capabilities")
        if not isinstance(capabilities, dict):
            errors.append(f"{prefix}.capabilities must be an object")
            capabilities = {}
        else:
            _reject_unknown_keys(
                capabilities,
                {"list", "tabs", "animation", "tracking", "formatting"},
                f"{prefix}.capabilities",
                errors,
            )
        list_capability = capabilities.get("list")
        if list_capability is not None:
            list_prefix = f"{prefix}.capabilities.list"
            if not isinstance(list_capability, dict):
                errors.append(f"{list_prefix} must be an object")
            else:
                _require_keys(
                    list_capability,
                    (
                        "layoutKind", "itemSurfaceIds", "pagination",
                        "refresh", "emptyStateId",
                    ),
                    list_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    list_capability,
                    {
                        "layoutKind", "itemSurfaceIds", "pagination",
                        "refresh", "emptyStateId",
                    },
                    list_prefix,
                    errors,
                )
                if list_capability.get("layoutKind") not in {
                    "single_column", "double_column", "waterfall", "grid",
                }:
                    errors.append(f"{list_prefix}.layoutKind is invalid")
                for surface_id in _validate_string_list(
                    list_capability.get("itemSurfaceIds"),
                    f"{list_prefix}.itemSurfaceIds",
                    errors,
                    non_empty=True,
                ):
                    stats["surface_refs"].append((list_prefix, surface_id))
                if list_capability.get("pagination") not in {
                    None, "cursor", "page_number", "offset",
                }:
                    errors.append(f"{list_prefix}.pagination is invalid")
                if not isinstance(list_capability.get("refresh"), bool):
                    errors.append(f"{list_prefix}.refresh must be boolean")
                empty_state_id = list_capability.get("emptyStateId")
                if empty_state_id is not None and (
                    not isinstance(empty_state_id, str) or not empty_state_id
                ):
                    errors.append(
                        f"{list_prefix}.emptyStateId must be null or non-empty"
                    )
                elif isinstance(empty_state_id, str):
                    stats["empty_state_refs"].append((list_prefix, empty_state_id))
        tabs = capabilities.get("tabs")
        if tabs is not None:
            tabs_prefix = f"{prefix}.capabilities.tabs"
            if not isinstance(tabs, dict):
                errors.append(f"{tabs_prefix} must be an object")
            else:
                _require_keys(
                    tabs,
                    ("items", "titleSource", "sticky", "switchMethods"),
                    tabs_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    tabs,
                    {"items", "titleSource", "sticky", "switchMethods"},
                    tabs_prefix,
                    errors,
                )
                tab_items = tabs.get("items")
                if not _non_empty_list(tab_items):
                    errors.append(f"{tabs_prefix}.items must be non-empty")
                    tab_items = []
                tab_ids: set[str] = set()
                for index, tab_item in enumerate(tab_items):
                    tab_prefix = f"{tabs_prefix}.items[{index}]"
                    if not isinstance(tab_item, dict):
                        errors.append(f"{tab_prefix} must be an object")
                        continue
                    _require_keys(
                        tab_item,
                        ("id", "titleRef", "contentSurfaceId", "sourceEvidenceIds"),
                        tab_prefix,
                        errors,
                    )
                    _reject_unknown_keys(
                        tab_item,
                        {"id", "titleRef", "contentSurfaceId", "sourceEvidenceIds"},
                        tab_prefix,
                        errors,
                    )
                    tab_id = tab_item.get("id")
                    if not isinstance(tab_id, str) or not tab_id:
                        errors.append(f"{tab_prefix}.id must be non-empty")
                    elif tab_id in tab_ids:
                        errors.append(f"duplicate tab id in {tabs_prefix}: {tab_id}")
                    else:
                        tab_ids.add(tab_id)
                    if (
                        not isinstance(tab_item.get("titleRef"), str)
                        or not tab_item.get("titleRef")
                    ):
                        errors.append(f"{tab_prefix}.titleRef must be non-empty")
                    content_surface_id = tab_item.get("contentSurfaceId")
                    if content_surface_id is not None and (
                        not isinstance(content_surface_id, str)
                        or not content_surface_id
                    ):
                        errors.append(
                            f"{tab_prefix}.contentSurfaceId must be null or non-empty"
                        )
                    elif isinstance(content_surface_id, str):
                        stats["surface_refs"].append(
                            (tab_prefix, content_surface_id)
                        )
                    _validate_evidence_refs(
                        tab_item.get("sourceEvidenceIds"),
                        f"{tab_prefix}.sourceEvidenceIds",
                        set(evidence_by_id),
                        errors,
                        non_empty=True,
                    )
                if tabs.get("titleSource") not in {
                    "fixed", "resource", "server", "runtime",
                }:
                    errors.append(f"{tabs_prefix}.titleSource is invalid")
                if not isinstance(tabs.get("sticky"), bool):
                    errors.append(f"{tabs_prefix}.sticky must be boolean")
                for method in _validate_string_list(
                    tabs.get("switchMethods"),
                    f"{tabs_prefix}.switchMethods",
                    errors,
                    non_empty=True,
                ):
                    if method not in {"click", "swipe"}:
                        errors.append(f"{tabs_prefix}.switchMethods contains invalid value")
        animation = capabilities.get("animation")
        if animation is not None:
            animation_prefix = f"{prefix}.capabilities.animation"
            if not isinstance(animation, dict):
                errors.append(f"{animation_prefix} must be an object")
            else:
                _require_keys(
                    animation,
                    ("kind", "parameters", "sourceEvidenceIds"),
                    animation_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    animation,
                    {"kind", "parameters", "sourceEvidenceIds"},
                    animation_prefix,
                    errors,
                )
                if not isinstance(animation.get("kind"), str) or not animation.get("kind"):
                    errors.append(f"{animation_prefix}.kind must be non-empty")
                if not isinstance(animation.get("parameters"), dict):
                    errors.append(f"{animation_prefix}.parameters must be an object")
                _validate_evidence_refs(
                    animation.get("sourceEvidenceIds"),
                    f"{animation_prefix}.sourceEvidenceIds",
                    set(evidence_by_id),
                    errors,
                    non_empty=True,
                )
        tracking = capabilities.get("tracking")
        if tracking is not None:
            tracking_prefix = f"{prefix}.capabilities.tracking"
            if not isinstance(tracking, list):
                errors.append(f"{tracking_prefix} must be an array")
                tracking = []
            for index, tracking_item in enumerate(tracking):
                item_prefix = f"{tracking_prefix}[{index}]"
                if not isinstance(tracking_item, dict):
                    errors.append(f"{item_prefix} must be an object")
                    continue
                _require_keys(
                    tracking_item,
                    ("event", "trigger", "params", "sourceEvidenceIds"),
                    item_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    tracking_item,
                    {"event", "trigger", "params", "sourceEvidenceIds"},
                    item_prefix,
                    errors,
                )
                for field in ("event", "trigger"):
                    if (
                        not isinstance(tracking_item.get(field), str)
                        or not tracking_item.get(field)
                    ):
                        errors.append(f"{item_prefix}.{field} must be non-empty")
                if not isinstance(tracking_item.get("params"), dict):
                    errors.append(f"{item_prefix}.params must be an object")
                _validate_evidence_refs(
                    tracking_item.get("sourceEvidenceIds"),
                    f"{item_prefix}.sourceEvidenceIds",
                    set(evidence_by_id),
                    errors,
                    non_empty=True,
                )
        formatting = capabilities.get("formatting")
        if formatting is not None:
            formatting_prefix = f"{prefix}.capabilities.formatting"
            if not isinstance(formatting, dict):
                errors.append(f"{formatting_prefix} must be an object")
            else:
                _require_keys(
                    formatting,
                    ("rule", "sourceEvidenceIds"),
                    formatting_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    formatting,
                    {"rule", "sourceEvidenceIds"},
                    formatting_prefix,
                    errors,
                )
                if not isinstance(formatting.get("rule"), str) or not formatting.get("rule"):
                    errors.append(f"{formatting_prefix}.rule must be non-empty")
                _validate_evidence_refs(
                    formatting.get("sourceEvidenceIds"),
                    f"{formatting_prefix}.sourceEvidenceIds",
                    set(evidence_by_id),
                    errors,
                    non_empty=True,
                )

        children = node.get("children")
        if not isinstance(children, list):
            errors.append(f"{prefix}.children must be an array")
            children = []
        for index, child in enumerate(children):
            visit(child, f"{prefix}.children[{index}]", node_id if isinstance(node_id, str) else parent_id)

    visit(render_tree, root_prefix)
    return behavior_refs, stats


def _validate_contract(
    document: dict[str, Any],
    artifact_root: Path | None = None,
    source_root: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        (
            "schemaVersion",
            "scope",
            "sourceManifest",
            "sourceEvidence",
            "targetCapabilities",
            "uiContract",
            "behaviorContracts",
            "dependencyDecisions",
            "platformContracts",
            "platformCapabilityDecisions",
            "slices",
            "acceptanceItems",
        ),
        "contract",
        errors,
    )
    _reject_unknown_keys(
        document,
        {
            "schemaVersion", "scope", "sourceManifest", "sourceEvidence",
            "targetCapabilities", "uiContract", "behaviorContracts",
            "dependencyDecisions", "platformContracts", "platformCapabilityDecisions",
            "slices", "acceptanceItems", "contractShards", "migrationTopology",
        },
        "contract",
        errors,
    )
    if document.get("schemaVersion") != "3.0":
        errors.append("contract.schemaVersion must be 3.0")

    scope = _require_object(document.get("scope"), "scope", errors)
    _require_keys(
        scope,
        ("mode", "entries", "required", "supporting", "boundaries", "outOfScope"),
        "scope",
        errors,
    )
    _reject_unknown_keys(
        scope,
        {"mode", "entries", "required", "supporting", "boundaries", "outOfScope"},
        "scope",
        errors,
    )
    if scope.get("mode") not in {"full_project", "selected_feature", "incremental"}:
        errors.append("scope.mode must be full_project, selected_feature, or incremental")
    for field in ("entries", "required"):
        _validate_string_list(scope.get(field), f"scope.{field}", errors, non_empty=True)
    for field in ("supporting", "boundaries", "outOfScope"):
        _validate_string_list(scope.get(field), f"scope.{field}", errors)

    evidence = document.get("sourceEvidence")
    if not _non_empty_list(evidence):
        errors.append("contract.sourceEvidence must be a non-empty array")
        evidence = []
    evidence_ids: set[str] = set()
    evidence_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(evidence):
        if not isinstance(item, dict):
            errors.append(f"sourceEvidence[{index}] must be an object")
            continue
        prefix = f"sourceEvidence[{index}]"
        _require_keys(item, ("id", "path", "kind", "sha256"), prefix, errors)
        _reject_unknown_keys(
            item,
            {
                "id", "path", "kind", "sha256", "symbol", "selector",
                "lineStart", "lineEnd", "fact", "module", "qualifier",
            },
            prefix,
            errors,
        )
        evidence_id = item.get("id")
        if isinstance(evidence_id, str) and evidence_id:
            if evidence_id in evidence_ids:
                errors.append(f"duplicate source evidence id: {evidence_id}")
            evidence_ids.add(evidence_id)
            evidence_by_id[evidence_id] = item
        else:
            errors.append(f"{prefix}.id must be non-empty")
        for field in ("path", "kind"):
            if not isinstance(item.get(field), str) or not item.get(field):
                errors.append(f"{prefix}.{field} must be non-empty")
        for field in ("symbol", "selector", "fact", "module", "qualifier"):
            if field in item and (
                not isinstance(item.get(field), str) or not item.get(field)
            ):
                errors.append(f"{prefix}.{field} must be non-empty")
        for field in ("lineStart", "lineEnd"):
            if field in item and (
                isinstance(item.get(field), bool)
                or not isinstance(item.get(field), int)
                or item[field] < 1
            ):
                errors.append(f"{prefix}.{field} must be a positive integer")
        digest = item.get("sha256")
        if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
            errors.append(f"{prefix}.sha256 must be a lowercase SHA-256 digest")
        if source_root is not None and isinstance(item.get("path"), str):
            try:
                source_path = _resolve_source_xml(source_root, item["path"])
                actual_digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
            except (OSError, ValueError) as exc:
                errors.append(f"{prefix}.path cannot be read from source root: {exc}")
            else:
                if digest != actual_digest:
                    errors.append(
                        f"{prefix}.sha256 does not match source file {item['path']}"
                    )

    source_manifest = _require_object(
        document.get("sourceManifest"), "sourceManifest", errors
    )
    _require_keys(
        source_manifest,
        (
            "revision", "entryEvidenceIds", "reachableEvidenceIds",
            "closureEdges", "unresolvedReferences",
        ),
        "sourceManifest",
        errors,
    )
    _reject_unknown_keys(
        source_manifest,
        {
            "revision", "entryEvidenceIds", "reachableEvidenceIds",
            "closureEdges", "unresolvedReferences",
        },
        "sourceManifest",
        errors,
    )
    revision = _require_object(
        source_manifest.get("revision"), "sourceManifest.revision", errors
    )
    _require_keys(revision, ("kind", "value"), "sourceManifest.revision", errors)
    _reject_unknown_keys(
        revision,
        {"kind", "value"},
        "sourceManifest.revision",
        errors,
    )
    if revision.get("kind") not in {"git", "tree_hash", "working_tree"}:
        errors.append("sourceManifest.revision.kind must be git, tree_hash, or working_tree")
    if not isinstance(revision.get("value"), str) or not revision.get("value"):
        errors.append("sourceManifest.revision.value must be non-empty")
    entry_evidence_ids = _validate_evidence_refs(
        source_manifest.get("entryEvidenceIds"),
        "sourceManifest.entryEvidenceIds",
        evidence_ids,
        errors,
        non_empty=True,
    )
    reachable_evidence_ids = _validate_evidence_refs(
        source_manifest.get("reachableEvidenceIds"),
        "sourceManifest.reachableEvidenceIds",
        evidence_ids,
        errors,
        non_empty=True,
    )
    if not set(entry_evidence_ids).issubset(set(reachable_evidence_ids)):
        errors.append(
            "sourceManifest.entryEvidenceIds must be included in reachableEvidenceIds"
        )
    if set(reachable_evidence_ids) != evidence_ids:
        errors.append(
            "sourceManifest.reachableEvidenceIds must exactly classify all sourceEvidence"
        )
    closure_edges = source_manifest.get("closureEdges")
    if not isinstance(closure_edges, list):
        errors.append("sourceManifest.closureEdges must be an array")
        closure_edges = []
    closure_edge_ids: set[str] = set()
    for index, edge in enumerate(closure_edges):
        prefix = f"sourceManifest.closureEdges[{index}]"
        if not isinstance(edge, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            edge,
            ("id", "fromEvidenceId", "toEvidenceId", "kind", "selector"),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            edge,
            {"id", "fromEvidenceId", "toEvidenceId", "kind", "selector"},
            prefix,
            errors,
        )
        edge_id = edge.get("id")
        if not isinstance(edge_id, str) or not edge_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif edge_id in closure_edge_ids:
            errors.append(f"duplicate source closure edge id: {edge_id}")
        else:
            closure_edge_ids.add(edge_id)
        for field in ("fromEvidenceId", "toEvidenceId"):
            if edge.get(field) not in evidence_ids:
                errors.append(f"{prefix}.{field} references missing source evidence")
        if edge.get("kind") not in SOURCE_CLOSURE_KINDS:
            errors.append(f"{prefix}.kind is invalid")
        if edge.get("toEvidenceId") not in reachable_evidence_ids:
            errors.append(f"{prefix}.toEvidenceId must be reachable")
        if not isinstance(edge.get("selector"), str) or not edge.get("selector"):
            errors.append(f"{prefix}.selector must be non-empty")
    unresolved = source_manifest.get("unresolvedReferences")
    if not isinstance(unresolved, list):
        errors.append("sourceManifest.unresolvedReferences must be an array")
        unresolved = []
    for index, item in enumerate(unresolved):
        prefix = f"sourceManifest.unresolvedReferences[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            item, ("fromEvidenceId", "kind", "reference", "reason"), prefix, errors
        )
        _reject_unknown_keys(
            item,
            {"fromEvidenceId", "kind", "reference", "reason"},
            prefix,
            errors,
        )
        if item.get("fromEvidenceId") not in evidence_ids:
            errors.append(f"{prefix}.fromEvidenceId references missing source evidence")
        for field in ("kind", "reference", "reason"):
            if not isinstance(item.get(field), str) or not item.get(field):
                errors.append(f"{prefix}.{field} must be non-empty")
    if source_root is not None:
        _validate_discovered_layout_closure(
            source_root,
            scope,
            evidence_by_id,
            source_manifest,
            errors,
        )

    behaviors = document.get("behaviorContracts")
    if not isinstance(behaviors, list):
        errors.append("contract.behaviorContracts must be an array")
        behaviors = []
    behavior_ids: set[str] = set()
    behavior_acceptance_refs: dict[str, list[str]] = {}
    behavior_subject_refs: list[tuple[str, str, str]] = []
    for index, behavior in enumerate(behaviors):
        prefix = f"behaviorContracts[{index}]"
        if not isinstance(behavior, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            behavior,
            (
                "id", "kind", "sourceEvidenceIds", "trigger", "execution", "inputs",
                "callEdges", "dataFlows", "outcomes", "acceptanceIds",
            ),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            behavior,
            {
                "id", "sliceId", "knowledgeTags", "kind", "sourceEvidenceIds", "trigger",
                "execution", "inputs", "callEdges", "dataFlows", "outcomes",
                "acceptanceIds",
            },
            prefix,
            errors,
        )
        behavior_id = behavior.get("id")
        if isinstance(behavior_id, str) and behavior_id:
            if behavior_id in behavior_ids:
                errors.append(f"duplicate behavior contract id: {behavior_id}")
            behavior_ids.add(behavior_id)
        else:
            errors.append(f"{prefix}.id must be non-empty")
        if behavior.get("kind") not in BEHAVIOR_KINDS:
            errors.append(f"{prefix}.kind is invalid")
        knowledge_tags = _validate_knowledge_tags(
            behavior.get("knowledgeTags"),
            f"{prefix}.knowledgeTags",
            errors,
        )
        _validate_evidence_refs(
            behavior.get("sourceEvidenceIds"),
            f"{prefix}.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )
        trigger = _require_object(behavior.get("trigger"), f"{prefix}.trigger", errors)
        _require_keys(trigger, ("kind", "sourceNodeId"), f"{prefix}.trigger", errors)
        _reject_unknown_keys(
            trigger,
            {"kind", "sourceNodeId"},
            f"{prefix}.trigger",
            errors,
        )
        if not isinstance(trigger.get("kind"), str) or not trigger.get("kind"):
            errors.append(f"{prefix}.trigger.kind must be non-empty")
        source_node_id = trigger.get("sourceNodeId")
        if source_node_id is not None:
            if not isinstance(source_node_id, str) or not source_node_id:
                errors.append(f"{prefix}.trigger.sourceNodeId must be null or non-empty")
            else:
                behavior_subject_refs.append(
                    (prefix, "node", source_node_id)
                )
        execution = _require_object(
            behavior.get("execution"), f"{prefix}.execution", errors
        )
        _require_keys(
            execution,
            ("mode", "sourceEvidenceIds"),
            f"{prefix}.execution",
            errors,
        )
        _reject_unknown_keys(
            execution,
            {
                "mode", "threading", "cancellation", "ordering",
                "retryPolicy", "scopeOwner", "delivery",
                "inactiveSubscriberPolicy", "replayCount", "backpressure",
                "callbackCleanup", "sourceEvidenceIds",
            },
            f"{prefix}.execution",
            errors,
        )
        if execution.get("mode") not in BEHAVIOR_EXECUTION_MODES:
            errors.append(f"{prefix}.execution.mode is invalid")
        _validate_extended_execution(
            execution,
            knowledge_tags,
            f"{prefix}.execution",
            errors,
        )
        _validate_evidence_refs(
            execution.get("sourceEvidenceIds"),
            f"{prefix}.execution.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )
        inputs = behavior.get("inputs")
        if not isinstance(inputs, list):
            errors.append(f"{prefix}.inputs must be an array")
        else:
            input_names: set[str] = set()
            for input_index, input_item in enumerate(inputs):
                input_prefix = f"{prefix}.inputs[{input_index}]"
                if not isinstance(input_item, dict):
                    errors.append(f"{input_prefix} must be an object")
                    continue
                _require_keys(
                    input_item, ("name", "type", "sourceRef"), input_prefix, errors
                )
                _reject_unknown_keys(
                    input_item,
                    {"name", "type", "sourceRef"},
                    input_prefix,
                    errors,
                )
                for field in ("name", "type", "sourceRef"):
                    if not isinstance(input_item.get(field), str) or not input_item.get(field):
                        errors.append(f"{input_prefix}.{field} must be non-empty")
                input_name = input_item.get("name")
                if isinstance(input_name, str) and input_name:
                    if input_name in input_names:
                        errors.append(
                            f"duplicate behavior input name in {prefix}: {input_name}"
                        )
                    input_names.add(input_name)
        call_edges = behavior.get("callEdges")
        if not _non_empty_list(call_edges):
            errors.append(f"{prefix}.callEdges must be non-empty")
            call_edges = []
        call_edge_ids: set[str] = set()
        for edge_index, edge in enumerate(call_edges):
            edge_prefix = f"{prefix}.callEdges[{edge_index}]"
            if not isinstance(edge, dict):
                errors.append(f"{edge_prefix} must be an object")
                continue
            _require_keys(
                edge,
                ("id", "fromEvidenceId", "toEvidenceId", "kind"),
                edge_prefix,
                errors,
            )
            _reject_unknown_keys(
                edge,
                {"id", "fromEvidenceId", "toEvidenceId", "kind"},
                edge_prefix,
                errors,
            )
            edge_id = edge.get("id")
            if not isinstance(edge_id, str) or not edge_id:
                errors.append(f"{edge_prefix}.id must be non-empty")
            elif edge_id in call_edge_ids:
                errors.append(f"duplicate call edge id in {prefix}: {edge_id}")
            else:
                call_edge_ids.add(edge_id)
            for field in ("fromEvidenceId", "toEvidenceId"):
                if edge.get(field) not in evidence_ids:
                    errors.append(f"{edge_prefix}.{field} references missing source evidence")
            if not isinstance(edge.get("kind"), str) or not edge.get("kind"):
                errors.append(f"{edge_prefix}.kind must be non-empty")
        data_flows = behavior.get("dataFlows")
        if not isinstance(data_flows, list):
            errors.append(f"{prefix}.dataFlows must be an array")
        else:
            data_flow_ids: set[str] = set()
            for flow_index, flow in enumerate(data_flows):
                flow_prefix = f"{prefix}.dataFlows[{flow_index}]"
                if not isinstance(flow, dict):
                    errors.append(f"{flow_prefix} must be an object")
                    continue
                _require_keys(
                    flow,
                    ("id", "from", "to", "transform", "sourceEvidenceIds"),
                    flow_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    flow,
                    {"id", "from", "to", "transform", "sourceEvidenceIds"},
                    flow_prefix,
                    errors,
                )
                flow_id = flow.get("id")
                if not isinstance(flow_id, str) or not flow_id:
                    errors.append(f"{flow_prefix}.id must be non-empty")
                elif flow_id in data_flow_ids:
                    errors.append(f"duplicate data flow id in {prefix}: {flow_id}")
                else:
                    data_flow_ids.add(flow_id)
                for field in ("from", "to"):
                    if not isinstance(flow.get(field), str) or not flow.get(field):
                        errors.append(f"{flow_prefix}.{field} must be non-empty")
                transform = flow.get("transform")
                if transform is not None and (
                    not isinstance(transform, str) or not transform
                ):
                    errors.append(f"{flow_prefix}.transform must be null or non-empty")
                _validate_evidence_refs(
                    flow.get("sourceEvidenceIds"),
                    f"{flow_prefix}.sourceEvidenceIds",
                    evidence_ids,
                    errors,
                    non_empty=True,
                )
        outcomes = behavior.get("outcomes")
        if not _non_empty_list(outcomes):
            errors.append(f"{prefix}.outcomes must be non-empty")
            outcomes = []
        behavior_outcome_ids: set[str] = set()
        behavior_effect_ids: set[str] = set()
        for outcome_index, outcome in enumerate(outcomes):
            outcome_prefix = f"{prefix}.outcomes[{outcome_index}]"
            if not isinstance(outcome, dict):
                errors.append(f"{outcome_prefix} must be an object")
                continue
            _require_keys(outcome, ("id", "condition", "effects"), outcome_prefix, errors)
            _reject_unknown_keys(
                outcome,
                {"id", "condition", "effects"},
                outcome_prefix,
                errors,
            )
            outcome_id = outcome.get("id")
            if not isinstance(outcome_id, str) or not outcome_id:
                errors.append(f"{outcome_prefix}.id must be non-empty")
            elif outcome_id in behavior_outcome_ids:
                errors.append(f"duplicate outcome id in {prefix}: {outcome_id}")
            else:
                behavior_outcome_ids.add(outcome_id)
            condition = _require_object(
                outcome.get("condition"), f"{outcome_prefix}.condition", errors
            )
            _require_keys(
                condition,
                ("kind", "expression", "sourceEvidenceIds"),
                f"{outcome_prefix}.condition",
                errors,
            )
            _reject_unknown_keys(
                condition,
                {"kind", "expression", "sourceEvidenceIds"},
                f"{outcome_prefix}.condition",
                errors,
            )
            if condition.get("kind") not in {
                "always", "success", "failure", "empty", "predicate",
            }:
                errors.append(f"{outcome_prefix}.condition.kind is invalid")
            if condition.get("kind") == "predicate" and (
                not isinstance(condition.get("expression"), str)
                or not condition.get("expression")
            ):
                errors.append(
                    f"{outcome_prefix}.condition.expression is required for predicate"
                )
            _validate_evidence_refs(
                condition.get("sourceEvidenceIds"),
                f"{outcome_prefix}.condition.sourceEvidenceIds",
                evidence_ids,
                errors,
                non_empty=True,
            )
            effects = outcome.get("effects")
            if not _non_empty_list(effects):
                errors.append(f"{outcome_prefix}.effects must be non-empty")
                effects = []
            for effect_index, effect in enumerate(effects):
                effect_prefix = f"{outcome_prefix}.effects[{effect_index}]"
                if not isinstance(effect, dict):
                    errors.append(f"{effect_prefix} must be an object")
                    continue
                _require_keys(
                    effect,
                    (
                        "id", "kind", "targetKind", "targetId", "operation",
                        "valueRef", "sourceEvidenceIds",
                    ),
                    effect_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    effect,
                    {
                        "id", "kind", "targetKind", "targetId", "operation",
                        "valueRef", "sourceEvidenceIds",
                    },
                    effect_prefix,
                    errors,
                )
                effect_id = effect.get("id")
                if not isinstance(effect_id, str) or not effect_id:
                    errors.append(f"{effect_prefix}.id must be non-empty")
                elif effect_id in behavior_effect_ids:
                    errors.append(
                        f"duplicate logic effect id in {prefix}: {effect_id}"
                    )
                else:
                    behavior_effect_ids.add(effect_id)
                if effect.get("kind") not in LOGIC_EFFECT_KINDS:
                    errors.append(f"{effect_prefix}.kind is invalid")
                target_kind = effect.get("targetKind")
                target_id = effect.get("targetId")
                if target_kind not in ACCEPTANCE_SUBJECT_KINDS:
                    errors.append(f"{effect_prefix}.targetKind is invalid")
                if not isinstance(target_id, str) or not target_id:
                    errors.append(f"{effect_prefix}.targetId must be non-empty")
                else:
                    behavior_subject_refs.append(
                        (effect_prefix, str(target_kind), target_id)
                    )
                if (
                    not isinstance(effect.get("operation"), str)
                    or not effect.get("operation")
                ):
                    errors.append(f"{effect_prefix}.operation must be non-empty")
                value_ref = effect.get("valueRef")
                if value_ref is not None and (
                    not isinstance(value_ref, str) or not value_ref
                ):
                    errors.append(f"{effect_prefix}.valueRef must be null or non-empty")
                _validate_evidence_refs(
                    effect.get("sourceEvidenceIds"),
                    f"{effect_prefix}.sourceEvidenceIds",
                    evidence_ids,
                    errors,
                    non_empty=True,
                )
        if isinstance(behavior_id, str) and behavior_id:
            behavior_acceptance_refs[behavior_id] = _validate_string_list(
                behavior.get("acceptanceIds"),
                f"{prefix}.acceptanceIds",
                errors,
                non_empty=True,
            )

    capabilities = _require_object(document.get("targetCapabilities"), "targetCapabilities", errors)
    _require_keys(
        capabilities,
        (
            "modules", "sourceSets", "requiredTargets", "buildCommands",
            "resourceSystem", "navigationSystem", "executionMatrix",
        ),
        "targetCapabilities",
        errors,
    )
    _reject_unknown_keys(
        capabilities,
        {
            "modules", "sourceSets", "requiredTargets", "buildCommands",
            "resourceSystem", "navigationSystem", "executionMatrix",
        },
        "targetCapabilities",
        errors,
    )
    for field in ("modules", "sourceSets"):
        _validate_string_list(
            capabilities.get(field),
            f"targetCapabilities.{field}",
            errors,
            non_empty=True,
        )
    for field in ("resourceSystem", "navigationSystem"):
        if not isinstance(capabilities.get(field), str) or not capabilities.get(field):
            errors.append(f"targetCapabilities.{field} must be non-empty")
    required_targets = capabilities.get("requiredTargets")
    commands = capabilities.get("buildCommands")
    if not _non_empty_list(required_targets):
        errors.append("targetCapabilities.requiredTargets must be non-empty")
    if not isinstance(commands, dict) or not commands:
        errors.append("targetCapabilities.buildCommands must define commands for required targets")
        commands = {}
    for target in required_targets if isinstance(required_targets, list) else []:
        if target not in commands or not commands.get(target):
            errors.append(f"targetCapabilities.buildCommands is missing required target: {target}")
    execution_matrix = capabilities.get("executionMatrix")
    if not _non_empty_list(execution_matrix):
        errors.append("targetCapabilities.executionMatrix must be non-empty")
        execution_matrix = []
    execution_targets: set[str] = set()
    for index, target_execution in enumerate(execution_matrix):
        prefix = f"targetCapabilities.executionMatrix[{index}]"
        if not isinstance(target_execution, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            target_execution, ("target", *EXECUTION_PHASES), prefix, errors
        )
        _reject_unknown_keys(
            target_execution,
            {"target", *EXECUTION_PHASES},
            prefix,
            errors,
        )
        target = target_execution.get("target")
        if not isinstance(target, str) or not target:
            errors.append(f"{prefix}.target must be non-empty")
        elif target in execution_targets:
            errors.append(f"duplicate target execution entry: {target}")
        else:
            execution_targets.add(target)
        for phase in EXECUTION_PHASES:
            gate_prefix = f"{prefix}.{phase}"
            gate = _require_object(target_execution.get(phase), gate_prefix, errors)
            _require_keys(
                gate,
                ("required", "availability", "command", "evidenceKind", "blocker"),
                gate_prefix,
                errors,
            )
            _reject_unknown_keys(
                gate,
                {"required", "availability", "command", "evidenceKind", "blocker"},
                gate_prefix,
                errors,
            )
            required = gate.get("required")
            availability = gate.get("availability")
            if not isinstance(required, bool):
                errors.append(f"{gate_prefix}.required must be boolean")
            if availability not in EXECUTION_AVAILABILITIES:
                errors.append(
                    f"{gate_prefix}.availability must be one of: "
                    f"{', '.join(sorted(EXECUTION_AVAILABILITIES))}"
                )
            if availability == "executable" and (
                not isinstance(gate.get("command"), str) or not gate.get("command")
            ):
                errors.append(f"{gate_prefix}.command is required when executable")
            if availability == "blocked" and (
                not isinstance(gate.get("blocker"), str) or not gate.get("blocker")
            ):
                errors.append(f"{gate_prefix}.blocker is required when blocked")
            if required is True and availability == "not_applicable":
                errors.append(
                    f"{gate_prefix} cannot be not_applicable when the phase is required"
                )
            if not isinstance(gate.get("evidenceKind"), str) or not gate.get("evidenceKind"):
                errors.append(f"{gate_prefix}.evidenceKind must be non-empty")
    if isinstance(required_targets, list) and execution_targets != set(required_targets):
        errors.append(
            "targetCapabilities.executionMatrix must exactly cover requiredTargets"
        )

    slices = document.get("slices")
    acceptance = document.get("acceptanceItems")
    if not _non_empty_list(slices):
        errors.append("contract.slices must be a non-empty array")
        slices = []
    if not _non_empty_list(acceptance):
        errors.append("contract.acceptanceItems must be a non-empty array")
        acceptance = []

    acceptance_ids: set[str] = set()
    acceptance_by_id: dict[str, dict[str, Any]] = {}
    acceptance_subject_refs: list[tuple[str, str, str]] = []
    global_validation_ids: set[str] = set()
    for index, item in enumerate(acceptance):
        prefix = f"acceptanceItems[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            item,
            ("id", "kind", "subjectRefs", "sourceEvidenceIds", "validation"),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            item,
            {
                "id", "kind", "subjectRefs", "sourceEvidenceIds",
                "validation", "layoutContractIds",
            },
            prefix,
            errors,
        )
        acceptance_id = item.get("id")
        if isinstance(acceptance_id, str) and acceptance_id:
            if acceptance_id in acceptance_ids:
                errors.append(f"duplicate acceptance item id: {acceptance_id}")
            acceptance_ids.add(acceptance_id)
            acceptance_by_id[acceptance_id] = item
        else:
            errors.append(f"{prefix}.id must be non-empty")
        if item.get("kind") not in ACCEPTANCE_KINDS:
            errors.append(
                f"{prefix}.kind must be one of: {', '.join(sorted(ACCEPTANCE_KINDS))}"
            )
        _validate_evidence_refs(
            item.get("sourceEvidenceIds"),
            f"{prefix}.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )
        subject_refs = item.get("subjectRefs")
        if not _non_empty_list(subject_refs):
            errors.append(f"{prefix}.subjectRefs must be non-empty")
            subject_refs = []
        for subject_index, subject in enumerate(subject_refs):
            subject_prefix = f"{prefix}.subjectRefs[{subject_index}]"
            if not isinstance(subject, dict):
                errors.append(f"{subject_prefix} must be an object")
                continue
            _require_keys(subject, ("kind", "id"), subject_prefix, errors)
            _reject_unknown_keys(
                subject,
                {"kind", "id"},
                subject_prefix,
                errors,
            )
            subject_kind = subject.get("kind")
            subject_id = subject.get("id")
            if subject_kind not in ACCEPTANCE_SUBJECT_KINDS:
                errors.append(f"{subject_prefix}.kind is invalid")
            if not isinstance(subject_id, str) or not subject_id:
                errors.append(f"{subject_prefix}.id must be non-empty")
            else:
                acceptance_subject_refs.append(
                    (subject_prefix, str(subject_kind), subject_id)
                )
        validation = item.get("validation")
        if not _non_empty_list(validation):
            errors.append(f"acceptance item {acceptance_id} must define validation")
            validation = []
        validation_ids: set[str] = set()
        for check_index, check in enumerate(validation):
            check_prefix = f"{prefix}.validation[{check_index}]"
            if not isinstance(check, dict):
                errors.append(f"{check_prefix} must be an object")
                continue
            _require_keys(
                check,
                ("id", "kind", "oracle", "requiredTargets", "evidenceRequired"),
                check_prefix,
                errors,
            )
            _reject_unknown_keys(
                check,
                {"id", "kind", "oracle", "requiredTargets", "evidenceRequired"},
                check_prefix,
                errors,
            )
            check_id = check.get("id")
            if not isinstance(check_id, str) or not check_id:
                errors.append(f"{check_prefix}.id must be non-empty")
            elif check_id in validation_ids:
                errors.append(f"duplicate validation check id in {acceptance_id}: {check_id}")
            else:
                validation_ids.add(check_id)
                if check_id in global_validation_ids:
                    errors.append(
                        f"duplicate validation check id across acceptance items: "
                        f"{check_id}"
                    )
                global_validation_ids.add(check_id)
            if check.get("kind") not in ACCEPTANCE_CHECK_KINDS:
                errors.append(f"{check_prefix}.kind is invalid")
            oracle = _require_object(
                check.get("oracle"), f"{check_prefix}.oracle", errors
            )
            _require_keys(oracle, ("type", "expected"), f"{check_prefix}.oracle", errors)
            _reject_unknown_keys(
                oracle,
                {"type", "expected"},
                f"{check_prefix}.oracle",
                errors,
            )
            if oracle.get("type") not in ORACLE_TYPES:
                errors.append(f"{check_prefix}.oracle.type is invalid")
            for target in _validate_string_list(
                check.get("requiredTargets"),
                f"{check_prefix}.requiredTargets",
                errors,
                non_empty=True,
            ):
                if isinstance(required_targets, list) and target not in required_targets:
                    errors.append(
                        f"{check_prefix}.requiredTargets references unknown target: {target}"
                    )
            evidence_requirements = _validate_string_list(
                check.get("evidenceRequired"),
                f"{check_prefix}.evidenceRequired",
                errors,
                non_empty=True,
            )
            for requirement in evidence_requirements:
                if requirement not in EVIDENCE_REQUIREMENTS:
                    errors.append(
                        f"{check_prefix}.evidenceRequired contains invalid value: "
                        f"{requirement}"
                    )
        if item.get("kind") == "behavior" and not _has_acceptance_check(
            item,
            kinds=BEHAVIOR_EVIDENCE_CHECK_KINDS,
            oracle_types=SEMANTIC_ORACLE_TYPES,
        ):
            errors.append(
                f"acceptance item {acceptance_id} behavior requires a unit-test, "
                "integration-test, runtime, or ui-runtime check with a semantic oracle"
            )
        if item.get("kind") == "ui" and not _has_acceptance_check(
            item,
            kinds=UI_EVIDENCE_CHECK_KINDS,
            oracle_types=SEMANTIC_ORACLE_TYPES,
        ):
            errors.append(
                f"acceptance item {acceptance_id} UI requires ui-structure or "
                "ui-runtime validation with a semantic oracle"
            )
        if _non_empty_list(item.get("layoutContractIds")) and not _has_acceptance_check(
            item,
            kinds=LAYOUT_CHECK_KINDS,
            oracle_types=SEMANTIC_ORACLE_TYPES,
        ):
            errors.append(
                f"acceptance item {acceptance_id} layout contracts require "
                "ui-structure or ui-runtime validation with a semantic oracle"
            )

    for behavior_id, refs in behavior_acceptance_refs.items():
        for acceptance_id in refs:
            if acceptance_id not in acceptance_ids:
                errors.append(
                    f"behavior contract {behavior_id} references missing acceptance item: "
                    f"{acceptance_id}"
                )

    ui_contract = _require_object(document.get("uiContract"), "uiContract", errors)
    _require_keys(
        ui_contract,
        (
            "uiScope", "screens", "stateMachines", "resources", "navigation",
            "layoutClosure", "criticalLayoutContracts",
        ),
        "uiContract",
        errors,
    )
    _reject_unknown_keys(
        ui_contract,
        {
            "uiScope", "screens", "stateMachines", "resources", "navigation",
            "layoutClosure", "criticalLayoutContracts",
        },
        "uiContract",
        errors,
    )
    if ui_contract.get("uiScope") not in {"none", "supporting", "required"}:
        errors.append("uiContract.uiScope must be none, supporting, or required")
    declares_layout = _declares_android_layout(ui_contract.get("resources"))
    declared_layout_assets = _declared_android_layout_assets(ui_contract.get("resources"))
    has_layout_evidence = _has_android_layout_evidence(evidence)
    if declares_layout and not _has_android_layout_evidence(evidence):
        errors.append(
            "uiContract declares Android layout resources but sourceEvidence has no concrete "
            "res/layout/*.xml item with kind layout, resource, or xml"
        )
    if has_layout_evidence and not declares_layout:
        errors.append(
            "sourceEvidence contains Android layouts but uiContract.resources does not classify them"
        )
    screens = ui_contract.get("screens")
    if not isinstance(screens, list):
        errors.append("uiContract.screens must be an array")
        screens = []
    if ui_contract.get("uiScope") != "none" and not screens:
        errors.append("uiContract.screens must be non-empty for a UI-bearing scope")
    render_behavior_refs: set[str] = set()
    render_tree_stats: dict[str, Any] = {
        "nodes": 0,
        "layout_backed_nodes": 0,
        "layout_backed_nodes_with_attrs": 0,
        "nodes_by_id": {},
        "parent_by_id": {},
        "layout_nodes_by_evidence": {},
        "state_effect_refs": set(),
        "surface_refs": [],
        "resource_refs": [],
        "constraint_node_refs": [],
        "empty_state_refs": [],
    }
    render_node_ids: set[str] = set()
    screen_ids: set[str] = set()
    attachment_ids: set[str] = set()
    screen_state_refs: list[tuple[str, str]] = []
    screen_navigation_refs: list[tuple[str, str]] = []
    attachment_anchor_refs: list[tuple[str, str]] = []
    for screen_index, screen in enumerate(screens):
        prefix = f"uiContract.screens[{screen_index}]"
        if not isinstance(screen, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            screen,
            (
                "id", "name", "kind", "sourceEvidenceIds", "root", "attachments",
                "stateMachineIds", "navigationIds", "acceptanceIds",
            ),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            screen,
            {
                "id", "name", "kind", "sourceEvidenceIds", "root", "attachments",
                "stateMachineIds", "navigationIds", "acceptanceIds",
            },
            prefix,
            errors,
        )
        screen_id = screen.get("id")
        if not isinstance(screen_id, str) or not screen_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif screen_id in screen_ids:
            errors.append(f"duplicate UI screen id: {screen_id}")
        else:
            screen_ids.add(screen_id)
        if not isinstance(screen.get("name"), str) or not screen.get("name"):
            errors.append(f"{prefix}.name must be non-empty")
        if screen.get("kind") not in SCREEN_KINDS:
            errors.append(
                f"{prefix}.kind must be one of: {', '.join(sorted(SCREEN_KINDS))}"
            )
        _validate_evidence_refs(
            screen.get("sourceEvidenceIds"),
            f"{prefix}.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )
        refs, _ = _validate_render_tree(
            screen.get("root"),
            evidence_by_id,
            errors,
            source_root,
            root_prefix=f"{prefix}.root",
            node_ids=render_node_ids,
            stats=render_tree_stats,
        )
        render_behavior_refs.update(refs)
        attachments = screen.get("attachments")
        if not isinstance(attachments, list):
            errors.append(f"{prefix}.attachments must be an array")
            attachments = []
        for attachment_index, attachment in enumerate(attachments):
            attachment_prefix = f"{prefix}.attachments[{attachment_index}]"
            if not isinstance(attachment, dict):
                errors.append(f"{attachment_prefix} must be an object")
                continue
            _require_keys(
                attachment,
                ("id", "kind", "anchorNodeId", "sourceEvidenceIds", "root"),
                attachment_prefix,
                errors,
            )
            _reject_unknown_keys(
                attachment,
                {"id", "kind", "anchorNodeId", "sourceEvidenceIds", "root"},
                attachment_prefix,
                errors,
            )
            attachment_id = attachment.get("id")
            if not isinstance(attachment_id, str) or not attachment_id:
                errors.append(f"{attachment_prefix}.id must be non-empty")
            elif attachment_id in attachment_ids:
                errors.append(f"duplicate UI attachment id: {attachment_id}")
            else:
                attachment_ids.add(attachment_id)
            if attachment.get("kind") not in ATTACHMENT_KINDS:
                errors.append(f"{attachment_prefix}.kind is invalid")
            anchor_id = attachment.get("anchorNodeId")
            if anchor_id is not None:
                if not isinstance(anchor_id, str) or not anchor_id:
                    errors.append(
                        f"{attachment_prefix}.anchorNodeId must be null or non-empty"
                    )
                else:
                    attachment_anchor_refs.append((attachment_prefix, anchor_id))
            _validate_evidence_refs(
                attachment.get("sourceEvidenceIds"),
                f"{attachment_prefix}.sourceEvidenceIds",
                evidence_ids,
                errors,
                non_empty=True,
            )
            refs, _ = _validate_render_tree(
                attachment.get("root"),
                evidence_by_id,
                errors,
                source_root,
                root_prefix=f"{attachment_prefix}.root",
                node_ids=render_node_ids,
                stats=render_tree_stats,
            )
            render_behavior_refs.update(refs)
        for state_id in _validate_string_list(
            screen.get("stateMachineIds"),
            f"{prefix}.stateMachineIds",
            errors,
        ):
            screen_state_refs.append((prefix, state_id))
        for navigation_id in _validate_string_list(
            screen.get("navigationIds"),
            f"{prefix}.navigationIds",
            errors,
        ):
            screen_navigation_refs.append((prefix, navigation_id))
        for acceptance_id in _validate_string_list(
            screen.get("acceptanceIds"),
            f"{prefix}.acceptanceIds",
            errors,
            non_empty=True,
        ):
            if acceptance_id not in acceptance_ids:
                errors.append(
                    f"{prefix}.acceptanceIds references missing acceptance item: "
                    f"{acceptance_id}"
                )
    for prefix, anchor_id in attachment_anchor_refs:
        if anchor_id not in render_node_ids:
            errors.append(f"{prefix}.anchorNodeId references missing render node: {anchor_id}")
    for prefix, target_node_id in render_tree_stats.get("constraint_node_refs", []):
        if target_node_id not in render_node_ids:
            errors.append(
                f"{prefix}.targetNodeId references missing render node: {target_node_id}"
            )
    for prefix, surface_id in render_tree_stats.get("surface_refs", []):
        if surface_id not in attachment_ids:
            errors.append(
                f"{prefix}.itemSurfaceIds references missing attachment: {surface_id}"
            )

    resources = ui_contract.get("resources")
    if not isinstance(resources, list):
        errors.append("uiContract.resources must be an array")
        resources = []
    resource_ids: set[str] = set()
    resource_by_id: dict[str, dict[str, Any]] = {}
    resource_ids_by_node: dict[str, set[str]] = {}
    declared_source_resource_refs: set[str] = set()
    for resource_index, resource in enumerate(resources):
        prefix = f"uiContract.resources[{resource_index}]"
        if not isinstance(resource, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            resource,
            (
                "id", "kind", "sourceRef", "sourceEvidenceIds",
                "usageNodeIds", "targetPolicy",
            ),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            resource,
            {
                "id", "kind", "sourceRef", "sourceEvidenceIds",
                "usageNodeIds", "targetPolicy",
            },
            prefix,
            errors,
        )
        resource_id = resource.get("id")
        if not isinstance(resource_id, str) or not resource_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif resource_id in resource_ids:
            errors.append(f"duplicate UI resource id: {resource_id}")
        else:
            resource_ids.add(resource_id)
            resource_by_id[resource_id] = resource
        if resource.get("kind") not in UI_RESOURCE_KINDS:
            errors.append(f"{prefix}.kind is invalid")
        if not isinstance(resource.get("sourceRef"), str) or not resource.get("sourceRef"):
            errors.append(f"{prefix}.sourceRef must be non-empty")
        else:
            if (
                resource.get("targetPolicy") == "compose_resource"
                and "*" in resource.get("sourceRef")
            ):
                errors.append(
                    f"{prefix}.sourceRef must name one concrete resource for "
                    "compose_resource"
                )
            normalized_source_ref = _normalize_android_resource_ref(
                resource.get("sourceRef")
            )
            if normalized_source_ref:
                declared_source_resource_refs.add(normalized_source_ref)
        _validate_evidence_refs(
            resource.get("sourceEvidenceIds"),
            f"{prefix}.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )
        if resource.get("targetPolicy") not in UI_RESOURCE_POLICIES:
            errors.append(f"{prefix}.targetPolicy is invalid")
        if (
            resource.get("kind") == "layout"
            and resource.get("targetPolicy") != "compose_structure"
        ):
            errors.append(
                f"{prefix}.targetPolicy must be compose_structure for Android layout XML"
            )
        usage_node_ids = _validate_string_list(
            resource.get("usageNodeIds"), f"{prefix}.usageNodeIds", errors
        )
        if (
            resource.get("targetPolicy") not in {"out_of_scope", "blocked"}
            and not usage_node_ids
        ):
            errors.append(
                f"{prefix}.usageNodeIds must be non-empty for an in-scope UI resource"
            )
        for node_id in usage_node_ids:
            if node_id not in render_node_ids:
                errors.append(f"{prefix}.usageNodeIds references missing node: {node_id}")
            elif isinstance(resource_id, str) and resource_id:
                resource_ids_by_node.setdefault(node_id, set()).add(resource_id)
    for prefix, resource_id, node_id in render_tree_stats.get("resource_refs", []):
        if resource_id not in resource_ids:
            errors.append(f"{prefix} references missing UI resource: {resource_id}")
            continue
        resource = resource_by_id.get(resource_id, {})
        if (
            isinstance(node_id, str)
            and node_id
            and node_id not in resource.get("usageNodeIds", [])
        ):
            errors.append(
                f"{prefix} resource {resource_id} must link back through usageNodeIds"
            )
    nodes_by_id = render_tree_stats.get("nodes_by_id", {})
    for node_id, used_resource_ids in resource_ids_by_node.items():
        node = nodes_by_id.get(node_id, {})
        node_resource_refs = set(
            node.get("presentation", {}).get("resourceRefs", [])
            if isinstance(node, dict)
            else []
        )
        required_presentation_refs = {
            resource_id
            for resource_id in used_resource_ids
            if resource_by_id.get(resource_id, {}).get("targetPolicy")
            != "compose_structure"
        }
        missing_refs = required_presentation_refs - node_resource_refs
        if missing_refs:
            errors.append(
                f"UI node {node_id}.presentation.resourceRefs misses resources linked "
                f"through usageNodeIds: {', '.join(sorted(missing_refs))}"
            )

    navigation = ui_contract.get("navigation")
    if not isinstance(navigation, list):
        errors.append("uiContract.navigation must be an array")
        navigation = []
    navigation_ids: set[str] = set()
    navigation_behavior_refs: set[str] = set()
    for navigation_index, navigation_item in enumerate(navigation):
        prefix = f"uiContract.navigation[{navigation_index}]"
        if not isinstance(navigation_item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            navigation_item,
            (
                "id", "sourceScreenId", "destination", "triggerBehaviorContractId",
                "arguments", "sourceEvidenceIds",
            ),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            navigation_item,
            {
                "id", "sourceScreenId", "destination", "triggerBehaviorContractId",
                "arguments", "sourceEvidenceIds",
            },
            prefix,
            errors,
        )
        navigation_id = navigation_item.get("id")
        if not isinstance(navigation_id, str) or not navigation_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif navigation_id in navigation_ids:
            errors.append(f"duplicate UI navigation id: {navigation_id}")
        else:
            navigation_ids.add(navigation_id)
        if navigation_item.get("sourceScreenId") not in screen_ids:
            errors.append(f"{prefix}.sourceScreenId references missing screen")
        destination = _require_object(
            navigation_item.get("destination"), f"{prefix}.destination", errors
        )
        _require_keys(
            destination, ("kind", "screenId", "externalRef"), f"{prefix}.destination", errors
        )
        _reject_unknown_keys(
            destination,
            {"kind", "screenId", "externalRef"},
            f"{prefix}.destination",
            errors,
        )
        if destination.get("kind") not in NAVIGATION_DESTINATION_KINDS:
            errors.append(f"{prefix}.destination.kind is invalid")
        elif destination.get("kind") == "screen":
            if destination.get("screenId") not in screen_ids:
                errors.append(f"{prefix}.destination.screenId references missing screen")
        elif destination.get("kind") == "external":
            if not isinstance(destination.get("externalRef"), str) or not destination.get("externalRef"):
                errors.append(
                    f"{prefix}.destination.externalRef is required for external navigation"
                )
        behavior_id = navigation_item.get("triggerBehaviorContractId")
        if isinstance(behavior_id, str) and behavior_id:
            navigation_behavior_refs.add(behavior_id)
        else:
            errors.append(f"{prefix}.triggerBehaviorContractId must be non-empty")
        arguments = navigation_item.get("arguments")
        if not isinstance(arguments, list):
            errors.append(f"{prefix}.arguments must be an array")
            arguments = []
        for argument_index, argument in enumerate(arguments):
            argument_prefix = f"{prefix}.arguments[{argument_index}]"
            if not isinstance(argument, dict):
                errors.append(f"{argument_prefix} must be an object")
                continue
            _require_keys(
                argument,
                ("name", "type", "required", "sourceRef"),
                argument_prefix,
                errors,
            )
            _reject_unknown_keys(
                argument,
                {"name", "type", "required", "sourceRef"},
                argument_prefix,
                errors,
            )
            for field in ("name", "type", "sourceRef"):
                if not isinstance(argument.get(field), str) or not argument.get(field):
                    errors.append(f"{argument_prefix}.{field} must be non-empty")
            if not isinstance(argument.get("required"), bool):
                errors.append(f"{argument_prefix}.required must be boolean")
        _validate_evidence_refs(
            navigation_item.get("sourceEvidenceIds"),
            f"{prefix}.sourceEvidenceIds",
            evidence_ids,
            errors,
            non_empty=True,
        )

    state_machines = ui_contract.get("stateMachines")
    if not isinstance(state_machines, list):
        errors.append("uiContract.stateMachines must be an array")
        state_machines = []
    state_machine_ids: set[str] = set()
    state_ids: set[str] = set()
    state_screen_by_id: dict[str, str] = {}
    state_effect_ids: set[str] = set()
    state_behavior_refs: set[str] = set()
    for machine_index, machine in enumerate(state_machines):
        prefix = f"uiContract.stateMachines[{machine_index}]"
        if not isinstance(machine, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            machine,
            ("id", "screenId", "initialStateId", "states", "transitions"),
            prefix,
            errors,
        )
        _reject_unknown_keys(
            machine,
            {"id", "screenId", "initialStateId", "states", "transitions"},
            prefix,
            errors,
        )
        machine_id = machine.get("id")
        if not isinstance(machine_id, str) or not machine_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif machine_id in state_machine_ids:
            errors.append(f"duplicate state machine id: {machine_id}")
        else:
            state_machine_ids.add(machine_id)
        if machine.get("screenId") not in screen_ids:
            errors.append(f"{prefix}.screenId references missing screen")
        machine_state_ids: set[str] = set()
        states = machine.get("states")
        if not _non_empty_list(states):
            errors.append(f"{prefix}.states must be non-empty")
            states = []
        for state_index, state in enumerate(states):
            state_prefix = f"{prefix}.states[{state_index}]"
            if not isinstance(state, dict):
                errors.append(f"{state_prefix} must be an object")
                continue
            _require_keys(
                state, ("id", "effects", "sourceEvidenceIds"), state_prefix, errors
            )
            _reject_unknown_keys(
                state,
                {"id", "effects", "sourceEvidenceIds"},
                state_prefix,
                errors,
            )
            state_id = state.get("id")
            if not isinstance(state_id, str) or not state_id:
                errors.append(f"{state_prefix}.id must be non-empty")
            elif state_id in state_ids:
                errors.append(f"duplicate UI state id: {state_id}")
            else:
                state_ids.add(state_id)
                machine_state_ids.add(state_id)
                if isinstance(machine.get("screenId"), str):
                    state_screen_by_id[state_id] = machine["screenId"]
            _validate_evidence_refs(
                state.get("sourceEvidenceIds"),
                f"{state_prefix}.sourceEvidenceIds",
                evidence_ids,
                errors,
                non_empty=True,
            )
            effects = state.get("effects")
            if not isinstance(effects, list):
                errors.append(f"{state_prefix}.effects must be an array")
                effects = []
            for effect_index, effect in enumerate(effects):
                effect_prefix = f"{state_prefix}.effects[{effect_index}]"
                if not isinstance(effect, dict):
                    errors.append(f"{effect_prefix} must be an object")
                    continue
                _require_keys(
                    effect, ("id", "nodeId", "properties", "sourceEvidenceIds"),
                    effect_prefix, errors,
                )
                _reject_unknown_keys(
                    effect,
                    {"id", "nodeId", "properties", "sourceEvidenceIds"},
                    effect_prefix,
                    errors,
                )
                effect_id = effect.get("id")
                if not isinstance(effect_id, str) or not effect_id:
                    errors.append(f"{effect_prefix}.id must be non-empty")
                elif effect_id in state_effect_ids:
                    errors.append(f"duplicate UI state effect id: {effect_id}")
                else:
                    state_effect_ids.add(effect_id)
                if effect.get("nodeId") not in render_node_ids:
                    errors.append(f"{effect_prefix}.nodeId references missing render node")
                if not isinstance(effect.get("properties"), dict) or not effect.get("properties"):
                    errors.append(f"{effect_prefix}.properties must be a non-empty object")
                _validate_evidence_refs(
                    effect.get("sourceEvidenceIds"),
                    f"{effect_prefix}.sourceEvidenceIds",
                    evidence_ids,
                    errors,
                    non_empty=True,
                )
        if machine.get("initialStateId") not in machine_state_ids:
            errors.append(f"{prefix}.initialStateId references missing local state")
        transitions = machine.get("transitions")
        if not isinstance(transitions, list):
            errors.append(f"{prefix}.transitions must be an array")
            transitions = []
        for transition_index, transition in enumerate(transitions):
            transition_prefix = f"{prefix}.transitions[{transition_index}]"
            if not isinstance(transition, dict):
                errors.append(f"{transition_prefix} must be an object")
                continue
            _require_keys(
                transition,
                (
                    "id", "fromStateId", "toStateId", "trigger",
                    "behaviorContractId", "sourceEvidenceIds",
                ),
                transition_prefix,
                errors,
            )
            _reject_unknown_keys(
                transition,
                {
                    "id", "fromStateId", "toStateId", "trigger",
                    "behaviorContractId", "sourceEvidenceIds",
                },
                transition_prefix,
                errors,
            )
            if not isinstance(transition.get("id"), str) or not transition.get("id"):
                errors.append(f"{transition_prefix}.id must be non-empty")
            if (
                not isinstance(transition.get("trigger"), str)
                or not transition.get("trigger")
            ):
                errors.append(f"{transition_prefix}.trigger must be non-empty")
            for field in ("fromStateId", "toStateId"):
                if transition.get(field) not in machine_state_ids:
                    errors.append(
                        f"{transition_prefix}.{field} references missing local state"
                    )
            behavior_id = transition.get("behaviorContractId")
            if isinstance(behavior_id, str) and behavior_id:
                state_behavior_refs.add(behavior_id)
            else:
                errors.append(f"{transition_prefix}.behaviorContractId must be non-empty")
            _validate_evidence_refs(
                transition.get("sourceEvidenceIds"),
                f"{transition_prefix}.sourceEvidenceIds",
                evidence_ids,
                errors,
                non_empty=True,
            )
    for prefix, state_machine_id in screen_state_refs:
        if state_machine_id not in state_machine_ids:
            errors.append(
                f"{prefix}.stateMachineIds references missing state machine: "
                f"{state_machine_id}"
            )
    for prefix, navigation_id in screen_navigation_refs:
        if navigation_id not in navigation_ids:
            errors.append(
                f"{prefix}.navigationIds references missing navigation: {navigation_id}"
            )
    node_state_effect_refs = set(render_tree_stats.get("state_effect_refs", set()))
    for effect_id in state_effect_ids - node_state_effect_refs:
        errors.append(f"state effect is not linked from its render node: {effect_id}")
    for effect_id in node_state_effect_refs - state_effect_ids:
        errors.append(f"render node references missing state effect: {effect_id}")
    for prefix, empty_state_id in render_tree_stats.get("empty_state_refs", []):
        if empty_state_id not in state_ids:
            errors.append(
                f"{prefix}.emptyStateId references missing UI state: {empty_state_id}"
            )

    ui_behavior_refs = (
        render_behavior_refs | navigation_behavior_refs | state_behavior_refs
    )
    if has_layout_evidence and render_tree_stats.get("layout_backed_nodes", 0) == 0:
        errors.append(
            "uiContract declares Android layout resources but screen roots/attachments "
            "have no node backed by concrete res/layout sourceEvidence"
        )

    if has_layout_evidence:
        layout_evidence_by_id = {
            evidence_id: item
            for evidence_id, item in evidence_by_id.items()
            if _is_layout_evidence(item)
        }
        normalized_evidence_paths = {
            evidence_id: str(item.get("path", "")).replace("\\", "/").lower()
            for evidence_id, item in layout_evidence_by_id.items()
        }
        declared_layout_evidence_ids: set[str] = set()
        for asset in declared_layout_assets:
            normalized_asset = str(asset).replace("\\", "/").lower()
            asset_name = Path(normalized_asset.replace("@layout/", "")).name
            if asset_name and not asset_name.endswith(".xml"):
                asset_name += ".xml"
            matched_evidence_ids = {
                evidence_id
                for evidence_id, path in normalized_evidence_paths.items()
                if path == normalized_asset or path.endswith(f"/{asset_name}")
            }
            declared_layout_evidence_ids.update(matched_evidence_ids)
            if not matched_evidence_ids:
                errors.append(
                    f"uiContract.resources layout has no matching concrete layout evidence: {asset}"
                )

        closure = ui_contract.get("layoutClosure")
        if not _non_empty_list(closure):
            errors.append("uiContract.layoutClosure must cover every in-scope Android layout")
            closure = []
        closure_evidence_ids: set[str] = set()
        closure_render_ids: set[str] = set()
        closure_by_evidence_id: dict[str, dict[str, Any]] = {}
        nodes_by_id = render_tree_stats.get("nodes_by_id", {})
        layout_nodes_by_evidence = render_tree_stats.get("layout_nodes_by_evidence", {})
        for index, item in enumerate(closure):
            prefix = f"uiContract.layoutClosure[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{prefix} must be an object")
                continue
            _require_keys(
                item,
                (
                    "evidenceId", "role", "discoveredFromEvidenceId",
                    "renderNodeIds", "status", "reason",
                ),
                prefix,
                errors,
            )
            evidence_id = item.get("evidenceId")
            if not isinstance(evidence_id, str) or not evidence_id:
                errors.append(f"{prefix}.evidenceId must be non-empty")
                continue
            if evidence_id in closure_evidence_ids:
                errors.append(f"duplicate layout closure evidence: {evidence_id}")
            closure_evidence_ids.add(evidence_id)
            closure_by_evidence_id[evidence_id] = item
            if evidence_id not in layout_evidence_by_id:
                errors.append(f"{prefix}.evidenceId must reference concrete res/layout XML evidence")
            role = item.get("role")
            if not isinstance(role, str) or not role:
                errors.append(f"{prefix}.role must be non-empty")
            discovered_from = item.get("discoveredFromEvidenceId")
            if discovered_from is not None and discovered_from not in evidence_by_id:
                errors.append(f"{prefix}.discoveredFromEvidenceId references missing source evidence")
            status = item.get("status")
            if status not in LAYOUT_CLOSURE_STATUSES:
                errors.append(
                    f"{prefix}.status must be one of: {', '.join(sorted(LAYOUT_CLOSURE_STATUSES))}"
                )
            if evidence_id in declared_layout_evidence_ids and status != "mapped":
                errors.append(f"{prefix}.status must be mapped for a declared UI layout resource")
            reason = item.get("reason")
            if not isinstance(reason, str):
                errors.append(f"{prefix}.reason must be a string")
            render_node_ids = item.get("renderNodeIds")
            if not isinstance(render_node_ids, list):
                errors.append(f"{prefix}.renderNodeIds must be an array")
                render_node_ids = []
            if status == "mapped" and not render_node_ids:
                errors.append(f"{prefix}.renderNodeIds must be non-empty when mapped")
            if status != "mapped" and not reason:
                errors.append(f"{prefix}.reason is required when status is {status}")
            actual_node_ids = set(layout_nodes_by_evidence.get(evidence_id, []))
            declared_node_ids = {
                node_id for node_id in render_node_ids if isinstance(node_id, str)
            }
            if status == "mapped" and declared_node_ids != actual_node_ids:
                errors.append(
                    f"{prefix}.renderNodeIds must exactly match UI tree nodes backed by {evidence_id}"
                )
            for node_id in declared_node_ids:
                closure_render_ids.add(node_id)
                if node_id not in nodes_by_id:
                    errors.append(f"{prefix} references missing render node: {node_id}")

            if status == "mapped" and source_root is not None and evidence_id in layout_evidence_by_id:
                try:
                    xml_path = _resolve_source_xml(
                        source_root,
                        str(layout_evidence_by_id[evidence_id].get("path", "")),
                    )
                    xml_index, _ = _layout_xml_index(xml_path)
                except (OSError, ET.ParseError, ValueError):
                    pass
                else:
                    expected_source_nodes = {
                        record["canonical"] for record in xml_index.values()
                    }
                    mapped_source_nodes = {
                        nodes_by_id[node_id].get("source", {}).get("selector")
                        for node_id in declared_node_ids
                        if node_id in nodes_by_id
                    }
                    mapped_canonical_nodes = {
                        xml_index[selector]["canonical"]
                        for selector in mapped_source_nodes
                        if selector in xml_index
                    }
                    missing_source_nodes = expected_source_nodes - mapped_canonical_nodes
                    if missing_source_nodes:
                        errors.append(
                            f"{prefix} is missing source XML nodes: {', '.join(sorted(missing_source_nodes))}"
                        )
                    canonical_to_node_id = {
                        xml_index[selector]["canonical"]: node_id
                        for node_id in declared_node_ids
                        if node_id in nodes_by_id
                        for selector in [nodes_by_id[node_id].get("source", {}).get("selector")]
                        if selector in xml_index
                    }
                    parent_by_id = render_tree_stats.get("parent_by_id", {})
                    for canonical, node_id in canonical_to_node_id.items():
                        source_parent = xml_index[canonical].get("parent")
                        expected_parent_id = canonical_to_node_id.get(source_parent)
                        if expected_parent_id and parent_by_id.get(node_id) != expected_parent_id:
                            errors.append(
                                f"{prefix} UI tree parent mismatch for {canonical}: "
                                f"expected {expected_parent_id}"
                            )

        if source_root is not None:
            layout_evidence_ids_by_name: dict[str, set[str]] = {}
            for evidence_id, item in layout_evidence_by_id.items():
                layout_name = Path(str(item.get("path", ""))).stem
                if layout_name:
                    layout_evidence_ids_by_name.setdefault(
                        layout_name, set()
                    ).add(evidence_id)
            for evidence_id, closure_item in closure_by_evidence_id.items():
                if (
                    closure_item.get("status") != "mapped"
                    or evidence_id not in layout_evidence_by_id
                ):
                    continue
                try:
                    xml_path = _resolve_source_xml(
                        source_root,
                        str(layout_evidence_by_id[evidence_id].get("path", "")),
                    )
                    included_layouts, source_resource_refs = (
                        _layout_xml_resource_refs(xml_path)
                    )
                except (OSError, ET.ParseError, ValueError):
                    continue
                for included_layout in sorted(included_layouts):
                    included_evidence_ids = layout_evidence_ids_by_name.get(
                        included_layout, set()
                    )
                    if not included_evidence_ids:
                        errors.append(
                            f"mapped layout {evidence_id} includes @layout/"
                            f"{included_layout} without source evidence"
                        )
                        continue
                    if not any(
                        closure_by_evidence_id.get(candidate, {}).get("status")
                        == "mapped"
                        for candidate in included_evidence_ids
                    ):
                        errors.append(
                            f"mapped layout {evidence_id} includes @layout/"
                            f"{included_layout}, but the included layout is not mapped"
                        )
                missing_resource_refs = (
                    source_resource_refs - declared_source_resource_refs
                )
                if missing_resource_refs:
                    errors.append(
                        f"mapped layout {evidence_id} has uncontracted UI resources: "
                        + ", ".join(sorted(missing_resource_refs))
                    )

        for evidence_id in set(layout_evidence_by_id) - closure_evidence_ids:
            errors.append(f"uiContract.layoutClosure is missing layout evidence: {evidence_id}")
        expected_layout_render_ids = {
            node_id
            for node_ids in render_tree_stats.get("layout_nodes_by_evidence", {}).values()
            for node_id in node_ids
            if isinstance(node_id, str)
        }
        for node_id in expected_layout_render_ids - closure_render_ids:
            errors.append(f"layout-backed render node is missing from layoutClosure: {node_id}")
    layout_contracts = ui_contract.get("criticalLayoutContracts")
    if not isinstance(layout_contracts, list):
        errors.append("uiContract.criticalLayoutContracts must be an array")
        layout_contracts = []
    layout_ids: set[str] = set()
    layout_by_id: dict[str, dict[str, Any]] = {}
    for index, layout in enumerate(layout_contracts):
        prefix = f"uiContract.criticalLayoutContracts[{index}]"
        if not isinstance(layout, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            layout,
            (
                "id", "screenId", "kind", "subjects", "sourceEvidenceIds", "acceptanceIds",
                "targetRequirements", "forbiddenPatterns", "stateRules", "variants",
            ),
            prefix,
            errors,
        )
        layout_id = layout.get("id")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.id must be non-empty")
            continue
        if layout_id in layout_ids:
            errors.append(f"duplicate critical layout contract id: {layout_id}")
        layout_ids.add(layout_id)
        layout_by_id[layout_id] = layout
        if screen_ids and layout.get("screenId") not in screen_ids:
            errors.append(f"{prefix}.screenId references missing UI screen: {layout.get('screenId')}")
        if layout.get("kind") not in LAYOUT_KINDS:
            errors.append(f"{prefix}.kind must be one of: {', '.join(sorted(LAYOUT_KINDS))}")
        for field in ("subjects", "sourceEvidenceIds", "acceptanceIds", "targetRequirements"):
            if not _non_empty_list(layout.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        for field in ("forbiddenPatterns", "stateRules", "variants"):
            if not isinstance(layout.get(field), list):
                errors.append(f"{prefix}.{field} must be an array")
        for evidence_id in layout.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(f"critical layout contract {layout_id} references missing source evidence: {evidence_id}")
        for acceptance_id in layout.get("acceptanceIds", []):
            acceptance_item = acceptance_by_id.get(acceptance_id)
            if acceptance_item is None:
                errors.append(f"critical layout contract {layout_id} references missing acceptance item: {acceptance_id}")
                continue
            if layout_id not in acceptance_item.get("layoutContractIds", []):
                errors.append(
                    f"critical layout contract {layout_id} is not linked back from acceptance item {acceptance_id}"
                )
        for field, required_keys in (
            ("stateRules", ("id", "when", "result", "sourceEvidenceIds")),
            ("variants", ("id", "when", "targetRequirements", "sourceEvidenceIds")),
        ):
            seen_case_ids: set[str] = set()
            for case_index, case in enumerate(layout.get(field, [])):
                case_prefix = f"{prefix}.{field}[{case_index}]"
                if not isinstance(case, dict):
                    errors.append(f"{case_prefix} must be an object")
                    continue
                _require_keys(case, required_keys, case_prefix, errors)
                case_id = case.get("id")
                if not isinstance(case_id, str) or not case_id:
                    errors.append(f"{case_prefix}.id must be non-empty")
                elif case_id in seen_case_ids:
                    errors.append(f"duplicate {field} id in {layout_id}: {case_id}")
                else:
                    seen_case_ids.add(case_id)
                case_evidence = case.get("sourceEvidenceIds")
                if not _non_empty_list(case_evidence):
                    errors.append(f"{case_prefix}.sourceEvidenceIds must be non-empty")
                else:
                    for evidence_id in case_evidence:
                        if evidence_id not in evidence_ids:
                            errors.append(f"{case_prefix} references missing source evidence: {evidence_id}")
                if field == "variants" and not _non_empty_list(case.get("targetRequirements")):
                    errors.append(f"{case_prefix}.targetRequirements must be non-empty")
    for acceptance_id, item in acceptance_by_id.items():
        layout_refs = item.get("layoutContractIds", [])
        if not isinstance(layout_refs, list):
            errors.append(f"acceptance item {acceptance_id}.layoutContractIds must be an array")
            continue
        for layout_id in layout_refs:
            layout = layout_by_id.get(layout_id)
            if layout is None:
                errors.append(f"acceptance item {acceptance_id} references missing layout contract: {layout_id}")
            elif acceptance_id not in layout.get("acceptanceIds", []):
                errors.append(
                    f"acceptance item {acceptance_id} is not linked back from critical layout contract {layout_id}"
                )

    sliced_acceptance: set[str] = set()
    acceptance_slice_owners: dict[str, list[str]] = {}
    slice_ids: set[str] = set()
    slice_order: list[str] = []
    slice_by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(slices):
        if not isinstance(item, dict):
            errors.append(f"slices[{index}] must be an object")
            continue
        slice_prefix = f"slices[{index}]"
        _require_keys(item, ("id", "dependsOn", "acceptanceIds", "gates"), slice_prefix, errors)
        _reject_unknown_keys(
            item,
            {
                "id", "dependsOn", "acceptanceIds", "gates", "kind",
                "behaviorContractIds", "platformCapabilityDecisionIds",
                "knowledgeTags",
            },
            slice_prefix,
            errors,
        )
        slice_id = item.get("id")
        if isinstance(slice_id, str) and slice_id:
            if slice_id in slice_ids:
                errors.append(f"duplicate slice id: {slice_id}")
            slice_ids.add(slice_id)
            slice_order.append(slice_id)
            slice_by_id[slice_id] = item
        else:
            errors.append(f"slices[{index}].id must be non-empty")
        if not isinstance(item.get("dependsOn"), list):
            errors.append(f"slice {slice_id} dependsOn must be an array")
        if not _non_empty_list(item.get("acceptanceIds")):
            errors.append(f"slice {slice_id} acceptanceIds must be non-empty")
        for acceptance_id in item.get("acceptanceIds", []):
            sliced_acceptance.add(acceptance_id)
            acceptance_slice_owners.setdefault(str(acceptance_id), []).append(
                str(slice_id)
            )
            if acceptance_id not in acceptance_ids:
                errors.append(f"slice {slice_id} references missing acceptance item: {acceptance_id}")
        if not _non_empty_list(item.get("gates")):
            errors.append(f"slice {slice_id} must define at least one gate")
        _validate_knowledge_tags(
            item.get("knowledgeTags"),
            f"{slice_prefix}.knowledgeTags",
            errors,
        )
        behavior_contract_ids = item.get("behaviorContractIds")
        if behavior_contract_ids is not None:
            for behavior_id in _validate_string_list(
                behavior_contract_ids,
                f"{slice_prefix}.behaviorContractIds",
                errors,
            ):
                if behavior_id not in behavior_ids:
                    errors.append(
                        f"{slice_prefix}.behaviorContractIds references missing "
                        f"behavior contract: {behavior_id}"
                    )
    slice_positions = {slice_id: index for index, slice_id in enumerate(slice_order)}
    for item in slices:
        if not isinstance(item, dict):
            continue
        for dependency in item.get("dependsOn", []):
            if dependency not in slice_ids:
                errors.append(f"slice {item.get('id')} depends on missing slice: {dependency}")
            elif dependency == item.get("id"):
                errors.append(f"slice {item.get('id')} cannot depend on itself")
            elif slice_positions.get(dependency, -1) >= slice_positions.get(str(item.get("id")), -1):
                errors.append(
                    f"slice order is not topological: {item.get('id')} appears before dependency {dependency}"
                )
    for acceptance_id in acceptance_ids - sliced_acceptance:
        errors.append(f"acceptance item is not assigned to a slice: {acceptance_id}")
    for acceptance_id, owners in sorted(acceptance_slice_owners.items()):
        if len(owners) != 1:
            errors.append(
                f"acceptance item must belong to exactly one slice: "
                f"{acceptance_id} -> {', '.join(owners)}"
            )

    visit_state: dict[str, int] = {}

    def visit_slice(slice_id: str, trail: list[str]) -> None:
        state = visit_state.get(slice_id, 0)
        if state == 1:
            cycle_start = trail.index(slice_id) if slice_id in trail else 0
            errors.append(
                "slice dependency cycle: " + " -> ".join([*trail[cycle_start:], slice_id])
            )
            return
        if state == 2:
            return
        visit_state[slice_id] = 1
        for dependency in slice_by_id.get(slice_id, {}).get("dependsOn", []):
            if dependency in slice_by_id:
                visit_slice(dependency, [*trail, slice_id])
        visit_state[slice_id] = 2

    for slice_id in slice_order:
        visit_slice(slice_id, [])

    topology = document.get("migrationTopology")
    if topology is not None:
        topology = _require_object(topology, "migrationTopology", errors)
        _require_keys(
            topology,
            ("orderedSliceIds", "layers", "cycles"),
            "migrationTopology",
            errors,
        )
        ordered = topology.get("orderedSliceIds")
        if ordered != slice_order:
            errors.append(
                "migrationTopology.orderedSliceIds must exactly match the dependency-ordered slices"
            )
        layers = topology.get("layers")
        if not _non_empty_list(layers) or any(not _non_empty_list(layer) for layer in layers):
            errors.append("migrationTopology.layers must be a non-empty array of non-empty arrays")
        elif {
            slice_id
            for layer in layers
            if isinstance(layer, list)
            for slice_id in layer
        } != slice_ids:
            errors.append("migrationTopology.layers must contain every slice exactly once")
        if topology.get("cycles") != []:
            errors.append("migrationTopology.cycles must be empty")

    contract_shards = document.get("contractShards")
    if contract_shards is not None:
        if not _non_empty_list(contract_shards):
            errors.append("contract.contractShards must be a non-empty array when present")
            contract_shards = []
        shard_ids: set[str] = set()
        sharded_slice_ids: list[str] = []
        for index, shard_ref in enumerate(contract_shards):
            prefix = f"contractShards[{index}]"
            if not isinstance(shard_ref, dict):
                errors.append(f"{prefix} must be an object")
                continue
            _require_keys(shard_ref, ("id", "path", "sliceIds"), prefix, errors)
            shard_id = shard_ref.get("id")
            if not isinstance(shard_id, str) or not shard_id:
                errors.append(f"{prefix}.id must be non-empty")
            elif shard_id in shard_ids:
                errors.append(f"duplicate contract shard id: {shard_id}")
            else:
                shard_ids.add(shard_id)
            raw_path = shard_ref.get("path")
            if (
                not isinstance(raw_path, str)
                or not raw_path.startswith("contract-shards/")
                or not raw_path.endswith(".json")
                or ".." in Path(raw_path).parts
            ):
                errors.append(f"{prefix}.path must be a safe contract-shards/*.json path")
            shard_slice_ids = shard_ref.get("sliceIds")
            if not _non_empty_list(shard_slice_ids):
                errors.append(f"{prefix}.sliceIds must be non-empty")
                shard_slice_ids = []
            for slice_id in shard_slice_ids:
                if slice_id not in slice_ids:
                    errors.append(f"{prefix} references unknown slice: {slice_id}")
                if slice_id in sharded_slice_ids:
                    errors.append(f"slice is assigned to multiple contract shards: {slice_id}")
                sharded_slice_ids.append(slice_id)
            if artifact_root is None or not isinstance(raw_path, str):
                continue
            shard_path = (artifact_root / raw_path).resolve()
            try:
                shard_path.relative_to(artifact_root.resolve())
            except ValueError:
                errors.append(f"{prefix}.path escapes the contract artifact root")
                continue
            try:
                shard = json.loads(shard_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"{prefix}.path cannot be read: {exc}")
                continue
            if not isinstance(shard, dict):
                errors.append(f"{prefix} document must be an object")
                continue
            shard_behaviors = shard.get("behaviorContracts")
            if not isinstance(shard_behaviors, list):
                errors.append(f"{prefix} document.behaviorContracts must be an array")
                continue
            for behavior_index, behavior in enumerate(shard_behaviors):
                behavior_prefix = f"{prefix}.behaviorContracts[{behavior_index}]"
                if not isinstance(behavior, dict):
                    errors.append(f"{behavior_prefix} must be an object")
                    continue
                _require_keys(
                    behavior,
                    (
                        "id", "sliceId", "kind", "sourceEvidenceIds", "trigger",
                        "execution", "inputs", "callEdges", "dataFlows", "outcomes",
                        "acceptanceIds",
                    ),
                    behavior_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    behavior,
                    {
                        "id", "sliceId", "knowledgeTags", "kind",
                        "sourceEvidenceIds", "trigger", "execution", "inputs",
                        "callEdges", "dataFlows", "outcomes", "acceptanceIds",
                    },
                    behavior_prefix,
                    errors,
                )
                knowledge_tags = _validate_knowledge_tags(
                    behavior.get("knowledgeTags"),
                    f"{behavior_prefix}.knowledgeTags",
                    errors,
                )
                behavior_id = behavior.get("id")
                if not isinstance(behavior_id, str) or not behavior_id:
                    errors.append(f"{behavior_prefix}.id must be non-empty")
                elif behavior_id in behavior_ids:
                    errors.append(f"duplicate behavior contract id: {behavior_id}")
                else:
                    behavior_ids.add(behavior_id)
                if behavior.get("sliceId") not in shard_slice_ids:
                    errors.append(
                        f"{behavior_prefix}.sliceId must belong to the shard's sliceIds"
                    )
                _validate_evidence_refs(
                    behavior.get("sourceEvidenceIds"),
                    f"{behavior_prefix}.sourceEvidenceIds",
                    evidence_ids,
                    errors,
                    non_empty=True,
                )
                trigger = _require_object(
                    behavior.get("trigger"), f"{behavior_prefix}.trigger", errors
                )
                _require_keys(
                    trigger,
                    ("kind", "sourceNodeId"),
                    f"{behavior_prefix}.trigger",
                    errors,
                )
                source_node_id = trigger.get("sourceNodeId")
                if source_node_id is not None and source_node_id not in render_node_ids:
                    errors.append(
                        f"{behavior_prefix}.trigger.sourceNodeId references missing render node"
                    )
                execution = _require_object(
                    behavior.get("execution"),
                    f"{behavior_prefix}.execution",
                    errors,
                )
                _require_keys(
                    execution,
                    ("mode", "sourceEvidenceIds"),
                    f"{behavior_prefix}.execution",
                    errors,
                )
                if execution.get("mode") not in BEHAVIOR_EXECUTION_MODES:
                    errors.append(f"{behavior_prefix}.execution.mode is invalid")
                _reject_unknown_keys(
                    execution,
                    {
                        "mode", "threading", "cancellation", "ordering",
                        "retryPolicy", "scopeOwner", "delivery",
                        "inactiveSubscriberPolicy", "replayCount", "backpressure",
                        "callbackCleanup", "sourceEvidenceIds",
                    },
                    f"{behavior_prefix}.execution",
                    errors,
                )
                _validate_extended_execution(
                    execution,
                    knowledge_tags,
                    f"{behavior_prefix}.execution",
                    errors,
                )
                _validate_evidence_refs(
                    execution.get("sourceEvidenceIds"),
                    f"{behavior_prefix}.execution.sourceEvidenceIds",
                    evidence_ids,
                    errors,
                    non_empty=True,
                )
                if not _non_empty_list(behavior.get("callEdges")):
                    errors.append(f"{behavior_prefix}.callEdges must be non-empty")
                else:
                    shard_call_edge_ids: set[str] = set()
                    for edge_index, edge in enumerate(behavior.get("callEdges", [])):
                        edge_prefix = f"{behavior_prefix}.callEdges[{edge_index}]"
                        if not isinstance(edge, dict):
                            errors.append(f"{edge_prefix} must be an object")
                            continue
                        _require_keys(
                            edge,
                            ("id", "fromEvidenceId", "toEvidenceId", "kind"),
                            edge_prefix,
                            errors,
                        )
                        edge_id = edge.get("id")
                        if not isinstance(edge_id, str) or not edge_id:
                            errors.append(f"{edge_prefix}.id must be non-empty")
                        elif edge_id in shard_call_edge_ids:
                            errors.append(
                                f"duplicate call edge id in {behavior_prefix}: {edge_id}"
                            )
                        else:
                            shard_call_edge_ids.add(edge_id)
                        for field in ("fromEvidenceId", "toEvidenceId"):
                            if edge.get(field) not in evidence_ids:
                                errors.append(
                                    f"{edge_prefix}.{field} references missing source evidence"
                                )
                shard_data_flows = behavior.get("dataFlows")
                if not isinstance(shard_data_flows, list):
                    errors.append(f"{behavior_prefix}.dataFlows must be an array")
                else:
                    shard_data_flow_ids: set[str] = set()
                    for flow_index, flow in enumerate(shard_data_flows):
                        flow_prefix = f"{behavior_prefix}.dataFlows[{flow_index}]"
                        if not isinstance(flow, dict):
                            errors.append(f"{flow_prefix} must be an object")
                            continue
                        _require_keys(
                            flow,
                            ("id", "from", "to", "transform", "sourceEvidenceIds"),
                            flow_prefix,
                            errors,
                        )
                        flow_id = flow.get("id")
                        if not isinstance(flow_id, str) or not flow_id:
                            errors.append(f"{flow_prefix}.id must be non-empty")
                        elif flow_id in shard_data_flow_ids:
                            errors.append(
                                f"duplicate data flow id in {behavior_prefix}: {flow_id}"
                            )
                        else:
                            shard_data_flow_ids.add(flow_id)
                        _validate_evidence_refs(
                            flow.get("sourceEvidenceIds"),
                            f"{flow_prefix}.sourceEvidenceIds",
                            evidence_ids,
                            errors,
                            non_empty=True,
                        )
                shard_outcomes = behavior.get("outcomes")
                if not _non_empty_list(shard_outcomes):
                    errors.append(f"{behavior_prefix}.outcomes must be non-empty")
                    shard_outcomes = []
                shard_outcome_ids: set[str] = set()
                shard_effect_ids: set[str] = set()
                for outcome_index, outcome in enumerate(shard_outcomes):
                    outcome_prefix = f"{behavior_prefix}.outcomes[{outcome_index}]"
                    if not isinstance(outcome, dict):
                        errors.append(f"{outcome_prefix} must be an object")
                        continue
                    _require_keys(
                        outcome,
                        ("id", "condition", "effects"),
                        outcome_prefix,
                        errors,
                    )
                    outcome_id = outcome.get("id")
                    if not isinstance(outcome_id, str) or not outcome_id:
                        errors.append(f"{outcome_prefix}.id must be non-empty")
                    elif outcome_id in shard_outcome_ids:
                        errors.append(
                            f"duplicate outcome id in {behavior_prefix}: {outcome_id}"
                        )
                    else:
                        shard_outcome_ids.add(outcome_id)
                    effects = outcome.get("effects")
                    if not _non_empty_list(effects):
                        errors.append(f"{outcome_prefix}.effects must be non-empty")
                        effects = []
                    for effect_index, effect in enumerate(effects):
                        effect_prefix = f"{outcome_prefix}.effects[{effect_index}]"
                        if not isinstance(effect, dict):
                            errors.append(f"{effect_prefix} must be an object")
                            continue
                        _require_keys(
                            effect,
                            (
                                "id", "kind", "targetKind", "targetId",
                                "operation", "valueRef", "sourceEvidenceIds",
                            ),
                            effect_prefix,
                            errors,
                        )
                        effect_id = effect.get("id")
                        if not isinstance(effect_id, str) or not effect_id:
                            errors.append(f"{effect_prefix}.id must be non-empty")
                        elif effect_id in shard_effect_ids:
                            errors.append(
                                f"duplicate logic effect id in {behavior_prefix}: "
                                f"{effect_id}"
                            )
                        else:
                            shard_effect_ids.add(effect_id)
                        if effect.get("kind") not in LOGIC_EFFECT_KINDS:
                            errors.append(f"{effect_prefix}.kind is invalid")
                        target_kind = effect.get("targetKind")
                        target_id = effect.get("targetId")
                        if target_kind not in ACCEPTANCE_SUBJECT_KINDS:
                            errors.append(f"{effect_prefix}.targetKind is invalid")
                        if not isinstance(target_id, str) or not target_id:
                            errors.append(f"{effect_prefix}.targetId must be non-empty")
                        else:
                            behavior_subject_refs.append(
                                (effect_prefix, str(target_kind), target_id)
                            )
                        _validate_evidence_refs(
                            effect.get("sourceEvidenceIds"),
                            f"{effect_prefix}.sourceEvidenceIds",
                            evidence_ids,
                            errors,
                            non_empty=True,
                        )
                acceptance_refs = _validate_string_list(
                    behavior.get("acceptanceIds"),
                    f"{behavior_prefix}.acceptanceIds",
                    errors,
                    non_empty=True,
                )
                for acceptance_id in acceptance_refs:
                    if acceptance_id not in acceptance_ids:
                        errors.append(
                            f"{behavior_prefix}.acceptanceIds references missing acceptance item: "
                            f"{acceptance_id}"
                        )
        if set(sharded_slice_ids) != slice_ids:
            errors.append("contractShards must assign every slice exactly once")

    for behavior_id in sorted(ui_behavior_refs - behavior_ids):
        errors.append(f"uiContract references missing behavior contract: {behavior_id}")

    dependency_decisions = document.get("dependencyDecisions")
    if not isinstance(dependency_decisions, list):
        errors.append("contract.dependencyDecisions must be an array")
        dependency_decisions = []
    decision_ids: set[str] = set()
    for index, decision in enumerate(dependency_decisions):
        prefix = f"dependencyDecisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            decision,
            (
                "id", "dependency", "sourceEvidenceIds", "compatibility", "decision",
                "reason", "alternativesChecked", "acceptanceIds",
            ),
            prefix,
            errors,
        )
        decision_id = decision.get("id")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif decision_id in decision_ids:
            errors.append(f"duplicate dependency decision id: {decision_id}")
        else:
            decision_ids.add(decision_id)
        if decision.get("decision") not in DEPENDENCY_DECISIONS:
            errors.append(
                f"{prefix}.decision must be one of: {', '.join(sorted(DEPENDENCY_DECISIONS))}"
            )
        for evidence_id in decision.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(f"dependency decision {decision_id} references missing source evidence: {evidence_id}")
        for acceptance_id in decision.get("acceptanceIds", []):
            if acceptance_id not in acceptance_ids:
                errors.append(f"dependency decision {decision_id} references missing acceptance item: {acceptance_id}")
        alternatives = decision.get("alternativesChecked")
        if not _non_empty_list(alternatives):
            errors.append(f"{prefix}.alternativesChecked must be non-empty")
            alternatives = []
        for alternative_index, alternative in enumerate(alternatives):
            alternative_prefix = f"{prefix}.alternativesChecked[{alternative_index}]"
            if not isinstance(alternative, dict):
                errors.append(f"{alternative_prefix} must be an object")
                continue
            _require_keys(alternative, ("kind", "candidate", "outcome", "evidence"), alternative_prefix, errors)

        if decision.get("decision") == "accepted_fixture":
            _require_keys(
                decision,
                (
                    "allowedBy", "preservedCapabilities", "missingCapabilities",
                    "userImpact", "replacementBoundary",
                ),
                prefix,
                errors,
            )
            if decision.get("allowedBy") not in FIXTURE_AUTHORIZERS:
                errors.append(f"{prefix}.allowedBy must identify scenario_contract or user_instruction")
            for field in ("preservedCapabilities", "missingCapabilities"):
                if not _non_empty_list(decision.get(field)):
                    errors.append(f"{prefix}.{field} must be non-empty")
            if not decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact is required")
            if not decision.get("replacementBoundary"):
                errors.append(f"{prefix}.replacementBoundary is required")
            if decision.get("compatibility") == "compatible":
                errors.append(f"{prefix} cannot use accepted_fixture for a compatible dependency")
            if any(
                isinstance(alternative, dict) and alternative.get("outcome") in {"available", "selected"}
                for alternative in alternatives
            ):
                errors.append(f"{prefix} cannot use accepted_fixture while an available alternative exists")

        fallback = decision.get("migrationFallback")
        if fallback is not None:
            fallback_prefix = f"{prefix}.migrationFallback"
            if decision.get("decision") != "blocked":
                errors.append(f"{fallback_prefix} is allowed only for a blocked production dependency")
            if not isinstance(fallback, dict):
                errors.append(f"{fallback_prefix} must be an object")
                continue
            _require_keys(
                fallback,
                (
                    "kind", "acceptanceIds", "sourceEvidenceIds", "preservedCapabilities",
                    "missingCapabilities", "userImpact", "replacementBoundary", "replacementRequired",
                ),
                fallback_prefix,
                errors,
            )
            if fallback.get("kind") != "source_derived":
                errors.append(f"{fallback_prefix}.kind must be source_derived")
            if fallback.get("replacementRequired") is not True:
                errors.append(f"{fallback_prefix}.replacementRequired must be true")
            for field in ("acceptanceIds", "sourceEvidenceIds", "preservedCapabilities", "missingCapabilities"):
                if not _non_empty_list(fallback.get(field)):
                    errors.append(f"{fallback_prefix}.{field} must be non-empty")
            if not fallback.get("userImpact"):
                errors.append(f"{fallback_prefix}.userImpact is required")
            if not fallback.get("replacementBoundary"):
                errors.append(f"{fallback_prefix}.replacementBoundary is required")
            for acceptance_id in fallback.get("acceptanceIds", []):
                if acceptance_id not in decision.get("acceptanceIds", []):
                    errors.append(
                        f"{fallback_prefix} acceptance item {acceptance_id} is not affected by {decision_id}"
                    )
                acceptance_item = acceptance_by_id.get(acceptance_id, {})
                if acceptance_item.get("kind") == "platform-host":
                    errors.append(
                        f"{fallback_prefix} cannot cover platform-host acceptance item {acceptance_id}; "
                        "the real platform capability must remain blocked"
                    )
            for evidence_id in fallback.get("sourceEvidenceIds", []):
                if evidence_id not in evidence_ids:
                    errors.append(f"{fallback_prefix} references missing source evidence: {evidence_id}")
            if any(
                isinstance(alternative, dict) and alternative.get("outcome") in {"available", "selected"}
                for alternative in alternatives
            ):
                errors.append(f"{fallback_prefix} cannot be used while a production alternative is available")

    platform_contracts = document.get("platformContracts")
    if not isinstance(platform_contracts, list):
        errors.append("contract.platformContracts must be an array")
        platform_contracts = []
    harmony_targets = [
        target for target in required_targets if isinstance(target, str)
        and ("ohos" in target.lower() or "harmony" in target.lower())
    ] if isinstance(required_targets, list) else []
    platform_by_target = {
        item.get("target"): item
        for item in platform_contracts
        if isinstance(item, dict) and item.get("target")
    }
    for target in harmony_targets:
        platform = platform_by_target.get(target)
        if not isinstance(platform, dict):
            errors.append(f"platformContracts is missing required Harmony target: {target}")
            continue
        _require_keys(
            platform,
            (
                "host", "manifestPath", "capabilities", "permissions",
                "windowPolicy", "runtimeChecks", "acceptanceIds",
            ),
            f"platformContracts[{target}]",
            errors,
        )
        capabilities_set = {
            str(item).lower() for item in platform.get("capabilities", [])
        } if isinstance(platform.get("capabilities"), list) else set()
        permissions = platform.get("permissions")
        if not isinstance(permissions, list):
            errors.append(f"platformContracts[{target}].permissions must be an array")
            permissions = []
        permission_names = {
            item.get("name") for item in permissions if isinstance(item, dict)
        }
        if "network" in capabilities_set and "ohos.permission.INTERNET" not in permission_names:
            errors.append(
                f"platformContracts[{target}] network capability requires ohos.permission.INTERNET"
            )
        window_policy = _require_object(
            platform.get("windowPolicy"), f"platformContracts[{target}].windowPolicy", errors
        )
        _require_keys(
            window_policy,
            ("mode", "systemBars", "insetOwnership", "imePolicy", "transitions"),
            f"platformContracts[{target}].windowPolicy",
            errors,
        )
        if "fullscreenSupport" in window_policy:
            errors.append(
                f"platformContracts[{target}].windowPolicy.fullscreenSupport is ambiguous; "
                "use source-backed transitions"
            )
        if window_policy.get("mode") not in {"fit_system_bars", "edge_to_edge"}:
            errors.append(
                f"platformContracts[{target}].windowPolicy.mode must be fit_system_bars or edge_to_edge"
            )
        if not _non_empty_list(window_policy.get("systemBars")):
            errors.append(f"platformContracts[{target}].windowPolicy.systemBars must be non-empty")
        if not window_policy.get("insetOwnership"):
            errors.append(f"platformContracts[{target}].windowPolicy.insetOwnership is required")
        if not window_policy.get("imePolicy"):
            errors.append(f"platformContracts[{target}].windowPolicy.imePolicy is required")
        runtime_checks = platform.get("runtimeChecks")
        runtime_check_set = set(runtime_checks) if isinstance(runtime_checks, list) else set()
        transitions = window_policy.get("transitions")
        if not isinstance(transitions, list):
            errors.append(f"platformContracts[{target}].windowPolicy.transitions must be an array")
            transitions = []
        transition_phases: set[str] = set()
        for index, transition in enumerate(transitions):
            prefix = f"platformContracts[{target}].windowPolicy.transitions[{index}]"
            if not isinstance(transition, dict):
                errors.append(f"{prefix} must be an object")
                continue
            _require_keys(
                transition,
                (
                    "phase", "trigger", "layoutFullScreen", "visibleSystemBars",
                    "orientation", "sourceEvidenceIds",
                ),
                prefix,
                errors,
            )
            phase = transition.get("phase")
            if phase not in {"enter", "exit"}:
                errors.append(f"{prefix}.phase must be enter or exit")
            else:
                transition_phases.add(phase)
            if not transition.get("trigger"):
                errors.append(f"{prefix}.trigger is required")
            if not isinstance(transition.get("layoutFullScreen"), bool):
                errors.append(f"{prefix}.layoutFullScreen must be boolean")
            if not isinstance(transition.get("visibleSystemBars"), list):
                errors.append(f"{prefix}.visibleSystemBars must be an array")
            if not transition.get("orientation"):
                errors.append(f"{prefix}.orientation is required")
            transition_evidence = transition.get("sourceEvidenceIds")
            if not _non_empty_list(transition_evidence):
                errors.append(f"{prefix}.sourceEvidenceIds must be non-empty")
            else:
                for evidence_id in transition_evidence:
                    if evidence_id not in evidence_ids:
                        errors.append(f"{prefix} references missing source evidence: {evidence_id}")
        if transitions:
            if transition_phases != {"enter", "exit"}:
                errors.append(
                    f"platformContracts[{target}].windowPolicy.transitions requires both enter and exit phases"
                )
            enter_transitions = [item for item in transitions if isinstance(item, dict) and item.get("phase") == "enter"]
            if not any(
                item.get("layoutFullScreen") is True and item.get("visibleSystemBars") == []
                for item in enter_transitions
            ):
                errors.append(
                    f"platformContracts[{target}].windowPolicy enter transition must enable full-screen layout "
                    "and hide status/navigation bars"
                )
            expected_exit_layout = window_policy.get("mode") == "edge_to_edge"
            initial_bars = window_policy.get("systemBars")
            exit_transitions = [item for item in transitions if isinstance(item, dict) and item.get("phase") == "exit"]
            if not any(
                item.get("layoutFullScreen") is expected_exit_layout
                and item.get("visibleSystemBars") == initial_bars
                for item in exit_transitions
            ):
                errors.append(
                    f"platformContracts[{target}].windowPolicy exit transition must restore the initial "
                    "layout and system bars"
                )
            if "window-fullscreen-transition" not in runtime_check_set:
                errors.append(
                    f"platformContracts[{target}] fullscreen transitions require "
                    "window-fullscreen-transition runtime check"
                )
        if "window-insets" not in runtime_check_set:
            errors.append(f"platformContracts[{target}] requires window-insets runtime check")
        if "network" in capabilities_set and "network-smoke" not in runtime_check_set:
            errors.append(f"platformContracts[{target}] network capability requires network-smoke runtime check")
        platform_acceptance = platform.get("acceptanceIds")
        if not _non_empty_list(platform_acceptance):
            errors.append(f"platformContracts[{target}].acceptanceIds must be non-empty")
        else:
            for acceptance_id in platform_acceptance:
                if acceptance_id not in acceptance_ids:
                    errors.append(
                        f"platformContracts[{target}] references missing acceptance item: {acceptance_id}"
                    )
            if transitions and not any(
                "window-fullscreen-transition"
                in _acceptance_validation_kinds(
                    acceptance_by_id.get(acceptance_id, {})
                )
                for acceptance_id in platform_acceptance
            ):
                errors.append(
                    f"platformContracts[{target}] fullscreen transitions require a platform acceptance item "
                    "validated by window-fullscreen-transition"
                )
            for runtime_check in runtime_check_set:
                if not any(
                    _has_acceptance_check(
                        acceptance_by_id.get(acceptance_id, {}),
                        kinds={runtime_check},
                        oracle_types={"runtime_probe"},
                    )
                    for acceptance_id in platform_acceptance
                ):
                    errors.append(
                        f"platformContracts[{target}] runtime check {runtime_check} "
                        "requires a linked acceptance runtime_probe oracle"
                    )

    platform_capability_decisions = document.get("platformCapabilityDecisions")
    if not isinstance(platform_capability_decisions, list):
        errors.append("contract.platformCapabilityDecisions must be an array")
        platform_capability_decisions = []
    decision_by_target_capability: dict[tuple[str, str], dict[str, Any]] = {}
    platform_decision_ids: set[str] = set()
    for index, decision in enumerate(platform_capability_decisions):
        prefix = f"platformCapabilityDecisions[{index}]"
        if not isinstance(decision, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            decision,
            (
                "id", "target", "capability", "sourceEvidenceIds", "acceptanceIds",
                "selectedRoute", "alternativesChecked", "sdkEvidence", "implementationPlan",
                "runtimeChecks", "runtimeVerificationRequired",
            ),
            prefix,
            errors,
        )
        decision_id = decision.get("id")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.id must be non-empty")
        elif decision_id in platform_decision_ids:
            errors.append(f"duplicate platform capability decision id: {decision_id}")
        else:
            platform_decision_ids.add(decision_id)
        target = str(decision.get("target") or "")
        capability = str(decision.get("capability") or "")
        if not target or not capability:
            errors.append(f"{prefix}.target and capability must be non-empty")
        else:
            key = (target, capability.lower())
            if key in decision_by_target_capability:
                errors.append(
                    f"duplicate platform capability decision for {target}/{capability}"
                )
            decision_by_target_capability[key] = decision
        if target not in harmony_targets:
            errors.append(f"{prefix}.target is not a required Harmony target: {target}")
        route = decision.get("selectedRoute")
        if route not in PLATFORM_ROUTES:
            errors.append(
                f"{prefix}.selectedRoute must be one of: {', '.join(sorted(PLATFORM_ROUTES))}"
            )
        for evidence_id in decision.get("sourceEvidenceIds", []):
            if evidence_id not in evidence_ids:
                errors.append(
                    f"platform capability decision {decision_id} references missing source evidence: "
                    f"{evidence_id}"
                )
        if not _non_empty_list(decision.get("sourceEvidenceIds")):
            errors.append(f"{prefix}.sourceEvidenceIds must be non-empty")
        if not _non_empty_list(decision.get("acceptanceIds")):
            errors.append(f"{prefix}.acceptanceIds must be non-empty")
        for acceptance_id in decision.get("acceptanceIds", []):
            if acceptance_id not in acceptance_ids:
                errors.append(
                    f"platform capability decision {decision_id} references missing acceptance item: "
                    f"{acceptance_id}"
                )

        alternatives = decision.get("alternativesChecked")
        if not _non_empty_list(alternatives):
            errors.append(f"{prefix}.alternativesChecked must be non-empty")
            alternatives = []
        selected_alternatives = []
        for alternative_index, alternative in enumerate(alternatives):
            alternative_prefix = f"{prefix}.alternativesChecked[{alternative_index}]"
            if not isinstance(alternative, dict):
                errors.append(f"{alternative_prefix} must be an object")
                continue
            _require_keys(
                alternative,
                ("route", "candidate", "outcome", "evidence"),
                alternative_prefix,
                errors,
            )
            if alternative.get("route") not in PRODUCTION_PLATFORM_ROUTES:
                errors.append(f"{alternative_prefix}.route must be a production route")
            if alternative.get("outcome") == "selected":
                selected_alternatives.append(alternative)
        if route in PRODUCTION_PLATFORM_ROUTES and not any(
            item.get("route") == route for item in selected_alternatives
        ):
            errors.append(
                f"{prefix} must select the same production route in alternativesChecked"
            )
        if route == "blocked" and any(
            isinstance(item, dict) and item.get("outcome") in {"available", "selected"}
            for item in alternatives
        ):
            errors.append(f"{prefix} cannot be blocked while a production route is available")

        sdk_evidence = _require_object(
            decision.get("sdkEvidence"), f"{prefix}.sdkEvidence", errors
        )
        _require_keys(
            sdk_evidence,
            ("sdkVersion", "surface", "symbols", "evidence"),
            f"{prefix}.sdkEvidence",
            errors,
        )
        if not sdk_evidence.get("sdkVersion"):
            errors.append(f"{prefix}.sdkEvidence.sdkVersion is required")
        if not sdk_evidence.get("surface"):
            errors.append(f"{prefix}.sdkEvidence.surface is required")
        if not sdk_evidence.get("evidence"):
            errors.append(f"{prefix}.sdkEvidence.evidence is required")
        if route in PRODUCTION_PLATFORM_ROUTES and not _non_empty_list(
            sdk_evidence.get("symbols")
        ):
            errors.append(
                f"{prefix}.sdkEvidence.symbols must name the selected library/API surface"
            )

        implementation_plan = _require_object(
            decision.get("implementationPlan"), f"{prefix}.implementationPlan", errors
        )
        _require_keys(
            implementation_plan,
            (
                "commonBoundary", "ohosImplementation", "productionBinding",
                "generatedSurfaces", "errorAndLifecycleSemantics",
            ),
            f"{prefix}.implementationPlan",
            errors,
        )
        if route in PRODUCTION_PLATFORM_ROUTES:
            for field in (
                "commonBoundary", "ohosImplementation", "productionBinding",
                "errorAndLifecycleSemantics",
            ):
                if not implementation_plan.get(field):
                    errors.append(f"{prefix}.implementationPlan.{field} is required")
            compact_planned_binding = " ".join(
                str(implementation_plan.get("productionBinding") or "")
                .lower()
                .replace("_", " ")
                .split()
            )
            if compact_planned_binding in BOUNDARY_ONLY_BINDINGS:
                errors.append(
                    f"{prefix}.implementationPlan.productionBinding must name the "
                    "production actual beyond the boundary"
                )
            if not _non_empty_list(implementation_plan.get("generatedSurfaces")):
                errors.append(
                    f"{prefix}.implementationPlan.generatedSurfaces must be non-empty"
                )
        if not _non_empty_list(decision.get("runtimeChecks")):
            errors.append(f"{prefix}.runtimeChecks must be non-empty")
        platform_runtime_checks = set(
            platform_by_target.get(target, {}).get("runtimeChecks", [])
        )
        for runtime_check in decision.get("runtimeChecks", []):
            if runtime_check not in platform_runtime_checks:
                errors.append(
                    f"{prefix}.runtimeChecks includes {runtime_check} but "
                    f"platformContracts[{target}].runtimeChecks does not"
                )
        if not isinstance(decision.get("runtimeVerificationRequired"), bool):
            errors.append(f"{prefix}.runtimeVerificationRequired must be boolean")
        elif decision.get("runtimeVerificationRequired") is True:
            decision_acceptance_ids = [
                acceptance_id
                for acceptance_id in decision.get("acceptanceIds", [])
                if isinstance(acceptance_id, str)
            ]
            for runtime_check in decision.get("runtimeChecks", []):
                if not any(
                    _has_acceptance_check(
                        acceptance_by_id.get(acceptance_id, {}),
                        kinds={runtime_check},
                        oracle_types={"runtime_probe"},
                    )
                    for acceptance_id in decision_acceptance_ids
                ):
                    errors.append(
                        f"{prefix} runtime check {runtime_check} requires a linked "
                        "acceptance runtime_probe oracle"
                    )
        if route in {"blocked", "out_of_scope"}:
            if not decision.get("blocker"):
                errors.append(f"{prefix}.blocker is required for route {route}")
            if not decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact is required for route {route}")

    for target in harmony_targets:
        platform = platform_by_target.get(target)
        if not isinstance(platform, dict):
            continue
        for capability in platform.get("capabilities", []):
            key = (target, str(capability).lower())
            if key not in decision_by_target_capability:
                errors.append(
                    f"missing platform capability decision for {target}/{capability}"
                )

    subject_ids_by_kind = {
        "screen": screen_ids,
        "surface": attachment_ids,
        "node": render_node_ids,
        "state": state_ids,
        "state_effect": state_effect_ids,
        "behavior": behavior_ids,
        "navigation": navigation_ids,
        "layout": layout_ids,
        "platform": set(harmony_targets) | platform_decision_ids,
        "resource": resource_ids,
        "build_target": set(required_targets) if isinstance(required_targets, list) else set(),
    }
    for prefix, subject_kind, subject_id in [
        *acceptance_subject_refs,
        *behavior_subject_refs,
    ]:
        if subject_kind not in subject_ids_by_kind:
            continue
        if subject_id not in subject_ids_by_kind[subject_kind]:
            errors.append(
                f"{prefix} references missing {subject_kind} contract: {subject_id}"
            )
    return errors


def _accepted_fixture_decisions(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("dependencyDecisions", [])
        if isinstance(item, dict) and item.get("decision") == "accepted_fixture" and item.get("id")
    }


def _migration_fallback_decisions(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Blocked production dependencies with a contract-owned renderable migration seam."""
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("dependencyDecisions", [])
        if isinstance(item, dict)
        and item.get("decision") == "blocked"
        and isinstance(item.get("migrationFallback"), dict)
        and item.get("id")
    }


def _critical_layout_contracts(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in ui_contract.get("criticalLayoutContracts", [])
        if isinstance(item, dict) and item.get("id")
    }


def _contract_render_nodes(contract: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    nodes: dict[str, dict[str, Any]] = {}
    stack: list[dict[str, Any]] = []
    for screen in ui_contract.get("screens", []):
        if not isinstance(screen, dict):
            continue
        if isinstance(screen.get("root"), dict):
            stack.append(screen["root"])
        for attachment in screen.get("attachments", []):
            if isinstance(attachment, dict) and isinstance(attachment.get("root"), dict):
                stack.append(attachment["root"])
    while stack:
        node = stack.pop()
        node_id = node.get("id")
        if isinstance(node_id, str) and node_id:
            nodes[node_id] = node
        stack.extend(
            child for child in node.get("children", [])
            if isinstance(child, dict)
        )
    return nodes


def _ui_node_acceptance_ids(
    contract: dict[str, Any] | None,
) -> dict[str, set[str]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    result: dict[str, set[str]] = {}
    for screen in ui_contract.get("screens", []):
        if not isinstance(screen, dict):
            continue
        acceptance_ids = {
            item
            for item in screen.get("acceptanceIds", [])
            if isinstance(item, str) and item
        }
        stack: list[dict[str, Any]] = []
        if isinstance(screen.get("root"), dict):
            stack.append(screen["root"])
        for attachment in screen.get("attachments", []):
            if isinstance(attachment, dict) and isinstance(attachment.get("root"), dict):
                stack.append(attachment["root"])
        while stack:
            node = stack.pop()
            node_id = node.get("id")
            if isinstance(node_id, str) and node_id:
                result.setdefault(node_id, set()).update(acceptance_ids)
            stack.extend(
                child
                for child in node.get("children", [])
                if isinstance(child, dict)
            )
    return result


def _contract_ui_resources_by_node(
    contract: dict[str, Any] | None,
) -> dict[str, set[str]]:
    if not isinstance(contract, dict):
        return {}
    ui_contract = contract.get("uiContract")
    if not isinstance(ui_contract, dict):
        return {}
    result: dict[str, set[str]] = {}
    for resource in ui_contract.get("resources", []):
        if (
            not isinstance(resource, dict)
            or not isinstance(resource.get("id"), str)
            or not resource.get("id")
            or resource.get("targetPolicy")
            in {"compose_structure", "out_of_scope", "blocked"}
        ):
            continue
        for node_id in resource.get("usageNodeIds", []):
            if isinstance(node_id, str) and node_id:
                result.setdefault(node_id, set()).add(resource["id"])
    return result


def _blocking_contract_decision_ids(
    contract: dict[str, Any] | None,
) -> set[str]:
    if not isinstance(contract, dict):
        return set()
    result = {
        str(item["id"])
        for item in contract.get("dependencyDecisions", [])
        if isinstance(item, dict)
        and item.get("id")
        and item.get("decision") == "blocked"
    }
    result.update(
        str(item["id"])
        for item in contract.get("platformCapabilityDecisions", [])
        if isinstance(item, dict)
        and item.get("id")
        and item.get("selectedRoute") == "blocked"
    )
    return result


def _validate_external_probe_ref(
    ref: str,
    artifact_root: Path | None,
    prefix: str,
    errors: list[str],
) -> None:
    relative_ref = ref.removeprefix("probe:")
    if artifact_root is None:
        errors.append(f"{prefix} cannot resolve probe without an artifact root")
        return
    try:
        receipt_path = _resolve_artifact_path(artifact_root, relative_ref)
    except (OSError, ValueError):
        errors.append(f"{prefix} probe path escapes artifact root: {relative_ref}")
        return
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        errors.append(f"{prefix} probe receipt is missing or invalid: {relative_ref}")
        return
    if not isinstance(receipt, dict):
        errors.append(f"{prefix} probe receipt must be an object: {relative_ref}")
        return
    required = {
        "id",
        "acceptanceIds",
        "acceptanceCheckIds",
        "kind",
        "command",
        "cwd",
        "target",
        "executionPhase",
        "executed",
        "exitCode",
        "logPath",
        "logSha256",
    }
    if not required.issubset(receipt):
        errors.append(f"{prefix} probe receipt is not a normalized check: {relative_ref}")
        return
    if receipt.get("executed") is not True or not isinstance(
        receipt.get("exitCode"), int
    ):
        errors.append(f"{prefix} probe receipt was not executed: {relative_ref}")
    for field in ("id", "command", "cwd", "target", "logPath"):
        if not isinstance(receipt.get(field), str) or not receipt.get(field):
            errors.append(f"{prefix} probe receipt {field} must be non-empty")
    log_sha256 = receipt.get("logSha256")
    if (
        not isinstance(log_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", log_sha256) is None
    ):
        errors.append(f"{prefix} probe receipt logSha256 is invalid")
        return
    try:
        log_path = _resolve_artifact_path(artifact_root, str(receipt.get("logPath")))
    except (OSError, ValueError):
        errors.append(f"{prefix} probe logPath escapes artifact root")
        return
    if not log_path.is_file():
        errors.append(f"{prefix} probe log does not exist: {receipt.get('logPath')}")
        return
    if hashlib.sha256(log_path.read_bytes()).hexdigest() != log_sha256:
        errors.append(f"{prefix} probe logSha256 does not match the raw log")


def _validate_mapping_state(
    mapping: dict[str, Any],
    *,
    prefix: str,
    applicable_acceptance_ids: set[str] | None,
    blocking_decision_ids: set[str] | None,
    artifact_root: Path | None,
    errors: list[str],
) -> tuple[str | None, set[str]]:
    status = mapping.get("status")
    if status not in MAPPING_STATUSES:
        errors.append(
            f"{prefix}.status must be one of: {', '.join(sorted(MAPPING_STATUSES))}"
        )
        status = None
    covered = set(
        _validate_string_list(
            mapping.get("coveredAcceptanceIds"),
            f"{prefix}.coveredAcceptanceIds",
            errors,
        )
    )
    blocker_refs = _validate_string_list(
        mapping.get("blockerRefs"),
        f"{prefix}.blockerRefs",
        errors,
    )
    unknown_coverage = (
        covered - applicable_acceptance_ids
        if applicable_acceptance_ids is not None
        else set()
    )
    if unknown_coverage:
        errors.append(
            f"{prefix}.coveredAcceptanceIds references unrelated acceptance ids: "
            + ", ".join(sorted(unknown_coverage))
        )
    if status == "not_started":
        if covered:
            errors.append(f"{prefix} not_started mapping cannot cover acceptance ids")
        if blocker_refs:
            errors.append(f"{prefix} not_started mapping cannot declare blockers")
    elif status == "partial":
        if not covered:
            errors.append(f"{prefix} partial mapping requires coveredAcceptanceIds")
    elif status == "blocked":
        if covered:
            errors.append(
                f"{prefix} blocked mapping with completed contributions must be partial"
            )
        if not blocker_refs:
            errors.append(f"{prefix} blocked mapping requires blockerRefs")
    elif status == "implemented":
        if applicable_acceptance_ids is not None and covered != applicable_acceptance_ids:
            errors.append(
                f"{prefix} implemented mapping must cover all applicable acceptance ids"
            )
        elif not covered:
            errors.append(f"{prefix} implemented mapping requires coveredAcceptanceIds")
        if blocker_refs:
            errors.append(f"{prefix} implemented mapping cannot declare blockers")
    for blocker_ref in blocker_refs:
        if blocker_ref.startswith("decision:"):
            decision_id = blocker_ref.removeprefix("decision:")
            if not decision_id or (
                blocking_decision_ids is not None
                and decision_id not in blocking_decision_ids
            ):
                errors.append(
                    f"{prefix}.blockerRefs does not resolve to a blocked contract "
                    f"decision: {blocker_ref}"
                )
        elif blocker_ref.startswith("probe:"):
            _validate_external_probe_ref(
                blocker_ref,
                artifact_root,
                f"{prefix}.blockerRefs",
                errors,
            )
        else:
            errors.append(
                f"{prefix}.blockerRefs must use decision: or probe: references"
            )
    return status, covered


def _contract_behaviors(
    contract: dict[str, Any] | None,
    artifact_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    behaviors: dict[str, dict[str, Any]] = {
        item["id"]: item
        for item in contract.get("behaviorContracts", [])
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and item.get("id")
    }
    if artifact_root is None:
        return behaviors
    for shard_ref in contract.get("contractShards", []):
        if not isinstance(shard_ref, dict) or not isinstance(shard_ref.get("path"), str):
            continue
        try:
            shard_path = _resolve_artifact_path(artifact_root, shard_ref["path"])
            shard = json.loads(shard_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(shard, dict):
            continue
        for item in shard.get("behaviorContracts", []):
            if (
                isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and item.get("id")
            ):
                behaviors[item["id"]] = item
    return behaviors


def _platform_capability_decisions(
    contract: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    if not isinstance(contract, dict):
        return {}
    return {
        item.get("id"): item
        for item in contract.get("platformCapabilityDecisions", [])
        if isinstance(item, dict) and item.get("id")
    }


def _validate_ledger(
    document: dict[str, Any],
    contract: dict[str, Any] | None = None,
    artifact_root: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        (
            "schemaVersion", "contractSchemaVersion", "contractRef",
            "uiNodeMappings", "behaviorMappings", "layoutMappings",
            "platformImplementations", "entries",
        ),
        "ledger",
        errors,
    )
    if document.get("schemaVersion") != "3.1":
        errors.append("ledger.schemaVersion must be 3.1")
    if document.get("contractSchemaVersion") != "3.0":
        errors.append("ledger.contractSchemaVersion must be 3.0")
    if isinstance(contract, dict) and (
        document.get("contractSchemaVersion") != contract.get("schemaVersion")
    ):
        errors.append("ledger.contractSchemaVersion must match the contract")
    render_nodes = _contract_render_nodes(contract)
    node_resource_ids = _contract_ui_resources_by_node(contract)
    node_acceptance_ids = _ui_node_acceptance_ids(contract)
    blocking_decision_ids = (
        _blocking_contract_decision_ids(contract)
        if isinstance(contract, dict)
        else None
    )
    ui_node_mappings = document.get("uiNodeMappings")
    if not isinstance(ui_node_mappings, list):
        errors.append("ledger.uiNodeMappings must be an array")
        ui_node_mappings = []
    mapped_node_ids: set[str] = set()
    for index, mapping in enumerate(ui_node_mappings):
        prefix = f"uiNodeMappings[{index}]"
        if not isinstance(mapping, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            mapping,
            (
                "nodeId", "status", "targets", "mappedAttrs", "resourceMappings",
                "stateHandling", "gateEvidence", "coveredAcceptanceIds",
                "blockerRefs",
            ),
            prefix,
            errors,
        )
        node_id = mapping.get("nodeId")
        if not isinstance(node_id, str) or not node_id:
            errors.append(f"{prefix}.nodeId must be non-empty")
            continue
        if node_id in mapped_node_ids:
            errors.append(f"duplicate UI node mapping: {node_id}")
        mapped_node_ids.add(node_id)
        source_node = render_nodes.get(node_id)
        if contract is not None and source_node is None:
            errors.append(f"{prefix} references unknown render node: {node_id}")
            continue
        status, _ = _validate_mapping_state(
            mapping,
            prefix=prefix,
            applicable_acceptance_ids=(
                node_acceptance_ids.get(node_id, set())
                if isinstance(contract, dict)
                else None
            ),
            blocking_decision_ids=blocking_decision_ids,
            artifact_root=artifact_root,
            errors=errors,
        )
        for field in ("targets", "mappedAttrs", "resourceMappings", "gateEvidence"):
            if not isinstance(mapping.get(field), list):
                errors.append(f"{prefix}.{field} must be an array")
        resource_mapping_ids: set[str] = set()
        resource_mappings = mapping.get("resourceMappings")
        if isinstance(resource_mappings, list):
            for resource_index, resource_mapping in enumerate(resource_mappings):
                resource_prefix = f"{prefix}.resourceMappings[{resource_index}]"
                if not isinstance(resource_mapping, dict):
                    errors.append(f"{resource_prefix} must be an object")
                    continue
                _require_keys(
                    resource_mapping,
                    ("resourceId", "targetRefs"),
                    resource_prefix,
                    errors,
                )
                _reject_unknown_keys(
                    resource_mapping,
                    {"resourceId", "targetRefs"},
                    resource_prefix,
                    errors,
                )
                resource_id = resource_mapping.get("resourceId")
                if not isinstance(resource_id, str) or not resource_id:
                    errors.append(f"{resource_prefix}.resourceId must be non-empty")
                elif resource_id in resource_mapping_ids:
                    errors.append(
                        f"{prefix}.resourceMappings has duplicate resourceId: "
                        f"{resource_id}"
                    )
                else:
                    resource_mapping_ids.add(resource_id)
                target_refs = _validate_string_list(
                    resource_mapping.get("targetRefs"),
                    f"{resource_prefix}.targetRefs",
                    errors,
                    non_empty=True,
                )
                if len(target_refs) != len(set(target_refs)):
                    errors.append(
                        f"{resource_prefix}.targetRefs must not contain duplicates"
                    )
        expected_resource_ids = (
            node_resource_ids.get(node_id, set())
            if isinstance(contract, dict)
            else None
        )
        unknown_resource_ids = (
            resource_mapping_ids - expected_resource_ids
            if expected_resource_ids is not None
            else set()
        )
        if unknown_resource_ids:
            errors.append(
                f"{prefix}.resourceMappings references unrelated resources: "
                + ", ".join(sorted(unknown_resource_ids))
            )
        if not isinstance(mapping.get("stateHandling"), str):
            errors.append(f"{prefix}.stateHandling must be a string")
        if status == "not_started":
            for field in (
                "targets",
                "mappedAttrs",
                "resourceMappings",
                "gateEvidence",
            ):
                if mapping.get(field):
                    errors.append(f"{prefix}.{field} must be empty when not_started")
            if mapping.get("stateHandling"):
                errors.append(
                    f"{prefix}.stateHandling must be empty when not_started"
                )
        if status == "partial" and not _non_empty_list(mapping.get("targets")):
            errors.append(f"{prefix}.targets must be non-empty when partial")
        if status == "blocked" and resource_mapping_ids:
            errors.append(f"{prefix}.resourceMappings must be empty when blocked")
        if status == "implemented":
            if not _non_empty_list(mapping.get("targets")):
                errors.append(f"{prefix}.targets must be non-empty when implemented")
            if not _non_empty_list(mapping.get("gateEvidence")):
                errors.append(f"{prefix}.gateEvidence must be non-empty when implemented")
            expected_attrs = (
                set(source_node.get("layout", {}).get("rawAttrs", {}))
                if source_node else set()
            )
            mapped_attrs = {
                item for item in mapping.get("mappedAttrs", [])
                if isinstance(item, str)
            }
            if mapped_attrs != expected_attrs:
                errors.append(
                    f"{prefix}.mappedAttrs must exactly cover contract attrs for {node_id}"
                )
            if (
                expected_resource_ids is not None
                and resource_mapping_ids != expected_resource_ids
            ):
                errors.append(
                    f"{prefix}.resourceMappings must exactly cover contract resources "
                    f"for {node_id}"
                )
    if contract is not None:
        for node_id in set(render_nodes) - mapped_node_ids:
            errors.append(f"missing UI node mapping for render node: {node_id}")

    behaviors = _contract_behaviors(contract, artifact_root)
    behavior_mappings = document.get("behaviorMappings")
    if not isinstance(behavior_mappings, list):
        errors.append("ledger.behaviorMappings must be an array")
        behavior_mappings = []
    mapped_behavior_ids: set[str] = set()
    behavior_mapping_states: dict[
        str,
        tuple[str | None, set[str], set[str]],
    ] = {}
    for index, mapping in enumerate(behavior_mappings):
        prefix = f"behaviorMappings[{index}]"
        if not isinstance(mapping, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            mapping,
            (
                "behaviorId", "status", "targets", "triggerTarget",
                "executionTarget", "inputMappings", "callEdgeMappings", "dataFlowMappings",
                "outcomeMappings", "effectMappings", "testRefs", "gateEvidence",
                "coveredAcceptanceIds", "blockerRefs",
            ),
            prefix,
            errors,
        )
        behavior_id = mapping.get("behaviorId")
        if not isinstance(behavior_id, str) or not behavior_id:
            errors.append(f"{prefix}.behaviorId must be non-empty")
            continue
        if behavior_id in mapped_behavior_ids:
            errors.append(f"duplicate behavior mapping: {behavior_id}")
        mapped_behavior_ids.add(behavior_id)
        behavior = behaviors.get(behavior_id)
        if contract is not None and behavior is None:
            errors.append(f"{prefix} references unknown behavior contract: {behavior_id}")
            continue
        applicable_acceptance_ids = {
            item
            for item in (behavior.get("acceptanceIds", []) if behavior else [])
            if isinstance(item, str) and item
        }
        status, covered_acceptance_ids = _validate_mapping_state(
            mapping,
            prefix=prefix,
            applicable_acceptance_ids=(
                applicable_acceptance_ids
                if isinstance(contract, dict)
                else None
            ),
            blocking_decision_ids=blocking_decision_ids,
            artifact_root=artifact_root,
            errors=errors,
        )
        behavior_mapping_states[behavior_id] = (
            status,
            covered_acceptance_ids,
            applicable_acceptance_ids,
        )
        for field in (
            "targets", "inputMappings", "callEdgeMappings",
            "dataFlowMappings", "outcomeMappings", "effectMappings",
            "testRefs", "gateEvidence",
        ):
            if not isinstance(mapping.get(field), list):
                errors.append(f"{prefix}.{field} must be an array")
        for field in ("triggerTarget", "executionTarget"):
            if not isinstance(mapping.get(field), str):
                errors.append(f"{prefix}.{field} must be a string")
        if status == "not_started":
            for field in (
                "targets",
                "inputMappings",
                "callEdgeMappings",
                "dataFlowMappings",
                "outcomeMappings",
                "effectMappings",
                "testRefs",
                "gateEvidence",
            ):
                if mapping.get(field):
                    errors.append(f"{prefix}.{field} must be empty when not_started")
            for field in ("triggerTarget", "executionTarget"):
                if mapping.get(field):
                    errors.append(f"{prefix}.{field} must be empty when not_started")
        if status == "partial" and not _non_empty_list(mapping.get("targets")):
            errors.append(f"{prefix}.targets must be non-empty when partial")
        if status != "implemented" or behavior is None:
            continue
        for field in ("targets", "testRefs", "gateEvidence"):
            if not _non_empty_list(mapping.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty when implemented")
        if not mapping.get("triggerTarget"):
            errors.append(f"{prefix}.triggerTarget must be non-empty when implemented")
        if not mapping.get("executionTarget"):
            errors.append(f"{prefix}.executionTarget must be non-empty when implemented")
        expected_mapping_ids = {
            "inputMappings": {
                item.get("name")
                for item in behavior.get("inputs", [])
                if isinstance(item, dict) and item.get("name")
            },
            "callEdgeMappings": {
                item.get("id")
                for item in behavior.get("callEdges", [])
                if isinstance(item, dict) and item.get("id")
            },
            "dataFlowMappings": {
                item.get("id")
                for item in behavior.get("dataFlows", [])
                if isinstance(item, dict) and item.get("id")
            },
            "outcomeMappings": {
                item.get("id")
                for item in behavior.get("outcomes", [])
                if isinstance(item, dict) and item.get("id")
            },
            "effectMappings": {
                effect.get("id")
                for outcome in behavior.get("outcomes", [])
                if isinstance(outcome, dict)
                for effect in outcome.get("effects", [])
                if isinstance(effect, dict) and effect.get("id")
            },
        }
        mapping_id_fields = {
            "inputMappings": "inputName",
            "callEdgeMappings": "callEdgeId",
            "dataFlowMappings": "dataFlowId",
            "outcomeMappings": "outcomeId",
            "effectMappings": "effectId",
        }
        for field, expected_ids in expected_mapping_ids.items():
            actual_ids = {
                item.get(mapping_id_fields[field])
                for item in mapping.get(field, [])
                if isinstance(item, dict) and item.get(mapping_id_fields[field])
            }
            if actual_ids != expected_ids:
                errors.append(
                    f"{prefix}.{field} must exactly cover contract {field}"
                )
    if contract is not None:
        for behavior_id in set(behaviors) - mapped_behavior_ids:
            errors.append(f"missing behavior mapping for contract: {behavior_id}")

    mappings = document.get("layoutMappings")
    if not isinstance(mappings, list):
        errors.append("ledger.layoutMappings must be an array")
        mappings = []
    layout_contracts = _critical_layout_contracts(contract)
    mapped_layout_ids: set[str] = set()
    for index, mapping in enumerate(mappings):
        prefix = f"layoutMappings[{index}]"
        if not isinstance(mapping, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            mapping,
            (
                "layoutContractId", "status", "targets", "mechanism", "stateHandling",
                "variantHandling", "scrollHandling", "gateEvidence",
                "coveredAcceptanceIds", "blockerRefs",
            ),
            prefix,
            errors,
        )
        layout_id = mapping.get("layoutContractId")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.layoutContractId must be non-empty")
            continue
        if layout_id in mapped_layout_ids:
            errors.append(f"duplicate layout mapping: {layout_id}")
        mapped_layout_ids.add(layout_id)
        if contract is not None and layout_id not in layout_contracts:
            errors.append(f"layout mapping references unknown critical layout contract: {layout_id}")
        contract_layout = layout_contracts.get(layout_id, {})
        status, _ = _validate_mapping_state(
            mapping,
            prefix=prefix,
            applicable_acceptance_ids=(
                {
                    item
                    for item in contract_layout.get("acceptanceIds", [])
                    if isinstance(item, str) and item
                }
                if isinstance(contract, dict)
                else None
            ),
            blocking_decision_ids=blocking_decision_ids,
            artifact_root=artifact_root,
            errors=errors,
        )
        if not isinstance(mapping.get("stateHandling"), list):
            errors.append(f"layout mapping {layout_id}.stateHandling must be an array")
        if not isinstance(mapping.get("variantHandling"), list):
            errors.append(f"layout mapping {layout_id}.variantHandling must be an array")
        if status in {"partial", "implemented"}:
            if not _non_empty_list(mapping.get("targets")):
                errors.append(
                    f"layout mapping {layout_id}.targets must be non-empty when {status}"
                )
            if not mapping.get("mechanism"):
                errors.append(
                    f"layout mapping {layout_id}.mechanism is required when {status}"
                )
            if not mapping.get("scrollHandling"):
                errors.append(
                    f"layout mapping {layout_id}.scrollHandling is required when {status}"
                )
        if status == "implemented" and not _non_empty_list(mapping.get("gateEvidence")):
            errors.append(
                f"layout mapping {layout_id}.gateEvidence must be non-empty when implemented"
            )
        if status == "not_started":
            for field in (
                "targets",
                "stateHandling",
                "variantHandling",
                "gateEvidence",
            ):
                if mapping.get(field):
                    errors.append(
                        f"layout mapping {layout_id}.{field} must be empty when not_started"
                    )
            for field in ("mechanism", "scrollHandling"):
                if mapping.get(field):
                    errors.append(
                        f"layout mapping {layout_id}.{field} must be empty when not_started"
                    )
        expected_state_ids = {
            item.get("id") for item in contract_layout.get("stateRules", [])
            if isinstance(item, dict) and item.get("id")
        }
        mapped_state_ids = {
            item.get("sourceRuleId") for item in mapping.get("stateHandling", [])
            if isinstance(item, dict) and item.get("sourceRuleId")
        }
        expected_variant_ids = {
            item.get("id") for item in contract_layout.get("variants", [])
            if isinstance(item, dict) and item.get("id")
        }
        mapped_variant_ids = {
            item.get("variantId") for item in mapping.get("variantHandling", [])
            if isinstance(item, dict) and item.get("variantId")
        }
        for state_id in mapped_state_ids - expected_state_ids:
            errors.append(f"layout mapping {layout_id} references unknown state rule: {state_id}")
        for variant_id in mapped_variant_ids - expected_variant_ids:
            errors.append(f"layout mapping {layout_id} references unknown variant: {variant_id}")
        if status == "implemented":
            for state_id in expected_state_ids - mapped_state_ids:
                errors.append(f"implemented layout mapping {layout_id} is missing source state rule: {state_id}")
            for variant_id in expected_variant_ids - mapped_variant_ids:
                errors.append(f"implemented layout mapping {layout_id} is missing source variant: {variant_id}")
    if contract is not None:
        for layout_id in set(layout_contracts) - mapped_layout_ids:
            errors.append(f"missing layout mapping for critical layout contract: {layout_id}")

    platform_decisions = _platform_capability_decisions(contract)
    platform_implementations = document.get("platformImplementations")
    if not isinstance(platform_implementations, list):
        errors.append("ledger.platformImplementations must be an array")
        platform_implementations = []
    seen_platform_implementations: set[str] = set()
    for index, implementation in enumerate(platform_implementations):
        prefix = f"platformImplementations[{index}]"
        if not isinstance(implementation, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            implementation,
            (
                "capabilityDecisionId", "status", "route", "targets",
                "productionBinding", "sdkSymbolsUsed", "testRefs", "gateEvidence",
                "coveredAcceptanceIds", "blockerRefs",
            ),
            prefix,
            errors,
        )
        decision_id = implementation.get("capabilityDecisionId")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.capabilityDecisionId must be non-empty")
            continue
        if decision_id in seen_platform_implementations:
            errors.append(f"duplicate platform implementation: {decision_id}")
        seen_platform_implementations.add(decision_id)
        decision = platform_decisions.get(decision_id)
        if contract is not None and decision is None:
            errors.append(f"{prefix} references unknown capability decision: {decision_id}")
            continue
        status, _ = _validate_mapping_state(
            implementation,
            prefix=prefix,
            applicable_acceptance_ids=(
                {
                    item
                    for item in (decision.get("acceptanceIds", []) if decision else [])
                    if isinstance(item, str) and item
                }
                if isinstance(contract, dict)
                else None
            ),
            blocking_decision_ids=blocking_decision_ids,
            artifact_root=artifact_root,
            errors=errors,
        )
        expected_route = (
            decision.get("selectedRoute")
            if decision
            else implementation.get("route")
        )
        if decision and implementation.get("route") != expected_route:
            errors.append(
                f"{prefix}.route must match contract selectedRoute {expected_route}"
            )
        if status == "not_started":
            for field in (
                "targets",
                "sdkSymbolsUsed",
                "testRefs",
                "gateEvidence",
            ):
                if implementation.get(field):
                    errors.append(f"{prefix}.{field} must be empty when not_started")
            if implementation.get("productionBinding"):
                errors.append(
                    f"{prefix}.productionBinding must be empty when not_started"
                )
        if status == "partial" and not _non_empty_list(
            implementation.get("targets")
        ):
            errors.append(f"{prefix}.targets must be non-empty when partial")
        if status != "implemented":
            continue
        if expected_route not in PRODUCTION_PLATFORM_ROUTES:
            errors.append(
                f"{prefix} cannot be implemented for non-production route {expected_route}"
            )
            continue
        if not _non_empty_list(implementation.get("targets")):
            errors.append(f"{prefix}.targets must be non-empty")
        if not _non_empty_list(implementation.get("sdkSymbolsUsed")):
            errors.append(f"{prefix}.sdkSymbolsUsed must be non-empty")
        if not _non_empty_list(implementation.get("testRefs")):
            errors.append(f"{prefix}.testRefs must be non-empty")
        if not _non_empty_list(implementation.get("gateEvidence")):
            errors.append(f"{prefix}.gateEvidence must be non-empty")
        binding = str(implementation.get("productionBinding") or "").lower()
        compact_binding = " ".join(binding.replace("_", " ").split())
        found = sorted(
            token for token in PRODUCTION_PLACEHOLDERS
            if token in binding
        )
        if found:
            errors.append(
                f"{prefix}.productionBinding uses non-production {found[0]} wiring"
            )
        if compact_binding in BOUNDARY_ONLY_BINDINGS:
            errors.append(
                f"{prefix}.productionBinding stops at a boundary without a production actual"
            )
        if decision:
            planned_binding = str(
                decision.get("implementationPlan", {}).get("productionBinding") or ""
            )
            if implementation.get("productionBinding") != planned_binding:
                errors.append(
                    f"{prefix}.productionBinding must match the contracted implementation plan"
                )
            planned_surfaces = {
                str(item)
                for item in decision.get("implementationPlan", {}).get("generatedSurfaces", [])
            }
            target_files = {
                str(item.get("file") if isinstance(item, dict) else item)
                for item in implementation.get("targets", [])
            }
            for planned_surface in planned_surfaces - target_files:
                errors.append(
                    f"{prefix}.targets is missing contracted production surface: {planned_surface}"
                )
            contracted_symbols = set(decision.get("sdkEvidence", {}).get("symbols", []))
            used_symbols = set(implementation.get("sdkSymbolsUsed", []))
            for symbol in contracted_symbols - used_symbols:
                errors.append(
                    f"{prefix}.sdkSymbolsUsed is missing contracted SDK symbol: {symbol}"
                )
        target_text = " ".join(
            str(item.get("file") if isinstance(item, dict) else item)
            for item in implementation.get("targets", [])
        ).lower()
        if "ohosmain" not in target_text and "harmonyapp" not in target_text:
            errors.append(
                f"{prefix}.targets must include a real ohosMain or harmonyApp implementation"
            )
        if expected_route in {"arkts_bridge", "hybrid_capi_arkts"} and ".ets" not in target_text:
            errors.append(f"{prefix}.targets must include the ArkTS bridge .ets surface")
        if (
            expected_route in {"ohos_capi", "hybrid_capi_arkts"}
            and not re.search(r"\.(?:c|cc|cpp|h|hpp|def)(?:\s|$)", target_text)
        ):
            errors.append(
                f"{prefix}.targets must include a native or CInterop linkage surface"
            )
    if contract is not None:
        for decision_id, decision in platform_decisions.items():
            if decision.get("selectedRoute") == "out_of_scope":
                continue
            if decision_id not in seen_platform_implementations:
                errors.append(
                    f"missing platform implementation for capability decision: {decision_id}"
                )

    entries = document.get("entries")
    if not _non_empty_list(entries):
        errors.append("ledger.entries must be a non-empty array")
        return errors
    seen: set[str] = set()
    contract_acceptance_ids = {
        str(item.get("id"))
        for item in (contract.get("acceptanceItems", []) if isinstance(contract, dict) else [])
        if isinstance(item, dict) and item.get("id")
    }
    contract_slice_by_acceptance: dict[str, str] = {}
    if isinstance(contract, dict):
        for slice_item in contract.get("slices", []):
            if not isinstance(slice_item, dict) or not slice_item.get("id"):
                continue
            for acceptance_id in slice_item.get("acceptanceIds", []):
                if isinstance(acceptance_id, str) and acceptance_id:
                    contract_slice_by_acceptance[acceptance_id] = str(slice_item["id"])
    fixture_decisions = _accepted_fixture_decisions(contract)
    fallback_decisions = _migration_fallback_decisions(contract)
    entry_status_by_id: dict[str, str] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{index}] must be an object")
            continue
        _require_keys(
            entry,
            ("acceptanceId", "sliceId", "status", "targets", "productionWiring", "testRefs", "gateEvidence"),
            f"entries[{index}]",
            errors,
        )
        acceptance_id = str(entry.get("acceptanceId", ""))
        if acceptance_id in seen:
            errors.append(f"duplicate ledger acceptanceId: {acceptance_id}")
        seen.add(acceptance_id)
        if contract is not None and acceptance_id not in contract_acceptance_ids:
            errors.append(f"unknown ledger acceptanceId: {acceptance_id}")
        expected_slice = contract_slice_by_acceptance.get(acceptance_id)
        if expected_slice and entry.get("sliceId") != expected_slice:
            errors.append(
                f"ledger acceptanceId {acceptance_id} must use owner slice "
                f"{expected_slice}"
            )
        if entry.get("status") not in LEDGER_STATUSES:
            errors.append(
                f"entry {acceptance_id} status must be one of: {', '.join(sorted(LEDGER_STATUSES))}"
            )
        else:
            entry_status_by_id[acceptance_id] = str(entry["status"])
        if entry.get("status") != "implemented":
            continue
        if not _non_empty_list(entry.get("targets")):
            errors.append(f"implemented entry {acceptance_id} must define targets")
        if not _non_empty_list(entry.get("testRefs")):
            errors.append(f"implemented entry {acceptance_id} must define testRefs")
        if not _non_empty_list(entry.get("gateEvidence")):
            errors.append(f"implemented entry {acceptance_id} must define gateEvidence")
        wiring = _require_object(entry.get("productionWiring"), f"entries[{index}].productionWiring", errors)
        kind = str(wiring.get("implementationKind", "")).lower()
        binding = str(wiring.get("binding", "")).lower()
        if kind == "accepted_fixture":
            dependency_decision_id = wiring.get("dependencyDecisionId")
            decision = fixture_decisions.get(dependency_decision_id)
            if not decision or acceptance_id not in decision.get("acceptanceIds", []):
                errors.append(
                    f"implemented entry {acceptance_id} accepted_fixture is not authorized by "
                    f"dependency decision {dependency_decision_id or '<missing>'}"
                )
            continue
        if kind == "source_derived_fallback":
            dependency_decision_id = wiring.get("dependencyDecisionId")
            decision = fallback_decisions.get(dependency_decision_id)
            fallback = decision.get("migrationFallback", {}) if decision else {}
            if not decision or acceptance_id not in fallback.get("acceptanceIds", []):
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback is not authorized by "
                    f"blocked dependency decision {dependency_decision_id or '<missing>'}"
                )
            if entry.get("productionReadiness") != "blocked_by_dependency":
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback must set "
                    "productionReadiness=blocked_by_dependency"
                )
            compact_binding = binding.replace(" ", "")
            technical_tokens = ("notimplementederror", "unsupportedoperationexception", "blockedrepository")
            if any(token in compact_binding for token in technical_tokens):
                errors.append(
                    f"implemented entry {acceptance_id} source_derived_fallback uses a technical unavailable binding"
                )
            continue
        blocking_decisions = [
            decision for decision in fallback_decisions.values()
            if acceptance_id in decision.get("migrationFallback", {}).get("acceptanceIds", [])
        ]
        if blocking_decisions:
            errors.append(
                f"implemented entry {acceptance_id} must cite source_derived_fallback for blocked dependency "
                f"{blocking_decisions[0].get('id')}"
            )
        found = sorted(token for token in PRODUCTION_PLACEHOLDERS if token in kind or token in binding)
        if found:
            errors.append(
                f"implemented entry {acceptance_id} uses non-production {found[0]} wiring: "
                f"{wiring.get('binding', '')}"
            )
        if kind != "production":
            errors.append(f"implemented entry {acceptance_id} productionWiring.implementationKind must be production")
    if contract is not None:
        for acceptance_id in sorted(contract_acceptance_ids - seen):
            errors.append(f"missing ledger acceptanceId: {acceptance_id}")
        for behavior_id, (
            mapping_status,
            covered_acceptance_ids,
            behavior_acceptance_ids,
        ) in behavior_mapping_states.items():
            owner_slices = {
                contract_slice_by_acceptance[acceptance_id]
                for acceptance_id in behavior_acceptance_ids
                if acceptance_id in contract_slice_by_acceptance
            }
            if len(owner_slices) <= 1:
                continue
            contributing_acceptance_ids = {
                acceptance_id
                for acceptance_id in behavior_acceptance_ids
                if entry_status_by_id.get(acceptance_id)
                in {"implemented", "partial"}
            }
            if (
                contributing_acceptance_ids
                and contributing_acceptance_ids != behavior_acceptance_ids
            ):
                if mapping_status != "partial":
                    errors.append(
                        f"behavior mapping {behavior_id} spans multiple slices and "
                        "must be partial while only some acceptance contributions exist"
                    )
                if covered_acceptance_ids != contributing_acceptance_ids:
                    errors.append(
                        f"behavior mapping {behavior_id}.coveredAcceptanceIds must "
                        "exactly match implemented/partial slice contributions"
                    )
            elif not contributing_acceptance_ids and mapping_status not in {
                "not_started",
                "blocked",
            }:
                errors.append(
                    f"behavior mapping {behavior_id} has no implemented slice "
                    "contribution and cannot be partial or implemented"
                )
            elif contributing_acceptance_ids == behavior_acceptance_ids:
                all_entries_implemented = all(
                    entry_status_by_id.get(acceptance_id) == "implemented"
                    for acceptance_id in behavior_acceptance_ids
                )
                expected_mapping_status = (
                    "implemented" if all_entries_implemented else "partial"
                )
                if mapping_status != expected_mapping_status:
                    errors.append(
                        f"behavior mapping {behavior_id} must be "
                        f"{expected_mapping_status} for its current slice contributions"
                    )
    return errors


def _validate_result(
    document: dict[str, Any],
    contract: dict[str, Any] | None = None,
    ledger: dict[str, Any] | None = None,
    artifact_root: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    _require_keys(
        document,
        (
            "schemaVersion", "contractSchemaVersion", "ledgerSchemaVersion",
            "contractRef", "ledgerRef", "finalStatus", "dimensionResults",
            "codeAudits", "behaviorAudits", "acceptedDifferences", "layoutResults",
            "platformCapabilityResults", "checks", "acceptanceResults",
        ),
        "result",
        errors,
    )
    if document.get("schemaVersion") != "3.0":
        errors.append("result.schemaVersion must be 3.0")
    if document.get("contractSchemaVersion") != "3.0":
        errors.append("result.contractSchemaVersion must be 3.0")
    if document.get("ledgerSchemaVersion") != "3.1":
        errors.append("result.ledgerSchemaVersion must be 3.1")
    if isinstance(contract, dict) and (
        document.get("contractSchemaVersion") != contract.get("schemaVersion")
    ):
        errors.append("result.contractSchemaVersion must match the contract")
    if isinstance(ledger, dict) and (
        document.get("ledgerSchemaVersion") != ledger.get("schemaVersion")
    ):
        errors.append("result.ledgerSchemaVersion must match the ledger")
    if document.get("finalStatus") not in RESULT_STATUSES:
        errors.append(
            f"result.finalStatus must be one of: {', '.join(sorted(RESULT_STATUSES))}"
        )
    checks = document.get("checks")
    results = document.get("acceptanceResults")
    if not isinstance(checks, list):
        errors.append("result.checks must be an array")
        checks = []
    if not isinstance(results, list):
        errors.append("result.acceptanceResults must be an array")
        results = []
    check_by_id: dict[str, dict[str, Any]] = {}
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            errors.append(f"checks[{index}] must be an object")
            continue
        _require_keys(
            check,
            (
                "id", "acceptanceIds", "acceptanceCheckIds", "kind", "command", "cwd", "target",
                "executionPhase", "executed", "exitCode", "logPath", "logSha256",
            ),
            f"checks[{index}]",
            errors,
        )
        check_id = check.get("id")
        if not isinstance(check_id, str) or not check_id:
            errors.append(f"checks[{index}].id must be non-empty")
        elif check_id in check_by_id:
            errors.append(f"duplicate result check id: {check_id}")
        else:
            check_by_id[check_id] = check
        for field in ("acceptanceIds", "acceptanceCheckIds", "behaviorContractIds"):
            if field in check:
                _validate_string_list(
                    check.get(field),
                    f"checks[{index}].{field}",
                    errors,
                )
        if check.get("kind") not in ACCEPTANCE_CHECK_KINDS:
            errors.append(f"checks[{index}].kind is invalid")
        if check.get("executionPhase") not in EXECUTION_PHASES:
            errors.append(f"checks[{index}].executionPhase is invalid")
        if (
            check.get("executionPhase") == "compile"
            and check.get("kind") != "build"
        ):
            errors.append(
                f"checks[{index}] compile evidence must use kind build"
            )
        for field in ("command", "cwd", "target", "logPath"):
            if not isinstance(check.get(field), str) or not check.get(field):
                errors.append(f"checks[{index}].{field} must be non-empty")
        log_sha256 = check.get("logSha256")
        if (
            not isinstance(log_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", log_sha256) is None
        ):
            errors.append(
                f"checks[{index}].logSha256 must be a lowercase SHA-256 digest"
            )
        if artifact_root is not None and isinstance(check.get("logPath"), str):
            try:
                log_path = _resolve_artifact_path(
                    artifact_root,
                    check["logPath"],
                )
            except (OSError, ValueError):
                errors.append(
                    f"checks[{index}].logPath escapes artifact root: "
                    f"{check.get('logPath')}"
                )
            else:
                if not log_path.is_file():
                    errors.append(
                        f"checks[{index}].logPath does not exist: "
                        f"{check.get('logPath')}"
                    )
                elif isinstance(log_sha256, str):
                    actual_sha256 = hashlib.sha256(log_path.read_bytes()).hexdigest()
                    if actual_sha256 != log_sha256:
                        errors.append(
                            f"checks[{index}].logSha256 does not match "
                            f"{check.get('logPath')}"
                        )
        if not isinstance(check.get("executed"), bool):
            errors.append(f"checks[{index}].executed must be boolean")
        exit_code = check.get("exitCode")
        if check.get("executed") is True and not isinstance(exit_code, int):
            errors.append(f"checks[{index}].exitCode must be an integer when executed")

    contract_acceptance_by_id = {
        str(item.get("id")): item
        for item in (contract.get("acceptanceItems", []) if isinstance(contract, dict) else [])
        if isinstance(item, dict) and item.get("id")
    }
    contract_acceptance_ids = set(contract_acceptance_by_id)
    contract_check_specs: dict[str, tuple[str, dict[str, Any]]] = {}
    for acceptance_id, acceptance in contract_acceptance_by_id.items():
        for check_spec in acceptance.get("validation", []):
            if not isinstance(check_spec, dict) or not check_spec.get("id"):
                continue
            check_spec_id = str(check_spec["id"])
            if check_spec_id in contract_check_specs:
                errors.append(
                    f"duplicate contract acceptance check id: {check_spec_id}"
                )
            else:
                contract_check_specs[check_spec_id] = (
                    acceptance_id,
                    check_spec,
                )
    contract_slice_by_acceptance: dict[str, str] = {}
    if isinstance(contract, dict):
        for slice_item in contract.get("slices", []):
            if not isinstance(slice_item, dict) or not slice_item.get("id"):
                continue
            for acceptance_id in slice_item.get("acceptanceIds", []):
                if isinstance(acceptance_id, str) and acceptance_id:
                    contract_slice_by_acceptance[acceptance_id] = str(slice_item["id"])
    for check_id, check in check_by_id.items():
        for acceptance_id in check.get("acceptanceIds", []):
            if contract is not None and acceptance_id not in contract_acceptance_ids:
                errors.append(
                    f"check {check_id} references unknown acceptance item: {acceptance_id}"
                )
        for check_spec_id in check.get("acceptanceCheckIds", []):
            spec_entry = contract_check_specs.get(check_spec_id)
            if contract is not None and spec_entry is None:
                errors.append(
                    f"check {check_id} references unknown acceptance check: "
                    f"{check_spec_id}"
                )
                continue
            if spec_entry is None:
                continue
            owner_acceptance_id, check_spec = spec_entry
            if owner_acceptance_id not in check.get("acceptanceIds", []):
                errors.append(
                    f"check {check_id} acceptance check {check_spec_id} does not "
                    f"belong to acceptance {', '.join(check.get('acceptanceIds', []))}"
                )
            if check.get("kind") != check_spec.get("kind"):
                errors.append(
                    f"check {check_id}.kind must match {check_spec_id}: "
                    f"{check_spec.get('kind')}"
                )
            if check.get("target") not in check_spec.get("requiredTargets", []):
                errors.append(
                    f"check {check_id}.target is not required by {check_spec_id}: "
                    f"{check.get('target')}"
                )
    dimension_results = document.get("dimensionResults")
    if not _non_empty_list(dimension_results):
        errors.append("result.dimensionResults must be a non-empty array")
        dimension_results = []
    seen_dimensions: set[str] = set()
    for index, dimension in enumerate(dimension_results):
        prefix = f"dimensionResults[{index}]"
        if not isinstance(dimension, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            dimension, ("dimension", "required", "status", "evidenceIds"), prefix, errors
        )
        name = dimension.get("dimension")
        if name not in VALIDATION_DIMENSIONS:
            errors.append(f"{prefix}.dimension is invalid")
        elif name in seen_dimensions:
            errors.append(f"duplicate validation dimension: {name}")
        else:
            seen_dimensions.add(name)
        required = dimension.get("required")
        status = dimension.get("status")
        if not isinstance(required, bool):
            errors.append(f"{prefix}.required must be boolean")
        if status not in DIMENSION_STATUSES:
            errors.append(f"{prefix}.status is invalid")
        if required is True and status == "NOT_REQUIRED":
            errors.append(f"{prefix} cannot be NOT_REQUIRED when required")
        evidence_refs = _validate_string_list(
            dimension.get("evidenceIds"), f"{prefix}.evidenceIds", errors
        )
        if status in {"PASS", "FAIL"} and not evidence_refs:
            errors.append(f"{prefix}.evidenceIds must be non-empty for {status}")
        for evidence_id in evidence_refs:
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing check: {evidence_id}")

    compile_dimension = next(
        (
            item for item in dimension_results
            if isinstance(item, dict) and item.get("dimension") == "compile"
        ),
        None,
    )
    if (
        isinstance(contract, dict)
        and isinstance(compile_dimension, dict)
        and compile_dimension.get("status") == "PASS"
    ):
        compile_evidence_ids = {
            item
            for item in compile_dimension.get("evidenceIds", [])
            if isinstance(item, str)
        }
        execution_matrix = contract.get("targetCapabilities", {}).get(
            "executionMatrix", []
        )
        for target_execution in execution_matrix:
            if not isinstance(target_execution, dict):
                continue
            target = target_execution.get("target")
            compile_gate = target_execution.get("compile")
            if not isinstance(target, str) or not isinstance(compile_gate, dict):
                continue
            if (
                compile_gate.get("required") is not True
                or compile_gate.get("availability") != "executable"
            ):
                continue
            expected_command = str(compile_gate.get("command") or "").strip()
            matching_checks = [
                check
                for check_id, check in check_by_id.items()
                if check_id in compile_evidence_ids
                and check.get("kind") == "build"
                and check.get("target") == target
                and check.get("executionPhase") == "compile"
                and str(check.get("command") or "").strip() == expected_command
                and check.get("executed") is True
                and check.get("exitCode") == 0
            ]
            if not matching_checks:
                errors.append(
                    f"missing successful compile evidence for target {target}: "
                    f"{expected_command}"
                )

    render_nodes = _contract_render_nodes(contract)
    node_resource_ids = _contract_ui_resources_by_node(contract)
    code_audits = document.get("codeAudits")
    if not isinstance(code_audits, list):
        errors.append("result.codeAudits must be an array")
        code_audits = []
    audited_node_ids: set[str] = set()
    for index, audit in enumerate(code_audits):
        prefix = f"codeAudits[{index}]"
        if not isinstance(audit, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            audit,
            (
                "nodeId", "status", "targetFile", "targetSymbol",
                "verifiedProperties", "evidenceIds",
            ),
            prefix,
            errors,
        )
        node_id = audit.get("nodeId")
        if not isinstance(node_id, str) or not node_id:
            errors.append(f"{prefix}.nodeId must be non-empty")
            continue
        if node_id in audited_node_ids:
            errors.append(f"duplicate code audit for UI node: {node_id}")
        audited_node_ids.add(node_id)
        source_node = render_nodes.get(node_id)
        if contract is not None and source_node is None:
            errors.append(f"{prefix} references unknown render node: {node_id}")
        if audit.get("status") not in {"PASS", "FAIL", "BLOCKED"}:
            errors.append(f"{prefix}.status is invalid")
        for field in ("targetFile", "targetSymbol"):
            if not isinstance(audit.get(field), str) or not audit.get(field):
                errors.append(f"{prefix}.{field} must be non-empty")
        verified_properties = set(
            _validate_string_list(
                audit.get("verifiedProperties"),
                f"{prefix}.verifiedProperties",
                errors,
            )
        )
        if source_node is not None:
            expected_properties = set(
                source_node.get("layout", {}).get("rawAttrs", {})
            )
            expected_properties.update(
                f"state:{effect_id}"
                for effect_id in source_node.get("stateEffectIds", [])
                if isinstance(effect_id, str)
            )
            expected_properties.update(
                f"event:{event.get('id')}"
                for event in source_node.get("events", [])
                if isinstance(event, dict) and event.get("id")
            )
            expected_properties.update(
                f"binding:{binding.get('id')}"
                for binding in source_node.get("bindings", [])
                if isinstance(binding, dict) and binding.get("id")
            )
            expected_properties.update(
                f"resource:{resource_id}"
                for resource_id in node_resource_ids.get(node_id, set())
            )
            if not expected_properties.issubset(verified_properties):
                errors.append(
                    f"{prefix}.verifiedProperties does not cover contracted "
                    "attrs/state/events/bindings/resources"
                )
        evidence_refs = _validate_string_list(
            audit.get("evidenceIds"),
            f"{prefix}.evidenceIds",
            errors,
            non_empty=True,
        )
        for evidence_id in evidence_refs:
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing check: {evidence_id}")
    if contract is not None:
        for node_id in set(render_nodes) - audited_node_ids:
            errors.append(f"missing code audit for render node: {node_id}")

    behaviors = _contract_behaviors(contract, artifact_root)
    behavior_audits = document.get("behaviorAudits")
    if not isinstance(behavior_audits, list):
        errors.append("result.behaviorAudits must be an array")
        behavior_audits = []
    audited_behavior_ids: set[str] = set()
    for index, audit in enumerate(behavior_audits):
        prefix = f"behaviorAudits[{index}]"
        if not isinstance(audit, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            audit,
            (
                "behaviorId", "status", "targetFiles", "targetSymbols",
                "verifiedTrigger", "verifiedExecution", "verifiedInputNames", "verifiedCallEdgeIds",
                "verifiedDataFlowIds", "verifiedOutcomeIds", "verifiedEffectIds",
                "evidenceIds",
            ),
            prefix,
            errors,
        )
        behavior_id = audit.get("behaviorId")
        if not isinstance(behavior_id, str) or not behavior_id:
            errors.append(f"{prefix}.behaviorId must be non-empty")
            continue
        if behavior_id in audited_behavior_ids:
            errors.append(f"duplicate behavior audit: {behavior_id}")
        audited_behavior_ids.add(behavior_id)
        behavior = behaviors.get(behavior_id)
        if contract is not None and behavior is None:
            errors.append(f"{prefix} references unknown behavior contract: {behavior_id}")
        status = audit.get("status")
        if status not in {"PASS", "FAIL", "BLOCKED"}:
            errors.append(f"{prefix}.status is invalid")
        for field in (
            "targetFiles", "targetSymbols", "verifiedInputNames",
            "verifiedCallEdgeIds", "verifiedDataFlowIds",
            "verifiedOutcomeIds", "verifiedEffectIds",
        ):
            _validate_string_list(
                audit.get(field),
                f"{prefix}.{field}",
                errors,
                non_empty=field in {"targetFiles", "targetSymbols"},
            )
        for field in ("verifiedTrigger", "verifiedExecution"):
            if not isinstance(audit.get(field), bool):
                errors.append(f"{prefix}.{field} must be boolean")
        evidence_ids = _validate_string_list(
            audit.get("evidenceIds"),
            f"{prefix}.evidenceIds",
            errors,
            non_empty=True,
        )
        for evidence_id in evidence_ids:
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing check: {evidence_id}")
        if status == "PASS" and behavior is not None:
            if audit.get("verifiedTrigger") is not True:
                errors.append(f"{prefix}.verifiedTrigger must be true for PASS")
            if audit.get("verifiedExecution") is not True:
                errors.append(f"{prefix}.verifiedExecution must be true for PASS")
            expected_coverage = {
                "verifiedInputNames": {
                    item.get("name")
                    for item in behavior.get("inputs", [])
                    if isinstance(item, dict) and item.get("name")
                },
                "verifiedCallEdgeIds": {
                    item.get("id")
                    for item in behavior.get("callEdges", [])
                    if isinstance(item, dict) and item.get("id")
                },
                "verifiedDataFlowIds": {
                    item.get("id")
                    for item in behavior.get("dataFlows", [])
                    if isinstance(item, dict) and item.get("id")
                },
                "verifiedOutcomeIds": {
                    item.get("id")
                    for item in behavior.get("outcomes", [])
                    if isinstance(item, dict) and item.get("id")
                },
                "verifiedEffectIds": {
                    effect.get("id")
                    for outcome in behavior.get("outcomes", [])
                    if isinstance(outcome, dict)
                    for effect in outcome.get("effects", [])
                    if isinstance(effect, dict) and effect.get("id")
                },
            }
            for field, expected_ids in expected_coverage.items():
                actual_ids = {
                    item
                    for item in audit.get(field, [])
                    if isinstance(item, str) and item
                }
                if actual_ids != expected_ids:
                    errors.append(
                        f"{prefix}.{field} must exactly cover contract logic"
                    )
            behavior_acceptance_ids = {
                acceptance_id
                for acceptance_id in behavior.get("acceptanceIds", [])
                if isinstance(acceptance_id, str) and acceptance_id
            }
            behavior_check_kinds = {
                kind
                for item in (
                    contract.get("acceptanceItems", [])
                    if isinstance(contract, dict)
                    else []
                )
                if isinstance(item, dict)
                and item.get("id") in behavior_acceptance_ids
                for kind in _acceptance_validation_kinds(item)
                if kind in BEHAVIOR_EVIDENCE_CHECK_KINDS
            }
            passing_behavior_checks = [
                check
                for evidence_id in evidence_ids
                if isinstance((check := check_by_id.get(evidence_id)), dict)
                and check.get("kind") in BEHAVIOR_EVIDENCE_CHECK_KINDS
                and check.get("kind") in behavior_check_kinds
                and check.get("executed") is True
                and check.get("exitCode") == 0
                and isinstance(check.get("behaviorContractIds"), list)
                and behavior_id in check.get("behaviorContractIds", [])
                and isinstance(check.get("acceptanceIds"), list)
                and bool(behavior_acceptance_ids & {
                    item
                    for item in check.get("acceptanceIds", [])
                    if isinstance(item, str) and item
                })
            ]
            if not passing_behavior_checks:
                errors.append(
                    f"{prefix} PASS requires executed behavior evidence matching "
                    "the behavior contract and its acceptance check type"
                )
    if contract is not None:
        for behavior_id in set(behaviors) - audited_behavior_ids:
            errors.append(f"missing behavior audit for contract: {behavior_id}")

    layout_contracts = _critical_layout_contracts(contract)
    layout_results = document.get("layoutResults")
    if not isinstance(layout_results, list):
        errors.append("result.layoutResults must be an array")
        layout_results = []
    seen_layout_results: set[str] = set()
    for index, layout_result in enumerate(layout_results):
        prefix = f"layoutResults[{index}]"
        if not isinstance(layout_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(layout_result, ("layoutContractId", "status", "evidenceIds"), prefix, errors)
        layout_id = layout_result.get("layoutContractId")
        if not isinstance(layout_id, str) or not layout_id:
            errors.append(f"{prefix}.layoutContractId must be non-empty")
            continue
        if layout_id in seen_layout_results:
            errors.append(f"duplicate layout result: {layout_id}")
        seen_layout_results.add(layout_id)
        if contract is not None and layout_id not in layout_contracts:
            errors.append(f"layout result references unknown critical layout contract: {layout_id}")
        if layout_result.get("status") not in LAYOUT_RESULT_STATUSES:
            errors.append(f"layout result {layout_id} has invalid status")
        evidence_ids = layout_result.get("evidenceIds")
        if not _non_empty_list(evidence_ids):
            errors.append(f"layout result {layout_id}.evidenceIds must be non-empty")
            continue
        for evidence_id in evidence_ids:
            check = check_by_id.get(evidence_id)
            if check is None:
                errors.append(f"layout result {layout_id} references missing evidence: {evidence_id}")
                continue
            if layout_id not in check.get("layoutContractIds", []):
                errors.append(f"layout evidence {evidence_id} does not cover layout contract {layout_id}")
    if contract is not None:
        for layout_id in set(layout_contracts) - seen_layout_results:
            errors.append(f"missing layout result for critical layout contract: {layout_id}")

    platform_decisions = _platform_capability_decisions(contract)
    platform_results = document.get("platformCapabilityResults")
    if not isinstance(platform_results, list):
        errors.append("result.platformCapabilityResults must be an array")
        platform_results = []
    seen_platform_results: set[str] = set()
    platform_result_by_id: dict[str, dict[str, Any]] = {}
    for index, platform_result in enumerate(platform_results):
        prefix = f"platformCapabilityResults[{index}]"
        if not isinstance(platform_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            platform_result,
            ("capabilityDecisionId", "status", "runtimeVerified", "evidenceIds"),
            prefix,
            errors,
        )
        decision_id = platform_result.get("capabilityDecisionId")
        if not isinstance(decision_id, str) or not decision_id:
            errors.append(f"{prefix}.capabilityDecisionId must be non-empty")
            continue
        if decision_id in seen_platform_results:
            errors.append(f"duplicate platform capability result: {decision_id}")
        seen_platform_results.add(decision_id)
        platform_result_by_id[decision_id] = platform_result
        decision = platform_decisions.get(decision_id)
        if contract is not None and decision is None:
            errors.append(f"{prefix} references unknown capability decision: {decision_id}")
        if platform_result.get("status") not in PLATFORM_RESULT_STATUSES:
            errors.append(f"{prefix}.status is invalid")
        if not isinstance(platform_result.get("runtimeVerified"), bool):
            errors.append(f"{prefix}.runtimeVerified must be boolean")
        evidence_ids = platform_result.get("evidenceIds")
        if not _non_empty_list(evidence_ids):
            errors.append(f"{prefix}.evidenceIds must be non-empty")
            continue
        for evidence_id in evidence_ids:
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")
    if contract is not None:
        for decision_id, decision in platform_decisions.items():
            if decision.get("selectedRoute") == "out_of_scope":
                continue
            if decision_id not in seen_platform_results:
                errors.append(
                    f"missing platform capability result for decision: {decision_id}"
                )
    accepted_differences = document.get("acceptedDifferences")
    if not isinstance(accepted_differences, list):
        errors.append("result.acceptedDifferences must be an array")
        accepted_differences = []
    difference_by_decision: dict[str, dict[str, Any]] = {}
    fixture_decisions = _accepted_fixture_decisions(contract)
    for index, difference in enumerate(accepted_differences):
        prefix = f"acceptedDifferences[{index}]"
        if not isinstance(difference, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            difference,
            (
                "dependencyDecisionId", "kind", "missingCapabilities", "userImpact",
                "notEvaluatedChecks", "evidenceIds",
            ),
            prefix,
            errors,
        )
        decision_id = difference.get("dependencyDecisionId")
        difference_by_decision[str(decision_id)] = difference
        if difference.get("kind") != "accepted_fixture":
            errors.append(f"{prefix}.kind must be accepted_fixture")
        decision = fixture_decisions.get(decision_id)
        if not decision:
            errors.append(f"{prefix} references unauthorized fixture decision: {decision_id}")
        else:
            if set(difference.get("missingCapabilities", [])) != set(decision.get("missingCapabilities", [])):
                errors.append(f"{prefix}.missingCapabilities must match the contract decision")
            if difference.get("userImpact") != decision.get("userImpact"):
                errors.append(f"{prefix}.userImpact must match the contract decision")
        for field in ("missingCapabilities", "notEvaluatedChecks", "evidenceIds"):
            if not _non_empty_list(difference.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        if not difference.get("userImpact"):
            errors.append(f"{prefix}.userImpact is required")
        for evidence_id in difference.get("evidenceIds", []):
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")
        not_evaluated = set(difference.get("notEvaluatedChecks", []))
        for check in checks:
            if not isinstance(check, dict) or check.get("kind") not in not_evaluated:
                continue
            if check.get("executed") is True and check.get("exitCode") == 0:
                errors.append(
                    f"{prefix}.notEvaluatedChecks includes {check.get('kind')} but result claims a passing check"
                )

    if isinstance(ledger, dict):
        used_fixture_decisions = {
            entry.get("productionWiring", {}).get("dependencyDecisionId")
            for entry in ledger.get("entries", [])
            if isinstance(entry, dict)
            and isinstance(entry.get("productionWiring"), dict)
            and entry["productionWiring"].get("implementationKind") == "accepted_fixture"
        }
        for decision_id in used_fixture_decisions:
            if decision_id not in difference_by_decision:
                errors.append(f"accepted fixture decision {decision_id} is missing an accepted difference")

    migration_fallbacks = document.get("migrationFallbacks", [])
    if not isinstance(migration_fallbacks, list):
        errors.append("result.migrationFallbacks must be an array")
        migration_fallbacks = []
    fallback_by_decision: dict[str, dict[str, Any]] = {}
    fallback_decisions = _migration_fallback_decisions(contract)
    for index, fallback_result in enumerate(migration_fallbacks):
        prefix = f"migrationFallbacks[{index}]"
        if not isinstance(fallback_result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            fallback_result,
            (
                "dependencyDecisionId", "kind", "missingCapabilities", "userImpact",
                "notEvaluatedChecks", "evidenceIds", "replacementRequired",
            ),
            prefix,
            errors,
        )
        decision_id = fallback_result.get("dependencyDecisionId")
        fallback_by_decision[str(decision_id)] = fallback_result
        decision = fallback_decisions.get(decision_id)
        contract_fallback = decision.get("migrationFallback", {}) if decision else {}
        if fallback_result.get("kind") != "source_derived_fallback":
            errors.append(f"{prefix}.kind must be source_derived_fallback")
        if not decision:
            errors.append(f"{prefix} references unauthorized migration fallback decision: {decision_id}")
        else:
            if set(fallback_result.get("missingCapabilities", [])) != set(contract_fallback.get("missingCapabilities", [])):
                errors.append(f"{prefix}.missingCapabilities must match the contract migrationFallback")
            if fallback_result.get("userImpact") != contract_fallback.get("userImpact"):
                errors.append(f"{prefix}.userImpact must match the contract migrationFallback")
        if fallback_result.get("replacementRequired") is not True:
            errors.append(f"{prefix}.replacementRequired must be true")
        for field in ("missingCapabilities", "notEvaluatedChecks", "evidenceIds"):
            if not _non_empty_list(fallback_result.get(field)):
                errors.append(f"{prefix}.{field} must be non-empty")
        for evidence_id in fallback_result.get("evidenceIds", []):
            if evidence_id not in check_by_id:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")

    used_migration_fallbacks: set[str] = set()
    if isinstance(ledger, dict):
        used_migration_fallbacks = {
            entry.get("productionWiring", {}).get("dependencyDecisionId")
            for entry in ledger.get("entries", [])
            if isinstance(entry, dict)
            and isinstance(entry.get("productionWiring"), dict)
            and entry["productionWiring"].get("implementationKind") == "source_derived_fallback"
        }
        for decision_id in used_migration_fallbacks:
            if decision_id not in fallback_by_decision:
                errors.append(f"migration fallback decision {decision_id} is missing migrationFallbacks evidence")
    if used_migration_fallbacks and document.get("finalStatus") == "PASS":
        errors.append("final PASS is forbidden while a source-derived migration fallback requires replacement")

    seen_acceptance_results: set[str] = set()
    for index, result in enumerate(results):
        prefix = f"acceptanceResults[{index}]"
        if not isinstance(result, dict):
            errors.append(f"{prefix} must be an object")
            continue
        _require_keys(
            result,
            ("acceptanceId", "status", "evidenceIds", "ownerSlice"),
            prefix,
            errors,
        )
        acceptance_id = result.get("acceptanceId")
        if not isinstance(acceptance_id, str) or not acceptance_id:
            errors.append(f"{prefix}.acceptanceId must be non-empty")
            continue
        if acceptance_id in seen_acceptance_results:
            errors.append(f"duplicate acceptance result: {acceptance_id}")
        seen_acceptance_results.add(acceptance_id)
        if contract is not None and acceptance_id not in contract_acceptance_ids:
            errors.append(f"unknown acceptance result: {acceptance_id}")
        expected_slice = contract_slice_by_acceptance.get(acceptance_id)
        if expected_slice and result.get("ownerSlice") != expected_slice:
            errors.append(
                f"{prefix}.ownerSlice must be {expected_slice} for {acceptance_id}"
            )
        if result.get("status") not in {"PASS", "FAIL", "BLOCKED"}:
            errors.append(f"{prefix}.status is invalid")
        evidence_ids = _validate_string_list(
            result.get("evidenceIds"),
            f"{prefix}.evidenceIds",
            errors,
        )
        for evidence_id in evidence_ids:
            check = check_by_id.get(evidence_id)
            if check is None:
                errors.append(f"{prefix} references missing evidence: {evidence_id}")
            elif acceptance_id not in check.get("acceptanceIds", []):
                errors.append(
                    f"{prefix} evidence {evidence_id} does not cover {acceptance_id}"
                )
        if result.get("status") == "PASS":
            acceptance = contract_acceptance_by_id.get(acceptance_id)
            if isinstance(acceptance, dict):
                for check_spec in acceptance.get("validation", []):
                    if not isinstance(check_spec, dict) or not check_spec.get("id"):
                        continue
                    check_spec_id = str(check_spec["id"])
                    for target in check_spec.get("requiredTargets", []):
                        if not isinstance(target, str) or not target:
                            continue
                        has_matching_evidence = any(
                            isinstance((check := check_by_id.get(evidence_id)), dict)
                            and check_spec_id
                            in check.get("acceptanceCheckIds", [])
                            and check.get("kind") == check_spec.get("kind")
                            and check.get("target") == target
                            and check.get("executed") is True
                            and check.get("exitCode") == 0
                            for evidence_id in evidence_ids
                        )
                        if not has_matching_evidence:
                            errors.append(
                                f"PASS acceptance {acceptance_id} is missing "
                                f"{check_spec_id} evidence for target {target}"
                            )
    if contract is not None:
        for acceptance_id in sorted(
            contract_acceptance_ids - seen_acceptance_results
        ):
            errors.append(f"missing acceptance result: {acceptance_id}")

    if document.get("finalStatus") == "PASS":
        if not checks:
            errors.append("PASS requires executed validation checks")
        if not results:
            errors.append("PASS requires acceptance results")
        for dimension in dimension_results:
            if not isinstance(dimension, dict) or dimension.get("required") is not True:
                continue
            if dimension.get("status") != "PASS":
                errors.append(
                    f"final PASS requires PASS dimension: {dimension.get('dimension')}"
                )
        for audit in code_audits:
            if isinstance(audit, dict) and audit.get("status") != "PASS":
                errors.append(
                    f"final PASS requires PASS code audit for {audit.get('nodeId')}"
                )
        for audit in behavior_audits:
            if isinstance(audit, dict) and audit.get("status") != "PASS":
                errors.append(
                    "final PASS requires PASS behavior audit for "
                    f"{audit.get('behaviorId')}"
                )
        required_logic_dimensions: set[str] = set()
        if behaviors:
            required_logic_dimensions.add("behavior")
        if any(behavior.get("dataFlows") for behavior in behaviors.values()):
            required_logic_dimensions.add("data")
        if any(
            behavior.get("kind") == "navigation"
            for behavior in behaviors.values()
        ) or (
            isinstance(contract, dict)
            and isinstance(contract.get("uiContract"), dict)
            and contract["uiContract"].get("navigation")
        ):
            required_logic_dimensions.add("navigation")
        for required_dimension in sorted(required_logic_dimensions):
            dimension_result = next(
                (
                    dimension
                    for dimension in dimension_results
                    if isinstance(dimension, dict)
                    and dimension.get("dimension") == required_dimension
                ),
                None,
            )
            if (
                dimension_result is None
                or dimension_result.get("required") is not True
                or dimension_result.get("status") != "PASS"
            ):
                errors.append(
                    f"final PASS requires the {required_dimension} dimension "
                    "to be required and PASS"
                )
        for check in checks:
            if not isinstance(check, dict):
                errors.append("PASS contains a malformed check")
                continue
            if check.get("executed") is not True:
                errors.append(f"PASS check {check.get('id')} must be executed")
            if check.get("exitCode") != 0:
                errors.append(f"PASS check {check.get('id')} must have exitCode 0")
            if not check.get("logPath"):
                errors.append(f"PASS check {check.get('id')} must record logPath")
        for result in results:
            if not isinstance(result, dict):
                errors.append("PASS contains a malformed acceptance result")
                continue
            if result.get("status") != "PASS":
                errors.append(f"final PASS contains non-PASS acceptance item: {result.get('acceptanceId')}")
            evidence_ids = result.get("evidenceIds")
            if not _non_empty_list(evidence_ids):
                errors.append(f"PASS acceptance item {result.get('acceptanceId')} has no evidenceIds")
                continue
            for evidence_id in evidence_ids:
                if evidence_id not in check_by_id:
                    errors.append(
                        f"PASS acceptance item {result.get('acceptanceId')} references missing evidence: {evidence_id}"
                    )
        layout_result_by_id = {
            item.get("layoutContractId"): item
            for item in layout_results
            if isinstance(item, dict) and item.get("layoutContractId")
        }
        for layout_id, layout_contract in layout_contracts.items():
            layout_result = layout_result_by_id.get(layout_id)
            if not isinstance(layout_result, dict) or layout_result.get("status") != "PASS":
                errors.append(f"final PASS requires PASS layout result for {layout_id}")
                continue
            passing_layout_checks = []
            for evidence_id in layout_result.get("evidenceIds", []):
                check = check_by_id.get(evidence_id)
                if not isinstance(check, dict):
                    continue
                if (
                    check.get("kind") in LAYOUT_CHECK_KINDS
                    and check.get("executed") is True
                    and check.get("exitCode") == 0
                    and layout_id in check.get("layoutContractIds", [])
                    and set(check.get("acceptanceIds", [])) & set(layout_contract.get("acceptanceIds", []))
                ):
                    passing_layout_checks.append(check)
            if not passing_layout_checks:
                errors.append(
                    f"final PASS layout contract {layout_id} requires executed ui-structure or ui-runtime evidence"
                )
        if isinstance(ledger, dict):
            ledger_layout_by_id = {
                item.get("layoutContractId"): item
                for item in ledger.get("layoutMappings", [])
                if isinstance(item, dict) and item.get("layoutContractId")
            }
            for layout_id in layout_contracts:
                mapping = ledger_layout_by_id.get(layout_id)
                if not isinstance(mapping, dict) or mapping.get("status") != "implemented":
                    errors.append(f"final PASS requires implemented ledger layout mapping for {layout_id}")
        if isinstance(contract, dict):
            for decision_id, decision in platform_decisions.items():
                if decision.get("selectedRoute") not in PRODUCTION_PLATFORM_ROUTES:
                    continue
                platform_result = platform_result_by_id.get(decision_id)
                if not isinstance(platform_result, dict) or platform_result.get("status") != "PASS":
                    errors.append(
                        f"final PASS requires PASS platform capability result for {decision_id}"
                    )
                    continue
                if (
                    decision.get("runtimeVerificationRequired") is True
                    and platform_result.get("runtimeVerified") is not True
                ):
                    errors.append(
                        f"final PASS requires runtime verification for platform capability {decision_id}"
                    )
                runtime_check_kinds = set(decision.get("runtimeChecks", []))
                if not any(
                    isinstance(check_by_id.get(evidence_id), dict)
                    and check_by_id[evidence_id].get("kind") in runtime_check_kinds
                    and check_by_id[evidence_id].get("executed") is True
                    and check_by_id[evidence_id].get("exitCode") == 0
                    and set(check_by_id[evidence_id].get("acceptanceIds", []))
                    & set(decision.get("acceptanceIds", []))
                    for evidence_id in platform_result.get("evidenceIds", [])
                ):
                    errors.append(
                        f"final PASS platform capability {decision_id} requires an executed "
                        "zero-exit runtime check"
                    )
            fullscreen_acceptance_ids = {
                item.get("id")
                for item in contract.get("acceptanceItems", [])
                if isinstance(item, dict)
                and "window-fullscreen-transition"
                in _acceptance_validation_kinds(item)
            }
            for acceptance_id in fullscreen_acceptance_ids:
                if not any(
                    isinstance(check, dict)
                    and check.get("kind") == "window-fullscreen-transition"
                    and acceptance_id in check.get("acceptanceIds", [])
                    and check.get("executed") is True
                    and check.get("exitCode") == 0
                    for check in checks
                ):
                    errors.append(
                        f"PASS acceptance item {acceptance_id} requires an executed "
                        "window-fullscreen-transition check"
                    )
    return errors


def validate_artifact(
    kind: str,
    document: Any,
    *,
    contract: dict[str, Any] | None = None,
    ledger: dict[str, Any] | None = None,
    artifact_root: Path | None = None,
    source_root: Path | None = None,
    target_root: Path | None = None,
) -> list[str]:
    if kind not in KINDS:
        return [f"unknown artifact kind: {kind}"]
    errors: list[str] = []
    obj = _require_object(document, kind, errors)
    if errors:
        return errors
    if kind == "contract":
        return _validate_contract(obj, artifact_root, source_root)
    if kind == "ledger":
        errors = _validate_ledger(obj, contract, artifact_root)
        if target_root is not None:
            _validate_target_ui_resources(
                obj,
                contract,
                target_root,
                errors,
            )
        return errors
    errors = _validate_result(obj, contract, ledger, artifact_root)
    if target_root is not None and isinstance(ledger, dict):
        _validate_target_ui_resources(
            ledger,
            contract,
            target_root,
            errors,
        )
    return errors


def _read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", required=True, choices=sorted(KINDS))
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--target-root", type=Path)
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.artifact.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read {args.artifact}: {exc}")
        return 2
    contract = None
    ledger = None
    if args.kind in {"ledger", "result"}:
        contract = _read_optional_json(args.artifact.parent / "migration_contract.json")
    if args.kind == "result":
        ledger = _read_optional_json(args.artifact.parent / "implementation_ledger.json")
    target_root = args.target_root
    if (
        target_root is None
        and args.artifact.parent.name == "kmp-migration"
        and args.artifact.parent.parent.name == ".a2c"
    ):
        target_root = args.artifact.parent.parent.parent
    errors = validate_artifact(
        args.kind,
        document,
        contract=contract,
        ledger=ledger,
        artifact_root=args.artifact.parent,
        source_root=args.source_root,
        target_root=target_root,
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print(f"PASS: {args.kind} artifact is valid: {args.artifact}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
