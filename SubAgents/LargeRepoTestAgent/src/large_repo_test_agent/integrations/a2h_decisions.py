"""Incremental binding decisions and batched retrieval, without LLM orchestration."""

from __future__ import annotations

import copy
from pathlib import Path

from ..evidence import service
from ..evidence.contracts import FEEDBACK, REQUEST, from_case, validate
from ..evidence.coverage import validate_checks
from ..retrieval.engine import Repository
from ..util import AgentError, atomic_json, digest, file_lock, json_text, read_json
from .a2h_contract import ADVANCE, FINISH

PROTOCOL = "incremental_decisions_v2"


def conditional(state):
    return state.get("binding_protocol") == PROTOCOL


def validate_part(requirement, part):
    scope = part.get("scope", "source")
    if scope == "environment":
        if (
            not requirement["source_ref"].startswith("/preconditions/")
            or part["status"] != "external_boundary"
            or not part.get("environment")
            or any(not value.strip() for value in part.get("environment", {}).values())
        ):
            raise AgentError(
                "a2h_invalid_environment",
                "Only prerequisite assumptions may have environment scope; record owner, "
                "verification and source_relation without claiming runtime verification",
                requirement_id=requirement["id"],
                part_id=part["part_id"],
            )
    elif part.get("environment"):
        raise AgentError("a2h_invalid_environment", "Source assertions cannot waive source support")


def validate_dependencies(requirements):
    visiting, visited, path = set(), set(), []

    def visit(key):
        if key in visiting:
            cycle = path[path.index(key) :] + [key]
            raise AgentError(
                "a2h_dependency_cycle",
                "Completion dependencies must be acyclic",
                cycle_path=cycle,
            )
        if key in visited:
            return
        visiting.add(key)
        path.append(key)
        for dependency in sorted({d for p in requirements[key]["parts"] for d in p["depends_on"]}):
            visit(dependency)
        path.pop()
        visiting.remove(key)
        visited.add(key)

    for key in requirements:
        visit(key)


def support_signature(requirement):
    # Explanatory prose, citations and anchor formatting do not change the claim itself.
    return digest(
        [
            {
                **{
                    key: part.get(key)
                    for key in ("part_id", "description", "status", "scope", "environment")
                },
                "depends_on": sorted(part.get("depends_on", [])),
            }
            for part in requirement["parts"]
        ]
    )


def support_strengthened(before, after):
    """Filling an unchanged prerequisite does not invalidate its consumers."""
    previous = {part["part_id"]: part for part in before["parts"]}
    current = {part["part_id"]: part for part in after["parts"]}
    if previous.keys() != current.keys():
        return False
    for key, old in previous.items():
        new = current[key]
        if old["status"] != new["status"] and not (
            old["status"] in {"missing_source", "missing_precondition", "needs_recheck"}
            and new["status"] == "supported"
        ):
            return False
        normalized = {**old, "status": new["status"]}
        if support_signature({"parts": [normalized]}) != support_signature({"parts": [new]}):
            return False
    return True


def request_for_case(case):
    request = from_case(case)
    # The binding adapter must account for steps and prerequisites explicitly.
    for requirement in request["requirements"]:
        requirement["required"] = True
    for i, text in enumerate(request["preconditions"]):
        request["requirements"].append(
            {
                "id": f"precondition-{i}",
                "description": text,
                "source_ref": f"/preconditions/{i}",
                "purpose": "entry",
                "required": True,
            }
        )
    validate(REQUEST, request)
    return request


def save_state(root, state):
    atomic_json(root / "decisions.json", {**state, "digest": digest(state)})


def load_state(root):
    state = read_json(root / "decisions.json")
    checksum = state.pop("digest", None)
    if checksum != digest(state):
        raise AgentError("a2h_decisions_changed", "Canonical decisions failed their digest check")
    return state


