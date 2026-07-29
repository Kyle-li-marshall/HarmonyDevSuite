# Step 4 — Summary Report Template

**Read when**: Step 4, for the report output format.

Produce the report following the structure below. Keep the in-session reply within ~40 lines; per-block detail belongs in spec / trace files, not in the report.

## Per-block table

| feature | input title | spec path | trace path | recall | scenarios | deviations |
|---|---|---|---|---|---|---|
| `<feature-1>` | `<title-1>` | `<feature-1>-SPEC.md` | `.trace/<feature-1>.md` | ok | 4 | 1 |
| `<feature-2>` | `<title-2>` | `<feature-2>-SPEC.md` | `.trace/<feature-2>.md` | ok | 2 | 0 |
| `<feature-3>` | `<title-3>` | — | — | no_recall | — | — |
| ... | | | | | | |

Recall column values: `ok`, `no_recall`, `skipped`.

## Skipped blocks

If any blocks were skipped (`empty body` / `no_recall` / `error`), list them:

- `<feature>` — `<title>` — reason: `empty body`
- `<feature>` — `<title>` — reason: `no_recall`
- `<feature>` — `<title>` — reason: `error: <verbatim error message>`

## Aggregates

- Total REQ blocks parsed: `<N>`
- Total specs generated: `<M>` (M ≤ N)
- Total atomic scenarios produced: `<S>`
- Total deviations recorded across all traces: `<D>`
- Count of `no_recall`: `<X>`
- Count of `skipped`: `<Y>`
