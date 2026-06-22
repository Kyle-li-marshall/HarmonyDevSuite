from __future__ import annotations
import asyncio
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from models.models import PipelineNode, CodingAgentType
from services.agent_status_service import AgentStatusService


class AgentRunner:
    SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
    SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"

    def __init__(self, coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE):
        self.coding_agent_type = coding_agent_type

    def _ts(self) -> str:
        return datetime.now().strftime('%H:%M:%S')

    def _agent_available(self) -> tuple[bool, str | None]:
        if self.coding_agent_type == CodingAgentType.OPENCODE:
            path = shutil.which("opencode")
            return (path is not None, path)
        elif self.coding_agent_type == CodingAgentType.JIUWENSWARM:
            conda_path = AgentStatusService._find_conda()
            if not conda_path:
                return (False, None)
            return (True, conda_path)
        elif self.coding_agent_type == CodingAgentType.CLAUDE:
            path = shutil.which("claude")
            return (path is not None, path)
        return (False, None)

    def _build_agent_cmd(self, extra_args: list[str]) -> list[str]:
        """Build the command args for running the coding agent."""
        if self.coding_agent_type == CodingAgentType.JIUWENSWARM:
            conda_path = AgentStatusService._find_conda()
            return [conda_path, "run", "-n", "jiuwenclaw", "jiuwenswarm-start"] + extra_args
        elif self.coding_agent_type == CodingAgentType.CLAUDE:
            claude_path = shutil.which("claude")
            cmd = [claude_path, "-p", "--output-format", "stream-json", "--dangerously-skip-permissions", "--verbose"]

            # System-level instructions that override skill-level behavior
            system_prompt = (
                "IMPORTANT TOOL RULES: "
                "1) You MUST always call Read on a file path before using Write on it, "
                "even if the file does not exist yet (the Read will return an error — "
                "that is expected, then proceed to Write). This is a hard requirement. "
            )
            if sys.platform == "win32":
                system_prompt += (
                    "2) There is no 'Bash' tool on this platform — always use 'PowerShell' tool "
                    "for shell commands. Adapt all shell commands to PowerShell syntax. "
                )
            cmd += ["--append-system-prompt", system_prompt]

            return cmd + extra_args
        # opencode (default)
        opencode_path = shutil.which("opencode")
        return [opencode_path] + extra_args

    def build_prompt(self, node: PipelineNode, android_path: str, target_path: str, output_path: str) -> str:
        effective_target = target_path or android_path
        if node.skill:
            skill_path = self._find_skill_path(node.skill)
            if skill_path:
                skill_md = skill_path / "SKILL.md"
                if skill_md.exists():
                    skill_content = skill_md.read_text(encoding="utf-8")
                    return (
                        f"Execute skill {node.skill} for Android project at {android_path}, "
                        f"convert to target at {effective_target}, output to {output_path or './output'}.\n\n"
                        f"Skill instructions:\n{skill_content}"
                    )
            return (
                f"Execute skill {node.skill} for Android project at {android_path}, "
                f"convert to target at {effective_target}, output to {output_path or './output'}.\n\n"
                f"Node description: {node.description}"
            )
        if node.subagent_type:
            return (
                f"Test converted app at {effective_target} using subagent {node.subagent_type}.\n"
                f"Report directory: {output_path or './reports'}\n\n"
                f"Node description: {node.description}"
            )
        return f"Process node '{node.name}': {node.description}"

    async def run_node(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        available, agent_path = self._agent_available()

        if not available:
            if node.subagent_type:
                gen = self._run_subagent_simulation(node, android_path, target_path, output_path)
            elif node.skill:
                gen = self._run_skill_simulation(node, android_path, target_path, output_path)
            else:
                gen = self._run_mock(node)
        elif node.subagent_type:
            gen = self._run_subagent(node, android_path, target_path, output_path, agent_path)
        elif node.skill:
            gen = self._run_skill(node, android_path, target_path, output_path, agent_path)
        else:
            gen = self._run_mock(node)

        async for line in gen:
            yield line

    async def _run_skill_simulation(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        effective_target = target_path or android_path
        skill_path = self._find_skill_path(node.skill)
        ts = self._ts

        yield f"[{ts()}] === Node: {node.name} ({node.id}) ==="
        yield f"[{ts()}] Skill: {node.skill}"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Mode: SIMULATION (Coding Agent not found, running mock)"

        prompt = self.build_prompt(node, android_path, target_path, output_path)
        yield f"[{ts()}] Prompt that would be sent to opencode:"
        for line in prompt.splitlines()[:5]:
            yield f"[{ts()}]   {line}"
        if len(prompt.splitlines()) > 5:
            yield f"[{ts()}]   ... ({len(prompt.splitlines())} lines total)"

        if skill_path:
            skill_md = skill_path / "SKILL.md"
            yield f"[{ts()}] Skill path: {skill_path}"
            if skill_md.exists():
                size = skill_md.stat().st_size
                yield f"[{ts()}] SKILL.md loaded ({size} bytes)"
                content = skill_md.read_text(encoding="utf-8")
                for line in content.splitlines():
                    stripped = line.strip()
                    if stripped and not stripped.startswith('#') and not stripped.startswith('---'):
                        yield f"[{ts()}] Skill desc: {stripped[:120]}"
                        break
        else:
            yield f"[{ts()}] [WARN] Skill '{node.skill}' path not found, using generic simulation"

        yield f"[{ts()}] Android project: {android_path}"
        yield f"[{ts()}] Target project: {effective_target}"
        if output_path:
            yield f"[{ts()}] Output directory: {output_path}"

        yield f"[{ts()}] Step 1/5: Analyzing input project structure..."
        await asyncio.sleep(1.2)
        yield f"[{ts()}]   Found layout files, resource mappings, and component definitions"

        yield f"[{ts()}] Step 2/5: Processing source files and extracting patterns..."
        await asyncio.sleep(1.0)
        yield f"[{ts()}]   Extracted UI components, navigation flows, and data bindings"

        yield f"[{ts()}] Step 3/5: Generating target platform artifacts..."
        await asyncio.sleep(1.5)
        yield f"[{ts()}]   Created target code declarations, business logic, and resource files"

        yield f"[{ts()}] Step 4/5: Writing output files to target project..."
        await asyncio.sleep(0.8)
        yield f"[{ts()}]   Wrote {node.name} output artifacts successfully"

        yield f"[{ts()}] Step 5/5: Validating conversion results..."
        await asyncio.sleep(0.6)
        yield f"[{ts()}]   Validation passed - all artifacts are syntactically correct"

        yield f"[{ts()}] === Node {node.id} completed (simulation) ==="

    async def _run_subagent_simulation(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        effective_target = target_path or android_path
        subagent_dir = self.SUBAGENTS_DIR / node.subagent_type
        ts = self._ts

        yield f"[{ts()}] === Node: {node.name} ({node.id}) ==="
        yield f"[{ts()}] SubAgent: {node.subagent_type}"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Mode: SIMULATION (Coding Agent not found, running mock)"

        prompt = self.build_prompt(node, android_path, target_path, output_path)
        yield f"[{ts()}] Prompt that would be sent to opencode:"
        for line in prompt.splitlines()[:5]:
            yield f"[{ts()}]   {line}"
        if len(prompt.splitlines()) > 5:
            yield f"[{ts()}]   ... ({len(prompt.splitlines())} lines total)"

        if subagent_dir.exists():
            yield f"[{ts()}] SubAgent path: {subagent_dir}"
            yield f"[{ts()}] SubAgent directory contents loaded"
        else:
            yield f"[{ts()}] [WARN] SubAgent '{node.subagent_type}' directory not found"

        yield f"[{ts()}] Target project: {effective_target}"

        yield f"[{ts()}] Step 1/4: Preparing test environment..."
        await asyncio.sleep(1.0)
        yield f"[{ts()}]   Test environment ready, connecting to device"

        yield f"[{ts()}] Step 2/4: Executing automated tests on target..."
        await asyncio.sleep(1.5)
        yield f"[{ts()}]   Running device-side verification tests on HarmonyOS app"

        yield f"[{ts()}] Step 3/4: Analyzing test results and identifying issues..."
        await asyncio.sleep(1.0)
        yield f"[{ts()}]   All test cases passed - no issues found"

        yield f"[{ts()}] Step 4/4: Generating test report..."
        await asyncio.sleep(0.5)
        yield f"[{ts()}]   Test report written to {output_path or './reports'}"

        yield f"[{ts()}] === Node {node.id} completed (simulation) ==="

    async def _run_skill(self, node: PipelineNode, android_path: str, target_path: str, output_path: str, agent_path: str):
        effective_target = target_path or android_path

        skill_path = self._find_skill_path(node.skill)
        if not skill_path:
            yield f"[{self._ts()}] [ERROR] Skill '{node.skill}' not found"
            raise ValueError(f"Skill {node.skill} not found")

        skill_md = skill_path / "SKILL.md"
        if not skill_md.exists():
            yield f"[{self._ts()}] [ERROR] SKILL.md not found for '{node.skill}'"
            raise ValueError(f"SKILL.md not found for {node.skill}")

        ts = self._ts
        yield f"[{ts()}] === Node: {node.name} ({node.id}) ==="
        yield f"[{ts()}] Skill: {node.skill}"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Agent path: {agent_path}"
        yield f"[{ts()}] Android: {android_path}"
        yield f"[{ts()}] Target: {effective_target}"
        yield f"[{ts()}] Output: {output_path}"
        yield f"[{ts()}] Loading SKILL.md from {skill_md}..."

        skill_content = skill_md.read_text(encoding="utf-8")
        prompt = (
            f"Execute skill {node.skill} for Android project at {android_path}, "
            f"convert to target at {effective_target}, output to {output_path or './output'}.\n\n"
            f"Skill instructions:\n{skill_content}"
        )

        yield f"[{ts()}] Prompt sent to agent ({len(prompt)} chars):"
        for line in prompt.splitlines()[:8]:
            yield f"[{ts()}]   {line}"
        if len(prompt.splitlines()) > 8:
            yield f"[{ts()}]   ... ({len(prompt.splitlines())} lines total, see prompt preview in UI)"

        if self.coding_agent_type == CodingAgentType.CLAUDE:
            cmd_args = self._build_agent_cmd([])  # Don't include prompt in CLI args
            yield f"[{ts()}] Running: claude -p --output-format stream-json (prompt via stdin)"

            env = os.environ.copy()
            claude_exe_dir = str(Path(shutil.which("claude")).resolve().parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin")
            if os.path.isdir(claude_exe_dir):
                env["PATH"] = claude_exe_dir + os.pathsep + env.get("PATH", "")

            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=effective_target,
                limit=10 * 1024 * 1024,  # 10MB buffer for long JSON lines
                env=env,
            )
            yield f"__PID__:{proc.pid}:skill"
            # Send prompt via stdin
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            async for line in self._stream_claude_json(proc):
                yield line
        else:
            yield f"[{ts()}] Running: opencode run --format json --dir {effective_target}"

            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", effective_target,
                "--dangerously-skip-permissions",
            ])
            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
            )
            yield f"__PID__:{proc.pid}:skill"
            # Send prompt via stdin
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            async for line in self._stream_opencode_json(proc):
                yield line

        returncode = await proc.wait()
        if returncode != 0:
            yield f"[{ts()}] [ERROR] {self.coding_agent_type.value} process exited with code {returncode}"
            raise RuntimeError(f"{self.coding_agent_type.value} process exited with code {returncode}")
        yield f"[{ts()}] === Node {node.id} completed ==="

    async def _run_subagent(self, node: PipelineNode, android_path: str, target_path: str, output_path: str, agent_path: str):
        effective_target = target_path or android_path
        subagent_dir = self.SUBAGENTS_DIR / node.subagent_type
        if not subagent_dir.exists():
            yield f"[{self._ts()}] [ERROR] SubAgent '{node.subagent_type}' not found"
            raise ValueError(f"SubAgent {node.subagent_type} not found")

        ts = self._ts
        yield f"[{ts()}] === Node: {node.name} ({node.id}) ==="
        yield f"[{ts()}] SubAgent: {node.subagent_type}"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Starting subagent execution..."

        prompt = (
            f"Test converted HarmonyOS app at {effective_target} using subagent {node.subagent_type}.\n"
            f"Android source: {android_path}\n"
            f"Report directory: {output_path or './reports'}\n\n"
            f"Node description: {node.description}"
        )

        yield f"[{ts()}] Prompt sent to agent ({len(prompt)} chars):"
        for line in prompt.splitlines()[:8]:
            yield f"[{ts()}]   {line}"

        if self.coding_agent_type == CodingAgentType.CLAUDE:
            yield f"[{ts()}] Running: claude -p --output-format stream-json (prompt via stdin)"

            cmd_args = self._build_agent_cmd([])  # Don't include prompt in CLI args

            env = os.environ.copy()
            claude_exe_dir = str(Path(shutil.which("claude")).resolve().parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin")
            if os.path.isdir(claude_exe_dir):
                env["PATH"] = claude_exe_dir + os.pathsep + env.get("PATH", "")

            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(subagent_dir),
                limit=10 * 1024 * 1024,  # 10MB buffer for long JSON lines
                env=env,
            )
            yield f"__PID__:{proc.pid}:subagent"
            # Send prompt via stdin
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            async for line in self._stream_claude_json(proc):
                yield line
        else:
            yield f"[{ts()}] Running: opencode run --format json --dir {effective_target}"

            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", effective_target,
                "--dangerously-skip-permissions",
            ])
            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(subagent_dir),
                limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
            )
            yield f"__PID__:{proc.pid}:subagent"
            # Send prompt via stdin
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            async for line in self._stream_opencode_json(proc):
                yield line

        returncode = await proc.wait()
        if returncode != 0:
            yield f"[{ts()}] [ERROR] {self.coding_agent_type.value} process exited with code {returncode}"
            raise RuntimeError(f"{self.coding_agent_type.value} process exited with code {returncode}")
        yield f"[{ts()}] === Node {node.id} completed ==="

    async def _run_mock(self, node: PipelineNode):
        ts = self._ts
        yield f"[{ts()}] === Node: {node.name} ({node.id}) ==="
        yield f"[{ts()}] Starting mock execution for '{node.name}'..."
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"

        steps = [
            "Analyzing project structure...",
            "Processing input files...",
            "Generating output artifacts...",
            "Writing reports...",
            "Mock execution completed successfully.",
        ]
        for step in steps:
            yield f"[{ts()}] {step}"
            await asyncio.sleep(0.8)

        yield f"[{ts()}] === Node {node.id} completed ==="

    async def _stream_process(self, proc: asyncio.subprocess.Process):
        """Generic process stdout streaming with chunk-based reading and heartbeat."""
        chunk_size = 8192
        heartbeat_interval = 15
        last_activity = asyncio.get_event_loop().time()
        line_count = 0
        partial = ""

        while True:
            try:
                data = await asyncio.wait_for(
                    proc.stdout.read(chunk_size),
                    timeout=heartbeat_interval,
                )
            except asyncio.TimeoutError:
                elapsed = int(asyncio.get_event_loop().time() - last_activity)
                ts = self._ts()
                yield f"[{ts}] 💓 Agent is working... (no output for {elapsed}s, {line_count} lines received)"
                last_activity = asyncio.get_event_loop().time()
                continue
            except (ValueError, OSError) as e:
                ts = self._ts()
                yield f"[{ts}] [WARN] Stream read error: {e}"
                break

            if not data:
                if partial.strip():
                    yield f"[{self._ts()}] {partial.rstrip()}"
                break

            last_activity = asyncio.get_event_loop().time()
            text = partial + data.decode("utf-8", errors="replace")
            segments = text.split("\n")
            partial = segments.pop()

            for seg in segments:
                line = seg.rstrip("\r").rstrip()
                if line:
                    line_count += 1
                    yield f"[{self._ts()}] {line}"

    async def _stream_opencode_json(self, proc: asyncio.subprocess.Process):
        """Stream opencode JSON output, reading line-by-line with error recovery and heartbeat."""
        heartbeat_interval = 15
        last_activity = asyncio.get_event_loop().time()
        line_count = 0

        while True:
            try:
                line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=heartbeat_interval)
            except asyncio.TimeoutError:
                elapsed = int(asyncio.get_event_loop().time() - last_activity)
                ts = self._ts()
                yield f"[{ts}] 💓 Agent is working... (no output for {elapsed}s, {line_count} lines received so far)"
                last_activity = asyncio.get_event_loop().time()
                continue
            except (ValueError, asyncio.LimitOverrunError):
                # Line too long for buffer — skip it and continue
                try:
                    await proc.stdout.read(1024 * 1024)
                except Exception:
                    pass
                yield f"[{self._ts()}] [WARN] Skipped oversized output line"
                continue
            except Exception as e:
                yield f"[{self._ts()}] [WARN] Stream read error: {e}"
                break

            if not line_bytes:
                break

            last_activity = asyncio.get_event_loop().time()
            line_count += 1
            raw = line_bytes.decode("utf-8", errors="replace").rstrip()
            if not raw:
                continue

            try:
                event = json.loads(raw)
                for line in self._format_opencode_event(event, raw):
                    yield line
            except json.JSONDecodeError:
                if raw.strip():
                    yield f"[{self._ts()}] {raw}"

    def _format_opencode_event(self, event: dict, raw: str):
        """Format a single opencode JSON event into display lines."""
        event_type = event.get("type", "")
        part = event.get("part", {})
        ts = self._ts()

        if event_type == "text":
            text = part.get("text", "") or part.get("content", "")
            if text:
                for line in text.splitlines():
                    stripped = line.strip()
                    if stripped:
                        yield f"[{ts}] {stripped}"

        elif event_type == "tool":
            tool_name = part.get("tool", "") or part.get("name", "")
            tool_input = part.get("input", {}) or part.get("args", {})
            if not tool_name:
                tool_name = part.get("toolName", part.get("tool_name", "unknown"))
            input_str = json.dumps(tool_input, ensure_ascii=False) if isinstance(tool_input, dict) else str(tool_input)
            if input_str == "{}" or input_str == "":
                yield f"[{ts}] 🔧 {tool_name}"
            else:
                yield f"[{ts}] 🔧 {tool_name}: {input_str[:200]}"

        elif event_type == "tool_result":
            result = part.get("output", "") or part.get("result", "") or part.get("content", "")
            if isinstance(result, list):
                text_parts = [c.get("text", "") for c in result if isinstance(c, dict)]
                result = "\n".join(text_parts)
            result_str = str(result)[:300]
            if result_str.strip():
                yield f"[{ts}] 📋 {result_str}"

        elif event_type == "patch":
            filename = part.get("file", "") or part.get("path", "")
            action = part.get("action", "")
            if filename:
                yield f"[{ts}] 📝 {action or 'write'}: {filename}"

        elif event_type == "step_start":
            step_name = part.get("name", "") or part.get("step", "") or part.get("tool", "")
            if step_name:
                yield f"[{ts}] ▶ Starting: {step_name}"
            else:
                yield f"[{ts}] ▶ Starting step..."

        elif event_type == "step_finish":
            reason = part.get("reason", "")
            if reason and reason != "tool-calls":
                yield f"[{ts}] ✓ step finished ({reason})"

        elif event_type == "error":
            error_msg = event.get("message", "") or part.get("message", "") or raw[:200]
            yield f"[{ts}] [ERROR] {error_msg}"

        elif event_type == "result":
            text = part.get("text", "") or part.get("content", "") or event.get("message", "")
            if text:
                yield f"[{ts}] ✅ {text}"

    async def _stream_claude_json(self, proc: asyncio.subprocess.Process):
        """Stream Claude Code stream-json output (one JSON object per line).

        The --output-format stream-json flag makes Claude CLI flush each event
        as a complete JSON line in real-time, avoiding the pipe buffering issue
        that causes text-mode output to be held until process exit.
        """
        heartbeat_interval = 15
        last_activity = asyncio.get_event_loop().time()
        line_count = 0

        while True:
            try:
                line_bytes = await asyncio.wait_for(
                    proc.stdout.readline(),
                    timeout=heartbeat_interval,
                )
            except asyncio.TimeoutError:
                elapsed = int(asyncio.get_event_loop().time() - last_activity)
                ts = self._ts()
                yield f"[{ts}] 💓 Agent is working... ({elapsed}s, {line_count} events)"
                last_activity = asyncio.get_event_loop().time()
                continue
            except (ValueError, asyncio.LimitOverrunError):
                try:
                    await proc.stdout.read(1024 * 1024)
                except Exception:
                    pass
                yield f"[{self._ts()}] [WARN] Skipped oversized output line"
                continue
            except (OSError, Exception) as e:
                ts = self._ts()
                yield f"[{ts}] [WARN] Stream read error: {e}"
                break

            if not line_bytes:
                # Stream ended (EOF from subprocess)
                ts = self._ts()
                yield f"[{ts}] Agent output stream ended ({line_count} events received)"
                break

            last_activity = asyncio.get_event_loop().time()
            line_count += 1
            raw = line_bytes.decode("utf-8", errors="replace").rstrip()
            if not raw:
                continue

            try:
                event = json.loads(raw)
                if self._is_context_overflow_error(event):
                    yield "__CONTEXT_OVERFLOW__"
                for line in self._format_claude_event(event):
                    yield line
            except json.JSONDecodeError:
                if raw.strip():
                    yield f"[{self._ts()}] {raw}"

    def _is_context_overflow_error(self, event: dict) -> bool:
        if not isinstance(event, dict):
            return False
        event_type = event.get("type", "")
        if event_type == "assistant":
            message = event.get("message", {})
            if isinstance(message, dict):
                content_blocks = message.get("content", [])
                if isinstance(content_blocks, list):
                    for block in content_blocks:
                        if isinstance(block, dict) and block.get("type") == "text":
                            text = block.get("text", "")
                            if "Range of input length" in text or "context_length_exceeded" in text:
                                return True
        elif event_type == "result":
            result_text = event.get("result", "")
            if isinstance(result_text, str):
                if "Range of input length" in result_text or "context_length_exceeded" in result_text:
                    return True
        return False

    def _format_claude_event(self, event: dict):
        """Format a Claude stream-json event into display lines."""
        if not isinstance(event, dict):
            return

        event_type = event.get("type", "")
        ts = self._ts()

        if event_type == "system":
            subtype = event.get("subtype", "")
            if subtype == "init":
                model = event.get("model", "")
                yield f"[{ts}] Session started (model: {model})"
            elif subtype == "task_started":
                desc = event.get("description", "")
                yield f"[{ts}] ▶ {desc or 'tool started'}"
            elif subtype == "task_notification":
                status = event.get("status", "")
                summary = event.get("summary", "")
                yield f"[{ts}] ✓ {summary or 'tool completed'} ({status})"
            # thinking_tokens updates are too noisy — skip
            return

        if event_type == "assistant":
            message = event.get("message", {})
            if not isinstance(message, dict):
                return
            content_blocks = message.get("content", [])
            if not isinstance(content_blocks, list):
                return
            for block in content_blocks:
                if not isinstance(block, dict):
                    continue
                block_type = block.get("type", "")
                if block_type == "text":
                    text = block.get("text", "")
                    if text and isinstance(text, str):
                        for line in text.splitlines():
                            stripped = line.strip()
                            if stripped:
                                yield f"[{ts}] {stripped}"
                elif block_type == "tool_use":
                    name = block.get("name", "")
                    tool_input = block.get("input", {})
                    input_str = json.dumps(tool_input, ensure_ascii=False) if isinstance(tool_input, dict) else str(tool_input)
                    if len(input_str) > 200:
                        input_str = input_str[:200] + "..."
                    yield f"[{ts}] 🔧 {name}: {input_str}"
                # Skip "thinking" blocks

        elif event_type == "user":
            # Tool results come back as user messages with tool_result content
            message = event.get("message", {})
            if not isinstance(message, dict):
                return
            content_blocks = message.get("content", [])
            if not isinstance(content_blocks, list):
                return
            for block in content_blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_result":
                    content = block.get("content", "")
                    if isinstance(content, list):
                        text_parts = []
                        for c in content:
                            if isinstance(c, dict):
                                text_parts.append(c.get("text", ""))
                            elif isinstance(c, str):
                                text_parts.append(c)
                        content = "\n".join(text_parts)
                    content_str = str(content)[:300]
                    if content_str.strip():
                        is_error = block.get("is_error", False)
                        # "File/Directory does not exist" is expected Read-before-Write — suppress entirely
                        if is_error and "does not exist" in content_str:
                            continue  # Don't show expected Read-before-Write messages
                        elif is_error:
                            prefix = "[ERROR]"
                        else:
                            prefix = "📋"
                        yield f"[{ts}] {prefix} {content_str}"
            # Also check tool_use_result shorthand
            tool_result = event.get("tool_use_result", {})
            if isinstance(tool_result, dict):
                stdout = tool_result.get("stdout", "")
                if isinstance(stdout, str) and stdout.strip():
                    yield f"[{ts}] 📋 {stdout.strip()[:300]}"

        elif event_type == "tool_result":
            content = event.get("content", "")
            if isinstance(content, list):
                text_parts = []
                for c in content:
                    if isinstance(c, dict):
                        text_parts.append(c.get("text", ""))
                    elif isinstance(c, str):
                        text_parts.append(c)
                content = "\n".join(text_parts)
            content_str = str(content)[:300]
            if content_str.strip():
                yield f"[{ts}] 📋 {content_str}"

        elif event_type == "result":
            is_error = event.get("is_error", False)
            if is_error:
                err = event.get("result", "") or event.get("error", "")
                yield f"[{ts}] [ERROR] {str(err)[:300]}"
            else:
                duration_ms = event.get("duration_ms", 0)
                turns = event.get("num_turns", 0)
                cost = event.get("total_cost_usd", 0)
                yield f"[{ts}] ✅ Done ({duration_ms}ms, {turns} turns, ${cost:.4f})"

    # ------------------------------------------------------------------ #
    # E2E execution methods
    # ------------------------------------------------------------------ #

    def _get_all_skills(self) -> dict:
        """Get all available skills from the Skills directory."""
        skills = {}
        if not self.SKILLS_DIR.exists():
            return skills
        for category_dir in self.SKILLS_DIR.iterdir():
            if not category_dir.is_dir():
                continue
            for skill_dir in category_dir.iterdir():
                if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
                    skills[skill_dir.name] = skill_dir
        return skills

    def _setup_target_skills(self, target_path: str) -> int:
        """Setup skills in target project for both OpenCode and Claude Code.

        OpenCode: symlinks in .opencode/skills/{name}/
        Claude Code:
          - .claude/commands/{name}.md  (slash commands)
          - .claude/skills/{name}/      (Skill tool discovery, symlink to source)
        """
        target = Path(target_path)
        all_skills = self._get_all_skills()

        # --- OpenCode: .opencode/skills/ symlinks ---
        opencode_dir = target / ".opencode" / "skills"
        opencode_dir.mkdir(parents=True, exist_ok=True)

        # --- Claude Code: .claude/commands/ (slash commands) ---
        claude_cmd_dir = target / ".claude" / "commands"
        claude_cmd_dir.mkdir(parents=True, exist_ok=True)

        # --- Claude Code: .claude/skills/ (Skill tool discovery) ---
        claude_skill_dir = target / ".claude" / "skills"
        claude_skill_dir.mkdir(parents=True, exist_ok=True)

        count = 0
        for skill_name, skill_path in all_skills.items():
            # OpenCode symlink
            link_path = opencode_dir / skill_name
            if link_path.exists() or link_path.is_symlink():
                if link_path.is_symlink():
                    link_path.unlink()
                elif link_path.is_dir():
                    shutil.rmtree(link_path)
            try:
                os.symlink(str(skill_path.resolve()), str(link_path))
            except Exception:
                try:
                    shutil.copytree(str(skill_path), str(link_path))
                except Exception:
                    pass

            # Claude Code: slash command (.claude/commands/{name}.md)
            skill_md = skill_path / "SKILL.md"
            if skill_md.exists():
                cmd_file = claude_cmd_dir / f"{skill_name}.md"
                try:
                    content = skill_md.read_text(encoding="utf-8")
                    cmd_file.write_text(content, encoding="utf-8")
                    count += 1
                except Exception:
                    pass

            # Claude Code: Skill tool discovery (.claude/skills/{name}/ → symlink)
            claude_link = claude_skill_dir / skill_name
            if claude_link.exists() or claude_link.is_symlink():
                if claude_link.is_symlink():
                    claude_link.unlink()
                elif claude_link.is_dir():
                    shutil.rmtree(claude_link)
            try:
                os.symlink(str(skill_path.resolve()), str(claude_link))
            except Exception:
                try:
                    shutil.copytree(str(skill_path), str(claude_link))
                except Exception:
                    pass

        # Create CLAUDE.md with platform-specific tool rules
        self._setup_claude_md(target_path)

        return count

    def _setup_claude_md(self, target_path: str) -> None:
        """Create CLAUDE.md in target project with essential tool usage rules."""
        target = Path(target_path)
        claude_md = target / "CLAUDE.md"

        rules = [
            "# Project Rules (Auto-generated by platform)",
            "",
            "## CRITICAL: Write Tool Usage",
            "",
            "**You MUST call the Read tool on a file path BEFORE calling the Write tool on that path.**",
            "This applies to ALL files, including new files that don't exist yet.",
            "",
            "For new files:",
            "1. Call Read with the target file path (it will return a \"File does not exist\" error — this is expected)",
            "2. Then call Write to create the file",
            "",
            "**Never skip the Read step. The Write tool will refuse to operate on files that have not been Read in the current session.**",
            "",
        ]

        if sys.platform == "win32":
            rules += [
                "## Platform: Windows",
                "",
                "- There is **no Bash tool** available. Always use the **PowerShell** tool for shell commands.",
                "- When skills or workflows reference 'Bash', substitute with 'PowerShell'.",
                "- PowerShell command equivalents:",
                "  - `mkdir -p X` → `New-Item -ItemType Directory -Force -Path X`",
                "  - `cat X` → `Get-Content X`",
                "  - `find . -name X` → `Get-ChildItem -Recurse -Filter X`",
                "  - `rm -rf X` → `Remove-Item -Recurse -Force X`",
                "  - `2>/dev/null` → `2>$null`",
                "",
            ]

        try:
            claude_md.write_text("\n".join(rules), encoding="utf-8")
        except Exception:
            pass

    def build_e2e_prompt(self, nodes: list, android_path: str, target_path: str, output_path: str, task_id: str | None = None) -> str:
        """Build E2E prompt — concise version that relies on auto-loaded skills."""
        effective_target = target_path or android_path
        # Flatten loop nodes to get all skills
        flat_nodes = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
            else:
                flat_nodes.append(node)

        skill_names = [n.skill for n in flat_nodes if n.skill]

        prompt_parts = []
        prompt_parts.append("=" * 60)
        prompt_parts.append("E2E MIGRATION TASK — FULL-LINK EXECUTION")
        prompt_parts.append("=" * 60)
        prompt_parts.append("")
        prompt_parts.append(f"Android source project: {android_path}")
        prompt_parts.append(f"Target project: {effective_target}")
        if output_path:
            prompt_parts.append(f"Output directory: {output_path}")
        if task_id:
            task_output_dir = str(Path(android_path) / "test_pipeline_outputs" / task_id)
            prompt_parts.append("=" * 60)
            prompt_parts.append("⚠️ ORCHESTRATOR PATH OVERRIDE (HIGHEST PRIORITY) ⚠️")
            prompt_parts.append("=" * 60)
            prompt_parts.append(f"Task ID: {task_id}")
            prompt_parts.append(f"Orchestrator-provided output directory: {task_output_dir}")
            prompt_parts.append("")
            prompt_parts.append("As per SKILL.md rule: '被编排层调用时，使用编排层传入的路径'")
            prompt_parts.append("You MUST use the orchestrator-provided path above for ALL output files.")
            prompt_parts.append("")
            prompt_parts.append("CONCRETE PATH EXAMPLES:")
            prompt_parts.append(f"- feature_checklist.md → {task_output_dir}/source_analysis/feature_checklist.md")
            prompt_parts.append(f"- test_intents.json → {task_output_dir}/source_analysis/test_intents.json")
            prompt_parts.append(f"- feature_tree.json → {task_output_dir}/source_analysis/feature_tree.json")
            prompt_parts.append("")
            prompt_parts.append("DO NOT use '<cwd>/test_pipeline_outputs/source_analysis/' directly!")
            prompt_parts.append("=" * 60)
        prompt_parts.append("")

        prompt_parts.append("EXECUTION PIPELINE (follow this order):")
        prompt_parts.append("-" * 40)
        for i, node in enumerate(flat_nodes, 1):
            skill_label = node.skill or node.subagent_type or "general"
            prompt_parts.append(f"  Step {i}: [{skill_label}] {node.name}")
            if node.description:
                prompt_parts.append(f"          {node.description}")
        prompt_parts.append("")

        prompt_parts.append("SKILL ACTIVATION PROTOCOL:")
        prompt_parts.append("-" * 40)
        prompt_parts.append("Before you start using EACH skill, you MUST output a marker line in this EXACT format:")
        prompt_parts.append("")
        for skill_name in skill_names:
            prompt_parts.append(f"  ▶ [SKILL:{skill_name}]")
        prompt_parts.append("")
        prompt_parts.append("Example: When you are about to use the 'android-project-analyst-team' skill, output:")
        prompt_parts.append("  ▶ [SKILL:android-project-analyst-team]")
        prompt_parts.append("")
        prompt_parts.append("This marker is CRITICAL for the platform to track your progress.")
        prompt_parts.append("")

        prompt_parts.append("AVAILABLE SKILLS:")
        prompt_parts.append("-" * 40)
        prompt_parts.append("All skills are pre-loaded as commands.")
        prompt_parts.append("Use them by name with a leading slash (e.g., /android-project-analyst-team).")
        prompt_parts.append("")
        for skill_name in skill_names:
            skill_path = self._find_skill_path(skill_name)
            if skill_path and (skill_path / "SKILL.md").exists():
                # Read just the first few lines (description) to keep prompt short
                lines = (skill_path / "SKILL.md").read_text(encoding="utf-8").splitlines()[:15]
                desc_lines = [l for l in lines if l.strip() and not l.startswith('---') and not l.startswith('#')]
                desc = desc_lines[0][:100] if desc_lines else "No description"
                prompt_parts.append(f"  • {skill_name}: {desc}")
        prompt_parts.append("")

        # Platform-specific tool mapping
        if sys.platform == "win32":
            prompt_parts.append("IMPORTANT — PLATFORM TOOL MAPPING:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("This is a WINDOWS environment. The following tool name mappings apply:")
            prompt_parts.append("  - 'Bash' tool is NOT available → use 'PowerShell' tool instead")
            prompt_parts.append("  - Adapt all shell commands to PowerShell syntax:")
            prompt_parts.append("    • 'ls' → 'Get-ChildItem' or 'ls' (PowerShell alias)")
            prompt_parts.append("    • 'cat' → 'Get-Content'")
            prompt_parts.append("    • 'find' → 'Get-ChildItem -Recurse'")
            prompt_parts.append("    • 'mkdir -p' → 'New-Item -ItemType Directory -Force'")
            prompt_parts.append("    • 'rm -rf' → 'Remove-Item -Recurse -Force'")
            prompt_parts.append("    • ';' chaining → ';' (same in PowerShell)")
            prompt_parts.append("    • '2>/dev/null' → '2>$null'")
            prompt_parts.append("  When skills reference 'Bash' tool, always use 'PowerShell' tool instead.")
            prompt_parts.append("")
            prompt_parts.append("TOOL USAGE RULES (Claude Code specific):")
            prompt_parts.append("-" * 40)
            prompt_parts.append("  - Write tool: You MUST Read a file before Writing to it.")
            prompt_parts.append("    For new files that don't exist yet, Read them first (will return an error)")
            prompt_parts.append("    and then Write. This is a hard requirement of the tool.")
            prompt_parts.append("  - NotebookEdit tool: Same Read-first requirement applies.")
            prompt_parts.append("")

        prompt_parts.append("=" * 60)
        prompt_parts.append("BEGIN EXECUTION NOW — remember to announce each skill with the ▶ [SKILL:name] marker!")
        prompt_parts.append("=" * 60)

        return "\n".join(prompt_parts)

    def _detect_skill(self, text: str, known_skills: list) -> str | None:
        """Detect skill activation from AI text output."""
        # Strategy 1: Explicit marker ▶ [SKILL:name] or [SKILL:name]
        match = re.search(r'\[SKILL:([a-zA-Z0-9_-]+)\]', text)
        if match:
            skill = match.group(1)
            if skill in known_skills:
                return skill

        # Strategy 2: Common activation phrases
        for skill in known_skills:
            patterns = [
                rf'(?:activating|loading|using|starting|executing|running)\s+(?:the\s+)?(?:skill\s+)?["\']?{re.escape(skill)}["\']?',
                rf'/{re.escape(skill)}\b',
            ]
            for pattern in patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    return skill

        return None

    async def run_e2e(self, nodes: list, android_path: str, target_path: str, output_path: str, custom_prompt: str | None = None, task_id: str | None = None):
        """Run full E2E pipeline as a single opencode process."""
        effective_target = target_path or android_path
        available, agent_path = self._agent_available()

        if not available:
            # Simulation mode: run each node sequentially
            ts = self._ts
            yield f"[{ts()}] ═══ E2E PIPELINE START (SIMULATION MODE) ═══"
            yield f"[{ts()}] Agent: {self.coding_agent_type.value} (not available, using mock)"
            yield f"[{ts()}] Total steps: {len(nodes)}"
            yield ""
            for node in nodes:
                yield f"__SKILL__:{node.skill or node.id}"
                if node.subagent_type:
                    gen = self._run_subagent_simulation(node, android_path, target_path, output_path)
                elif node.skill:
                    gen = self._run_skill_simulation(node, android_path, target_path, output_path)
                else:
                    gen = self._run_mock(node)
                async for line in gen:
                    yield line
                yield ""
            yield f"[{ts()}] ═══ E2E PIPELINE COMPLETED ═══"
            return

        # Real E2E execution
        ts = self._ts
        yield f"[{ts()}] ═══ E2E PIPELINE START ═══"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Agent path: {agent_path}"
        yield f"[{ts()}] Android: {android_path}"
        yield f"[{ts()}] Target: {effective_target}"

        # Setup skills in target project
        yield f"[{ts()}] Setting up skills in target project..."
        skill_count = self._setup_target_skills(effective_target)
        yield f"[{ts()}] ✓ {skill_count} skills set up (.opencode/skills/ + .claude/commands/ + .claude/skills/ + CLAUDE.md)"

        # Build E2E prompt — use custom prompt if provided
        if custom_prompt:
            prompt = custom_prompt
            yield f"[{ts()}] Using custom prompt ({len(prompt)} chars, {len(prompt.splitlines())} lines)"
        else:
            prompt = self.build_e2e_prompt(nodes, android_path, effective_target, output_path, task_id=task_id)
            yield f"[{ts()}] E2E prompt built ({len(prompt)} chars, {len(prompt.splitlines())} lines)"
        yield ""

        # Flatten nodes to get skill→node mapping
        flat_nodes = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
            else:
                flat_nodes.append(node)
        skill_names = [n.skill for n in flat_nodes if n.skill]

        # Build command based on agent type
        if self.coding_agent_type == CodingAgentType.CLAUDE:
            cmd_args = self._build_agent_cmd([])  # Don't include prompt in CLI args
            yield f"[{ts()}] Launching: claude -p --output-format stream-json (prompt via stdin)"
            yield f"[{ts()}] Prompt length: {len(prompt)} chars"
            yield ""

            # Build environment with claude.exe directory in PATH
            # Claude Code's internal tools (Glob, Grep) need to find claude.exe
            env = os.environ.copy()
            claude_exe_dir = str(Path(shutil.which("claude")).resolve().parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin")
            if os.path.isdir(claude_exe_dir):
                env["PATH"] = claude_exe_dir + os.pathsep + env.get("PATH", "")

            max_retries = 3
            current_prompt = prompt
            current_skill = None
            resumable_skills = {"app-testcase-design", "feature-intent-generator"}
            
            for attempt in range(max_retries + 1):
                proc = await asyncio.create_subprocess_exec(
                    *cmd_args,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    cwd=effective_target,
                    limit=10 * 1024 * 1024,  # 10MB buffer for long JSON lines
                    env=env,
                )

                # Report PID to pipeline service for process monitoring
                yield f"__PID__:{proc.pid}:e2e"

                # Send prompt via stdin (avoids OS command-line length limits)
                if proc.stdin:
                    proc.stdin.write(current_prompt.encode('utf-8'))
                    await proc.stdin.drain()
                    proc.stdin.close()

                # Stream output and detect skill transitions
                context_overflow_detected = False
                async for line in self._stream_claude_json(proc):
                    if line == "__CONTEXT_OVERFLOW__":
                        context_overflow_detected = True
                        continue
                    # Check for skill activation in the line
                    detected = self._detect_skill(line, skill_names)
                    if detected:
                        current_skill = detected
                        yield f"__SKILL__:{detected}"
                    yield line

                returncode = await proc.wait()

                if context_overflow_detected and attempt < max_retries:
                    if current_skill and current_skill in resumable_skills:
                        yield f"[{ts()}] ⚠️ Context overflow detected in skill '{current_skill}' (attempt {attempt + 1}/{max_retries})"
                        yield f"[{ts()}] 🔄 Restarting with resume prompt..."
                        current_prompt = self._build_resume_prompt(nodes, android_path, effective_target, output_path, task_id=task_id)
                        yield f"[{ts()}] Resume prompt length: {len(current_prompt)} chars"
                        yield ""
                        continue
                    else:
                        yield f"[{ts()}] ⚠️ Context overflow detected, but skill '{current_skill}' is not resumable"
                        yield f"[{ts()}] [ERROR] E2E process exited with code {returncode}"
                        raise RuntimeError(f"E2E process exited with code {returncode}")
                elif returncode != 0:
                    yield f"[{ts()}] [ERROR] E2E process exited with code {returncode}"
                    raise RuntimeError(f"E2E process exited with code {returncode}")
                else:
                    break
        else:
            # OpenCode or JiuwenSwarm
            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", effective_target,
                "--dangerously-skip-permissions",
                "--model", "opencode/big-pickle",
            ])
            yield f"[{ts()}] Launching: {' '.join(cmd_args[:6])}..."
            yield f"[{ts()}] Prompt length: {len(prompt)} chars"
            yield ""

            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                limit=100 * 1024 * 1024,  # 100MB buffer for large JSON lines from opencode
            )

            # Report PID to pipeline service for process monitoring
            yield f"__PID__:{proc.pid}:e2e"

            # Send prompt via stdin
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            # Stream output and detect skill transitions
            async for line in self._stream_opencode_json(proc):
                # Check for skill activation in the line
                detected = self._detect_skill(line, skill_names)
                if detected:
                    yield f"__SKILL__:{detected}"
                yield line

        returncode = await proc.wait()
        yield ""
        yield f"[{ts()}] Agent process exited with code {returncode}"
        if returncode != 0:
            yield f"[{ts()}] [ERROR] E2E process exited with code {returncode}"
            raise RuntimeError(f"E2E process exited with code {returncode}")
        yield f"[{ts()}] ═══ E2E PIPELINE COMPLETED ═══"

    def _build_resume_prompt(self, nodes: list[PipelineNode], android_path: str, target_path: str, output_path: str, task_id: str | None = None) -> str:
        output_dir = Path(output_path)
        if task_id:
            task_output_dir = Path(android_path) / "test_pipeline_outputs" / task_id
            if task_output_dir.exists():
                output_dir = task_output_dir
        
        existing_files = []
        if output_dir.exists():
            for f in output_dir.rglob("*"):
                if f.is_file():
                    rel_path = f.relative_to(output_dir)
                    existing_files.append(str(rel_path))
        
        pipeline_steps = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    pipeline_steps.append(f"- {sn.name} (skill: {sn.skill})")
            else:
                pipeline_steps.append(f"- {node.name} (skill: {node.skill})")

        effective_output = str(output_dir) if task_id else output_path
        resume_prompt = f"""# 上下文溢出恢复 - 继续执行任务

## 任务上下文溢出，需要继续执行

### 当前状态
- 输出目录: {effective_output}
- Android 源码: {android_path}
- 目标项目: {target_path}

### 已生成的文件
"""
        if existing_files:
            resume_prompt += "```\n" + "\n".join(existing_files[:50]) + "\n```\n"
            if len(existing_files) > 50:
                resume_prompt += f"... 还有 {len(existing_files) - 50} 个文件\n"
        else:
            resume_prompt += "（无已生成文件）\n"

        resume_prompt += f"""
### Pipeline 步骤
{chr(10).join(pipeline_steps)}

### 恢复指引
1. 检查输出目录中已有的文件，判断哪些步骤已完成
2. 从未完成的步骤继续执行
3. 每个步骤完成后立即写入文件，避免上下文累积
4. 如果再次遇到上下文溢出，系统会自动重启并继续

### 重要提醒
- 根据已有文件判断进度，不要重复已完成的工作
- 优先完成核心步骤，确保关键产物生成
- 如果某个步骤需要大量上下文，考虑分批次处理
"""
        return resume_prompt

    def _find_skill_path(self, skill_name: str) -> Path | None:
        if not self.SKILLS_DIR.exists():
            return None
        for category_dir in self.SKILLS_DIR.iterdir():
            if not category_dir.is_dir():
                continue
            for skill_dir in category_dir.iterdir():
                if not skill_dir.is_dir():
                    continue
                if skill_dir.name == skill_name:
                    return skill_dir
                for sub_dir in skill_dir.iterdir():
                    if sub_dir.is_dir() and sub_dir.name == skill_name:
                        return sub_dir
        return None