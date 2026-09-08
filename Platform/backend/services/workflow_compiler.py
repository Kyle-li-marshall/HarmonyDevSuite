"""Static validation for the two-node-type workflow contract."""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from utils.safe_path import UnsafeAssetNameError, validate_path_segment

REFERENCE_RE = re.compile(r"\$\{([^{}]+)\}")
IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
INPUT_TYPES = frozenset(
    {"any", "path", "file", "directory", "json", "text", "glob", "boolean"}
)
OUTPUT_TYPES = frozenset({"file", "directory", "json", "text"})
QUICK_GATE_TYPES = frozenset(
    {
        "file_exists",
        "directory_exists",
        "glob",
        "non_empty_file",
        "json_valid",
    }
)


class WorkflowValidationError(ValueError):
    def __init__(self, errors: Iterable[str]):
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


class WorkflowCompiler:
    """Validate schema, references, capabilities, selection and the DAG."""

    def __init__(
        self,
        adapter_registry=None,
        skill_manager=None,
        schema_path: Optional[Path] = None,
    ) -> None:
        self._adapters = adapter_registry
        self._skills = skill_manager
        self._schema_validator: Optional[Draft202012Validator] = None
        if schema_path is not None:
            path = Path(schema_path)
            try:
                schema = json.loads(path.read_text(encoding="utf-8"))
                Draft202012Validator.check_schema(schema)
            except (OSError, json.JSONDecodeError, SchemaError) as exc:
                raise WorkflowValidationError(
                    [f"failed to load workflow schema {path}: {exc}"]
                ) from exc
            self._schema_validator = Draft202012Validator(schema)

    def compile(
        self,
        workflow: Mapping[str, Any],
        *,
        selected_node_ids: Optional[Iterable[str]] = None,
        workflow_inputs: Optional[Mapping[str, Any]] = None,
    ) -> List[str]:
        errors: List[str] = []
        if self._schema_validator is not None:
            for issue in sorted(
                self._schema_validator.iter_errors(workflow),
                key=lambda item: tuple(str(part) for part in item.absolute_path),
            ):
                location = ".".join(
                    str(part) for part in issue.absolute_path
                ) or "<root>"
                errors.append(f"schema {location}: {issue.message}")
        nodes = workflow.get("nodes", [])
        if not isinstance(nodes, list) or not nodes:
            return ["workflow must have at least one node"]
        if not all(isinstance(node, Mapping) for node in nodes):
            return ["workflow nodes must be objects"]

        self._validate_workflow_declarations(workflow, errors)
        node_map: Dict[str, Mapping[str, Any]] = {}
        for index, node in enumerate(nodes):
            raw_node_id = node.get("id")
            if not isinstance(raw_node_id, str) or not raw_node_id:
                errors.append(f"node at index {index} is missing id")
                continue
            node_id = raw_node_id
            try:
                validate_path_segment(node_id)
            except (UnsafeAssetNameError, ValueError) as exc:
                errors.append(f"node {node_id!r}: invalid id: {exc}")
            if not IDENTIFIER_RE.fullmatch(node_id):
                errors.append(
                    f"node {node_id!r}: id must use letters, numbers, "
                    "hyphens or underscores"
                )
            if node_id in node_map:
                errors.append(f"duplicate node id: {node_id}")
                continue
            node_map[node_id] = node

        for node_id, node in node_map.items():
            dependencies = node.get("depends_on") or []
            if not isinstance(dependencies, list):
                errors.append(f"node {node_id}: depends_on must be a list")
                dependencies = []
            for dependency in dependencies:
                if not isinstance(dependency, str):
                    errors.append(
                        f"node {node_id}: dependencies must be node ID strings"
                    )
                elif dependency == node_id:
                    errors.append(f"node {node_id}: cannot depend on itself")
                elif dependency not in node_map:
                    errors.append(
                        f"node {node_id}: unknown dependency {dependency!r}"
                    )

            node_type = node.get("type")
            if node_type not in {"agent", "command"}:
                errors.append(
                    f"node {node_id}: type must be 'agent' or 'command', "
                    f"got {node_type!r}"
                )
            elif node_type == "agent":
                self._validate_agent(
                    node_id,
                    node,
                    errors,
                    workflow_inputs=workflow_inputs,
                )
            else:
                command = node.get("command")
                if not isinstance(command, str) or not command.strip():
                    errors.append(
                        f"node {node_id}: command node requires a command string"
                    )

            self._validate_io(node_id, node, errors)
            self._validate_gates(node_id, node, errors)
            self._validate_remediation(node_id, node, node_map, errors)

        cycle = self._find_cycle(node_map)
        if cycle:
            errors.append(f"dependency cycle detected: {' -> '.join(cycle)}")

        self._validate_remediation_regions(node_map, errors)

        workflow_input_names = self._workflow_input_names(workflow)
        ancestors = {
            node_id: self._ancestors(node_id, node_map)
            for node_id in node_map
        }
        for node_id, node in node_map.items():
            self._validate_references(
                node_id,
                node,
                node_map,
                workflow_input_names,
                ancestors[node_id],
                errors,
            )

        if selected_node_ids is not None:
            selected = {str(value) for value in selected_node_ids}
            unknown = sorted(selected - set(node_map))
            if unknown:
                errors.append(
                    "unknown selected nodes: " + ", ".join(unknown)
                )
            if not selected:
                errors.append("selected node set cannot be empty")

        if workflow_inputs is not None:
            self._validate_workflow_values(
                workflow,
                workflow_inputs,
                errors,
            )
        return errors

    def compile_or_raise(
        self,
        workflow: Mapping[str, Any],
        **kwargs,
    ) -> None:
        errors = self.compile(workflow, **kwargs)
        if errors:
            raise WorkflowValidationError(errors)

    def dependency_closure(
        self,
        workflow: Mapping[str, Any],
        selected_node_ids: Iterable[str],
    ) -> Set[str]:
        nodes = workflow.get("nodes") or []
        node_map = {
            str(node.get("id")): node
            for node in nodes
            if isinstance(node, Mapping) and node.get("id")
        }
        selected = {str(node_id) for node_id in selected_node_ids}
        unknown = selected - set(node_map)
        if unknown:
            raise WorkflowValidationError(
                ["unknown selected nodes: " + ", ".join(sorted(unknown))]
            )
        closure: Set[str] = set()

        def add(node_id: str) -> None:
            if node_id in closure:
                return
            closure.add(node_id)
            for dependency in node_map[node_id].get("depends_on") or []:
                add(str(dependency))

        for node_id in selected:
            add(node_id)
        return closure

    def _validate_agent(
        self,
        node_id: str,
        node: Mapping[str, Any],
        errors: List[str],
        *,
        workflow_inputs: Optional[Mapping[str, Any]],
    ) -> None:
        agent = node.get("agent")
        if not isinstance(agent, Mapping):
            errors.append(f"node {node_id}: agent node requires agent config")
            return
        adapter = agent.get("adapter")
        if not isinstance(adapter, str) or not adapter.strip():
            errors.append(f"node {node_id}: agent.adapter is required")
        skill = agent.get("skill")
        if skill is not None and not isinstance(skill, str):
            errors.append(f"node {node_id}: agent.skill must be a string")
        elif isinstance(skill, str) and skill:
            resolved_skill = self._resolve_agent_skill(skill, workflow_inputs)
            if (
                resolved_skill is not None
                and self._skills is not None
                and not self._skills.is_available(resolved_skill)
            ):
                errors.append(f"node {node_id}: Skill not found: {resolved_skill}")
        requirements = agent.get("requires") or []
        if not isinstance(requirements, list):
            errors.append(f"node {node_id}: agent.requires must be a list")
            return
        resolved_adapter = self._resolve_agent_adapter(
            str(adapter or ""),
            workflow_inputs,
        )
        if self._adapters is None or not resolved_adapter:
            return
        try:
            registered = self._adapters.get(resolved_adapter)
        except Exception as exc:
            errors.append(f"node {node_id}: {exc}")
            return
        missing = set(map(str, requirements)) - set(registered.capabilities)
        if skill and "skill" not in registered.capabilities:
            missing.add("skill")
        if missing:
            errors.append(
                f"node {node_id}: adapter {resolved_adapter} lacks capabilities: "
                + ", ".join(sorted(missing))
            )

    @staticmethod
    def _resolve_agent_adapter(
        adapter: str,
        workflow_inputs: Optional[Mapping[str, Any]],
    ) -> Optional[str]:
        if "${" not in adapter:
            return adapter
        if workflow_inputs is None:
            return None
        match = REFERENCE_RE.fullmatch(adapter)
        if not match:
            return None
        parts = match.group(1).split(".")
        if len(parts) != 3 or parts[:2] != ["workflow", "inputs"]:
            return None
        value = workflow_inputs.get(parts[2])
        return str(value) if value not in (None, "") else None

    @staticmethod
    def _resolve_agent_skill(
        skill: str,
        workflow_inputs: Optional[Mapping[str, Any]],
    ) -> Optional[str]:
        """Resolve a ``${workflow.inputs.<name>}`` reference in agent.skill.

        Returns the raw string when it is a literal skill name, the resolved
        value when a reference can be looked up, or ``None`` when the
        reference cannot be resolved yet (e.g. during catalog load).
        """
        if "${" not in skill:
            return skill
        if workflow_inputs is None:
            return None
        match = REFERENCE_RE.fullmatch(skill)
        if not match:
            return None
        parts = match.group(1).split(".")
        if len(parts) != 3 or parts[:2] != ["workflow", "inputs"]:
            return None
        value = workflow_inputs.get(parts[2])
        return str(value) if value not in (None, "") else None

    @staticmethod
    def _validate_io(
        node_id: str,
        node: Mapping[str, Any],
        errors: List[str],
    ) -> None:
        inputs = node.get("inputs") or {}
        outputs = node.get("outputs") or {}
        if not isinstance(inputs, Mapping):
            errors.append(f"node {node_id}: inputs must be an object")
            inputs = {}
        if not isinstance(outputs, Mapping):
            errors.append(f"node {node_id}: outputs must be an object")
            outputs = {}
        for name, spec in inputs.items():
            if not isinstance(name, str) or not IDENTIFIER_RE.fullmatch(name):
                errors.append(
                    f"node {node_id}: invalid input name {name!r}"
                )
            if not isinstance(spec, Mapping):
                errors.append(f"node {node_id}: input {name} must be an object")
                continue
            input_type = str(spec.get("type") or "any")
            if input_type not in INPUT_TYPES:
                errors.append(
                    f"node {node_id}: input {name} has unsupported type "
                    f"{input_type!r}"
                )
            if not isinstance(spec.get("path"), str):
                errors.append(f"node {node_id}: input {name} requires path")
            elif (
                "${" not in str(spec["path"])
                and not WorkflowCompiler._safe_relative(str(spec["path"]))
            ):
                errors.append(
                    f"node {node_id}: input {name} escapes task directory: "
                    f"{spec['path']!r}"
                )
        for name, spec in outputs.items():
            if not isinstance(name, str) or not IDENTIFIER_RE.fullmatch(name):
                errors.append(
                    f"node {node_id}: invalid output name {name!r}"
                )
            if not isinstance(spec, Mapping):
                errors.append(f"node {node_id}: output {name} must be an object")
                continue
            output_type = str(spec.get("type") or "file")
            if output_type not in OUTPUT_TYPES:
                errors.append(
                    f"node {node_id}: output {name} has unsupported type "
                    f"{output_type!r}"
                )
            path = spec.get("path")
            if not isinstance(path, str) or not path.strip():
                errors.append(f"node {node_id}: output {name} requires path")
                continue
            if "${" in path:
                errors.append(
                    f"node {node_id}: output {name} path cannot contain "
                    "runtime references"
                )
            elif not WorkflowCompiler._safe_relative(path):
                errors.append(
                    f"node {node_id}: output {name} escapes task directory: "
                    f"{path!r}"
                )

    @staticmethod
    def _validate_gates(
        node_id: str,
        node: Mapping[str, Any],
        errors: List[str],
    ) -> None:
        gates = node.get("gates") or {}
        if not isinstance(gates, Mapping):
            errors.append(f"node {node_id}: gates must be an object")
            return
        quick = gates.get("quick") or []
        if not isinstance(quick, list):
            errors.append(f"node {node_id}: gates.quick must be a list")
        else:
            for index, gate in enumerate(quick):
                if not isinstance(gate, Mapping):
                    errors.append(
                        f"node {node_id}: quick gate {index} must be an object"
                    )
                    continue
                gate_type = str(gate.get("type") or "")
                if gate_type not in QUICK_GATE_TYPES:
                    errors.append(
                        f"node {node_id}: unsupported quick gate type "
                        f"{gate_type!r}"
                    )
                if not isinstance(gate.get("path"), str) or not gate["path"].strip():
                    errors.append(
                        f"node {node_id}: quick gate {index} requires path"
                    )
        model = gates.get("model") or {}
        if not isinstance(model, Mapping):
            errors.append(f"node {node_id}: gates.model must be an object")
        elif model.get("enabled", False):
            if not isinstance(model.get("prompt"), str) or not model["prompt"].strip():
                errors.append(
                    f"node {node_id}: enabled model gate requires prompt"
                )
        auto_fix = gates.get("auto_fix") or {}
        if not isinstance(auto_fix, Mapping):
            errors.append(f"node {node_id}: gates.auto_fix must be an object")
        else:
            max_rounds = auto_fix.get("max_rounds", 3)
            if isinstance(max_rounds, bool) or not isinstance(max_rounds, int):
                errors.append(
                    f"node {node_id}: gates.auto_fix.max_rounds must be an integer"
                )
            elif not 1 <= max_rounds <= 10:
                errors.append(
                    f"node {node_id}: gates.auto_fix.max_rounds must be in range 1..10"
                )

    @staticmethod
    def _remediation_outcome_keys() -> tuple[str, ...]:
        return ("succeeded", "remediate", "blocked", "failed")

    @classmethod
    def _remediation_region(
        cls,
        controller_id: str,
        back_to: str,
        node_map: Mapping[str, Mapping[str, Any]],
    ) -> Optional[Set[str]]:
        """Nodes on any path from `back_to` to `controller_id` inclusive.

        Returns None if `back_to` is not actually an ancestor of the controller
        (the caller is expected to surface that as a validation error first).
        """
        if back_to not in node_map or controller_id not in node_map:
            return None
        ancestors = cls._ancestors(controller_id, node_map)
        if back_to not in ancestors:
            return None
        region: Set[str] = {controller_id, back_to}
        stack: List[str] = [controller_id]
        while stack:
            current = stack.pop()
            for dep in node_map[current].get("depends_on") or []:
                if dep in region:
                    continue
                if dep == back_to:
                    region.add(dep)
                    continue
                ancestors_of_dep = cls._ancestors(dep, node_map)
                if back_to in ancestors_of_dep or dep == back_to:
                    region.add(dep)
                    stack.append(dep)
        return region

    def _validate_remediation(
        self,
        node_id: str,
        node: Mapping[str, Any],
        node_map: Mapping[str, Mapping[str, Any]],
        errors: List[str],
    ) -> None:
        remediation = node.get("remediation")
        if remediation is None:
            return
        if not isinstance(remediation, Mapping):
            errors.append(f"node {node_id}: remediation must be an object")
            return
        back_to = remediation.get("back_to")
        if not isinstance(back_to, str) or not back_to:
            errors.append(f"node {node_id}: remediation.back_to is required")
            return
        if not IDENTIFIER_RE.fullmatch(back_to):
            errors.append(
                f"node {node_id}: remediation.back_to must match identifier rules"
            )
        elif back_to not in node_map:
            errors.append(
                f"node {node_id}: remediation.back_to references unknown node "
                f"{back_to!r}"
            )
        elif back_to == node_id:
            errors.append(
                f"node {node_id}: remediation.back_to cannot reference itself"
            )
        elif back_to not in self._ancestors(node_id, node_map):
            errors.append(
                f"node {node_id}: remediation.back_to {back_to!r} must be an ancestor"
            )

        label = remediation.get("label")
        if label is not None and (not isinstance(label, str) or not label.strip()):
            errors.append(f"node {node_id}: remediation.label must be a non-empty string")

        max_rounds = remediation.get("max_rounds")
        if not isinstance(max_rounds, int) or isinstance(max_rounds, bool):
            errors.append(
                f"node {node_id}: remediation.max_rounds must be an integer"
            )
        elif max_rounds < 1 or max_rounds > 10:
            errors.append(
                f"node {node_id}: remediation.max_rounds must be in range 1..10"
            )

        decision = remediation.get("decision")
        if not isinstance(decision, Mapping):
            errors.append(
                f"node {node_id}: remediation.decision is required and must be an object"
            )
            return
        output_name = decision.get("output")
        if not isinstance(output_name, str) or not output_name:
            errors.append(
                f"node {node_id}: remediation.decision.output is required"
            )
        elif not IDENTIFIER_RE.fullmatch(output_name):
            errors.append(
                f"node {node_id}: remediation.decision.output must match identifier rules"
            )
        else:
            outputs = node.get("outputs") or {}
            spec = outputs.get(output_name)
            if not isinstance(spec, Mapping):
                errors.append(
                    f"node {node_id}: remediation.decision.output "
                    f"{output_name!r} is not a declared output"
                )
            else:
                if spec.get("type") != "json":
                    errors.append(
                        f"node {node_id}: remediation.decision.output "
                        f"{output_name!r} must be JSON type"
                    )
                if not spec.get("required", False):
                    errors.append(
                        f"node {node_id}: remediation.decision.output "
                        f"{output_name!r} must be required"
                    )

        json_pointer = decision.get("json_pointer")
        if not isinstance(json_pointer, str) or not json_pointer.startswith("/"):
            errors.append(
                f"node {node_id}: remediation.decision.json_pointer "
                "must start with '/'"
            )

        outcomes = decision.get("outcomes")
        if not isinstance(outcomes, Mapping):
            errors.append(
                f"node {node_id}: remediation.decision.outcomes is required"
            )
            return
        seen_values: Set[str] = set()
        duplicate_values: List[str] = []
        for key in self._remediation_outcome_keys():
            value = outcomes.get(key)
            if value is None:
                errors.append(
                    f"node {node_id}: remediation.decision.outcomes.{key} is required"
                )
                continue
            if not isinstance(value, list) or any(
                not isinstance(item, str) or not item for item in value
            ):
                errors.append(
                    f"node {node_id}: remediation.decision.outcomes.{key} "
                    "must be a list of non-empty strings"
                )
                continue
            for item in value:
                if item in seen_values:
                    duplicate_values.append(item)
                seen_values.add(item)
        if duplicate_values:
            errors.append(
                f"node {node_id}: remediation.decision.outcomes values must be "
                f"mutually exclusive; duplicates: {sorted(set(duplicate_values))}"
            )

    def _validate_remediation_regions(
        self,
        node_map: Mapping[str, Mapping[str, Any]],
        errors: List[str],
    ) -> None:
        controllers: Dict[str, Set[str]] = {}
        for controller_id, node in node_map.items():
            remediation = node.get("remediation")
            if not isinstance(remediation, Mapping):
                continue
            back_to = str(remediation.get("back_to") or "")
            region = self._remediation_region(controller_id, back_to, node_map)
            if region is None:
                continue
            controllers[controller_id] = region
            non_controller_region = region - {controller_id}
            for member_id in non_controller_region:
                member_outputs = (node_map[member_id].get("outputs") or {}).keys()
                for other_id, other_node in node_map.items():
                    if other_id in region:
                        continue
                    other_inputs = other_node.get("inputs") or {}
                    for input_spec in other_inputs.values():
                        path = (
                            input_spec.get("path")
                            if isinstance(input_spec, Mapping)
                            else None
                        )
                        if not isinstance(path, str):
                            continue
                        for reference in REFERENCE_RE.findall(path):
                            parts = reference.split(".")
                            if (
                                len(parts) == 4
                                and parts[0] == "nodes"
                                and parts[1] == member_id
                                and parts[2] == "outputs"
                                and parts[3] in member_outputs
                            ):
                                errors.append(
                                    f"node {other_id}: cannot consume "
                                    f"{member_id}.{parts[3]} from remediation "
                                    f"region of {controller_id}"
                                )
        for cid_a, region_a in controllers.items():
            for cid_b, region_b in controllers.items():
                if cid_a >= cid_b:
                    continue
                overlap = (region_a & region_b) - {cid_a, cid_b}
                if overlap:
                    errors.append(
                        f"remediation regions of {cid_a} and {cid_b} overlap "
                        f"on {sorted(overlap)}"
                    )

    def _controller_for_node(
        self,
        node_id: str,
        node_map: Mapping[str, Mapping[str, Any]],
    ) -> Optional[str]:
        """Return the controller id whose remediation region covers `node_id`.

        A node X lies in the remediation region of controller C with back_to B
        iff X is on the B..C path inclusive, i.e. X is an ancestor of C (or
        X == C) AND B is an ancestor of X (or B == X).
        """
        ancestors_cache: Dict[str, Set[str]] = {}
        for controller_id, node in node_map.items():
            rem = node.get("remediation")
            if not isinstance(rem, Mapping):
                continue
            back_to = str(rem.get("back_to") or "")
            if back_to not in node_map or back_to == controller_id:
                continue
            controller_ancestors = ancestors_cache.get(controller_id)
            if controller_ancestors is None:
                controller_ancestors = self._ancestors(controller_id, node_map)
                ancestors_cache[controller_id] = controller_ancestors
            if node_id != controller_id and node_id not in controller_ancestors:
                continue
            if node_id == back_to:
                return controller_id
            x_ancestors = ancestors_cache.get(node_id)
            if x_ancestors is None:
                x_ancestors = self._ancestors(node_id, node_map)
                ancestors_cache[node_id] = x_ancestors
            if back_to in x_ancestors:
                return controller_id
        return None

    def _validate_references(
        self,
        node_id: str,
        node: Mapping[str, Any],
        node_map: Mapping[str, Mapping[str, Any]],
        workflow_inputs: Set[str],
        ancestors: Set[str],
        errors: List[str],
    ) -> None:
        input_specs = node.get("inputs") or {}
        output_specs = node.get("outputs") or {}
        for reference in self._references(node):
            parts = reference.split(".")
            if len(parts) == 3 and parts[:2] == ["workflow", "inputs"]:
                if parts[2] not in workflow_inputs:
                    errors.append(
                        f"node {node_id}: unknown workflow input {parts[2]!r}"
                    )
                continue
            if (
                len(parts) == 2
                and parts[0] == "remediation"
                and parts[1] == "feedback"
            ):
                if self._controller_for_node(node_id, node_map) is None:
                    errors.append(
                        f"node {node_id}: ${{{reference}}} requires placement in "
                        "a remediation region"
                    )
                continue
            if len(parts) == 4 and parts[0] == "nodes" and parts[2] == "outputs":
                upstream_id, output_name = parts[1], parts[3]
                upstream = node_map.get(upstream_id)
                if upstream is None:
                    errors.append(
                        f"node {node_id}: unknown output node {upstream_id!r}"
                    )
                    continue
                if upstream_id not in ancestors:
                    errors.append(
                        f"node {node_id}: output reference to non-upstream "
                        f"node {upstream_id!r}"
                    )
                upstream_outputs = upstream.get("outputs") or {}
                if output_name not in upstream_outputs:
                    errors.append(
                        f"node {node_id}: node {upstream_id} has no output "
                        f"{output_name!r}"
                    )
                continue
            if len(parts) == 2 and parts[0] == "inputs":
                if parts[1] not in input_specs:
                    errors.append(
                        f"node {node_id}: unknown local input {parts[1]!r}"
                    )
                continue
            if len(parts) == 2 and parts[0] == "outputs":
                if parts[1] not in output_specs:
                    errors.append(
                        f"node {node_id}: unknown local output {parts[1]!r}"
                    )
                continue
            errors.append(f"node {node_id}: unsupported reference ${{{reference}}}")

        for input_name, input_spec in (
            input_specs.items() if isinstance(input_specs, Mapping) else ()
        ):
            path = input_spec.get("path") if isinstance(input_spec, Mapping) else None
            if not isinstance(path, str):
                continue
            match = REFERENCE_RE.fullmatch(path)
            if not match:
                continue
            parts = match.group(1).split(".")
            if len(parts) == 2 and parts[0] == "remediation" and parts[1] == "feedback":
                continue
            if len(parts) != 4 or parts[0] != "nodes":
                continue
            upstream = node_map.get(parts[1]) or {}
            upstream_spec = (upstream.get("outputs") or {}).get(parts[3]) or {}
            expected = str(input_spec.get("type") or "any")
            actual = str(upstream_spec.get("type") or "file")
            if not self._types_compatible(actual, expected):
                errors.append(
                    f"node {node_id}: input {input_name} expects {expected}, "
                    f"but {parts[1]}.{parts[3]} produces {actual}"
                )

    @staticmethod
    def _validate_workflow_declarations(
        workflow: Mapping[str, Any],
        errors: List[str],
    ) -> None:
        declarations = workflow.get("inputs") or {}
        if isinstance(declarations, list):
            for name in declarations:
                if not isinstance(name, str) or not IDENTIFIER_RE.fullmatch(name):
                    errors.append(f"invalid workflow input name: {name!r}")
            return
        if not isinstance(declarations, Mapping):
            errors.append("workflow inputs must be an object or list")
            return
        for name, spec in declarations.items():
            if not isinstance(name, str) or not IDENTIFIER_RE.fullmatch(name):
                errors.append(f"invalid workflow input name: {name!r}")
            if not isinstance(spec, Mapping):
                errors.append(f"workflow input {name!r} must be an object")
                continue
            input_type = str(spec.get("type") or "any")
            if input_type not in INPUT_TYPES:
                errors.append(
                    f"workflow input {name!r} has unsupported type "
                    f"{input_type!r}"
                )

    @staticmethod
    def _validate_workflow_values(
        workflow: Mapping[str, Any],
        values: Mapping[str, Any],
        errors: List[str],
    ) -> None:
        declarations = workflow.get("inputs") or {}
        if isinstance(declarations, list):
            declarations = {str(name): {} for name in declarations}
        if not isinstance(declarations, Mapping):
            errors.append("workflow inputs must be an object or list")
            return
        for name, spec in declarations.items():
            spec = spec if isinstance(spec, Mapping) else {}
            if spec.get("required", False) and values.get(name) in (None, ""):
                errors.append(f"missing required workflow input: {name}")
                continue
            value = values.get(name)
            if value in (None, ""):
                continue
            input_type = str(spec.get("type") or "any")
            if input_type == "boolean":
                if not isinstance(value, bool):
                    errors.append(
                        f"workflow input {name}: expected boolean, got {type(value).__name__}"
                    )
                continue
            if input_type in {"any", "text"}:
                continue
            if input_type == "json" and isinstance(value, (dict, list)):
                continue
            path = Path(str(value)).expanduser()
            if input_type == "glob":
                if not glob.glob(str(path)):
                    errors.append(
                        f"workflow input {name}: glob has no matches: {path}"
                    )
            elif input_type == "path":
                if not path.exists():
                    errors.append(
                        f"workflow input {name}: path does not exist: {path}"
                    )
            elif input_type == "directory":
                if not path.is_dir():
                    errors.append(
                        f"workflow input {name}: directory does not exist: {path}"
                    )
            elif input_type in {"file", "json"}:
                if not path.is_file():
                    errors.append(
                        f"workflow input {name}: file does not exist: {path}"
                    )
                elif input_type == "json":
                    try:
                        json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        errors.append(
                            f"workflow input {name}: invalid JSON file: {path}"
                        )

    @staticmethod
    def _workflow_input_names(workflow: Mapping[str, Any]) -> Set[str]:
        inputs = workflow.get("inputs") or {}
        if isinstance(inputs, Mapping):
            return {
                name
                for name in inputs
                if isinstance(name, str) and IDENTIFIER_RE.fullmatch(name)
            }
        if isinstance(inputs, list):
            return {
                name
                for name in inputs
                if isinstance(name, str) and IDENTIFIER_RE.fullmatch(name)
            }
        return set()

    @staticmethod
    def _references(value: Any):
        if isinstance(value, str):
            yield from REFERENCE_RE.findall(value)
        elif isinstance(value, Mapping):
            for nested in value.values():
                yield from WorkflowCompiler._references(nested)
        elif isinstance(value, list):
            for nested in value:
                yield from WorkflowCompiler._references(nested)

    @staticmethod
    def _safe_relative(value: str) -> bool:
        path = PurePosixPath(value.replace("\\", "/"))
        return not path.is_absolute() and ".." not in path.parts

    @staticmethod
    def _types_compatible(actual: str, expected: str) -> bool:
        if expected in {"any", "path"}:
            return True
        if actual == expected:
            return True
        return expected == "file" and actual in {"json", "text"}

    @staticmethod
    def _ancestors(
        node_id: str,
        node_map: Mapping[str, Mapping[str, Any]],
    ) -> Set[str]:
        result: Set[str] = set()
        stack = list(node_map[node_id].get("depends_on") or [])
        while stack:
            dependency = str(stack.pop())
            if dependency in result or dependency not in node_map:
                continue
            result.add(dependency)
            stack.extend(node_map[dependency].get("depends_on") or [])
        return result

    @staticmethod
    def _find_cycle(
        node_map: Mapping[str, Mapping[str, Any]],
    ) -> Optional[List[str]]:
        visited: Set[str] = set()
        active: Set[str] = set()

        def visit(node_id: str, path: List[str]) -> Optional[List[str]]:
            if node_id in active:
                start = path.index(node_id)
                return path[start:] + [node_id]
            if node_id in visited or node_id not in node_map:
                return None
            active.add(node_id)
            for dependency in node_map[node_id].get("depends_on") or []:
                cycle = visit(str(dependency), path + [node_id])
                if cycle:
                    return cycle
            active.remove(node_id)
            visited.add(node_id)
            return None

        for node_id in node_map:
            cycle = visit(node_id, [])
            if cycle:
                return cycle
        return None
