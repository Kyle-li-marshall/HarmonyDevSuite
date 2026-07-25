---
name: autotest-agent
description: Run the repository AutoTestAgent for a declared test-execution workflow node.
---

# AutoTest Agent Bridge

Use the checked-in `SubAgents/AutoTestAgent-master` implementation to execute the
test intent or test-case input named in the prompt.

- Verify the device and HAP prerequisites before execution.
- Never fabricate device interaction, screenshots, pass counts, or reports.
- Preserve the AutoTestAgent raw report under the declared node output directory.
- Write the declared `result` output as valid JSON containing the real command,
  device, case totals, pass/fail counts, report paths, and blocking reason.
- Emit structured JSON progress lines during setup, execution, attribution, and
  report generation.
- Fail when required device or application prerequisites are unavailable.
