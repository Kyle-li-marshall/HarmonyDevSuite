# Feature Tree Scope

Read this reference during pre-flight when a `feature_tree.json` artifact is available or when the user selects a page/function group from an application feature tree.

## Purpose

`feature_tree.json` is the user-facing selectable feature tree. In the current workflow this node may be mocked: the tree can be produced by an external generator or supplied as an existing artifact. The migration orchestrator consumes it; it does not need to implement feature discovery itself.

The tree is a scope-selection artifact, not a replacement for source analysis, `ui_tree.json`, `ui_parity_matrix.json`, or `logic_behavior_contract.json`.

## Required Artifacts

When feature-tree scoping is used, store:

```text
.a2c/kmp-migration/nodes/preflight/feature_tree.json
.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json
.a2c/kmp-migration/nodes/preflight/scope_binding.json
```

`feature_tree.json` is the display/input tree. `feature_scope_selection.json` is the internal selection contract generated after user selection. `scope_binding.json` is the execution boundary contract generated before Phase 1; downstream analysis, migration, and validation must treat it as the scoped hard boundary.

## Tree Semantics

- Any node with `children` is a selectable group.
- Any node without `children` is a feature leaf, regardless of `level`. Do not assume exactly four levels; valid trees may contain L3, L4, L5, or deeper leaves.
- A selected non-leaf node expands to all descendant feature leaves.
- A selected leaf node expands to that single feature.
- Parent/group nodes are not independently implemented unless source evidence maps them to a route, page, tab, menu, navigation shell, or reusable UI component.

Expected useful fields:

- `name`
- `level`
- `source_files` for group nodes when available
- `source_file` for leaf nodes
- `raw_identifier` for leaf source anchors
- `children`

Missing optional fields do not block the tree gate if the leaf has enough evidence to locate source code through `source_file` and `raw_identifier`.

## Feature Scope Selection

`feature_scope_selection.json` must include:

```json
{
  "selectedPath": ["查询中心", "教务", "成绩"],
  "selectionMode": "tree_subtree",
  "featureTreePath": ".a2c/kmp-migration/nodes/preflight/feature_tree.json",
  "expandedFeatures": [
    {
      "featureKey": "stable key derived from path/source_file/raw_identifier",
      "path": ["查询中心", "教务", "成绩", "成绩搜索过滤"],
      "name": "成绩搜索过滤",
      "level": "L4",
      "sourceFile": "app/src/main/java/.../GradeUI.kt",
      "rawIdentifier": "GradeScreen/CustomTextField/courseName.contains/lessonCode.contains"
    }
  ],
  "sourceFiles": ["app/src/main/java/.../GradeUI.kt"],
  "featureCount": 1
}
```

`featureKey` may be generated at selection time. It must be stable enough within the migration run to link Phase 1 analysis, Phase 2 implementation status, Phase 3 validation cases, and final reporting.

## Scope Binding

`scope_binding.json` narrows the selected feature tree contract into source-backed execution inputs. It must include selected paths, expanded feature leaves, primary source files, direct parent navigation/context, raw identifiers, and classified direct dependencies such as UI owners, adapter owners, ViewModels, repositories, and resources.

Phase 1 may inspect only files listed in `scope_binding.json` plus newly discovered direct dependencies that are recorded with source evidence and reason. It must not scan or migrate unrelated sibling pages simply because they share the same parent feature-tree node.

If `featureCount` is large, the binding may mark `scopeMode: too_broad_review_recommended`; this is a warning that the selected tree node is no longer a small incremental slice, not permission to skip the gate.

## Downstream Rules

- Phase 1 must map every selected feature leaf to source-backed UI, behavior, data, resource, API, or platform evidence, or mark it `unresolved_feature_mapping` with impact.
- When `scope_binding.json` exists, Phase 1 must use it as the hard read boundary and record any necessary expansion with evidence.
- `raw_identifier` entries are source anchors. Use them to locate likely owners, UI nodes, behavior bindings, data fields, and navigation targets, but verify against source code before marking mappings confirmed.
- Phase 2 must preserve feature status as `implemented`, `reused_existing`, `blocked`, `out_of_scope`, or `accepted_difference`.
- Phase 2 must implement only selected feature leaves plus required ancestor context and direct dependencies recorded in `scope_binding.json`.
- Phase 3 must generate or map validation cases from selected feature leaves plus `ui_parity_matrix.json` and `logic_behavior_contract.json`.
- Phase 3 defaults to scoped fast validation unless shared platform wiring, platform actuals, or final completion status require full target validation.
- Final reports must summarize selected feature coverage and unresolved selected features.
