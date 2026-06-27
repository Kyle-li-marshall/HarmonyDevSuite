from __future__ import annotations
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from models.models import PipelineNode, CodingAgentType
from services.agent_status_service import AgentStatusService
from services.environment_config_service import get_config_paths, get_platform_config


class AgentRunner:
    SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
    SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"

    def __init__(self, coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE):
        self.coding_agent_type = coding_agent_type

    def _ts(self) -> str:
        return datetime.now().strftime('%H:%M:%S')

    @staticmethod
    def _subprocess_session_kwargs() -> dict:
        """Run agent processes in their own process group on Unix.

        Pipeline cancellation kills the tracked process group. Without a new
        session, the agent can share the backend server's process group and
        cancelling a task can terminate the Suite backend itself.
        """
        if sys.platform == "win32":
            return {}
        return {"start_new_session": True}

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

    def _feature_tree_source_path(self) -> Path | None:
        source_path = str((get_platform_config().get("feature_tree") or {}).get("source_path") or "").strip()
        if not source_path:
            return None
        return Path(source_path)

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
        # On Windows, .CMD wrappers cause issues — find the actual .exe
        if sys.platform == "win32" and opencode_path and opencode_path.lower().endswith(".cmd"):
            exe_path = Path(opencode_path).parent / "node_modules" / "opencode-ai" / "bin" / "opencode.exe"
            if exe_path.exists():
                opencode_path = str(exe_path)
        cmd = [opencode_path] + extra_args
        return cmd

    def _get_opencode_model(self, target_path: str) -> str:
        """Read the default model from opencode.json config. Falls back to opencode/big-pickle."""
        try:
            home = Path.home()
            # Check global config locations
            for config_path in [
                home / ".config" / "opencode" / "opencode.json",
                home / ".opencode" / "opencode.json",
                Path(target_path) / "opencode.json",
                Path(target_path) / ".opencode" / "opencode.json",
            ]:
                if config_path.exists():
                    config = json.loads(config_path.read_text(encoding="utf-8"))
                    model = config.get("model")
                    if model:
                        return model
        except Exception:
            pass
        return "opencode/big-pickle"

    def build_prompt(self, node: PipelineNode, android_path: str, target_path: str, output_path: str) -> str:
        if node.skill:
            skill_path = self._find_skill_path(node.skill)
            if skill_path:
                skill_md = skill_path / "SKILL.md"
                if skill_md.exists():
                    skill_content = skill_md.read_text(encoding="utf-8")
                    return (
                        f"Execute skill {node.skill} for Android project at {android_path}, "
                        f"convert to target at {target_path}, output to {output_path or './output'}.\n\n"
                        f"Skill instructions:\n{skill_content}"
                    )
            return (
                f"Execute skill {node.skill} for Android project at {android_path}, "
                f"convert to target at {target_path}, output to {output_path or './output'}.\n\n"
                f"Node description: {node.description}"
            )
        if node.subagent_type:
            return (
                f"Test converted app at {target_path} using subagent {node.subagent_type}.\n"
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
        yield f"[{ts()}] Target project: {target_path}"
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

        yield f"[{ts()}] Target project: {target_path}"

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
        yield f"[{ts()}] Target: {target_path}"
        yield f"[{ts()}] Output: {output_path}"
        yield f"[{ts()}] Loading SKILL.md from {skill_md}..."

        skill_content = skill_md.read_text(encoding="utf-8")
        prompt = (
            f"Execute skill {node.skill} for Android project at {android_path}, "
            f"convert to target at {target_path}, output to {output_path or './output'}.\n\n"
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
                cwd=target_path,
                limit=10 * 1024 * 1024,  # 10MB buffer for long JSON lines
                env=env,
                **self._subprocess_session_kwargs(),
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
            yield f"[{ts()}] Running: opencode run --format json --dir {target_path}"

            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", target_path,
                "--dangerously-skip-permissions",
            ])
            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
                **self._subprocess_session_kwargs(),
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
            f"Test converted HarmonyOS app at {target_path} using subagent {node.subagent_type}.\n"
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
                **self._subprocess_session_kwargs(),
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
            yield f"[{ts()}] Running: opencode run --format json --dir {target_path}"

            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", target_path,
                "--dangerously-skip-permissions",
            ])
            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(subagent_dir),
                limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
                **self._subprocess_session_kwargs(),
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
                # Log raw JSON for first few lines and errors
                if line_count <= 3 or event.get("type") == "error":
                    yield f"[{self._ts()}] [RAW] {raw[:500]}"
                for line in self._format_opencode_event(event, raw):
                    yield line
            except json.JSONDecodeError as e:
                if raw.strip():
                    # Show that JSON parsing failed and provide truncated raw output
                    yield f"[{self._ts()}] [JSON PARSE ERROR] {str(e)}: {raw[:500]}"

    async def _stream_popen_output(self, proc: subprocess.Popen):
        """Stream output from a subprocess.Popen process, reading lines via asyncio.to_thread."""
        heartbeat_interval = 15
        last_activity = asyncio.get_event_loop().time()
        line_count = 0

        while True:
            # Read line in thread to avoid blocking event loop
            line_bytes = await asyncio.to_thread(proc.stdout.readline)

            if not line_bytes:
                break

            last_activity = asyncio.get_event_loop().time()
            line_count += 1
            raw = line_bytes.decode("utf-8", errors="replace").rstrip()
            if not raw:
                continue

            # Check for heartbeat (no output for a while)
            elapsed = int(asyncio.get_event_loop().time() - last_activity)
            if line_count == 0 and elapsed > heartbeat_interval:
                yield f"[{self._ts()}] 💓 Agent is working..."
                last_activity = asyncio.get_event_loop().time()

            try:
                event = json.loads(raw)
                for line in self._format_opencode_event(event, raw):
                    yield line
            except json.JSONDecodeError:
                # Non-JSON line — likely a --print-logs entry showing subagent progress
                if raw.strip():
                    # Filter out noisy DEBUG lines, keep INFO/WARN/ERROR
                    lower = raw.lower()
                    if any(lvl in lower for lvl in ["info", "warn", "error", "subagent", "session", "dispatch"]):
                        yield f"[{self._ts()}] {raw.strip()[:300]}"

    async def _stream_opencode_merged(self, proc: asyncio.subprocess.Process):
        """Stream stdout (JSON events) and stderr (logs) interleaved via a queue.

        stdout lines are parsed as JSON events (via _format_opencode_event).
        stderr lines are shown as [LOG] entries for subagent progress visibility.
        """
        import collections
        queue: asyncio.Queue = asyncio.Queue()
        SENTINEL = object()

        async def _read_stdout():
            """Read JSON events from stdout, push formatted lines to queue."""
            try:
                while True:
                    try:
                        line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=30)
                    except asyncio.TimeoutError:
                        # No stdout output — check if stderr has activity
                        if proc.stderr:
                            try:
                                peek = await asyncio.wait_for(proc.stderr.readline(), timeout=0.1)
                                if peek:
                                    await queue.put(("stderr", peek))
                                    continue
                            except (asyncio.TimeoutError, Exception):
                                pass
                        await queue.put(("heartbeat", None))
                        continue
                    if not line_bytes:
                        break
                    raw = line_bytes.decode("utf-8", errors="replace").rstrip()
                    if not raw:
                        continue
                    await queue.put(("stdout", raw.encode("utf-8")))
            except Exception as e:
                await queue.put(("error", str(e).encode()))
            finally:
                await queue.put(SENTINEL)

        async def _read_stderr():
            """Read log lines from stderr (--print-logs), push to queue."""
            if not proc.stderr:
                return
            try:
                while True:
                    line_bytes = await proc.stderr.readline()
                    if not line_bytes:
                        break
                    await queue.put(("stderr", line_bytes))
            except Exception:
                pass

        # Start both readers
        stdout_task = asyncio.create_task(_read_stdout())
        stderr_task = asyncio.create_task(_read_stderr())

        stdout_done = False
        last_activity = asyncio.get_event_loop().time()
        last_real_output = asyncio.get_event_loop().time()  # Only real stdout events reset this
        MAX_INACTIVITY_SECONDS = 6000

        while True:
            item = await queue.get()
            if item is SENTINEL:
                stdout_done = True
                continue
            if stdout_done and queue.empty():
                break

            source, data = item

            if source == "heartbeat":
                elapsed = int(asyncio.get_event_loop().time() - last_real_output)
                if elapsed > MAX_INACTIVITY_SECONDS:
                    yield f"[{self._ts()}] [ERROR] No real output for {elapsed}s (>{MAX_INACTIVITY_SECONDS}s). Killing process — model may be unresponsive."
                    proc.kill()
                    break
                yield f"[{self._ts()}] 💓 Agent is working... (no output for {elapsed}s)"
                continue

            if source == "error":
                yield f"[{self._ts()}] [STREAM ERROR] {data.decode('utf-8', errors='replace')}"
                continue

            raw = data.decode("utf-8", errors="replace").rstrip()
            if not raw:
                continue

            last_activity = asyncio.get_event_loop().time()

            if source == "stderr":
                # --print-logs output: show as [LOG] for subagent progress
                # stderr logs indicate the process is alive (LLM thinking, permissions, etc.)
                last_real_output = asyncio.get_event_loop().time()
                lower = raw.lower()
                if any(lvl in lower for lvl in ["info", "warn", "error", "subagent", "session", "dispatch", "tool", "message"]):
                    yield f"[{self._ts()}] 📋 {raw.strip()[:300]}"
            else:
                # stdout: real output from the agent — reset inactivity timer
                last_real_output = asyncio.get_event_loop().time()
                # parse as JSON event
                try:
                    event = json.loads(raw)
                    for line in self._format_opencode_event(event, raw):
                        yield line
                except json.JSONDecodeError:
                    # Non-JSON stdout line (rare)
                    lower = raw.lower()
                    if any(lvl in lower for lvl in ["info", "warn", "error", "subagent", "session", "dispatch"]):
                        yield f"[{self._ts()}] {raw.strip()[:300]}"

        # Cleanup
        stdout_task.cancel()
        stderr_task.cancel()

    def _format_opencode_event(self, event: dict, raw: str):
        """Format a single opencode JSON event into display lines.

        Shows full model inputs/outputs (tool calls, tool results, text responses)
        without truncation so users can see exactly what was sent to and received
        from the LLM.
        """
        event_type = event.get("type", "")
        part = event.get("part", {})
        ts = self._ts()

        if event_type == "text":
            # Model output — the LLM's response text
            text = part.get("text", "") or part.get("content", "")
            if text:
                yield f"[{ts}] 🤖 Model output:"
                for line in text.splitlines():
                    stripped = line.strip()
                    if stripped:
                        yield f"  │ {stripped}"

        elif event_type == "tool":
            # Tool call — the model's request to use a tool (this is the LLM's output)
            tool_name = part.get("tool", "") or part.get("name", "")
            tool_input = part.get("input", {}) or part.get("args", {})
            if not tool_name:
                tool_name = part.get("toolName", part.get("tool_name", "unknown"))
            input_str = json.dumps(tool_input, ensure_ascii=False, indent=2) if isinstance(tool_input, dict) else str(tool_input)
            if input_str == "{}" or input_str == "":
                yield f"[{ts}] 🔧 Tool call: {tool_name}"
            else:
                yield f"[{ts}] 🔧 Tool call: {tool_name}"
                # Show full input without truncation
                for line in input_str.splitlines():
                    yield f"  │ {line}"

        elif event_type == "tool_result":
            # Tool result — what was returned to the model (this is the LLM's input)
            result = part.get("output", "") or part.get("result", "") or part.get("content", "")
            if isinstance(result, list):
                text_parts = [c.get("text", "") for c in result if isinstance(c, dict)]
                result = "\n".join(text_parts)
            result_str = str(result)
            if result_str.strip():
                yield f"[{ts}] 📥 Tool result (model input):"
                # Show full result without truncation
                for line in result_str.splitlines():
                    if line.strip():
                        yield f"  │ {line}"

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
            # opencode error format: {"type":"error", "error":{"name":"...", "data":{"message":"..."}}}
            error_obj = event.get("error", {})
            error_name = error_obj.get("name", "")
            error_data = error_obj.get("data", {})
            
            # Try to extract message from nested structure
            error_msg = (
                error_data.get("message", "") or 
                error_obj.get("message", "") or
                event.get("message", "") or 
                part.get("message", "")
            )
            
            # Format: [ErrorName] message, or fallback to raw JSON
            if error_name and error_msg:
                yield f"[{ts}] [ERROR] [{error_name}] {error_msg}"
            elif error_msg:
                yield f"[{ts}] [ERROR] {error_msg}"
            else:
                # Fallback: show truncated raw JSON for debugging
                yield f"[{ts}] [ERROR] {raw[:500]}"

        elif event_type == "result":
            text = part.get("text", "") or part.get("content", "") or event.get("message", "")
            if text:
                yield f"[{ts}] ✅ {text}"

        elif event_type == "message":
            # opencode message events — may contain LLM request/response details
            msg = part.get("text", "") or part.get("content", "") or event.get("message", "")
            role = part.get("role", "") or event.get("role", "")
            if msg:
                if role:
                    yield f"[{ts}] 💬 [{role}]: {msg}"
                else:
                    yield f"[{ts}] 💬 {msg}"

        # Also check for llm/stream events from opencode --print-logs JSON output
        elif event_type in ("llm_request", "llm_response", "llm_chunk", "chat", "completion"):
            # These events contain raw LLM input/output
            yield f"[{ts}] 🔀 {event_type}: {raw[:1000]}"

        # Catch-all: show unknown event types with their raw content for debugging
        elif event_type not in ("", "session", "session_update"):
            # Show unknown events so users can see what's happening
            content_preview = raw[:500] if len(raw) > 500 else raw
            yield f"[{ts}] [{event_type}] {content_preview}"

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
                for line in self._format_claude_event(event):
                    yield line
            except json.JSONDecodeError:
                if raw.strip():
                    yield f"[{self._ts()}] {raw}"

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

    def _setup_target_skills(self, target_path: str, extra_opencode_roots: list[str] | None = None) -> int:
        """Setup skills in target project for both OpenCode and Claude Code.

        OpenCode: symlinks in .opencode/skills/{name}/ for target and optional
        execution roots.
        Claude Code:
          - .claude/commands/{name}.md  (slash commands)
          - .claude/skills/{name}/      (Skill tool discovery, symlink to source)
        """
        target = Path(target_path)
        all_skills = self._get_all_skills()

        # --- OpenCode: .opencode/skills/ symlinks ---
        opencode_roots = [target]
        for root in extra_opencode_roots or []:
            try:
                root_path = Path(root).expanduser().resolve()
            except Exception:
                continue
            if root_path not in opencode_roots:
                opencode_roots.append(root_path)
        opencode_dirs = []
        for root in opencode_roots:
            opencode_dir = root / ".opencode" / "skills"
            opencode_dir.mkdir(parents=True, exist_ok=True)
            opencode_dirs.append(opencode_dir)

        # --- Claude Code: .claude/commands/ (slash commands) ---
        claude_cmd_dir = target / ".claude" / "commands"
        claude_cmd_dir.mkdir(parents=True, exist_ok=True)

        # --- Claude Code: .claude/skills/ (Skill tool discovery) ---
        claude_skill_dir = target / ".claude" / "skills"
        claude_skill_dir.mkdir(parents=True, exist_ok=True)

        count = 0
        for skill_name, skill_path in all_skills.items():
            # OpenCode symlink(s)
            for opencode_dir in opencode_dirs:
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

    @staticmethod
    def _agent_execution_dir(android_path: str, target_path: str) -> str:
        """Choose an execution root that contains both source and target projects.

        OpenCode treats absolute paths outside --dir as external_directory and may
        pause for interactive approval. Running from a common project parent keeps
        the Android source readable while preserving absolute target paths.
        """
        try:
            android_root = Path(android_path).expanduser().resolve()
            target_root = Path(target_path).expanduser().resolve()
            common = Path(os.path.commonpath([str(android_root), str(target_root)]))
        except Exception:
            return target_path

        if str(common) in {"/", ""}:
            return target_path
        return str(common)

    @staticmethod
    def _flatten_nodes(nodes: list) -> list:
        flat_nodes = []
        for node in nodes:
            if getattr(node, "is_loop", False) and getattr(node, "sub_nodes", None):
                flat_nodes.extend(AgentRunner._flatten_nodes(node.sub_nodes))
            else:
                flat_nodes.append(node)
        return flat_nodes

    @staticmethod
    def _is_ui_visual_align_task(nodes: list) -> bool:
        return any(node.skill == "kmp-ui-visual-aligner-node" for node in AgentRunner._flatten_nodes(nodes))

    @staticmethod
    def _is_inside_path(path: Path, root: Path) -> bool:
        try:
            path.resolve().relative_to(root.resolve())
            return True
        except ValueError:
            return False

    @staticmethod
    def _mirror_visual_reference(android_path: str, target_path: str, output_path: str) -> tuple[str, str | None]:
        """Mirror external visual reference screenshots into the target tree.

        OpenCode discovers project-local skills from the --dir project. For UI
        visual alignment the Android input is a screenshot path, so we can copy
        it into the target/output tree and run the agent from the KMP project
        without losing access to the reference image.
        """
        source = Path(android_path).expanduser()
        target_root = Path(target_path).expanduser().resolve()
        if not source.exists():
            return android_path, f"reference path does not exist, using original path: {android_path}"

        try:
            source_resolved = source.resolve()
            if AgentRunner._is_inside_path(source_resolved, target_root):
                return str(source_resolved), None
        except Exception:
            source_resolved = source

        mirror_root = Path(output_path).expanduser() if output_path else target_root / ".a2c" / "kmp-migration" / "nodes" / "ui-visual-aligner"
        mirror_root = mirror_root / "reference_screenshots"
        mirror_root.mkdir(parents=True, exist_ok=True)

        if source_resolved.is_file():
            destination = mirror_root / source_resolved.name
            if source_resolved.resolve() != destination.resolve():
                shutil.copy2(source_resolved, destination)
            return str(destination.resolve()), f"mirrored reference screenshot to target-local path: {destination}"

        if source_resolved.is_dir():
            destination = mirror_root / source_resolved.name
            shutil.copytree(source_resolved, destination, dirs_exist_ok=True)
            return str(destination.resolve()), f"mirrored reference screenshot directory to target-local path: {destination}"

        return android_path, f"reference path is neither file nor directory, using original path: {android_path}"

    def build_e2e_prompt(
        self,
        nodes: list,
        android_path: str,
        target_path: str,
        output_path: str,
        execution_dir: str | None = None,
    ) -> str:
        """Build E2E prompt — concise version that relies on auto-loaded skills."""
        # Flatten loop nodes to get all skills
        flat_nodes = []
        for node in nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
            else:
                flat_nodes.append(node)

        skill_names = [n.skill for n in flat_nodes if n.skill]
        has_feature_scope = any(n.id == "feature-scope" for n in flat_nodes)
        is_kmp_migration = any(
            n.skill in {"android-project-analyst-team", "android-to-kmp-migrator-team", "kmp-test-validator-team"}
            for n in flat_nodes
        )
        use_kmp_orchestrator = is_kmp_migration
        if use_kmp_orchestrator and "kmp-migration-orchestrator" not in skill_names:
            skill_names.insert(0, "kmp-migration-orchestrator")
        skill_names = list(dict.fromkeys(skill_names))
        needs_feature_tree_output = any(
            n.skill == "android-source-analysis" or n.id == "e2e-case-gen"
            for n in flat_nodes
        )
        needs_test_intents_output = any(
            n.skill == "app-testcase-design"
            or n.id in {"e2e-case-gen", "e2e-case-run", "e2e-report"}
            for n in flat_nodes
        )
        is_ui_visual_align = any(n.skill == "kmp-ui-visual-aligner-node" for n in flat_nodes)

        prompt_parts = []
        prompt_parts.append("=" * 60)
        if is_ui_visual_align:
            prompt_parts.append("KMP UI VISUAL ALIGNMENT TASK — SINGLE NODE EXECUTION")
        else:
            prompt_parts.append("E2E MIGRATION TASK — FULL-LINK EXECUTION")
        prompt_parts.append("=" * 60)
        prompt_parts.append("")
        if is_ui_visual_align:
            platform_config = get_platform_config()
            multimodal_model = (
                (platform_config.get("ui_visual_alignment") or {}).get("multimodal_model") or {}
            )
            prompt_parts.append(f"Android reference screenshot path: {android_path}")
            prompt_parts.append(f"KMP project path: {target_path}")
            prompt_parts.append("")
            prompt_parts.append("UI VISUAL ALIGNER INPUT CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("- Treat `android_path` as the Android reference screenshot file or screenshot directory, not an Android project.")
            prompt_parts.append("- Treat `target_path` as the KMP project root.")
            prompt_parts.append("- Run the `kmp-ui-visual-aligner-node` skill as a standalone node.")
            prompt_parts.append("- Generate node artifacts under the KMP project at `.a2c/kmp-migration/nodes/ui-visual-aligner/`.")
            prompt_parts.append("- Also mirror the final report or a short pointer under the task output directory for Suite visibility when useful.")
            prompt_parts.append("")
            prompt_parts.append("Multimodal model config for semantic screenshot inspection:")
            prompt_parts.append(f"- Config file: {get_config_paths().get('runtime')}")
            prompt_parts.append(f"- Enabled: {bool(multimodal_model.get('enabled', True))}")
            prompt_parts.append(f"- Provider: {multimodal_model.get('provider') or ''}")
            prompt_parts.append(f"- Model: {multimodal_model.get('name') or ''}")
            prompt_parts.append(f"- Base URL: {multimodal_model.get('base_url') or ''}")
            prompt_parts.append("- API key is stored in the runtime config file; do not print it in logs or reports.")
            prompt_parts.append("- If enabled but model name, base URL, or API key is missing, mark semantic visual inspection as BLOCKED instead of guessing.")
            prompt_parts.append("- You MUST run the skill script `scripts/semantic_visual_inspect.py` for semantic issue selection after deterministic scoring.")
            prompt_parts.append("- Do not use the coding agent's text model as a substitute for semantic screenshot inspection.")
            prompt_parts.append("Expected semantic inspector command shape:")
            prompt_parts.append("  <python> <skill-path>/scripts/semantic_visual_inspect.py \\")
            prompt_parts.append(f"    --runtime-config {get_config_paths().get('runtime')} \\")
            prompt_parts.append("    --reference <android-reference.png> \\")
            prompt_parts.append("    --candidate <kmp-generated.png> \\")
            prompt_parts.append("    --score <artifact-dir>/score-report/<visual_id>/score.json \\")
            prompt_parts.append("    --out <artifact-dir>/visual-issues.json \\")
            prompt_parts.append("    --visual-id <visual_id>")
        else:
            prompt_parts.append(f"Android source project: {android_path}")
            prompt_parts.append(f"Target project: {target_path}")
        if output_path:
            prompt_parts.append(f"Output directory: {output_path}")
        prompt_parts.append("")

        if skill_names:
            prompt_parts.append("PROJECT-LOCAL SKILL RESOLUTION:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("Prefer project-local skill files over global/user skill installations when names duplicate.")
            for skill_name in skill_names:
                if execution_dir:
                    prompt_parts.append(f"- {skill_name}: {execution_dir}/.opencode/skills/{skill_name}/SKILL.md")
                prompt_parts.append(f"- {skill_name} target mirror: {target_path}/.opencode/skills/{skill_name}/SKILL.md")
            prompt_parts.append("If a skill tool reports the skill is missing or a duplicate global skill is selected, read the listed project-local SKILL.md directly and follow it.")
            prompt_parts.append("")

        if is_ui_visual_align:
            prompt_parts.append("UI VISUAL ALIGNMENT CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("Execute exactly one node. The node must:")
            prompt_parts.append("  1. Add or repair deterministic Compose preview/screenshot capture in the KMP project.")
            prompt_parts.append("  2. Generate KMP screenshots.")
            prompt_parts.append("  3. Produce deterministic score evidence: score.json, heatmap.png, side-by-side.png.")
            prompt_parts.append("  4. Use multimodal/semantic inspection to select zero, one, or two actionable visual issues.")
            prompt_parts.append("  5. Apply only targeted UI fixes for selected issues, then rerun screenshot generation and scoring.")
            prompt_parts.append("  6. Stop after PASS, BLOCKED, or 3 repair loops.")
            prompt_parts.append("Do not run the full KMP migration or validator pipeline.")
            prompt_parts.append("Do not treat status bar time/battery/signal differences as visual issues.")
            prompt_parts.append("")

        if use_kmp_orchestrator:
            kmp_artifact_root = f"{target_path}/.a2c/kmp-migration"
            foundation_library_path = (
                f"{target_path}/.opencode/skills/android-to-kmp-migrator-team/"
                "references/harmonyos-kmp-foundation-libraries.md"
            )
            foundation_api_knowledge_path = (
                f"{target_path}/.opencode/skills/android-to-kmp-migrator-team/"
                "references/foundation-api-knowledge/index.json"
            )
            prompt_parts.append("KMP ORCHESTRATOR CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("This incremental Android-to-KMP pipeline MUST use /kmp-migration-orchestrator as the governing migration contract.")
            prompt_parts.append("Do not treat the visible pipeline nodes as independent ad hoc steps; treat them as UI-visible phases of the orchestrator workflow.")
            prompt_parts.append("")
            prompt_parts.append("Phase mapping:")
            prompt_parts.append("  - Step [feature-scope] = Orchestrator Pre-Flight feature-tree scope normalization")
            prompt_parts.append("  - Step [scope-bind] = deterministic source scope binding before Phase 1")
            prompt_parts.append("  - Step [android-project-analyst-team] / [diff-analyze] = scoped Orchestrator Phase 1 source analysis and parity contracts")
            prompt_parts.append("  - Step [android-to-kmp-migrator-team] / [incremental-migrate] = Orchestrator Phase 2 KMP implementation")
            prompt_parts.append("  - Step [kmp-test-validator-team] / [validate] = scoped fast validation, then optional full validation when required")
            prompt_parts.append("  - Step [report] = Orchestrator Phase 4 final report and remaining-gap gate")
            prompt_parts.append("")
            prompt_parts.append("Before completing pre-flight and before every phase transition, apply the orchestrator references when present:")
            prompt_parts.append("  references/artifact-contract.md, references/feature-tree-scope.md, references/phase-gates.md,")
            prompt_parts.append("  references/gate-enforcement.md, references/ui-tree-handoff.md, and references/parity-contract.md.")
            prompt_parts.append("")
            prompt_parts.append("Canonical KMP artifact root:")
            prompt_parts.append(f"  {kmp_artifact_root}")
            prompt_parts.append("The task output directory may be used as a platform mirror, but KMP orchestration artifacts and gate evidence must be written under the canonical root.")
            prompt_parts.append("")

            prompt_parts.append("KMP FOUNDATION LIBRARY DEPENDENCY CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("When the target has HarmonyOS/OpenHarmony markers or the benchmark requires ohosArm64, dependency resolution MUST use the project-local HarmonyOS KMP foundation library reference:")
            prompt_parts.append(f"  {foundation_library_path}")
            prompt_parts.append("It MUST also use the fixed API knowledge base for selected foundation-library APIs; do not infer APIs from library names and do not probe Maven during normal migration:")
            prompt_parts.append(f"  {foundation_api_knowledge_path}")
            prompt_parts.append("When a knowledge-base entry has a `cookbook` path, read that cookbook and follow its recommended imports, replacement patterns, and HarmonyOS constraints before writing code.")
            prompt_parts.append("Before implementation, write dependency artifacts under:")
            prompt_parts.append(f"  {kmp_artifact_root}/nodes/phase2/dependency_resolution.json")
            prompt_parts.append(f"  {kmp_artifact_root}/nodes/phase2/dependency_resolution_report.md")
            prompt_parts.append("Those artifacts MUST include `Source Dependency Inventory`, `Foundation Library Replacement Plan`, and `Foundation API Knowledge` sections.")
            prompt_parts.append("Inventory Android-only source Gradle dependencies/imports including Hilt/Dagger, Retrofit/OkHttp, Room/SQLite, DataStore/SharedPreferences/MMKV, Coil/Glide/Picasso, WorkManager, Firebase, protobuf/Wire, paging, logging, crypto, and test libraries.")
            prompt_parts.append("For each in-scope dependency choose exactly one decision: reuse_existing, replace_with_foundation_library, wrap_with_expect_actual, out_of_scope, or blocked.")
            prompt_parts.append("For every selected foundation coordinate, record the matching API knowledge entry, linked cookbook path when present, or `api_knowledge_missing`; if missing, block or choose another known coordinate instead of guessing imports/signatures.")
            prompt_parts.append("Do not silently downgrade in-scope persistence, networking, image loading, DI, logging, paging, protobuf, or stream-test behavior to final in-memory repositories, fake API clients, manual service locators, placeholders, or unverified stubs when the foundation reference lists a compatible production library.")
            prompt_parts.append("Use the listed KMP/HarmonyOS library or record a concrete build/API blocker with user-visible impact. Final validation must check this plan was followed.")
            prompt_parts.append("")

            prompt_parts.append("KMP PHASE 1 REQUIRED ARTIFACT CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("Phase 1 MUST NOT collapse analysis, PRD, UI tree, and parity contracts into a single Markdown file.")
            prompt_parts.append("Before marking the Phase 1/analyze step complete, write these canonical files under the KMP artifact root:")
            prompt_parts.append(f"  - {kmp_artifact_root}/spec/prd.md")
            prompt_parts.append(f"  - {kmp_artifact_root}/spec/design.md")
            prompt_parts.append(f"  - {kmp_artifact_root}/spec/verification.md")
            prompt_parts.append(f"  - {kmp_artifact_root}/spec/migration-plan.md")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1/ui_tree.json")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1/ui_tree.schema.json")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1/ui_parity_matrix.json")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1/logic_behavior_contract.json")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1/source_analysis_report.md")
            prompt_parts.append(f"  - {kmp_artifact_root}/nodes/phase1-analysis/report.md")
            prompt_parts.append("If UI is in scope, `ui_tree.json` and `ui_parity_matrix.json` are required even when visual screenshots are absent.")
            prompt_parts.append("If no UI is in scope, write an explicit `ui_tree.json` with `ui_scope: not_applicable` and the reason.")
            prompt_parts.append("Final migration/validation must consume these files by path; do not rely on prose-only source_analysis_spec.md.")
            prompt_parts.append("")

            prompt_parts.append("KMP INCREMENTAL IMPLEMENTATION ORDER:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("For UI-bearing incremental scopes, do not implement pure static UI first and do not attempt full UI+full logic in one pass.")
            prompt_parts.append("Use this order inside the migration implementation phase:")
            prompt_parts.append("  1. State contract: define the screen state, events, navigation parameters, and minimal data models needed to render the selected UI.")
            prompt_parts.append("  2. Thin logic + UI: implement the Compose UI together with a minimal ViewModel/state holder and mock or fixture repository so the screen renders from state, not hardcoded literals.")
            prompt_parts.append("  3. Early compile gate: run a narrow Gradle/source-set compile check before visual or deep logic work.")
            prompt_parts.append("  4. Visual alignment: if Android reference screenshots are provided in the user prompt or artifact contract, generate KMP screenshots and run the UI visual aligner workflow before deep logic fill. If no screenshots are provided, record `visual_alignment_status: SKIPPED_NO_REFERENCE_SCREENSHOT`.")
            prompt_parts.append("  5. Full logic fill: replace fixtures with source-backed repositories, API/cache/persistence/platform adapters, permissions, and navigation effects while preserving the already-aligned UI state contract.")
            prompt_parts.append(f"     Before leaving Phase 2, write {kmp_artifact_root}/nodes/phase2/logic_fill_status.json with status COMPLETE/PARTIAL/BLOCKED, replaced_fixtures, retained_fixtures_with_scope_reason, source_backed_components, and remaining_gaps.")
            prompt_parts.append(f"     Also write {kmp_artifact_root}/nodes/phase2/post_visual_logic_fill_report.md explaining what logic was filled after visual alignment and why any fixture/mock remains.")
            prompt_parts.append("  6. Regression gate: rerun compile and, when screenshots exist, rerun screenshot scoring after full logic is wired.")
            prompt_parts.append("  7. Final validation/package gate: only then run broader validation, HAP packaging, and final report synthesis.")
            prompt_parts.append("Do not mark a UI-bearing slice complete if the UI is hardcoded without state surfaces, or if full logic rewires the UI without a regression screenshot/visual note.")
            prompt_parts.append("Do not proceed from visual alignment directly to validation without the post-visual logic fill artifacts above.")
            prompt_parts.append("")

        if has_feature_scope:
            prompt_parts.append("FEATURE SCOPE MOCK NODE:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("This pipeline includes Step [feature-scope], a mocked application feature analysis / selection node.")
            prompt_parts.append("Do NOT regenerate the application feature tree from source in this step.")
            feature_tree_source_path = self._feature_tree_source_path()
            if feature_tree_source_path:
                prompt_parts.append("Use this configured feature tree JSON as the feature inventory input:")
                prompt_parts.append(f"  {feature_tree_source_path}")
            else:
                prompt_parts.append("No feature tree source path is configured; rely on the UI-provided FEATURE TREE SELECTION if present.")
            prompt_parts.append("The UI may append a FEATURE TREE SELECTION section to this prompt; if present, use that selected scope.")
            prompt_parts.append("")
            prompt_parts.append("The feature tree may have variable depth. Treat any node without children as a selectable leaf feature,")
            prompt_parts.append("and preserve each selected node's path, raw_identifier, source_file/source_files, and source_section when available.")
            prompt_parts.append("")
            prompt_parts.append("If no UI selection is provided, choose a small incremental demo scope:")
            prompt_parts.append("  - Prefer the first non-leaf page under the hardcoded feature tree.")
            prompt_parts.append("  - Otherwise choose the first non-leaf node with no more than 30 descendant leaf features.")
            prompt_parts.append("  - If neither exists, choose the first leaf feature.")
            prompt_parts.append("")
            prompt_parts.append("Write the resolved selection contract to:")
            prompt_parts.append(f"  {output_path}/source_analysis/feature_scope_selection.json")
            if use_kmp_orchestrator:
                prompt_parts.append("Also write the same resolved selection contract to the orchestrator pre-flight artifact path:")
                prompt_parts.append(f"  {target_path}/.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json")
                prompt_parts.append("Copy or reference the hardcoded feature tree at:")
                prompt_parts.append(f"  {target_path}/.a2c/kmp-migration/nodes/preflight/feature_tree.json")
            prompt_parts.append("The JSON MUST include: featureTreePath, selectedPath, selectionMode, expandedFeatures,")
            prompt_parts.append("sourceFiles, featureCount, and notes. Downstream KMP analysis, migration, validation,")
            prompt_parts.append("and test generation MUST use this file as the in-scope boundary.")
            prompt_parts.append("")

        if is_ui_visual_align:
            prompt_parts.append("UI VISUAL ALIGNMENT OUTPUTS:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"Canonical node artifact directory: {target_path}/.a2c/kmp-migration/nodes/ui-visual-aligner")
            prompt_parts.append("Required files:")
            prompt_parts.append("  - input-contract.json")
            prompt_parts.append("  - preview-plan.md")
            prompt_parts.append("  - screenshot-run.md")
            prompt_parts.append("  - score-report/<visual_id>/score.json")
            prompt_parts.append("  - score-report/<visual_id>/heatmap.png")
            prompt_parts.append("  - score-report/<visual_id>/side-by-side.png")
            prompt_parts.append("  - visual-issues.json")
            prompt_parts.append("  - visual-alignment-report.md")
            prompt_parts.append("")

        if use_kmp_orchestrator:
            scope_binding_path = f"{target_path}/.a2c/kmp-migration/nodes/preflight/scope_binding.json"
            prompt_parts.append("STRICT SCOPED INCREMENTAL EXECUTION:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("This is an incremental page/feature migration, not a full-project migration.")
            prompt_parts.append("The platform pre-flight may materialize a deterministic scope binding artifact at:")
            prompt_parts.append(f"  {scope_binding_path}")
            prompt_parts.append("If that file exists, it is the hard execution boundary for Phase 1, Phase 2, and Phase 3.")
            prompt_parts.append("")
            prompt_parts.append("Phase 1 may inspect only:")
            prompt_parts.append("  - files listed in scope_binding.json.sourceFiles")
            prompt_parts.append("  - direct parent navigation/shell files listed in scope_binding.json.parentRoutes or uiOwners")
            prompt_parts.append("  - direct adapter/item/layout, ViewModel, repository/API, and resource dependencies listed in scope_binding.json")
            prompt_parts.append("  - a newly discovered direct dependency only when the report records the exact source evidence and reason")
            prompt_parts.append("Do not scan or migrate unrelated sibling pages just because they share the same parent feature-tree node.")
            prompt_parts.append("")
            prompt_parts.append("Phase 2 must implement only selected feature leaves plus required ancestor shell/context from scope_binding.json.")
            prompt_parts.append("Phase 3 defaults to fast scoped validation: static diagnostics, common/source-set compile checks, target module build, and scoped fidelity audit.")
            prompt_parts.append("Full Android/iOS/HarmonyOS validation is required only when the scope changed shared platform wiring, final completion is being claimed, or a gate explicitly requires it.")
            prompt_parts.append("")

            prompt_parts.append("HARMONYOS HAP PACKAGING GATE:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("When the target contains `harmonyApp`, Phase 3 must attempt HarmonyOS packaging after KMP publish when the required tools are available.")
            prompt_parts.append("Required order:")
            prompt_parts.append("  1. Run the relevant Gradle publish task, for example `./gradlew :composeApp:publishDebugBinariesToHarmonyApp`, when it exists.")
            prompt_parts.append("  2. Prefer the target template runscript when present, for example `runscript/runOhosApp-Mac.sh` on macOS or `runscript/runOhosApp-Win.bat` on Windows, because it sets DevEco/ohpm/hvigor paths correctly.")
            prompt_parts.append("  3. If running commands manually from `harmonyApp`, run `ohpm install --all` before any hvigor assemble command so `compose.har` is expanded into `oh_modules` and CMake can find `compose::skikobridge`.")
            prompt_parts.append("  4. Run hvigor sync with DevEco's bundled hvigor when available, for example `node \"$DEVECO_HOME/tools/hvigor/bin/hvigorw.js\" --sync -p product=default -p buildMode=debug --analyze=normal --parallel --incremental --daemon`.")
            prompt_parts.append("  5. Run HAP packaging using DevEco's bundled hvigor when available, for example `node \"$DEVECO_HOME/tools/hvigor/bin/hvigorw.js\" --mode module -p module=entry@default -p product=default -p buildMode=debug -p requiredDeviceType=phone assembleHap --analyze=normal --parallel --incremental --daemon`; fall back to `./hvigorw assembleHap`, `hvigorw assembleHap`, or `hvigor assembleHap` only when bundled hvigor is unavailable.")
            prompt_parts.append("  6. Collect produced `.hap` files from `harmonyApp/**/build/**/outputs/**/*.hap` or equivalent output directories.")
            prompt_parts.append("Capture `ohpm install`, hvigor sync, and hvigor assemble logs. If HAP packaging cannot run, write an explicit `hap_packaging_status: BLOCKED` or `SKIPPED_WITH_REASON` entry in validation and final reports with the exact missing prerequisite: ohpm, hvigor/hvigorw, DevEco SDK, signing config, Node/npm runtime, HarmonyOS SDK, or missing/invalid compose.har.")
            prompt_parts.append("Do not report `skikobridge` as a missing standalone HAR. In this template it is provided by `compose.har` after `ohpm install --all`; if CMake cannot find `compose::skikobridge`, first verify that `harmonyApp/oh_modules` contains the expanded compose package.")
            prompt_parts.append("Do not claim HarmonyOS package validation is complete when `harmonyApp` exists but HAP packaging was not attempted or not explained.")
            prompt_parts.append("")

        if "android-to-kmp-migrator-team" in skill_names or "kmp-test-validator-team" in skill_names:
            prompt_parts.append("KMP QUALITY GATES FROM ZPY FIXES:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("App shell fidelity is a hard gate. If the Android source has custom drawer/header/menu, root fragment host, player holder/bottom sheet/mini-player, CoordinatorLayout/AppBarLayout/collapsing toolbar, tabs/ViewPager, or source-specific toolbar/search behavior, the KMP app shell must preserve those landmarks before feature slices are marked complete.")
            prompt_parts.append("Do not accept a generic Material3 app shell (ModalNavigationDrawer, simple TopAppBar, static menu items, no player holder/bottom sheet) as faithful when the source shell is custom. Mark it partial and remediate.")
            prompt_parts.append("A selected feature or slice is not completed merely because placeholder UI compiles. If its data/logic/player/persistence path is still Stub/empty/default, mark that feature/slice blocked or partial and explain the missing implementation.")
            prompt_parts.append("Validation must compare reports against the actual target tree. If reports claim implemented files/features that are absent, or the target mostly contains StubRepository/emptyList/default data, write project_status: partial and do not claim completion.")
            prompt_parts.append("")

        prompt_parts.append("EXECUTION PIPELINE (follow this order):")
        prompt_parts.append("-" * 40)
        for i, node in enumerate(flat_nodes, 1):
            marker = node.skill or node.id
            skill_label = node.skill or node.subagent_type or "manual"
            prompt_parts.append(f"  Step {i}: [{marker}] {node.name} ({skill_label})")
            if node.description:
                prompt_parts.append(f"          {node.description}")
        prompt_parts.append("")

        prompt_parts.append("STEP ACTIVATION PROTOCOL:")
        prompt_parts.append("-" * 40)
        prompt_parts.append("Before you start EACH step, you MUST output a marker line in this EXACT format:")
        prompt_parts.append("")
        for node in flat_nodes:
            marker = node.skill or node.id
            prompt_parts.append(f"  ▶ [SKILL:{marker}]  ← {node.name}")
        prompt_parts.append("")
        prompt_parts.append("Example: When you are about to start the '源码分析' step, output:")
        prompt_parts.append("  ▶ [SKILL:e2e-source-analysis]")
        prompt_parts.append("")
        prompt_parts.append("CRITICAL: You MUST output the [SKILL:...] marker BEFORE starting each step,")
        prompt_parts.append("including steps that don't use a skill (e.g. test execution, report generation).")
        prompt_parts.append("The marker must match EXACTLY as shown above. This is how the platform tracks progress.")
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

        prompt_parts.append("OUTPUT REQUIREMENTS:")
        prompt_parts.append("-" * 40)
        prompt_parts.append(f"  ★ Your output directory: {output_path}")
        if use_kmp_orchestrator:
            prompt_parts.append(f"  ★ Canonical KMP orchestration artifacts MUST be written under: {target_path}/.a2c/kmp-migration")
            prompt_parts.append("  ★ The task output directory is only for platform-visible mirrors and legacy task artifacts.")
            prompt_parts.append("  ★ Do NOT write to stale shared locations (e.g. ./source_analysis/, ./test_pipeline_outputs/ outside this task, ./testcase_design/, ./test_report/).")
        elif is_ui_visual_align:
            prompt_parts.append(f"  ★ Canonical UI visual alignment artifacts MUST be written under: {target_path}/.a2c/kmp-migration/nodes/ui-visual-aligner")
            prompt_parts.append(f"  ★ Task output directory for Suite-visible mirrors: {output_path}")
            prompt_parts.append("  ★ Do NOT use stale screenshots or stale score reports from previous runs.")
        else:
            prompt_parts.append("  ★ ALL generated files MUST be written to this directory ONLY.")
            prompt_parts.append("  ★ Do NOT write to any other location (e.g. ./source_analysis/, ./test_pipeline_outputs/).")
        prompt_parts.append("")
        prompt_parts.append("  Per-step output paths:")
        for i, node in enumerate(flat_nodes, 1):
            marker = node.skill or node.id
            if node.id == "feature-scope":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - input: existing feature_tree.json")
                prompt_parts.append(f"      - output: {output_path}/source_analysis/feature_scope_selection.json")
                if use_kmp_orchestrator:
                    prompt_parts.append(f"      - canonical: {target_path}/.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json")
            elif node.id == "scope-bind":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - input: {target_path}/.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json")
                prompt_parts.append(f"      - output: {output_path}/source_analysis/scope_binding.json")
                if use_kmp_orchestrator:
                    prompt_parts.append(f"      - canonical: {target_path}/.a2c/kmp-migration/nodes/preflight/scope_binding.json")
            elif node.skill == "android-source-analysis":
                prompt_parts.append(f"    Step {i} [{marker}]: {output_path}/source_analysis/feature_tree.json")
            elif node.skill == "app-testcase-design":
                prompt_parts.append(f"    Step {i} [{marker}]: {output_path}/testcase_design/test_intents.json")
            elif node.id == "e2e-case-gen":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - {output_path}/source_analysis/feature_tree.json")
                prompt_parts.append(f"      - {output_path}/testcase_design/test_intents.json")
            elif node.id == "e2e-case-run" or node.id == "e2e-report":
                prompt_parts.append(f"    Step {i} [{marker}]: {output_path}/test_report/")
        prompt_parts.append("")
        output_item_no = 1
        if needs_feature_tree_output:
            prompt_parts.append(f"  {output_item_no}. feature_tree.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/source_analysis/feature_tree.json")
            prompt_parts.append("     Create the directory first: New-Item -ItemType Directory -Force -Path '" + output_path + "/source_analysis'")
            prompt_parts.append("")
            output_item_no += 1
        if has_feature_scope:
            prompt_parts.append(f"  {output_item_no}. feature_scope_selection.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/source_analysis/feature_scope_selection.json")
            if use_kmp_orchestrator:
                prompt_parts.append("     and:")
                prompt_parts.append(f"     {target_path}/.a2c/kmp-migration/nodes/preflight/feature_scope_selection.json")
            prompt_parts.append("     This file is the authoritative scope contract for all later KMP incremental migration steps.")
            prompt_parts.append("")
            output_item_no += 1
        if any(n.id == "scope-bind" for n in flat_nodes):
            prompt_parts.append(f"  {output_item_no}. scope_binding.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/source_analysis/scope_binding.json")
            if use_kmp_orchestrator:
                prompt_parts.append("     and:")
                prompt_parts.append(f"     {target_path}/.a2c/kmp-migration/nodes/preflight/scope_binding.json")
            prompt_parts.append("     Later KMP analysis, migration, and validation MUST treat this as the hard scoped execution boundary.")
            prompt_parts.append("")
            output_item_no += 1
        if needs_test_intents_output:
            prompt_parts.append(f"  {output_item_no}. test_intents.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/testcase_design/test_intents.json")
            prompt_parts.append("     Create the directory first: New-Item -ItemType Directory -Force -Path '" + output_path + "/testcase_design'")
            prompt_parts.append("")
            output_item_no += 1
            prompt_parts.append(f"  {output_item_no}. All test intents (test_intents.json) MUST be written in Chinese (中文).")
            prompt_parts.append("")
        prompt_parts.append("")
        prompt_parts.append("⚠ CRITICAL — DO NOT READ OLD ARTIFACTS:")
        prompt_parts.append("-" * 40)
        prompt_parts.append("  Do NOT read or reuse any files from:")
        prompt_parts.append("    - ./test_pipeline_outputs/ (except YOUR output directory)")
        prompt_parts.append("    - ./source_analysis/")
        prompt_parts.append("    - ./testcase_design/")
        prompt_parts.append("    - ./test_report/")
        prompt_parts.append("  These may contain outputs from PREVIOUS runs and are NOT yours.")
        prompt_parts.append(f"  Your outputs go to: {output_path}")
        prompt_parts.append("  If files already exist in your output directory, OVERWRITE them with fresh data.")
        prompt_parts.append("  Each task run MUST produce its OWN artifacts from scratch.")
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
        prompt_parts.append("BEGIN EXECUTION NOW — remember to announce each step with the ▶ [SKILL:...] marker!")
        prompt_parts.append("=" * 60)

        return "\n".join(prompt_parts)

    def _detect_skill(self, text: str, known_skills: list) -> str | None:
        """Detect skill activation from AI text output or tool_use events."""
        tool_match = re.search(r'\[tool_use\]\s*(\{.*\})\s*$', text.strip())
        if tool_match:
            try:
                event = json.loads(tool_match.group(1))
                part = event.get("part") or {}
                state = part.get("state") or {}
                tool_name = part.get("tool")
                skill_name = (state.get("input") or {}).get("name")
                if tool_name == "skill" and skill_name in known_skills:
                    return skill_name
            except Exception:
                pass

        # Only accept an explicit standalone progress marker. OpenCode may echo the
        # full prompt or print duplicate-skill warnings that include skill names;
        # loose matching here causes nodes to be marked complete without execution.
        match = re.search(r'^(?:\[[^\]]+\]\s*)?(?:[│|]\s*)?▶\s*\[SKILL:([a-zA-Z0-9_-]+)\]', text.strip())
        if match:
            skill = match.group(1)
            if skill in known_skills:
                return skill

        # OpenCode often emits the required marker through a bash echo tool call.
        # In that case the standalone marker is nested inside the tool_use JSON
        # output, so parse only completed bash tool output instead of searching
        # arbitrary logs for skill names.
        if "[tool_use]" in text and "▶ [SKILL:" in text:
            try:
                payload = text[text.index("{"):]
                event = json.loads(payload)
                part = event.get("part") or {}
                state = part.get("state") or {}
                if part.get("tool") == "bash" and state.get("status") == "completed":
                    candidate_text = "\n".join(
                        str(value or "")
                        for value in [
                            state.get("output"),
                            (state.get("metadata") or {}).get("output"),
                        ]
                    )
                    for candidate_line in candidate_text.splitlines():
                        nested = re.search(r'^\s*▶\s*\[SKILL:([a-zA-Z0-9_-]+)\]', candidate_line.strip())
                        if nested:
                            skill = nested.group(1)
                            if skill in known_skills:
                                return skill
            except Exception:
                pass

        return None

    @staticmethod
    def _feature_selection_block(prompt: str) -> str:
        marker = "FEATURE TREE SELECTION (UI SELECTED SCOPE):"
        idx = prompt.find(marker)
        if idx < 0:
            return ""
        return prompt[idx:].strip()

    @staticmethod
    def _parse_feature_selection(prompt: str | None) -> dict | None:
        if not prompt:
            return None
        block = AgentRunner._feature_selection_block(prompt)
        if not block:
            return None
        match = re.search(r"```json\s*(.*?)\s*```", block, re.S)
        raw = match.group(1) if match else block.split(":", 1)[-1].strip()
        try:
            parsed = json.loads(raw)
        except Exception:
            return None
        return parsed if isinstance(parsed, dict) else None

    def _materialize_feature_scope_selection(self, target_path: str, output_path: str, custom_prompt: str | None) -> dict | None:
        selection = self._parse_feature_selection(custom_prompt)
        if not selection:
            return None

        source_tree = self._feature_tree_source_path()
        task_scope_dir = Path(output_path) / "source_analysis" if output_path else None
        preflight_dir = Path(target_path) / ".a2c" / "kmp-migration" / "nodes" / "preflight"
        legacy_scope_dir = Path(target_path) / ".a2c" / "kmp-migration" / "source_analysis"
        preflight_dir.mkdir(parents=True, exist_ok=True)
        legacy_scope_dir.mkdir(parents=True, exist_ok=True)
        if task_scope_dir:
            task_scope_dir.mkdir(parents=True, exist_ok=True)

        if source_tree:
            selection.setdefault("featureTreePath", str(source_tree))
        else:
            selection.setdefault("featureTreePath", "")
        selection.setdefault("selectionMode", "ui-multi-select")
        selection.setdefault("notes", [])
        if isinstance(selection["notes"], list):
            selection["notes"].append("Materialized by SUITE feature-scope mock node before LLM analysis.")

        selection_text = json.dumps(selection, ensure_ascii=False, indent=2)
        written = []
        for path in [
            task_scope_dir / "feature_scope_selection.json" if task_scope_dir else None,
            preflight_dir / "feature_scope_selection.json",
            legacy_scope_dir / "feature_scope_selection.json",
        ]:
            if path is None:
                continue
            path.write_text(selection_text + "\n", encoding="utf-8")
            written.append(str(path))

        if source_tree and source_tree.is_file():
            feature_tree_text = source_tree.read_text(encoding="utf-8")
            (preflight_dir / "feature_tree.json").write_text(feature_tree_text, encoding="utf-8")
            written.append(str(preflight_dir / "feature_tree.json"))

        return {
            "selection": selection,
            "written": written,
            "feature_count": selection.get("featureCount") or len(selection.get("expandedFeatures") or []),
        }

    @staticmethod
    def _rel_source_file(value: object) -> str | None:
        if not isinstance(value, str):
            return None
        value = value.strip()
        if not value:
            return None
        marker = "/app/src/"
        if marker in value:
            return "app/src/" + value.split(marker, 1)[1]
        if value.startswith("app/src/"):
            return value
        return value

    @staticmethod
    def _classify_scope_file(rel_path: str) -> str:
        lower = rel_path.lower()
        name = Path(rel_path).name.lower()
        if "/res/" in lower:
            return "resources"
        if "adapter" in lower or "viewholder" in lower or "holder" in lower or "/item/" in lower:
            return "adapterOwners"
        if "viewmodel" in lower or name.endswith("vm.kt") or name.endswith("vm.java"):
            return "viewModels"
        if "repository" in lower or "manager" in lower or "service" in lower or "database" in lower or "dao" in lower:
            return "repositories"
        if "fragment" in lower or "activity" in lower or "screen" in lower or "ui" in lower:
            return "uiOwners"
        return "supportingFiles"

    @staticmethod
    def _source_file_exists(android_root: Path, rel_path: str) -> bool:
        try:
            return (android_root / rel_path).is_file()
        except Exception:
            return False

    def _build_scope_binding(self, android_path: str, selection: dict) -> dict:
        android_root = Path(android_path).expanduser()
        files: set[str] = set()
        raw_identifiers: list[dict] = []

        for rel in selection.get("sourceFiles") or []:
            normalized = self._rel_source_file(rel)
            if normalized:
                files.add(normalized)

        for feature in selection.get("expandedFeatures") or []:
            if not isinstance(feature, dict):
                continue
            normalized = self._rel_source_file(feature.get("source_file"))
            if normalized:
                files.add(normalized)
            for rel in feature.get("source_files") or []:
                normalized = self._rel_source_file(rel)
                if normalized:
                    files.add(normalized)
            raw = feature.get("raw_identifier")
            if raw:
                raw_identifiers.append({
                    "path": feature.get("path"),
                    "name": feature.get("name"),
                    "rawIdentifier": raw,
                    "sourceFile": normalized,
                })

        grouped: dict[str, list[str]] = {
            "uiOwners": [],
            "adapterOwners": [],
            "viewModels": [],
            "repositories": [],
            "resources": [],
            "supportingFiles": [],
        }
        missing: list[str] = []
        for rel in sorted(files):
            grouped[self._classify_scope_file(rel)].append(rel)
            if not self._source_file_exists(android_root, rel):
                missing.append(rel)

        selected_paths = selection.get("selectedPaths") or []
        ancestor_context = selection.get("ancestorContext") or []
        expanded = selection.get("expandedFeatures") or []
        feature_count = selection.get("featureCount") or len(expanded)
        try:
            feature_count_num = int(feature_count)
        except Exception:
            feature_count_num = len(expanded)
        broad_scope = feature_count_num > 30

        parent_routes = []
        for path in ancestor_context:
            if isinstance(path, str):
                parent_routes.append({"path": path, "reason": "ancestorContext from selected feature tree path"})

        selected_leaf_paths = []
        for feature in expanded:
            if isinstance(feature, dict) and feature.get("path"):
                selected_leaf_paths.append(feature["path"])

        binding = {
            "schemaVersion": "1.0",
            "source": "HarmonyAINativeSUITE scope-bind node",
            "selectedPaths": selected_paths,
            "selectedLeafPaths": selected_leaf_paths,
            "ancestorContext": ancestor_context,
            "featureCount": feature_count_num,
            "scopeMode": "too_broad_review_recommended" if broad_scope else "focused_incremental",
            "sourceFiles": sorted(files),
            "parentRoutes": parent_routes,
            "rawIdentifiers": raw_identifiers,
            "outOfScope": [
                "Unselected sibling pages/features under the same parent tree node",
                "Playback/download/settings/search/detail flows unless listed in selectedLeafPaths or required as direct dependency",
                "Full-project migration and full-project SPEC generation",
            ],
            "phase1AllowedReads": {
                "primaryFiles": sorted(files),
                "allowedExpansion": [
                    "direct parent navigation/shell owner",
                    "direct adapter/ViewHolder/item layout dependency",
                    "direct ViewModel/repository/API dependency",
                    "direct resource referenced by an in-scope source file",
                ],
                "expansionRule": "Any expansion must cite source evidence and be written back into scope_binding.json or Phase 1 gate-audit.md.",
            },
            "phase2ImplementationBoundary": {
                "mustImplement": "selectedLeafPaths plus required ancestor page/navigation/container context",
                "mustNotImplement": "unselected sibling feature leaves unless a direct dependency is proven",
                "statusRequiredForEveryLeaf": ["implemented", "reused_existing", "blocked", "out_of_scope", "accepted_difference"],
            },
            "phase3ValidationBoundary": {
                "defaultMode": "fast_scoped_validation",
                "requiredChecks": [
                    "static diagnostics for changed KMP files",
                    "common/source-set compile checks when available",
                    "target module build affected by the slice",
                    "HarmonyOS publish plus HAP packaging when harmonyApp and hvigor/hvigorw are available",
                    "scoped fidelity audit against ui_tree/ui_parity/logic contracts",
                ],
                "fullValidationTriggers": [
                    "shared platform wiring changed",
                    "final complete migration status is claimed",
                    "platform-specific actuals or packaging changed",
                    "harmonyApp exists and HAP packaging status is not yet recorded",
                ],
            },
            **grouped,
            "missingSourceFiles": missing,
            "notes": [
                "Generated before LLM execution to prevent full-project wandering.",
                "Use this file as the hard boundary for scoped incremental KMP migration.",
            ],
        }
        if broad_scope:
            binding["notes"].append(
                "Selected scope expands to more than 30 feature leaves; consider narrowing selected pages before claiming a fast incremental run."
            )
        return binding

    def _materialize_scope_binding(self, android_path: str, target_path: str, output_path: str) -> dict | None:
        preflight_dir = Path(target_path) / ".a2c" / "kmp-migration" / "nodes" / "preflight"
        selection_path = preflight_dir / "feature_scope_selection.json"
        if not selection_path.is_file():
            return None

        selection = json.loads(selection_path.read_text(encoding="utf-8"))
        if not isinstance(selection, dict):
            return None

        binding = self._build_scope_binding(android_path, selection)
        binding_text = json.dumps(binding, ensure_ascii=False, indent=2)
        task_scope_dir = Path(output_path) / "source_analysis" if output_path else None
        legacy_scope_dir = Path(target_path) / ".a2c" / "kmp-migration" / "source_analysis"
        preflight_dir.mkdir(parents=True, exist_ok=True)
        legacy_scope_dir.mkdir(parents=True, exist_ok=True)
        if task_scope_dir:
            task_scope_dir.mkdir(parents=True, exist_ok=True)

        written = []
        for path in [
            task_scope_dir / "scope_binding.json" if task_scope_dir else None,
            preflight_dir / "scope_binding.json",
            legacy_scope_dir / "scope_binding.json",
        ]:
            if path is None:
                continue
            path.write_text(binding_text + "\n", encoding="utf-8")
            written.append(str(path))

        return {
            "binding": binding,
            "written": written,
            "feature_count": binding.get("featureCount", 0),
            "source_file_count": len(binding.get("sourceFiles") or []),
            "scope_mode": binding.get("scopeMode"),
        }

    def _apply_custom_prompt(self, generated_prompt: str, custom_prompt: str | None, output_path: str) -> str:
        if not custom_prompt or custom_prompt.strip() == generated_prompt.strip():
            return generated_prompt

        selection_block = self._feature_selection_block(custom_prompt)
        if selection_block:
            # The UI preview prompt is built before task creation, so it cannot know
            # the final task-specific output directory. Rebuild the canonical prompt
            # with the real output_path and append only the user's selected scope.
            return f"{generated_prompt}\n\n{selection_block}"

        return self._fix_output_paths(custom_prompt, output_path)

    @staticmethod
    def _fix_output_paths(prompt: str, output_path: str) -> str:
        """Fix all output_path references in a user-edited prompt.

        Uses plain string replacement to avoid regex escaping issues
        with Windows backslash paths like C:\\Users\\...
        """
        if not output_path:
            return prompt

        # Use plain string replacement for output directory lines
        # to avoid regex escaping issues with backslashes in Windows paths

        # Fix "Output directory: <anything>" — split by lines and replace
        lines = prompt.split('\n')
        fixed_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('Output directory:'):
                line = f"Output directory: {output_path}"
            elif stripped.startswith('★ Your output directory:'):
                line = f"★ Your output directory: {output_path}"
            elif stripped.startswith('Your outputs go to:'):
                line = f"Your outputs go to: {output_path}"
            # Fix per-step paths: "Step N [...]: /source_analysis/..." → with output_path
            elif re.match(r'^\s+Step \d+ \[[^\]]+\]: /(?:source_analysis|testcase_design|test_report)/', line):
                line = re.sub(
                    r'^(\s+Step \d+ \[[^\]]+\]: )(/.*)',
                    lambda m: f"{m.group(1)}{output_path}/{m.group(2).lstrip('/')}",
                    line
                )
            # Fix "feature_tree.json MUST be saved at:" next line
            elif stripped.startswith('/') and ('source_analysis/' in stripped or 'testcase_design/' in stripped or 'test_report/' in stripped):
                # This is a path line that starts with / — prepend output_path
                line = f"     {output_path}/{stripped.lstrip('/')}"
            # Fix "Create the directory first: New-Item ... -Path '/source_analysis'"
            elif "New-Item -ItemType Directory -Force -Path '/" in line:
                line = line.replace(
                    "-Path '/source_analysis'",
                    f"-Path '{output_path}/source_analysis'"
                ).replace(
                    "-Path '/testcase_design'",
                    f"-Path '{output_path}/testcase_design'"
                )
            fixed_lines.append(line)

        return '\n'.join(fixed_lines)

    async def run_e2e(self, nodes: list, android_path: str, target_path: str, output_path: str, custom_prompt: str | None = None):
        """Run full E2E pipeline as a single opencode process."""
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
        is_ui_visual_align = self._is_ui_visual_align_task(nodes)
        effective_android_path = android_path
        reference_mirror_message = None
        if is_ui_visual_align:
            try:
                effective_android_path, reference_mirror_message = await asyncio.to_thread(
                    self._mirror_visual_reference,
                    android_path,
                    target_path,
                    output_path,
                )
            except Exception as e:
                reference_mirror_message = f"reference screenshot mirror failed, using original path: {type(e).__name__}: {e}"
                effective_android_path = android_path

        execution_dir = target_path if is_ui_visual_align and effective_android_path != android_path else self._agent_execution_dir(effective_android_path, target_path)
        yield f"[{ts()}] ═══ E2E PIPELINE START ═══"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Agent path: {agent_path}"
        yield f"[{ts()}] Agent execution dir: {execution_dir}"
        yield f"[{ts()}] Android: {effective_android_path}"
        if reference_mirror_message:
            yield f"[{ts()}] {reference_mirror_message}"
        yield f"[{ts()}] Target: {target_path}"
        yield f"[{ts()}] Output: {output_path}"

        # Clean up old artifacts in the target project that could confuse the LLM
        # Only remove non-task-specific directories (the old shared output dirs)
        old_dirs = ["source_analysis", "testcase_design", "test_report"]
        for d in old_dirs:
            old_path = os.path.join(target_path, d)
            if os.path.isdir(old_path):
                try:
                    await asyncio.to_thread(shutil.rmtree, old_path, True)
                    yield f"[{ts()}] Cleaned old artifact dir: {d}/"
                except Exception:
                    pass

        # Ensure task-specific output directory exists
        if output_path:
            os.makedirs(os.path.join(output_path, "source_analysis"), exist_ok=True)
            os.makedirs(os.path.join(output_path, "testcase_design"), exist_ok=True)
            os.makedirs(os.path.join(output_path, "test_report"), exist_ok=True)
            yield f"[{ts()}] ✓ Task output dirs created at: {output_path}"

        agent_nodes = nodes
        has_feature_scope_node = any(node.id == "feature-scope" for node in nodes)
        if has_feature_scope_node:
            try:
                materialized = await asyncio.to_thread(
                    self._materialize_feature_scope_selection,
                    target_path,
                    output_path,
                    custom_prompt,
                )
            except Exception as e:
                materialized = None
                yield f"[{ts()}] ⚠ Feature scope mock could not be materialized by platform: {e}"

            if materialized:
                yield "__SKILL__:feature-scope"
                yield f"[{ts()}] Feature scope mock materialized by platform ({materialized.get('feature_count', 0)} features)"
                for path in materialized.get("written", []):
                    yield f"[{ts()}]   wrote: {path}"
                agent_nodes = [node for node in nodes if node.id != "feature-scope"]
                yield f"[{ts()}] Skipping LLM execution for feature-scope; next pre-flight node starts at scope-bind/diff-analyze"

        has_scope_bind_node = any(node.id == "scope-bind" for node in nodes)
        if has_scope_bind_node:
            try:
                scope_bound = await asyncio.to_thread(
                    self._materialize_scope_binding,
                    effective_android_path,
                    target_path,
                    output_path,
                )
            except Exception as e:
                scope_bound = None
                yield f"[{ts()}] ⚠ Scope binding could not be materialized by platform: {e}"

            if scope_bound:
                yield "__SKILL__:scope-bind"
                yield (
                    f"[{ts()}] Scope binding materialized by platform "
                    f"({scope_bound.get('feature_count', 0)} features, "
                    f"{scope_bound.get('source_file_count', 0)} source files, "
                    f"mode={scope_bound.get('scope_mode')})"
                )
                for path in scope_bound.get("written", []):
                    yield f"[{ts()}]   wrote: {path}"
                agent_nodes = [node for node in agent_nodes if node.id != "scope-bind"]
                yield f"[{ts()}] Skipping LLM execution for scope-bind; next agent phase starts at diff/analyze"

        # Setup skills in target project — run in thread to avoid blocking event loop
        yield f"[{ts()}] Setting up skills in target and execution directories..."
        skill_count = await asyncio.to_thread(self._setup_target_skills, target_path, [execution_dir])
        yield f"[{ts()}] ✓ {skill_count} skills set up (target .opencode/.claude + execution-dir .opencode/skills)"

        # Always build E2E prompt with the correct output_path from the task
        # The output_path is set at task creation time and must match assets_output_path
        prompt = await asyncio.to_thread(
            self.build_e2e_prompt,
            agent_nodes,
            effective_android_path,
            target_path,
            output_path,
            execution_dir,
        )
        yield f"[{ts()}] E2E prompt built ({len(prompt)} chars, {len(prompt.splitlines())} lines)"

        if custom_prompt and custom_prompt.strip() != prompt.strip():
            yield f"[{ts()}] User-edited prompt detected, applying it to the runtime prompt"
            prompt = self._apply_custom_prompt(prompt, custom_prompt, output_path)
            if effective_android_path != android_path:
                prompt = prompt.replace(android_path, effective_android_path)

        yield ""

        # Flatten nodes to get skill→node mapping
        # Include both skill names AND node IDs for detection
        flat_nodes = []
        for node in agent_nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
            else:
                flat_nodes.append(node)
        # Detection keys: skill name (if available) + node ID
        skill_names = []
        for n in flat_nodes:
            if n.skill:
                skill_names.append(n.skill)
            skill_names.append(n.id)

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

            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=target_path,
                limit=10 * 1024 * 1024,  # 10MB buffer for long JSON lines
                env=env,
                **self._subprocess_session_kwargs(),
            )

            # Report PID to pipeline service for process monitoring
            yield f"__PID__:{proc.pid}:e2e"

            # Send prompt via stdin (avoids OS command-line length limits)
            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()

            # Stream output and detect skill transitions
            async for line in self._stream_claude_json(proc):
                # Check for skill activation in the line
                detected = self._detect_skill(line, skill_names)
                if detected:
                    yield f"__SKILL__:{detected}"
                yield line
        else:
            # OpenCode or JiuwenSwarm with retry logic for transient errors
            cmd_args = self._build_agent_cmd([
                "run",
                "--format", "json",
                "--dir", execution_dir,
                "--dangerously-skip-permissions",
                "--model", self._get_opencode_model(target_path),
                "--pure",  # Disable plugins/MCP to avoid "UnknownError" in non-interactive mode
                "--print-logs",      # Print logs to stderr for subagent progress visibility
                "--log-level", "INFO",  # INFO level shows subagent dispatch/completion
            ])
            
            MAX_RETRIES = 2
            TRANSIENT_ERROR_PATTERNS = ["UnknownError", "Unexpected server error", "server error", "connection refused"]
            
            for attempt in range(MAX_RETRIES + 1):
                if attempt > 0:
                    delay = attempt * 5  # 5s, 10s delay
                    yield f"[{ts()}] 🔄 Retrying in {delay}s (attempt {attempt + 1}/{MAX_RETRIES + 1})..."
                    await asyncio.sleep(delay)
                    yield f"[{ts()}] Retrying..."
                
                yield f"[{ts()}] Launching: {' '.join(cmd_args[:8])}..."
                yield f"[{ts()}] Prompt: {len(prompt)} chars"
                yield ""

                proc = await asyncio.create_subprocess_exec(
                    *cmd_args,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,  # Separate stderr for --print-logs
                    cwd=execution_dir,
                    limit=100 * 1024 * 1024,
                    env={**os.environ, "PYTHONUNBUFFERED": "1", "NODE_NO_BUFFER": "1", "FORCE_COLOR": "0"},
                    **self._subprocess_session_kwargs(),
                )

                # Report PID to pipeline service for process monitoring
                yield f"__PID__:{proc.pid}:e2e"

                # Send prompt via stdin
                if proc.stdin:
                    proc.stdin.write(prompt.encode('utf-8'))
                    await proc.stdin.drain()
                    proc.stdin.close()
                    try:
                        await proc.stdin.wait_closed()
                    except Exception:
                        pass

                # Stream stdout + stderr merged, detect skill transitions
                output_lines = []
                saw_normal_stop = False
                async for line in self._stream_opencode_merged(proc):
                    output_lines.append(line)
                    detected = self._detect_skill(line, skill_names)
                    if detected:
                        yield f"__SKILL__:{detected}"
                    yield line
                    if "✓ step finished (stop)" in line:
                        saw_normal_stop = True
                        break

                if saw_normal_stop:
                    try:
                        returncode = await asyncio.wait_for(proc.wait(), timeout=5)
                    except asyncio.TimeoutError:
                        yield f"[{ts()}] Agent reported normal stop but process did not exit within 5s; terminating lingering process"
                        proc.terminate()
                        try:
                            await asyncio.wait_for(proc.wait(), timeout=5)
                        except asyncio.TimeoutError:
                            proc.kill()
                            await proc.wait()
                        returncode = 0
                else:
                    returncode = await proc.wait()

                yield ""
                yield f"[{ts()}] Agent process exited with code {returncode}"
                
                # Check if this is a transient error that should be retried
                is_transient = False
                if returncode != 0 and attempt < MAX_RETRIES:
                    # Check output for transient error patterns
                    for line in output_lines:
                        if any(pattern in line for pattern in TRANSIENT_ERROR_PATTERNS):
                            is_transient = True
                            break
                
                if is_transient:
                    yield f"[{ts()}] ⚠️ Detected transient error, will retry..."
                    continue
                else:
                    # Not a transient error or max retries reached
                    if returncode != 0:
                        yield f"[{ts()}] [ERROR] E2E process exited with code {returncode}"
                        raise RuntimeError(f"E2E process exited with code {returncode}")
                    break  # Success
            
            yield f"[{ts()}] ═══ E2E PIPELINE COMPLETED ═══"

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
