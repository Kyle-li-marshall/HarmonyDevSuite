#!/usr/bin/env python3
"""Generate the user-facing scenario capability matrix from static YAML."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "Platform" / "backend" / "config"
CATALOG_PATH = CONFIG_DIR / "scenarios.yaml"
README_PATH = ROOT / "README.md"
MATRIX_PATH = ROOT / "docs" / "capability-matrix.md"
BEGIN = "<!-- BEGIN GENERATED SCENARIO CAPABILITIES -->"
END = "<!-- END GENERATED SCENARIO CAPABILITIES -->"


def load_scenarios() -> list[dict]:
    catalog = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    paths: set[Path] = set()
    for pattern in catalog["includes"]:
        paths.update(CONFIG_DIR.glob(pattern))
    scenarios: list[dict] = []
    for path in sorted(paths):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        scenario = payload["scenario"]
        scenario["_source"] = path.relative_to(ROOT).as_posix()
        scenarios.append(scenario)
    return sorted(scenarios, key=lambda item: (item["group"], item["id"]))


def render_readme_block(scenarios: list[dict]) -> str:
    groups = Counter(item["group"] for item in scenarios)
    enabled = sum(item.get("enabled", True) for item in scenarios)
    rows = [
        BEGIN,
        "## 当前场景能力",
        "",
        (
            f"当前 Catalog 共声明 **{len(scenarios)}** 个静态场景，"
            f"其中 **{enabled}** 个可执行、"
            f"**{len(scenarios) - enabled}** 个因缺少浏览器端到端验收而禁用。"
        ),
        "",
        "| 场景组 | 场景数 |",
        "| --- | ---: |",
    ]
    rows.extend(
        f"| `{group}` | {count} |"
        for group, count in sorted(groups.items())
    )
    rows.extend([
        "",
        "完整场景、节点、Skill、可用状态与 YAML 来源见",
        "[自动生成的能力矩阵](docs/capability-matrix.md)。",
        "",
        "> 本区块由 `scripts/generate_capability_matrix.py` 生成，禁止手工修改。",
        END,
    ])
    return "\n".join(rows)


def render_matrix(scenarios: list[dict]) -> str:
    rows = [
        "# Scenario capability matrix",
        "",
        "> 此文件由 `scripts/generate_capability_matrix.py` 从",
        "> `Platform/backend/config/scenarios/**/*.yaml` 自动生成。",
        "> Nodes 统计流程中的所有 agent 和 command 节点；Skills 只列出 agent 节点引用的 Skill，二者数量不必相等。",
        "",
        "| Group | Scenario | Status | Nodes | Skills | Source |",
        "| --- | --- | --- | ---: | --- | --- |",
    ]
    for scenario in scenarios:
        nodes = scenario["pipeline"]["nodes"]
        skills = sorted({
            node.get("agent", {}).get("skill")
            for node in nodes
            if node.get("agent", {}).get("skill")
        })
        enabled = scenario.get("enabled", True)
        status = "enabled" if enabled else (
            f"disabled: {scenario.get('availability_reason', '未说明原因')}"
        )
        rows.append(
            "| {group} | `{id}` — {name} | {status} | {nodes} | {skills} | "
            "`{source}` |".format(
                group=scenario["group"],
                id=scenario["id"],
                name=str(scenario["name"]).replace("|", "\\|"),
                status=status.replace("|", "\\|"),
                nodes=len(nodes),
                skills=", ".join(f"`{skill}`" for skill in skills) or "—",
                source=scenario["_source"],
            )
        )
    rows.extend([
        "",
        f"Total: {len(scenarios)} scenarios.",
        "",
    ])
    return "\n".join(rows)


def updated_readme(current: str, block: str) -> str:
    if BEGIN in current and END in current:
        prefix, remainder = current.split(BEGIN, 1)
        _, suffix = remainder.split(END, 1)
        return f"{prefix}{block}{suffix}"
    start = current.find("## 特性清单与版本计划")
    end_marker = "\n\n---\n\n## 参与共建"
    end = current.find(end_marker, start)
    if start < 0 or end < 0:
        raise RuntimeError("README capability section markers were not found")
    return f"{current[:start]}{block}{current[end:]}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail when generated files are stale",
    )
    args = parser.parse_args()
    scenarios = load_scenarios()
    matrix = render_matrix(scenarios)
    readme = README_PATH.read_text(encoding="utf-8")
    expected_readme = updated_readme(readme, render_readme_block(scenarios))
    if args.check:
        stale = []
        if not MATRIX_PATH.exists() or MATRIX_PATH.read_text(encoding="utf-8") != matrix:
            stale.append(str(MATRIX_PATH.relative_to(ROOT)))
        if readme != expected_readme:
            stale.append(str(README_PATH.relative_to(ROOT)))
        if stale:
            print("stale generated capability metadata: " + ", ".join(stale))
            return 1
        print(f"capability matrix is current ({len(scenarios)} scenarios)")
        return 0
    MATRIX_PATH.write_text(matrix, encoding="utf-8", newline="\n")
    README_PATH.write_text(expected_readme, encoding="utf-8", newline="\n")
    print(f"generated capability matrix for {len(scenarios)} scenarios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
