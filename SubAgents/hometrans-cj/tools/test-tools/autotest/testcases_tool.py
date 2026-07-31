#!/usr/bin/env python3
"""Generate or validate testcases.json for the Self-Testing Agent.

Subcommands:
    generate <input-json> <output-json> [--validate]
        Rewrite app_name → bundle_name and compose `test_steps` strictly
        ("动作：..." / "预期结果：..."). Optionally re-validate the output.

    validate <testcases-json>
        Check a `testcases.json` (array of cases) against the schema in
        `testcases_schema.md`. Exit 0 = PASSED, exit 1 = FAILED.

The forbidden-strings and section-header rules live in this file as the single
source of truth — generate enforces them at write time, validate re-checks them
on existing files.
"""

import argparse
import json
import os
import re
import sys

# Ensure UTF-8 output on Windows
os.environ.setdefault("PYTHONIOENCODING", "utf-8")


# =============================================================================
# Shared schema invariants — used by both generate and validate
# =============================================================================

# Substrings that must not appear anywhere in `test_steps`. Keep the validator
# in lock-step with the generator: anything that the generator refuses to emit
# must also be rejected by the validator.
FORBIDDEN_STRINGS = ("前置条件", "Spec:", "Scenario:", "ability_name:", "module_name:")

# `test_steps` must contain only the two lines starting with `动作：` and
# `预期结果：`. `【…】` section headers (e.g. 【说明】, 【待测应用信息】) are forbidden.
SECTION_HEADER_RE = re.compile(r"【(.+?)】")

REQUIRED_LINES = ("动作：", "预期结果：")

TEST_STEPS_TEMPLATE = """\
动作：{actions}
预期结果：{expected_results}"""


# =============================================================================
# Generate
# =============================================================================

def rewrite_app_name(text: str, app_name: str, bundle_name: str) -> str:
    """Safety net: replace remaining app_name references with bundle_name."""
    if app_name and app_name in text:
        text = text.replace(app_name, bundle_name)
    return text


def compose_test_steps(app_name: str, bundle_name: str,
                       actions: str, expected_results: str) -> str:
    """Compose a compliant test_steps string with only 动作 and 预期结果."""
    rewritten_actions = rewrite_app_name(actions, app_name, bundle_name)
    rewritten_expected = rewrite_app_name(expected_results, app_name, bundle_name)

    test_steps = TEST_STEPS_TEMPLATE.format(
        actions=rewritten_actions,
        expected_results=rewritten_expected,
    )
    # Final safety: rewrite once more in case app_name only became visible after composition.
    test_steps = rewrite_app_name(test_steps, app_name, bundle_name)

    for forbidden in FORBIDDEN_STRINGS:
        if forbidden in test_steps:
            raise ValueError(
                f"FATAL: forbidden string '{forbidden}' found in generated test_steps. "
                f"This is a bug in testcases_tool.py."
            )
    for section in SECTION_HEADER_RE.findall(test_steps):
        raise ValueError(
            f"FATAL: unexpected section header 【{section}】 in generated test_steps. "
            f"test_steps should only contain 动作 and 预期结果."
        )
    return test_steps


def generate(input_data: dict) -> list[dict]:
    """Generate compliant testcases array from input data."""
    bundle_name = input_data["bundle_name"]
    app_name = input_data["app_name"]
    cases = input_data["cases"]

    result = []
    for case in cases:
        test_steps = compose_test_steps(
            app_name=app_name,
            bundle_name=bundle_name,
            actions=case["actions"],
            expected_results=case["expected_results"],
        )
        result.append({
            "case_name": case["case_name"],
            "bundle_name": bundle_name,
            "app_name": app_name,
            "test_steps": test_steps,
        })
    return result


# =============================================================================
# Validate
# =============================================================================

def validate_testcases(filepath: str) -> list[str]:
    """Return a list of validation error messages. Empty list means PASSED."""
    with open(filepath, "r", encoding="utf-8") as f:
        cases = json.load(f)

    if not isinstance(cases, list):
        return ["Root element is not a JSON array"]

    errors: list[str] = []
    for i, c in enumerate(cases):
        ts = c.get("test_steps", "")
        name = c.get("case_name", f"case_{i}")
        app_name = c.get("app_name", "")
        bundle_name = c.get("bundle_name", "")
        prefix = f"Case {i + 1} [{name}]"

        # Required lines
        for required in REQUIRED_LINES:
            if required not in ts:
                errors.append(f"{prefix}: MISSING {required} line")

        # Forbidden substrings (single source of truth shared with the generator)
        for forbidden in FORBIDDEN_STRINGS:
            if forbidden in ts:
                errors.append(f"{prefix}: CONTAINS {forbidden} (must be excluded)")

        # Forbidden section headers
        for section in SECTION_HEADER_RE.findall(ts):
            errors.append(
                f"{prefix}: CONTAINS unexpected section header 【{section}】 "
                f"(test_steps should only contain 动作 and 预期结果)"
            )

        # App name must be rewritten to bundle_name
        if app_name and bundle_name and app_name != bundle_name and app_name in ts:
            errors.append(
                f"{prefix}: test_steps contains app_name '{app_name}' instead of bundle_name "
                f"'{bundle_name}'. All app name references in test_steps must use bundle_name."
            )

    return errors


# =============================================================================
# CLI
# =============================================================================

def cmd_generate(args) -> None:
    with open(args.input, "r", encoding="utf-8") as f:
        input_data = json.load(f)

    testcases = generate(input_data)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(testcases, f, ensure_ascii=False, indent=2)

    print(f"Generated {len(testcases)} test cases -> {args.output}")

    if args.validate:
        errors = validate_testcases(args.output)
        if errors:
            print("VALIDATION FAILED:")
            for e in errors:
                print(f"  [FAIL] {e}")
            sys.exit(1)
        print(f"VALIDATION PASSED: all {len(testcases)} cases conform to the schema")


def cmd_validate(args) -> None:
    errors = validate_testcases(args.path)
    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        sys.exit(1)
    with open(args.path, "r", encoding="utf-8") as f:
        cases = json.load(f)
    print(f"VALIDATION PASSED: all {len(cases)} cases have correct test_steps format")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate or validate testcases.json for the Self-Testing Agent."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="Generate compliant testcases.json from an extracted input")
    p_gen.add_argument("input", help="Path to the extracted input JSON")
    p_gen.add_argument("output", help="Path to write the compliant testcases.json")
    p_gen.add_argument("--validate", action="store_true",
                       help="After writing, re-validate the output against the schema")
    p_gen.set_defaults(func=cmd_generate)

    p_val = sub.add_parser("validate", help="Validate an existing testcases.json against the schema")
    p_val.add_argument("path", help="Path to the testcases.json to validate")
    p_val.set_defaults(func=cmd_validate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
