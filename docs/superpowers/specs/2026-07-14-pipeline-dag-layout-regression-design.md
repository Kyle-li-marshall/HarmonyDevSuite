# Pipeline DAG Layout Regression Fix

## Problem

Adding explicit `depends_on` relationships to the benchmark pipeline switches
`PipelineFlow` from Dagre layout to a scenario-specific manual layout. That
manual layout only recognizes the incremental migration and test node IDs. All
unrecognized nodes receive the same fallback position, so benchmark setup,
normalization, and scoring nodes overlap and their edges cross the graph.

## Design

Select layout by graph shape instead of merely checking whether any dependency
exists:

- Use the existing manual layout only when both the `test-design` and
  `test-execution` branch nodes are present.
- Use Dagre for ordinary dependency DAGs, including the benchmark pipeline.
- Keep loop edges excluded from Dagre ranking as they are today.

This preserves the intentional two-row test workflow while making ordinary DAG
layout resilient to new node IDs.

## Verification

Extract the layout-strategy predicate into a small TypeScript module and cover
it with a regression test that verifies:

- a benchmark-style dependency chain selects Dagre;
- the existing test branch selects manual layout;
- node order alone does not force manual layout.

Run the focused regression test and the frontend production build. No backend,
pipeline execution, or task-state behavior changes are included.
