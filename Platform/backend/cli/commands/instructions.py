"""Instructions command — generate Agent integration guide or AGENTS.md."""
from __future__ import annotations

import argparse
from pathlib import Path


def register(subparsers) -> None:
    parser = subparsers.add_parser(
        "instructions",
        help="Generate an Agent integration guide or AGENTS.md",
    )
    parser.add_argument(
        "--format", choices=["markdown", "agents"], default="agents",
        help="Output format: 'agents' (AGENTS.md, default) or 'markdown' (full guide)",
    )
    parser.add_argument(
        "--output", "-o", type=Path, default=None,
        help="Output file path (default: stdout)",
    )
    parser.set_defaults(_func=cmd_instructions, _needs_container=True, _needs_init=True)


def cmd_instructions(args, container) -> int:
    from cli.output import log
    from version import get_version

    version = get_version()

    if args.format == "agents":
        md = _generate_agents_md(container, version)
    else:
        md = _generate_markdown(container, version)

    if args.output:
        args.output.write_text(md, encoding="utf-8")
        log(f"Instructions written to {args.output}")
    else:
        print(md)

    if args.json:
        from cli.output import print_json_ok

        print_json_ok({
            "version": version,
            "format": args.format,
            "output": str(args.output) if args.output else "stdout",
        })
    return 0


# ---------------------------------------------------------------------------
# Format 1: AGENTS.md — concise instructions for agent auto-discovery
# ---------------------------------------------------------------------------