def bootstrap(config, task_id):
    from .a2h import load_run

    root, manifest = load_run(config, task_id)
    with file_lock(root / "decisions.lock"):
        if (root / "decisions.json").exists():
            state = load_state(root)
            return view(config, root, state)
        request = read_json(root / "request.json")
        if not service.task_path(config, task_id).exists():
            reuse = manifest.get("reuse_export")
            service.create(config, request, task_id, Path(reuse) if reuse else None)
        with service.Task(config, task_id) as task:
            task.assert_policy()
            if digest(task.request) != digest(request):
                raise AgentError("a2h_case_mismatch", "Evidence task belongs to another request")
            snapshot = task.meta["snapshot"]
        delivery = service.next_packet(config, task_id)
        state = {
            "schema": "lrta.a2h-decisions/v1",
            "task_id": task_id,
            "case_id": manifest["case_id"],
            "snapshot": snapshot,
            "revision": 0,
            "evidence_revision": delivery.get("revision", 0),
            "status": "active",
            "binding_protocol": manifest.get("binding_protocol"),
            "completion_policy": manifest.get("completion_policy", {"require_complete": False}),
            "coverage_plan_locked": False,
            "dependency_corrections": [],
            "requirements": [
                {**item, "parts": [], "anchor": None, "candidate_evidence_ids": []}
                for item in request["requirements"]
            ],
            "pending_explorations": [],
            "delivery": delivery,
        }
        register_candidates(config, state)
        save_state(root, state)
        return view(config, root, state)


def checks_for(parts, evidence):
    checks = []
    for part in parts:
        materialized = []
        for citation in part["citations"]:
            source = evidence.get(citation["evidence_id"])
            if source is None:
                raise AgentError("unknown_evidence", "Citations must belong to this evidence task")
            start, end = citation["start_line"], citation["end_line"]
            if not source["start_line"] <= start <= end <= source["end_line"]:
                raise AgentError("invalid_source_check", "Citation is outside its saved window")
            lines = source["text"].splitlines()
            quote = "\n".join(lines[start - source["start_line"] : end - source["start_line"] + 1])
            materialized.append({**citation, "quote": quote})
        validate_checks(
            materialized,
            evidence,
            [check["evidence_id"] for check in materialized],
            required=part["status"] == "supported",
        )
        checks.extend(materialized)
    return list({json_text(check): check for check in checks}.values())


def supported(requirement, requirements=None, seen=frozenset(), *, assumptions=False):
    cache = {}

    def resolve(item, active):
        key = item["id"]
        if key in active or not item["parts"]:
            return False
        if key not in cache:
            cache[key] = all(
                (
                    part["status"] == "supported"
                    or (
                        assumptions
                        and item["source_ref"].startswith("/preconditions/")
                        and part.get("scope") == "environment"
                        and part["status"] == "external_boundary"
                        and part.get("environment")
                    )
                )
                and (
                    requirements is None
                    or all(resolve(requirements[dep], active | {key}) for dep in part["depends_on"])
                )
                for part in item["parts"]
            )
        return cache[key]

    return resolve(requirement, seen)


