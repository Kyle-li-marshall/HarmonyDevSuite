# Migration: android-to-kmp-migrator → android-to-kmp-migrator-team

## Source Skill

**Name**: android-to-kmp-migrator
**Type**: Single-agent controller skill with 20 node skill specs
**Location**: `skills/android-to-kmp-migrator/`

## Conversion Rationale

The original `android-to-kmp-migrator` skill defined 20 node skill specs with a complex 13-step dispatch order, but ran as a single-agent controller. This caused several failure modes:

1. **Skipped review/fix loops**: A single agent tends to skip the review/fix cycle after implementation because "it looks done"
2. **Blurred stage boundaries**: Without enforced gates, implementation nodes would drift into preparation work
3. **No parallel execution**: The 5 preparation tasks (theme, resources, navigation, platform API, state model) could run in parallel but were executed serially
4. **Quality gate bypass**: Validation checks could be skipped or their failures silently ignored

## Conversion Result

**Name**: android-to-kmp-migrator-team
**Type**: Teamskill (multi-role)
**Pattern**: C+B (Specialization Pipeline + Parallel Decomposition)
**Roles**: 12

### Role Mapping

| Original Node(s) | Teamskill Role |
|---|---|
| Migration workspace state | workspace-state-manager |
| Legacy SPEC delta review | spec-reviewer |
| Target project understand | target-analyst |
| Migration alignment | migration-aligner |
| Dependency resolution | dependency-resolver |
| Theme + Resource + Navigation + Platform API + State model | preparation-coordinator (parallel) |
| UI mockup implementation | ui-implementer |
| Dataflow logic implementation | logic-implementer |
| Module/node migration review + fix | review-fixer |
| Source set + API parity + UI fidelity + Build check | validation-gate |
| PRD completion check | completion-checker |
| Migration report | report-generator |

### What the Team Adds

1. **True parallelism**: The 5 preparation tasks now run concurrently via preparation-coordinator
2. **Enforced quality gates**: Each stage transition has explicit pass/fail criteria
3. **Review/fix loops**: The review-fixer role enforces re-review after every fix
4. **Failure routing**: Validation failures are routed to responsible nodes with actionable context
5. **Resource accounting**: bind.md makes the token and time costs explicit
6. **Anti-overlap boundaries**: Each role has explicit Forbidden/Mandatory constraints

## Files Created

| File | Purpose |
|---|---|
| SKILL.md | Entry point with frontmatter and workflow overview |
| workflow.md | Mermaid diagram, detailed steps, quality gates, final report format |
| bind.md | Resource constraints, behavioral constraints, failure handling |
| dependencies.yaml | External skills and tools required |
| roles/*.md (12 files) | Per-role identity, success criteria, output schema, inline persona |

## Usage

The Teamskill is invoked the same way as the original skill, but now executes as a coordinated multi-role team:

```
Use android-to-kmp-migrator-team when migrating a Legacy Android codebase to Kotlin Multiplatform.
```

The controller (Leader) orchestrates the 12 roles according to the workflow defined in workflow.md, enforcing quality gates and routing failures to responsible nodes.
