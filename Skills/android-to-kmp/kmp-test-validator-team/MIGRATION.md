# Migration: kmp-test-validator → kmp-test-validator-team

## Source Skill

**Name**: kmp-test-validator  
**Type**: Single-agent skill (controller support skill registry)  
**Location**: `skills/kmp-test-validator/`

## Conversion Rationale

When a single agent runs the kmp-test-validator skill, it systematically:

1. **Skips quality gates** — Single agents tend to continue running tests even when build gate fails, because "the user wants results"
2. **Blurs stage boundaries** — Single agents may directly modify upstream validation plan during remediation, instead of re-running per contract
3. **Omits workspace state refresh** — Single agents tend to skip state refresh steps because they "seem unimportant"
4. **Converges to simplified paths** — When encountering blockers, single agents tend to report failure directly instead of trying to rerun other nodes to resolve

By converting 9 node skills into independent roles with enforced quality gates and stage boundaries, the team ensures validation workflow completeness and reliability.

## Pattern Selection

**Pattern**: C (Specialization Pipeline)

**Justification**:
- 9 sequential stages with explicit handoff contracts
- Quality gates between stages (build gate must pass before tests)
- Each stage has bounded responsibility and output schema
- Single agents blur stage boundaries; separate roles enforce them

## Role Mapping

| Source Node Skill | Target Role | Responsibility |
|---|---|---|
| validation-workspace-state | workspace-state-keeper | Maintain workflow state ledger |
| validation-input-contract | input-contract-validator | Verify migration scenario |
| android-kmp-fidelity-audit | fidelity-auditor | Compare Android vs KMP |
| kmp-validation-plan | validation-planner | Discover KMP structure |
| build-preview-gate | build-gate-keeper | Execute build gate |
| test-case-decomposition | test-decomposer | Decompose test cases |
| test-execution | test-executor | Execute tests |
| validation-remediation | remediator | Apply fixes |
| validation-report | report-synthesizer | Synthesize final report |

## What the Team Adds

1. **True sequential execution** — 9 isolated agents instead of 1 agent role-playing 9 stages
2. **Enforced quality gates** — Each gate has explicit pass/fail criteria; stages refuse to run if gates fail
3. **Stage isolation** — Each role has `**Forbidden**: do NOT redo upstream work` boundary
4. **Resource accounting** — `bind.md` makes token/time costs explicit per stage
5. **Workspace state discipline** — Dedicated role ensures state is always refreshed

## Files Created

```
kmp-test-validator-team/
├── SKILL.md                    # Entry point with roles[] frontmatter
├── workflow.md                 # Mermaid diagram + 10-step protocol
├── bind.md                     # Resource limits + failure handling
├── dependencies.yaml           # External skills/tools
└── roles/
    ├── workspace-state-keeper.md
    ├── input-contract-validator.md
    ├── fidelity-auditor.md
    ├── validation-planner.md
    ├── build-gate-keeper.md
    ├── test-decomposer.md
    ├── test-executor.md
    ├── remediator.md
    └── report-synthesizer.md
```

## Validator Result

```
[PASS] 0 warning(s), 0 error(s).
```

## Usage

The new Teamskill is triggered the same way as the original skill:

> Use when validating Android-to-KMP migration output after migration report indicates `ready_for_validation`.

The key difference is that the team enforces stage boundaries and quality gates that a single agent might skip.