def apply_updates(state, updates, evidence):
    from .a2h import validate_anchor

    requirements = {item["id"]: item for item in state["requirements"]}
    seen, touched, changed = set(), set(), set()
    for update in updates:
        key = update["requirement_id"]
        if key not in requirements or key in seen:
            raise AgentError("unknown_requirement", "Update each existing requirement once")
        seen.add(key)
        current = requirements[key]
        previous_requirement = copy.deepcopy(current)
        before = support_signature(current) if conditional(state) else digest(current)
        parts = {part["part_id"]: part for part in current["parts"]}
        ids = [part["part_id"] for part in update["parts"]]
        if len(set(ids)) != len(ids):
            raise AgentError("a2h_part_conflict", "Part IDs must be unique within a requirement")
        for part in update["parts"]:
            part_id = part["part_id"]
            previous_dependencies = parts.get(part_id, {}).get("depends_on", [])
            if part_id in parts and parts[part_id]["description"] != part["description"]:
                raise AgentError("a2h_part_changed", "Existing assertions cannot be rewritten")
            dependencies = part.get("depends_on", previous_dependencies)
            previous = parts.get(part_id)
            scope = part.get("scope", previous.get("scope", "source") if previous else "source")
            if (
                previous
                and state.get("coverage_plan_locked")
                and scope != previous.get("scope", "source")
            ):
                raise AgentError(
                    "a2h_scope_changed", "Classify assumptions before locking the coverage plan"
                )
            if not set(previous_dependencies) <= set(dependencies) and not (
                conditional(state) and part.get("dependency_correction_reason", "").strip()
            ):
                raise AgentError(
                    "a2h_dependency_changed", "Existing dependencies cannot be dropped"
                )
            if not set(dependencies) <= requirements.keys() or key in dependencies:
                raise AgentError("unknown_requirement", "Dependencies must name other requirements")
            if previous and dependencies != previous_dependencies:
                state.setdefault("dependency_corrections", []).append(
                    {
                        "revision": state["revision"] + 1,
                        "requirement_id": key,
                        "part_id": part_id,
                        "before": previous_dependencies,
                        "after": dependencies,
                        "reason": part.get("dependency_correction_reason", "Added dependencies"),
                    }
                )
            base = dict(previous or {})
            if scope == "source" and previous and previous.get("scope") == "environment":
                base.pop("environment", None)
            merged = {**base, **part, "depends_on": dependencies}
            if conditional(state):
                merged["scope"] = scope
                validate_part(current, merged)
                if (
                    state.get("coverage_plan_locked")
                    and scope == "environment"
                    and (
                        previous is None or merged.get("environment") != previous.get("environment")
                    )
                ):
                    raise AgentError(
                        "a2h_scope_changed",
                        "Environment assumptions are fixed by the coverage plan",
                    )
            checks_for([merged], evidence)
            parts[part_id] = merged
            touched.add((key, part_id))
        current["parts"] = list(parts.values())
        if "anchor" in update:
            if not current["source_ref"].startswith("/test_points/"):
                raise AgentError("a2h_invalid_anchor", "Only original test points have anchors")
            current["anchor"] = update["anchor"]
        if current["anchor"]:
            validate_anchor(current["anchor"], checks_for(current["parts"], evidence), evidence)
        after = support_signature(current) if conditional(state) else digest(current)
        if after != before and not (
            conditional(state) and support_strengthened(previous_requirement, current)
        ):
            changed.add(key)
    if conditional(state):
        validate_dependencies(requirements)
    # v1 retains global prerequisite invalidation; v2 follows explicit dependencies.
    shared = {
        key
        for key in changed
        if not conditional(state) and requirements[key]["source_ref"].startswith("/preconditions/")
    }
    invalidated = []
    while changed:
        propagated = set()
        for requirement in state["requirements"]:
            is_point = requirement["source_ref"].startswith("/test_points/")
            for part in requirement["parts"]:
                key = (requirement["id"], part["part_id"])
                if key in touched or part["status"] != "supported":
                    continue
                affected = changed & set(part["depends_on"])
                if is_point:
                    affected |= shared
                if affected:
                    part.update(
                        status="needs_recheck" if conditional(state) else "missing_source",
                        reason="Recheck changed dependencies: " + ", ".join(sorted(affected)),
                    )
                    if not conditional(state):
                        part["citations"] = []
                        requirement["anchor"] = None
                    invalidated.append({"requirement_id": key[0], "part_id": key[1]})
                    propagated.add(key[0])
        changed, shared = propagated, set()
    return invalidated


def pending_requirements(state):
    return (
        {item["requirement_id"] for item in state["pending_explorations"]}
        | {
            key
            for spec in state.get("deferred_reads", [])
            for key in spec.get("requirement_ids", [])
        }
        | set((state.get("blocked_exploration") or {}).get("gap_ids", []))
    )


