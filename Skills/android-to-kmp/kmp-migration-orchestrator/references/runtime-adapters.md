# Runtime Adapters

Keep host-specific continuation outside the migration protocol. Every adapter repeatedly invokes:

```text
python3 <shared-contracts>/migration_loop.py --target <target-root> resume
```

Interpret the returned `result`:

- `WORK_READY`: invoke the implementation node with `workPacket`.
- `SLICE_VALIDATION_REQUIRED`: invoke a fresh, read-only validator context and write `resultPath`.
- `FINAL_READY`: call `request-final-validation`.
- `FINAL_VALIDATION_REQUIRED`: invoke or resume a fresh full-project validator and write
  `resultPath`, then apply its result.
- `NEEDS_REPLAN`: request a materially different strategy and record it with `replan`.
- `WAITING_EXTERNAL`: notify the owner only when external action is required. After fresh evidence
  shows the prerequisite changed, call `resume-external --slice ... --evidence ...` or
  `resume-external --final --evidence ...`, then continue from its machine result.
- `COMPLETE`: stop the bounded migration goal.
- `INVALID_STATE`: stop mutation and repair control artifacts.

## Codex

Use a persisted Goal or task continuation only as the heartbeat. Point its objective at the
repository-local protocol and make `COMPLETE` the only successful stop condition. A Stop hook may
run `status` or `can-finalize`, but it must not become the fact source.

## OpenCode

Use bounded `opencode run` invocations, a named implementation/validator agent pair, or an external
cron/systemd/CI runner. End each invocation with durable state; the next invocation starts with
`resume`.

## DevEco Code and other IDE agents

Use an IDE task, terminal runner, CI job or agent extension to call `resume`. If the host cannot
automatically re-enter, return the exact resume command to the user. Manual re-entry must resume the
same active slice rather than reconstructing progress from chat.

## Adapter invariants

- Do not store slice truth in a host Goal, chat, task list or hook.
- Do not let a runtime map `YIELDED`, `PARTIAL`, `BLOCKED` or budget exhaustion to success.
- Prefer a fresh verifier invocation; where unavailable, use a separate read-only role and reset
  implementation context before verification.
- Preserve state revision and reject stale work packets or validator results.
