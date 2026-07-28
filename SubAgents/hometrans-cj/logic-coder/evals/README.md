# logic-coder eval fixtures

This directory contains lightweight fixtures for manually validating the
Cangjie `logic-coder` agent without running the full HomeTrans pipeline.

## What This Checks

Use these fixtures to verify that `logic-coder`:

- reads a narrowed HomeTrans `plan.md` first
- calls `agents/logic-coder/scripts/cangjie_context_query.py`
- reads the generated `rules_file`
- uses Context7 as the default rule provider, unless `x2cj_local` is selected
  explicitly for offline comparison
- edits only the plan-approved Cangjie file
- replaces a Cangjie stub without inventing mocks or helper layers
- writes `commit-info.md` on success or `issues.md` for a real blocker

The fixture is intentionally small. It is not a full pipeline eval for
`logic-context-builder`, `review-fixer`, or project scaffolding.

## Prepare A Workdir

From the repository root:

```bash
python3 agents/logic-coder/evals/prepare_eval.py \
  --case simple-method \
  --workdir /tmp/hometrans-logic-coder-simple
```

The primary Context7 library is
`CONTEXT7_LIBRARY_ID=/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`
(fixed in `cangjie_context_query.py`). Pass `--context7-library-id <id>` only
to override it for a comparison run.

The script copies the fixture and renders:

```text
/tmp/hometrans-logic-coder-simple/
  source-java/
  cangjie-project/
  output/
    plan.md
    cangjie-context-request.json
```

## Script-Layer Check

Default Context7 provider:

Run the context query wrapper directly:

```bash
python3 agents/logic-coder/scripts/cangjie_context_query.py \
  --request /tmp/hometrans-logic-coder-simple/output/cangjie-context-request.json \
  --out-dir /tmp/hometrans-logic-coder-simple/output/cangjie-context-1
```

Expected result:

- `cangjie-context-result.json` is written.
- The primary library is `CONTEXT7_LIBRARY_ID=/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb` (fixed in code), so no env var is needed. If Context7
  returns relevant snippets, `status` should be `ok` or `partial_ok`, and
  `rules_file` should exist.
- If `CONTEXT7_API_KEY` is required by the backend and missing/invalid, `status`
  should be `provider_failed` with a `context7_*` `failure_kind`.

Explicit local x2cj comparison:

```bash
python3 agents/logic-coder/evals/prepare_eval.py \
  --case simple-method \
  --workdir /tmp/hometrans-logic-coder-simple-local \
  --provider x2cj_local

python3 agents/logic-coder/scripts/cangjie_context_query.py \
  --request /tmp/hometrans-logic-coder-simple-local/output/cangjie-context-request.json \
  --out-dir /tmp/hometrans-logic-coder-simple-local/output/cangjie-context-1
```

If Java 17+ is available, local x2cj `status` should be `ok` or `partial_ok`.
If the local Java runtime is too old for x2cj's analyzer jar, `failure_kind`
should be `java_runtime_too_old`.

## Agent-Layer Check

Invoke `logic-coder` with:

```text
plan_file=/tmp/hometrans-logic-coder-simple/output/plan.md
java_project_dir=/tmp/hometrans-logic-coder-simple/source-java
cangjie_project_dir=/tmp/hometrans-logic-coder-simple/cangjie-project
output_path=/tmp/hometrans-logic-coder-simple/output
plugin_path=<repo root>
```

Then compare the run with `simple-method/expected.md`.

Do not require exact generated Cangjie text. Treat this as a contract eval:
the observable behavior and file boundaries matter more than a byte-for-byte
translation.