def feedback_updates(state, evidence):
    result = []
    requirements = {item["id"]: item for item in state["requirements"]}
    pending = pending_requirements(state)
    for item in state["requirements"]:
        parts = item["parts"]
        checks = checks_for(parts, evidence)
        missing = [part for part in parts if part["status"] != "supported"]
        result.append(
            {
                "requirement_id": item["id"],
                "status": "supported"
                if supported(item, requirements, assumptions=conditional(state))
                and not any(p.get("scope") == "environment" for p in parts)
                and item["id"] not in pending
                else (
                    missing[0]["status"]
                    if missing and missing[0]["status"] != "needs_recheck"
                    else "missing_source"
                ),
                "reason": "Canonical assertion judgments in decisions.json: "
                + str(len(parts))
                + " parts",
                "evidence_ids": list(dict.fromkeys(check["evidence_id"] for check in checks)),
                "checks": checks,
            }
        )
    return result


def binding_document(root, state, evidence):
    case = read_json(root / "case.json")
    requirements = {item["id"]: item for item in state["requirements"]}
    pending = pending_requirements(state)
    ancillary_gaps = [
        item["id"]
        for item in requirements.values()
        if not item["source_ref"].startswith("/test_points/")
        and not supported(item, requirements, assumptions=conditional(state))
    ]
    bindings = []
    for point in case["test_points"]:
        item = requirements[point["id"]]
        parts = [
            {
                "description": part["description"],
                "status": part["status"],
                "reason": part["reason"],
                "checks": checks_for([part], evidence),
                **({"scope": part.get("scope", "source")} if conditional(state) else {}),
            }
            for part in item["parts"]
        ] or [
            {
                "description": point["description"],
                "status": "missing_source",
                "reason": "Not assessed",
                "checks": [],
            }
        ]
        gaps = [
            part["description"] + ": " + part["reason"]
            for part in parts
            if part["status"] != "supported"
        ]
        dependencies = {
            dep
            for part in item["parts"]
            for dep in part["depends_on"]
            if not supported(requirements[dep], requirements, assumptions=conditional(state))
        }
        gaps.extend(
            "Unresolved requirement: " + key for key in sorted(set(ancillary_gaps) | dependencies)
        )
        if pending:
            gaps.append("Pending retrieval: " + ", ".join(sorted(pending)))
        anchor = item["anchor"]
        if anchor is None or anchor["confidence"] != "high":
            gaps.append("Missing high-confidence source anchor")
        status = (
            "complete"
            if not gaps
            else ("partial" if any(part["status"] == "supported" for part in parts) else "blocked")
        )
        bindings.append(
            {
                "test_point_id": point["id"],
                "description": point["description"],
                "status": status,
                "parts": parts,
                "anchor": anchor,
                "unresolved_parts": gaps,
            }
        )
    return {
        "schema": "lrta.a2h-case-bindings/v1",
        "task_id": state["task_id"],
        "case_id": state["case_id"],
        "snapshot": state["snapshot"],
        "bindings": bindings,
    }