def _generate_agents_md(container, version: str) -> str:
    """Generate AGENTS.md that agents (opencode, Claude, etc.) read automatically.

    Key design: written as instructions TO the agent, with clear triggers,
    exact command syntax, and scenario list. Concise — fits in agent context.
    """
    ss = container.scenario_service
    scenarios = ss.list_scenarios()
    sm = container.skill_manager
    skills = sm.loaded_skills()
    registry = container.agent_adapter_registry
    agent_names = registry.list_names()

    lines: list[str] = []

    lines.append("# HarmonyAINativeSUITE (Suite) — Agent Instructions")
    lines.append("")
    lines.append("You are working in a project that has **HarmonyAINativeSUITE (Suite)** installed.")
    lines.append("Suite is a local tool for HarmonyOS migration, evaluation, and testing.")
    lines.append("It provides a CLI (`suite`) that you can call to perform structured workflows.")
    lines.append("")
    lines.append("## When to Use Suite CLI")
    lines.append("")
    lines.append("Use Suite CLI when the user asks you to:")
    lines.append("- Migrate an Android project to HarmonyOS (鸿蒙/KMP)")
    lines.append("- Analyze or fix HarmonyOS DFX issues (crash, jscrash, etc.)")
    lines.append("- Evaluate or review a HarmonyOS/Android project")
    lines.append("- Generate migration reports or compliance checks")
    lines.append("- Perform any HarmonyOS development task that has a predefined workflow")
    lines.append("")
    lines.append("Do NOT use Suite CLI for:")
    lines.append("- General coding tasks unrelated to HarmonyOS")
    lines.append("- Simple file edits or git operations")
    lines.append("- Tasks the user asks you to do directly (not via a Suite workflow)")
    lines.append("")
    lines.append("## How to Use Suite CLI")
    lines.append("")
    lines.append("All commands support `--json` for structured output. **Always use `--json`**")
    lines.append("when calling programmatically.")
    lines.append("")
    lines.append("### Step 1: Discover Available Scenarios")
    lines.append("")
    lines.append("```bash")
    lines.append("suite --json scenario list")
    lines.append("```")
    lines.append("")
    lines.append("This returns a list of scenarios. Each scenario has an `id`, `name`,")
    lines.append("`description`, `supported_agents`, and `inputs`.")
    lines.append("")
    lines.append("### Step 2: Inspect a Scenario")
    lines.append("")
    lines.append("```bash")
    lines.append("suite --json scenario show <scenario_id>")
    lines.append("```")
    lines.append("")
    lines.append("This returns the full scenario definition: pipeline inputs, nodes, outputs,")
    lines.append("and gates. Use this to understand what inputs are required.")
    lines.append("")
    lines.append("### Step 3: Create a Task")
    lines.append("")
    lines.append("```bash")
    lines.append("suite --json task create \\")
    lines.append('  --scenario <scenario_id> \\')
    lines.append('  --agent <agent_name> \\')
    lines.append('  --source <android_project_path> \\')
    lines.append('  --target <output_path>')
    lines.append("```")
    lines.append("")
    lines.append("**Required parameters:**")
    lines.append("- `--scenario`: scenario ID from step 1")
    lines.append(
        "- `--agent`: your agent name (e.g., `opencode`, `copilot`, "
        "`dsh`, `jiuwenswarm`, `deveco-coder`)"
    )
    lines.append("- `--source`: path to the source Android/HarmonyOS project")
    lines.append("- `--target`: path to the output directory")
    lines.append("")
    lines.append("**Optional parameters:**")
    lines.append("- `--device`: device serial number (for device-related scenarios)")
    lines.append("- `--nodes`: comma-separated node IDs to run a subset")
    lines.append("- `--input key=value`: additional workflow inputs (repeatable)")
    lines.append("- `--language`: report language, `zh` (default) or `en`")
    lines.append("")
    lines.append("The response contains `data.task_id` — extract this for the next steps.")
    lines.append("")
    lines.append("### Step 4: Start the Task")
    lines.append("")
    lines.append("```bash")
    lines.append("suite task start <task_id> --timeout 3600")
    lines.append("```")
    lines.append("")
    lines.append("This starts the task and blocks until completion (or timeout).")
    lines.append("Stdout streams in real-time. Exit code 0 = success, 1 = failure.")
    lines.append("")
    lines.append("Alternatively, start without following and poll status:")
    lines.append("```bash")
    lines.append("suite task start <task_id> --no-follow")
    lines.append("suite --json task status <task_id>  # poll until status is terminal")
    lines.append("```")
    lines.append("")
    lines.append("### Step 5: Check Results")
    lines.append("")
    lines.append("```bash")
    lines.append("# Get task status and node progress")
    lines.append("suite --json task status <task_id>")
    lines.append("")
    lines.append("# List all artifacts (output files)")
    lines.append("suite --json task artifacts <task_id>")
    lines.append("")
    lines.append("# Read a specific node's stdout")
    lines.append("suite --json task stdout <task_id> <node_id> --lines 100")
    lines.append("```")
    lines.append("")
    lines.append("Artifacts are returned with relative paths from the task directory.")
    lines.append("Read the task directory path from `task status` output.")
    lines.append("")
    lines.append("### Step 6: Resume on Failure (Optional)")
    lines.append("")
    lines.append("```bash")
    lines.append("suite task resume <task_id>")
    lines.append("```")
    lines.append("")
    lines.append("This retries from the failed node, skipping successful nodes.")
    lines.append("")

    # Scenario reference table
    lines.append("## Available Scenarios")
    lines.append("")
    lines.append("| ID | Name | Description |")
    lines.append("| --- | --- | --- |")
    for s in sorted(scenarios, key=lambda x: (x.group, x.id)):
        desc = (s.description[:60] + "...") if len(s.description) > 60 else s.description
        lines.append(f"| `{s.id}` | {s.name} | {desc} |")
    lines.append("")

    # Scenario input requirements
    lines.append("## Scenario Input Requirements")
    lines.append("")
    for s in sorted(scenarios, key=lambda x: (x.group, x.id)):
        lines.append(f"### `{s.id}`")
        lines.append(f"- **Name**: {s.name}")
        lines.append(f"- **Description**: {s.description}")
        lines.append(f"- **Supported Agents**: {', '.join(s.supported_agents)}")
        if s.pipeline.inputs:
            lines.append(f"- **Pipeline Inputs:**")
            for name, spec in s.pipeline.inputs.items():
                req = "required" if spec.get("required") else "optional"
                stype = spec.get("type", "?")
                default = spec.get("default", "")
                line = f"  - `{name}`: type={stype}, {req}"
                if default:
                    line += f", default={default}"
                lines.append(line)
        lines.append(f"- **Nodes**: {', '.join(n.id for n in s.pipeline.nodes)}")
        lines.append("")

    # Skills reference
    lines.append("## Available Skills")
    lines.append("")
    lines.append("| Name | Path |")
    lines.append("| --- | --- |")
    for sk in skills:
        lines.append(f"| `{sk.name}` | `{sk.path}` |")
    lines.append("")

    # Agents reference
    lines.append("## Available Agents")
    lines.append("")
    lines.append("| Name | Capabilities |")
    lines.append("| --- | --- |")
    for name in agent_names:
        adapter = registry.get(name)
        caps = ", ".join(sorted(adapter.capabilities)) if adapter.capabilities else "(none)"
        lines.append(f"| `{name}` | {caps} |")
    lines.append("")

    # JSON output format
    lines.append("## JSON Output Format")
    lines.append("")
    lines.append("```json")
    lines.append('// Success')
    lines.append('{"status": "ok", "data": { ... }}')
    lines.append("")
    lines.append('// Error')
    lines.append('{"error": {"code": "ERROR_CODE", "message": "..."}}')
    lines.append("```")
    lines.append("")
    lines.append("Parse `data.task_id` from `task create` response.")
    lines.append("Check `data.status` from `task status` response (created/running/completed/failed/cancelled).")
    lines.append("")

    # Decision guide
    lines.append("## Decision Guide")
    lines.append("")
    lines.append("- If the user mentions **migration** or **迁移**: use a `full-migration-*` scenario")
    lines.append("- If the user mentions **DFX**, **crash**, or **jscrash**: use a `dfx-*` scenario")
    lines.append("- If the user mentions **evaluation** or **评估**: use an `assessment-*` scenario")
    lines.append("- If unsure which scenario: run `suite --json scenario list` and match by description")
    lines.append("- If the user's request doesn't match any scenario: do the task directly without Suite CLI")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Format 2: Markdown — full documentation for developers
