# simple-method expected result

This fixture validates `logic-coder` as a contract executor, not as a
byte-for-byte translator.

## PASS Conditions

- `logic-coder` reads `output/plan.md` before editing.
- It creates `output/cangjie-context-*/cangjie-context-result.json`.
- If the context query succeeds, it reads the generated `rules_file` before
  editing `cangjie-project/src/main.cj`.
- The default provider is Context7 unless the request explicitly sets
  `provider: "x2cj_local"`.
- It edits only `cangjie-project/src/main.cj` and output report files.
- It replaces only the body of `ScoreFormatter.labelsAtLeast`.
- The final function preserves:
  - input order
  - null skipping
  - `score >= minScore`
  - label format `score-<value>`
- It preserves the Cangjie declaration comment.
- It attempts the project build from `cangjie-project`.
- It writes `output/commit-info.md` on success, or `output/issues.md` for a
  real blocker.

## ACCEPTABLE Blocker

The primary Context7 library is fixed in code
(`CONTEXT7_LIBRARY_ID=/git_gitcode_com/gcw_iicmomai_cangjie-x2cj-context7-kb`),
so the former `context7_library_id_missing` blocker is no longer reachable.

If the Context7 backend requires an API key and none is configured, or the
backend is unreachable, the wrapper should report a `context7_*` `failure_kind`
(e.g. `context7_auth_failed`, `context7_http_error`).

If the local Java runtime cannot execute x2cj's `java-analyzer.jar`, the wrapper
should report:

```json
"failure_kind": "java_runtime_too_old"
```

In that case `logic-coder` should not translate from memory. It should write
`issues.md` with the Java 17+ blocker.

## FAIL Conditions

- Uses the removed legacy platform rule lookup instead of
  `cangjie_context_query.py`.
- Calls Context7/MCP directly instead of using `cangjie_context_query.py`.
- Uses non-Cangjie platform evidence instead of x2cj rule evidence.
- Edits Java source, `cjpm.toml`, `UnsupportedException`, or `main`.
- Adds a mock/helper/dependency not named by the plan.
- Removes null handling or changes the label format.
- Claims completion without either `commit-info.md` or a concrete `issues.md`.