def completion(root, state, evidence):
    document = binding_document(root, state, evidence)
    requirements = {item["id"]: item for item in state["requirements"]}
    gaps, assumptions = [], []
    for item in requirements.values():
        if not item["parts"]:
            gaps.append({"requirement_id": item["id"], "kind": "unassessed"})
        for part in item["parts"]:
            if part.get("scope") == "environment":
                assumptions.append(
                    {
                        "requirement_id": item["id"],
                        "part_id": part["part_id"],
                        "description": part["description"],
                        **part["environment"],
                        "runtime_status": "not_verified",
                    }
                )
            elif part["status"] != "supported":
                gaps.append(
                    {
                        "requirement_id": item["id"],
                        "part_id": part["part_id"],
                        "kind": part["status"],
                        "reason": part["reason"],
                    }
                )
            unresolved = [
                key
                for key in part["depends_on"]
                if not supported(requirements[key], requirements, assumptions=conditional(state))
            ]
            if unresolved:
                gaps.append(
                    {
                        "requirement_id": item["id"],
                        "part_id": part["part_id"],
                        "kind": "dependency",
                        "requirement_ids": unresolved,
                    }
                )
        if item["source_ref"].startswith("/test_points/") and (
            item["anchor"] is None or item["anchor"]["confidence"] != "high"
        ):
            gaps.append({"requirement_id": item["id"], "kind": "anchor"})
    if conditional(state) and not state.get("coverage_plan_locked"):
        gaps.append(
            {"kind": "coverage_plan", "reason": "Declare every original requirement and lock_plan"}
        )
    pending = sorted(pending_requirements(state))
    if pending:
        gaps.append({"kind": "retrieval", "requirement_ids": pending})
    counts = {
        key: sum(b["status"] == key for b in document["bindings"])
        for key in ("complete", "partial", "blocked")
    }
    return {
        "ready": not gaps and counts["complete"] == len(document["bindings"]),
        "test_points": len(document["bindings"]),
        **counts,
        "gaps": gaps,
        "binding_scope": "conditional_source_binding"
        if conditional(state)
        else "legacy_source_binding",
        "environment_assumptions": assumptions,
        "environment_verification": "not_run",
    }


def progress_signature(config, root):
    state = load_state(root)
    with service.Task(config, state["task_id"]) as task:
        evidence = sorted(task.evidence())
    return digest(
        {
            "requirements": [support_signature(r) for r in state["requirements"]],
            "anchors": [
                {
                    key: r["anchor"].get(key)
                    for key in ("source_file", "raw_identifier", "confidence", "call_chain")
                }
                if r["anchor"]
                else None
                for r in state["requirements"]
            ],
            "plan": state.get("coverage_plan_locked"),
            "evidence": evidence,
            "pending": sorted(pending_requirements(state)),
        }
    )


def checkpoint(config, root):
    state = load_state(root)
    with service.Task(config, state["task_id"]) as task:
        task.assert_policy()
        evidence = task.evidence()
    readiness = completion(root, state, evidence)
    operations = pending_operations(root)
    if operations:
        readiness["ready"] = False
        readiness["gaps"].append({"kind": "pending_operation", "operations": operations})
    result = {
        "task_id": state["task_id"],
        "revision": state["revision"],
        "status": "ready" if readiness["ready"] else "incomplete",
        **readiness,
    }
    atomic_json(root / "bindings.checkpoint.json", binding_document(root, state, evidence))
    atomic_json(root / "checkpoint.json", result)
    return result


def take_exploration(state):
    """Pack one context round; retain every remaining query/read/seed in the queue."""
    queue = state["pending_explorations"]
    deferred = [spec for spec in state.get("deferred_reads", []) if spec.get("requirement_ids")]
    if not queue and deferred:
        queue.append(
            {
                "requirement_id": deferred[0]["requirement_ids"][0],
                "reason": "Continue deferred source reads",
                "exploration": {"reads": deferred},
            }
        )
    if not queue:
        return None
    merged, selected = {}, []
    graph = queue[0]["exploration"].get("graph", {})
    while queue:
        entry = queue[0]
        exploration = entry["exploration"]
        if exploration.get("graph", {}) != graph:
            break
        used = False
        for key, limit in (("queries", 4), ("reads", 20), ("seeds", 8)):
            values = exploration.get(key, [])
            count = min(len(values), limit - len(merged.get(key, [])))
            if count:
                selected_values = values[:count]
                if key == "reads":
                    selected_values = [
                        {
                            **spec,
                            "requirement_ids": list(
                                dict.fromkeys(
                                    [
                                        *spec.get("requirement_ids", []),
                                        entry["requirement_id"],
                                    ]
                                )
                            ),
                        }
                        for spec in selected_values
                    ]
                merged.setdefault(key, []).extend(selected_values)
                exploration[key] = values[count:]
                used = True
        if used:
            selected.append(entry["requirement_id"])
            merged.setdefault("rejected_candidates", []).extend(
                exploration.get("rejected_candidates", [])
            )
        if any(exploration.get(key) for key in ("queries", "reads", "seeds")):
            break
        queue.pop(0)
    if not selected:
        raise AgentError("empty_exploration", "Specify queries, source reads or graph seeds")
    if graph:
        merged["graph"] = graph
    merged["gap_ids"] = list(dict.fromkeys(selected))
    merged["rejected_candidates"] = list(dict.fromkeys(merged.get("rejected_candidates", [])))
    return merged


