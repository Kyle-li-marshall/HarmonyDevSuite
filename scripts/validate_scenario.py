#!/usr/bin/env python3
"""Validate a scenario YAML through the full create_task → compile chain.

Simulates the exact data path that create_task uses:
  YAML → ScenarioCatalog.load() (JSON Schema)
       → Pipeline Pydantic model (field defaults, dropped fields)
       → _declarative_workflow_definition (exclude_none + allowed filter)
       → WorkflowCompiler.compile() (DAG, references, remediation)

Usage:
  python scripts/validate_scenario.py d2c-figma-to-arkui
  python scripts/validate_scenario.py --all
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "Platform" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from models.models import PipelineNode
from services.scenario_catalog import ScenarioCatalog, ScenarioCatalogError
from services.workflow_compiler import WorkflowCompiler


# Must match pipeline_service._declarative_workflow_definition
ALLOWED_KEYS = {
    "id", "name", "type", "description", "depends_on",
    "inputs", "outputs", "prompt", "agent", "command",
    "gates", "timeout", "remediation",
}


def serialize_node(raw: dict) -> dict:
    """Simulate PipelineNode.model_dump(exclude_none=True) + allowed filter."""
    node = PipelineNode(**raw)
    return {
        k: v
        for k, v in node.model_dump(mode="python", exclude_none=True).items()
        if k in ALLOWED_KEYS
    }


def validate_scenario(catalog: ScenarioCatalog, scenario_id: str) -> list[str]:
    errors: list[str] = []

    try:
        scenario = catalog.get(scenario_id)
    except Exception as e:
        return [f"  [FAIL] get('{scenario_id}'): {e}"]

    raw_nodes = scenario["pipeline"]["nodes"]
    pipeline_inputs = scenario["pipeline"].get("inputs", {})

    # Step 1: Pydantic model serialization (the missing link)
    serialized_nodes = []
    for raw in raw_nodes:
        try:
            serialized = serialize_node(raw)
            serialized_nodes.append(serialized)
        except Exception as e:
            errors.append(f"  [FAIL] node '{raw.get('id', '?')}' model serialization: {e}")
            serialized_nodes.append(raw)  # fall back to raw for compile

    # Step 2: Check command nodes have no agent, agent nodes have adapter
    for n in serialized_nodes:
        nid = n.get("id", "?")
        ntype = n.get("type", "?")
        if ntype == "command":
            if "agent" in n:
                errors.append(f"  [FAIL] node '{nid}': command node has agent field (should be None/excluded)")
        elif ntype == "agent":
            agent = n.get("agent")
            if not agent or "adapter" not in agent:
                errors.append(f"  [FAIL] node '{nid}': agent node missing adapter")

    # Step 3: Check remediation blocks survived serialization
    for n in serialized_nodes:
        nid = n.get("id", "?")
        rem = n.get("remediation")
        if rem:
            back_to = rem.get("back_to", "?")
            max_rounds = rem.get("max_rounds", "?")
            print(f"  [OK]   node '{nid}': remediation back_to={back_to} max_rounds={max_rounds}")

    # Step 4: Compiler validation (DAG, references, remediation regions)
    workflow = {"inputs": pipeline_inputs, "nodes": serialized_nodes}
    compile_errors = WorkflowCompiler().compile(workflow)
    if compile_errors:
        for e in compile_errors:
            errors.append(f"  [FAIL] compile: {e}")

    # Step 5: Print node summary
    print(f"  --- nodes ({len(serialized_nodes)}) ---")
    for n in serialized_nodes:
        nid = n.get("id", "?")
        ntype = n.get("type", "?")
        deps = n.get("depends_on", [])
        has_agent = "agent" in n
        has_remed = "remediation" in n
        skill = n.get("agent", {}).get("skill", "") if has_agent else ""
        tags = []
        if has_agent:
            tags.append(f"skill={skill}")
        if has_remed:
            tags.append(f"remediation={n['remediation']['back_to']}")
        tag_str = " ".join(tags) if tags else ""
        print(f"  {nid:20s} type={ntype:8s} depends_on={deps} {tag_str}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario_id", nargs="?", help="scenario id to validate")
    parser.add_argument("--all", action="store_true", help="validate all scenarios")
    args = parser.parse_args()

    if not args.scenario_id and not args.all:
        parser.print_help()
        return 1

    config_dir = BACKEND_DIR / "config"
    catalog = ScenarioCatalog(config_dir)

    try:
        catalog.load()
    except ScenarioCatalogError as e:
        print(f"[FAIL] ScenarioCatalog.load(): {e}")
        return 1

    if args.all:
        scenario_ids = [s["id"] for s in catalog.all()]
    else:
        scenario_ids = [args.scenario_id]

    total_errors = 0
    for sid in scenario_ids:
        print(f"\n=== {sid} ===")
        errors = validate_scenario(catalog, sid)
        if errors:
            total_errors += len(errors)
            for e in errors:
                print(e)
        else:
            print(f"  [OK] all checks passed")

    print(f"\n{'='*40}")
    if total_errors:
        print(f"[FAIL] {total_errors} error(s) across {len(scenario_ids)} scenario(s)")
        return 1
    else:
        print(f"[OK] {len(scenario_ids)} scenario(s) validated successfully")
        return 0


if __name__ == "__main__":
    sys.exit(main())
