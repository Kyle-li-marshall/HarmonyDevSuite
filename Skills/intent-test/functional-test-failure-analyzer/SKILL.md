---
name: functional-test-failure-analyzer
description: Use when functional UI tests contain FAIL results and remediation needs evidence from HTML/JSON reports, agent logs, layouts, or screenshots before code changes.
---

# Functional Test Failure Analyzer

## Purpose

Convert each failed UI test from a generic result into evidence-backed repair context. Analyze before editing product code. Do not control loop count or rewrite test results.

## Inputs

Read `functional_fix_request.json`. For every `failedCases[].reportDir`, recursively locate:

- the newest test report `.json` and `.html`;
- `agent.log` files;
- `layout/step_*.json` files around the failed step;
- screenshots or other image evidence when present;
- the original case fields in `task_results.jsonl`.

Prefer structured JSON and logs for facts. Use HTML to fill missing conclusions. Never infer actual UI state from the generic reason `HTML报告显示失败`.

## Analysis

For each failed case:

1. Reconstruct the last successful action and first failed assertion.
2. Record expected and actual behavior with direct artifact paths.
3. Classify as `PRODUCT_DEFECT`, `TEST_DEFECT`, `ENVIRONMENT_FAILURE`, or `UNDETERMINED`.
4. Identify suspected target files only when source or navigation evidence supports them.
5. Limit `suggestedFixScope` to the failed feature and its direct dependencies.

Do not edit application code until both required analysis artifacts are written.

## Required Outputs

Write beside `functional_fix_request.json`:

- `functional_failure_analysis.json`
- `functional_failure_analysis.md`

JSON schema:

```json
{
  "schemaVersion": 1,
  "cases": [{
    "caseId": "INT001",
    "verdict": "PRODUCT_DEFECT",
    "failedStep": 4,
    "lastSuccessfulAction": "opened Settings",
    "expected": "Content entry is visible",
    "actual": "Content entry is absent",
    "evidence": {
      "htmlReport": "absolute path",
      "jsonReport": "absolute path",
      "agentLogs": ["absolute path"],
      "layouts": ["absolute path"],
      "screenshots": ["absolute path"]
    },
    "suspectedTargetFiles": [],
    "suggestedFixScope": "settings content navigation",
    "confidence": 0.9
  }]
}
```

Every path must exist. Use `null` or an empty list when evidence is unavailable. The Markdown file must summarize the same verdicts and evidence without adding unsupported claims.

## Repair Handoff

Only `PRODUCT_DEFECT` cases may drive migration edits. Report other classifications as unresolved and do not compensate for them by changing product behavior. After repair, preserve both analysis files for loop reporting.