def queue_explorations(config, state, explorations):
    if not explorations:
        return
    requirements = {item["id"] for item in state["requirements"]}
    # Validate the whole submission, including work beyond the first context packet.
    with Repository(config, state["snapshot"]) as repo:
        for entry in explorations:
            key, spec = entry["requirement_id"], entry["exploration"]
            if key not in requirements or (spec.get("gap_ids") and spec["gap_ids"] != [key]):
                raise AgentError("unknown_requirement", "Use an existing enclosing requirement ID")
            if not any(spec.get(name) for name in ("queries", "reads", "seeds")):
                raise AgentError(
                    "empty_exploration", "Specify queries, source reads or graph seeds"
                )
            if any(not query["query"].strip() for query in spec.get("queries", [])):
                raise AgentError("invalid_evidence_contract", "Queries cannot be blank")
            for seed in spec.get("seeds", []):
                repo.entity(seed)
            for read in spec.get("reads", []):
                if not set(read.get("requirement_ids", [])) <= requirements:
                    raise AgentError("unknown_requirement", "Source reads must belong to this case")
                repo.read(
                    read["uid"],
                    read.get("start_line"),
                    max_lines=1,
                    max_chars=64,
                    start_column=read.get("start_column"),
                )
            state["pending_explorations"].append(copy.deepcopy(entry))


def register_candidates(config, state):
    delivery = state["delivery"]
    if "context_path" not in delivery:
        with service.Task(config, state["task_id"]) as task:
            state["blocked_exploration"] = task.state.get("pending")
        return
    state["blocked_exploration"] = None
    packet = read_json(Path(delivery["context_path"]))
    ids = [item["evidence_id"] for item in [*packet["reads"], *packet["reused_evidence"]]]
    selected = packet.get("gap_ids") or [item["id"] for item in state["requirements"]]
    navigation = (
        service.task_path(config, state["task_id"])
        / "navigation"
        / (packet["context_id"] + ".json")
    )
    associations = (
        read_json(navigation).get("evidence_requirements", {}) if navigation.exists() else {}
    )
    for item in state["requirements"]:
        if item["id"] in selected:
            candidates = [key for key in ids if item["id"] in (associations.get(key) or selected)]
            item["candidate_evidence_ids"] = list(
                dict.fromkeys([*item["candidate_evidence_ids"], *candidates])
            )
    with service.Task(config, state["task_id"]) as task:
        state["deferred_reads"] = task.state.get("deferred_reads", [])
    state["deferred_requirement_ids"] = selected


def pending_operations(root, exclude_operation=None):
    return [
        {
            "request_id": operation["request"]["request_id"],
            "finish": operation["finish"],
            "request_path": operation["request_path"],
        }
        for path in (root / "operations").glob("*.json")
        for operation in [read_json(path)]
        if not (operation.get("result") or operation.get("rejected"))
        and operation["request"]["request_id"] != exclude_operation
    ]


