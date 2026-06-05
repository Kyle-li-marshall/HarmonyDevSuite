# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 4 | Phase 1 runs 4 foundation analysts in parallel |
| `total_wall_clock_budget` | 30 min | Upper bound for full analysis including all phases |
| `total_token_budget` | 500k tokens | Budget across all 7 roles; prevents one analyst from exhausting context |
| `per_phase_wall_clock` | 10 min per phase | Each phase should complete within 10 minutes |
| `per_role_token_budget` | 70k per role | Symmetric allocation for each analyst |

## Behavioral Constraints

- **Leader-as-orchestrator only**: the Leader dispatches teammates and integrates outputs into SPEC. The Leader does NOT perform analysis, write node artifacts, or substitute any role's work.
- **Phase isolation**: Each phase MUST NOT modify upstream phase outputs — only read and build upon them.
- **Parallel isolation in Phase 1**: The 4 foundation analysts run in parallel and MUST NOT see each other's output during their work — isolation ensures independent analysis.
- **Sequential dependency enforcement**: Phase 2/3/4 roles MUST receive outputs from their declared dependencies. Leader MUST NOT dispatch a role until all its dependencies have completed successfully.
- **Quality gate enforcement**: Each phase transition requires a quality gate pass. Failed gates trigger explicit halt and user notification — no silent degradation.
- **Source path discipline**: Every claim in node outputs MUST cite source file paths. Claims without evidence MUST be marked as "assumption" or "unknown".
- **No code modification**: This is an analysis-only skill. No role may modify source code in any way.

## Failure Handling

### (a) Teammate failure

| Failure mode | Response |
|---|---|
| Teammate timeout | Retry once (single retry only). On 2nd timeout, mark role's section in the Final Report as `[ROLE MISSING — teammate timed out]` and proceed with remaining phases if dependencies allow. |
| Malformed teammate output (does not match Output Schema) | Re-dispatch with the schema explicitly inlined and a "your previous output was malformed" preamble. Max 1 retry. On 2nd malformed output, mark as `[ROLE MISSING — malformed output]` and proceed if dependencies allow. |
| Teammate returns `BLOCKED` verdict | Halt the pipeline. Surface the blocking reason to user. Do NOT proceed to dependent phases. |
| Teammate returns `PARTIAL` verdict | Proceed to dependent phases. Flag the partial coverage in verification.md. |

### (b) Input over-scale degradation

| Trigger condition | Degraded mode |
|---|---|
| Project size > 500k LOC | Warn user. Reduce to Phase 1 only (foundation analysis). Skip Phases 2-4. Generate partial SPEC with explicit scope limitation. |
| Module count > 20 | Warn user. Focus on main app module only. Document excluded modules in verification.md. |
| API count > 100 | Warn user. Sample top 50 most-used APIs. Document sampling approach in api-analyst output. |
| Resource count > 1000 | Warn user. Focus on resources referenced in code. Document excluded resources in resource-analyst output. |

### Escalation rules

- If any Phase 1 role returns `[ROLE MISSING]`, the run is **DEGRADED** — proceed with available foundation outputs, flag missing coverage in verification.md.
- If Phase 2/3/4 dependencies are missing, **HALT** — cannot proceed without required inputs. Emit partial report with explicit "HALTED: missing dependencies" header.
- If `total_wall_clock_budget` is exceeded, halt all in-flight teammates, emit whatever partial outputs exist, and tag the report `INCOMPLETE: budget exceeded`.
- If `total_token_budget` is exceeded mid-run, halt new dispatches, allow in-flight to complete, emit partial report tagged `INCOMPLETE: token budget exceeded`.
- If 50%+ of roles return `[ROLE MISSING]` or `BLOCKED`, the run is **FAILED** — emit a partial report with explicit "FAILED: insufficient role coverage" header and surface to user.
