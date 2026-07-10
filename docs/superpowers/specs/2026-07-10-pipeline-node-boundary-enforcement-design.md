# Pipeline Node Boundary Enforcement Design

## Problem

The incremental Android-to-KMP pipeline launches each visible node as a separate agent call, but a user-edited full-pipeline prompt is currently passed unchanged to every call. During `diff-analyze`, that prompt exposes Phase 2 implementation instructions and tells the agent to treat visible nodes as orchestrator phases rather than independent execution boundaries. The analyzer can therefore edit KMP source files while the task state remains `diff-analyze`.

## Required behavior

- Every agent call receives the global migration contract plus an explicit current-node execution boundary.
- The agent must execute only the current node and must not activate or perform later phases.
- `diff-analyze` may read Android and target sources and may write task analysis artifacts.
- `diff-analyze` must not create, edit, delete, or rename target project source files.
- `incremental-migrate` remains the first node allowed to change target source files.
- A boundary violation fails the current node and task and reports the changed target files.

## Design

### Node-scoped prompt

Before calling `AgentRunner.run_e2e`, the pipeline service derives a node-scoped prompt from the generated single-node prompt. User-selected feature scope is retained. Relevant global contracts remain available through the generated KMP prompt and project-local skills, but the full user-edited multi-step execution pipeline is not used as the executable prompt for an individual node.

The generated prompt includes a `CURRENT NODE EXECUTION BOUNDARY` section containing the node ID, skill, allowed responsibility, and an instruction to stop after producing that node's artifacts. For analysis nodes it explicitly prohibits target source mutation and Phase 2 implementation.

### Target source mutation guard

Immediately before `diff-analyze`, the service snapshots target source files using relative path, size, and content digest. It excludes generated/build/output/cache/VCS directories and task artifact roots. After the agent exits, the service compares the snapshot with the current tree.

Created, modified, deleted, or renamed source files are boundary violations. Permitted analysis artifacts outside the source tree do not trigger the guard. On violation, the service:

1. marks `diff-analyze` failed;
2. marks the task failed;
3. records a concise error containing the changed relative paths;
4. broadcasts the existing failure events;
5. does not revert user or agent files automatically.

Not reverting is intentional: the platform must not destroy pre-existing user work, and the evidence remains available for review.

## Failure and cancellation behavior

The mutation check runs when the agent completes normally or raises. Cancellation keeps the existing task cancellation behavior. If both agent execution and the boundary check fail, the original execution error is retained with the boundary violation appended when possible.

## Tests

- A node-scoping test proves a full pipeline custom prompt is not passed verbatim to `diff-analyze` and that the generated prompt contains the current-node boundary.
- A mutation-guard test writes a target source file during `diff-analyze` and expects node/task failure with the file path in the error.
- A control test writes an allowed analysis artifact and expects no boundary failure.
- Existing migrate/validate concurrency and full backend tests remain green.