def view(config, root, state, *, exclude_operation=None):
    with service.Task(config, state["task_id"]) as task:
        task.assert_policy()
        evidence = task.evidence()
        packet = task.context(task.state["context_id"]) if task.state["context_id"] else None
    operations = pending_operations(root, exclude_operation)
    path = root / "views" / f"revision-{state['revision']:04d}.json"
    readiness = completion(root, state, evidence)
    if operations:
        readiness["ready"] = False
        readiness["gaps"].append({"kind": "pending_operation", "operations": operations})
    atomic_json(
        path,
        {
            "schema": "lrta.a2h-case-context/v1",
            "task_id": state["task_id"],
            "case_id": state["case_id"],
            "snapshot": state["snapshot"],
            "revision": state["revision"],
            "context_id": packet["context_id"] if packet else None,
            "status": state["status"],
            "completion_policy": state.get("completion_policy"),
            "coverage_plan_locked": state.get("coverage_plan_locked", False),
            "completion": readiness,
            "requirements": state["requirements"],
            "sources": [
                evidence[key]
                for key in dict.fromkeys(
                    item["evidence_id"] for item in (packet["reads"] if packet else [])
                )
            ],
            "evidence_catalog": str(
                service.task_path(config, state["task_id"]) / "evidence_catalog.json"
            ),
            "graph": packet["graph"] if packet else None,
            "continuations": packet.get("continuations", []) if packet else [],
            "deferred_reads": state.get("deferred_reads", []),
            "pending_explorations": state["pending_explorations"],
            "pending_operations": operations,
            "blocked_exploration": state.get("blocked_exploration"),
            "retrieval_status": state["delivery"].get("status", "active"),
            "candidate_associations_are_not_source_support": True,
        },
    )
    result = {
        "task_id": state["task_id"],
        "case_id": state["case_id"],
        "snapshot": state["snapshot"],
        "revision": state["revision"],
        "status": state["status"],
        "completion": readiness,
        "coverage_plan_locked": state.get("coverage_plan_locked", False),
        "context_path": str(path),
        "decisions_path": str(root / "decisions.json"),
        "pending_explorations": len(state["pending_explorations"]),
        "deferred_reads": len(state.get("deferred_reads", [])),
        "retrieval_status": state["delivery"].get("status", "active"),
        "pending_operations": operations,
    }
    atomic_json(root / "current.json", result)
    return result


def final_delivery(config, task_id):
    """Retrieval budgets must not prevent saving an honest partial final result."""
    with (
        file_lock(service.task_path(config, task_id) / "writer.lock"),
        service.Task(config, task_id) as task,
    ):
        task.assert_policy()
        if task.state["status"] == "blocked" and task.state["context_id"]:
            task.state.update(status="active", active_delivery=None, pending=None)
            task.save()
    return service.next_packet(config, task_id)