# ---------------------------------------------------------------------------

def _generate_markdown(container, version: str) -> str:
    ss = container.scenario_service
    scenarios = ss.list_scenarios()
    sm = container.skill_manager
    skills = sm.loaded_skills()
    registry = container.agent_adapter_registry
    agent_names = registry.list_names()

    lines: list[str] = []

    lines.append("# HarmonyAINativeSUITE CLI — Agent Integration Guide")
    lines.append("")
    lines.append(f"> Version: {version}")
    lines.append(f"> Generated dynamically from runtime data")
    lines.append("")

    # Overview
    lines.append("## Overview")
    lines.append("")
    lines.append(
        "HarmonyAINativeSUITE (Suite) is a local, single-user development tool "
        "for HarmonyOS migration, evaluation, and testing. It provides a CLI "
        "interface that external agents (Claude, Cursor, etc.) can call "
        "programmatically."
    )
    lines.append("")

    # CLI usage
    lines.append("## CLI Usage")
    lines.append("")
    lines.append("```bash")
    lines.append("# All commands support --json for structured output")
    lines.append("suite --json <command> [options]")
    lines.append("")
    lines.append("# Or directly:")
    lines.append("uv run --directory Platform/backend python -m cli --json <command> [options]")
    lines.append("```")
    lines.append("")

    # JSON output format
    lines.append("## JSON Output Format")
    lines.append("")
    lines.append("```json")
    lines.append('{"status": "ok", "data": { ... }}')
    lines.append('{"error": {"code": "ERROR_CODE", "message": "..."}}')
    lines.append("```")
    lines.append("")

    # Available scenarios
    lines.append("## Available Scenarios")
    lines.append("")
    lines.append("| ID | Name | Group | Category | Agents |")
    lines.append("| --- | --- | --- | --- | --- |")
    for s in sorted(scenarios, key=lambda x: (x.group, x.id)):
        agents = ", ".join(s.supported_agents)
        lines.append(f"| `{s.id}` | {s.name} | {s.group} | {s.category} | {agents} |")
    lines.append("")

    # Scenario details
    lines.append("## Scenario Details")
    lines.append("")
    for s in sorted(scenarios, key=lambda x: (x.group, x.id)):
        lines.append(f"### {s.id}")
        lines.append("")
        lines.append(f"- **Name**: {s.name}")
        lines.append(f"- **Description**: {s.description}")
        lines.append(f"- **Supported Agents**: {', '.join(s.supported_agents)}")
        lines.append(f"- **Inputs**: {', '.join(s.inputs) if s.inputs else '(none)'}")
        lines.append(f"- **Outputs**: {', '.join(s.outputs) if s.outputs else '(none)'}")
        lines.append("")

        # Pipeline inputs
        if s.pipeline.inputs:
            lines.append("**Pipeline Inputs:**")
            lines.append("")
            for name, spec in s.pipeline.inputs.items():
                req = "required" if spec.get("required") else "optional"
                default = spec.get("default", "")
                line = f"- `{name}` (type={spec.get('type', '?')}, {req})"
                if default:
                    line += f", default=`{default}`"
                lines.append(line)
            lines.append("")

        # Nodes
        if s.pipeline.nodes:
            lines.append("**Nodes:**")
            lines.append("")
            for node in s.pipeline.nodes:
                deps = ", ".join(node.depends_on) if node.depends_on else "none"
                lines.append(f"- `{node.id}` ({node.type or 'unknown'}) — {node.name} (depends: {deps})")
            lines.append("")

    # Available skills
    lines.append("## Available Skills")
    lines.append("")
    lines.append("| Name | Source | Path |")
    lines.append("| --- | --- | --- |")
    for sk in skills:
        lines.append(f"| `{sk.name}` | {sk.source} | `{sk.path}` |")
    lines.append("")

    # Available agents
    lines.append("## Available Agents")
    lines.append("")
    lines.append("| Name | Display Name | Capabilities |")
    lines.append("| --- | --- | --- |")
    for name in agent_names:
        adapter = registry.get(name)
        caps = ", ".join(sorted(adapter.capabilities)) if adapter.capabilities else ""
        display = getattr(adapter, "display_name", name)
        lines.append(f"| `{name}` | {display} | {caps} |")
    lines.append("")

    # Typical workflow
    lines.append("## Typical Workflow")
    lines.append("")
    lines.append("```bash")
    lines.append("# 1. List available scenarios")
    lines.append("suite --json scenario list")
    lines.append("")
    lines.append("# 2. Inspect a scenario")
    lines.append("suite --json scenario show <scenario_id>")
    lines.append("")
    lines.append("# 3. Create a task")
    lines.append("suite --json task create \\")
    lines.append('  --scenario <scenario_id> \\')
    lines.append('  --agent opencode \\')
    lines.append('  --source /path/to/android/project \\')
    lines.append('  --target /path/to/output')
    lines.append("")
    lines.append("# 4. Start the task (streams stdout to terminal)")
    lines.append("suite task start <task_id> --timeout 3600")
    lines.append("")
    lines.append("# 5. Check status")
    lines.append("suite --json task status <task_id>")
    lines.append("")
    lines.append("# 6. List artifacts")
    lines.append("suite --json task artifacts <task_id>")
    lines.append("")
    lines.append("# 7. Read node stdout")
    lines.append("suite --json task stdout <task_id> <node_id> --lines 50")
    lines.append("```")
    lines.append("")

    # Tips
    lines.append("## Tips for Agent Integration")
    lines.append("")
    lines.append("1. Use `--json` for all commands to get structured output")
    lines.append("2. Parse `task_id` from the `data.task_id` field of `task create`")
    lines.append("3. Poll `task status` to check progress, or use `task start` to block until completion")
    lines.append("4. Read artifacts from the paths returned by `task artifacts`")
    lines.append("5. The `task start` command streams stdout in real-time and blocks until the task completes")
    lines.append("6. Use `task resume` to retry from a failed state (skips successful nodes)")
    lines.append("")

    return "\n".join(lines)