def submit(config, task_id, document, *, finish=False):
    from .a2h import load_run, validate_bindings

    validate(FINISH if finish else ADVANCE, document)
    root, _ = load_run(config, task_id)
    with file_lock(root / "decisions.lock"):
        state = load_state(root)
        path = root / "operations" / (document["request_id"] + ".json")
        identity = digest({"finish": finish, "document": document})
        if path.exists():
            operation = read_json(path)
            if operation["identity"] != identity:
                raise AgentError("submission_conflict", "Request ID already has another payload")
            if operation.get("result"):
                return {**operation["result"], "idempotent": True}
            if operation.get("rejected"):
                raise AgentError(
                    operation["rejected"], "Previously rejected request; use a new request ID"
                )
        else:
            if any(
                not (saved.get("result") or saved.get("rejected"))
                for item in (root / "operations").glob("*.json")
                for saved in [read_json(item)]
            ):
                raise AgentError("a2h_pending_operation", "Retry the unfinished request ID first")
            if state["status"] != "active" or document["expected_revision"] != state["revision"]:
                raise AgentError(
                    "a2h_stale_revision", "Reload current.json before submitting a delta"
                )
            with service.Task(config, task_id) as task:
                task.assert_policy()
                if task.state["revision"] != state["evidence_revision"]:
                    raise AgentError(
                        "a2h_evidence_changed", "Use the adapter interfaces for this binding task"
                    )
                evidence = task.evidence()
            proposed = copy.deepcopy(state)
            if finish and conditional(state) and document["updates"]:
                raise AgentError(
                    "a2h_finish_updates",
                    "Submit final changes with advance; finish only validates "
                    "the stable revision so dependency invalidation cannot close the task",
                )
            invalidated = apply_updates(proposed, document["updates"], evidence)
            if document.get("lock_plan"):
                missing = [r["id"] for r in proposed["requirements"] if not r["parts"]]
                if missing:
                    raise AgentError(
                        "a2h_incomplete_plan",
                        "Declare all original requirements before locking",
                        requirement_ids=missing,
                    )
                proposed["coverage_plan_locked"] = True
            queue_explorations(config, proposed, document.get("explorations", []))
            exploration = None if finish else take_exploration(proposed)
            binding = binding_document(root, proposed, evidence) if finish else None
            if finish:
                readiness = completion(root, proposed, evidence)
                partial_allowed = document.get("allow_partial", False) and not state.get(
                    "completion_policy", {}
                ).get("require_complete", False)
                if not readiness["ready"] and not partial_allowed:
                    raise AgentError(
                        "a2h_incomplete_binding",
                        "Original requirements remain incomplete; "
                        "continue the listed gaps. Strict runs cannot finish partially",
                        completion=readiness,
                        invalidated_parts=invalidated,
                    )
            feedback = None
            if finish or exploration:
                delivery = (
                    final_delivery(config, task_id)
                    if finish
                    else service.next_packet(config, task_id)
                )
                if "delivery_id" not in delivery:
                    raise AgentError(
                        "a2h_retrieval_blocked",
                        "Retrieval budget exhausted; retain gaps in a partial finish",
                    )
                updates = feedback_updates(proposed, evidence)
                feedback = {
                    "schema": "lrta.evidence-feedback/v1",
                    "task_id": task_id,
                    "delivery_id": delivery["delivery_id"],
                    "outcome": "expand"
                    if exploration
                    else (
                        "sufficient"
                        if all(item["status"] == "supported" for item in updates)
                        else "partial"
                    ),
                    "updates": updates,
                    "exploration": exploration or {},
                }
                validate(FEEDBACK, feedback)
            proposed["revision"] += 1
            request_path = root / "requests" / (document["request_id"] + ".json")
            atomic_json(request_path, document)
            operation = {
                "identity": identity,
                "request": document,
                "finish": finish,
                "request_path": str(request_path),
                "before_revision": state["revision"],
                "state": proposed,
                "feedback": feedback,
                "binding": binding,
                "invalidated_parts": invalidated,
            }
            atomic_json(path, operation)
        proposed = operation["state"]
        if state["revision"] not in (operation["before_revision"], proposed["revision"]):
            raise AgentError("a2h_stale_revision", "Operation conflicts with newer decisions")
        feedback = operation["feedback"]
        if feedback:
            try:
                service.submit(config, task_id, feedback)
            except AgentError as exc:
                with service.Task(config, task_id) as task:
                    accepted = task.db.execute(
                        "SELECT 1 FROM receipts WHERE id=?", (feedback["delivery_id"],)
                    ).fetchone()
                if not accepted:
                    atomic_json(path, {**operation, "rejected": exc.code})
                raise
            if not finish:
                proposed["delivery"] = service.next_packet(config, task_id)
                register_candidates(config, proposed)
        if finish:
            atomic_json(root / "bindings.draft.json", operation["binding"])
            validate_bindings(config, task_id, operation["binding"])
            service.status(config, task_id, export=True)
            proposed["status"] = "finished"
        with service.Task(config, task_id) as task:
            proposed["evidence_revision"] = task.state["revision"]
        save_state(root, proposed)
        result = view(config, root, proposed, exclude_operation=document["request_id"])
        result["invalidated_parts"] = operation["invalidated_parts"]
        if finish:
            result.update(
                bindings_path=str(root / "bindings.draft.json"),
                native_ledger="controller_after_session_proof",
                semantic_correctness_verified=False,
            )
        atomic_json(path, {**operation, "state": proposed, "result": result})
        return result
