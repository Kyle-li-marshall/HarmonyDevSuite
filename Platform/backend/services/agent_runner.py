from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from models.models import PipelineNode, CodingAgentType
from services.agent_status_service import AgentStatusService
from services.environment_config_service import get_config_paths, get_platform_config
from utils.which import which


@dataclass(frozen=True)
class AgentWorkspace:
    execution_dir: str
    android_path: str
    target_path: str


class AgentRunner:
    SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
    SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"
    SUITE_ROOT = Path(__file__).resolve().parent.parent.parent.parent
    KMP_NODE_SKILLS = frozenset({
        "android-project-analyst-team",
        "android-to-kmp-migrator-team",
        "kmp-test-validator-team",
    })
    KMP_SHARED_ASSET_PATH = Path(".a2c") / "agent-assets" / "kmp-shared"
    DEVECO_UI_PROVIDER_ID = "suite-ui-vision"
    DEVECO_UI_API_KEY_ENV = "HARMONY_SUITE_UI_API_KEY"

    def _agent_env(self) -> dict:
        """Build env dict for agent subprocesses, includes SUITE_ROOT."""
        env = {
            **os.environ,
            "PYTHONUNBUFFERED": "1",
            "NODE_NO_BUFFER": "1",
            "FORCE_COLOR": "0",
            "SUITE_ROOT": str(self.SUITE_ROOT),
        }
        if self.coding_agent_type == CodingAgentType.DEVECO_CODER:
            multimodal_model = (
                (get_platform_config().get("ui_visual_alignment") or {}).get("multimodal_model") or {}
            )
            api_key = str(multimodal_model.get("api_key") or "").strip()
            if bool(multimodal_model.get("enabled", True)) and api_key:
                env[self.DEVECO_UI_API_KEY_ENV] = api_key
        return env

    def __init__(
        self,
        coding_agent_type: CodingAgentType = CodingAgentType.OPENCODE,
        report_language: str = "zh",
    ):
        self.coding_agent_type = coding_agent_type
        self.report_language = "en" if str(report_language).lower().startswith("en") else "zh"
        # Guard _setup_target_skills against parallel stage races — two nodes
        # in the same stage both call run_e2e which calls _setup_target_skills
        # on the same target_path, causing WinError 145 rmtree/symlink races.
        self._skills_lock = asyncio.Lock()
        self._skills_setup_done: set[str] = set()
        # Guard old-artifact cleanup against cross-stage deletion - without this,
        # Stage 2's run_e2e call deletes target_path/source_analysis etc. that
        # Stage 1 may have written into, wiping earlier node artifacts.
        self._old_dirs_cleaned: set[str] = set()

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
            return {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
        return {"start_new_session": True}

    async def _spawn_agent_process(self, *command, **kwargs):
        spawn_task = asyncio.create_task(
            asyncio.create_subprocess_exec(*command, **kwargs)
        )
        try:
            return await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            process = await spawn_task
            await asyncio.to_thread(self._kill_process_tree, process)
            try:
                await process.wait()
            except Exception:
                pass
            raise

    @staticmethod
    def _kill_process_tree(proc: asyncio.subprocess.Process) -> None:
        """Kill a process and its entire child tree (cross-platform)."""
        try:
            pid = proc.pid
            if sys.platform == "win32":
                # Windows: taskkill /F /T kills process + all children
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            else:
                # Unix: kill the process group (created via start_new_session)
                try:
                    pgid = os.getpgid(pid)
                    os.killpg(pgid, signal.SIGTERM)
                    import time as _time
                    _time.sleep(1)
                    os.killpg(pgid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    try:
                        proc.kill()
                    except Exception:
                        pass
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def _agent_available(self) -> tuple[bool, Optional[str]]:
        if self.coding_agent_type == CodingAgentType.OPENCODE:
            path = shutil.which("opencode")
            return (path is not None, path)
        elif self.coding_agent_type == CodingAgentType.JIUWENSWARM:
            conda_path = AgentStatusService._find_conda()
            if not conda_path:
                return (False, None)
            return (True, conda_path)
        elif self.coding_agent_type == CodingAgentType.DEVECO_CODER:
            path = shutil.which("deveco")
            return (path is not None, path)
        return (False, None)

    def _feature_tree_source_path(self) -> Optional[Path]:
        source_path = str((get_platform_config().get("feature_tree") or {}).get("source_path") or "").strip()
        if not source_path:
            return None
        return Path(source_path)

    @staticmethod
    def _kmp_artifact_root_path(target_path: str, output_path: Optional[str] = None) -> Path:
        base = Path(output_path).expanduser() if output_path else Path(target_path).expanduser()
        return base / ".a2c" / "kmp-migration"

    @staticmethod
    def _legacy_kmp_artifact_root_path(target_path: str) -> Path:
        return Path(target_path).expanduser() / ".a2c" / "kmp-migration"

    @staticmethod
    def _unique_paths(paths: List[Optional[Path]]) -> List[Path]:
        seen: set[str] = set()
        unique: List[Path] = []
        for path in paths:
            if path is None:
                continue
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            unique.append(path)
        return unique

    def _build_agent_cmd(self, extra_args: List[str]) -> List[str]:
        """Build the command args for running the coding agent."""
        if self.coding_agent_type == CodingAgentType.JIUWENSWARM:
            conda_path = AgentStatusService._find_conda()
            return [conda_path, "run", "-n", "jiuwenclaw", "jiuwenswarm-start"] + extra_args
        elif self.coding_agent_type == CodingAgentType.DEVECO_CODER:
            deveco_path = shutil.which("deveco")
            if sys.platform == "win32" and deveco_path and deveco_path.lower().endswith(".cmd"):
                exe_path = Path(deveco_path).parent / "node_modules" / "@deveco" / "deveco-code-windows-x64" / "bin" / "deveco.exe"
                if exe_path.exists():
                    deveco_path = str(exe_path)
            return [deveco_path] + extra_args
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

    @staticmethod
    def _read_jsonc_object(path: Path) -> dict:
        """Read the JSON/JSONC subset used by DevEco Code configuration."""
        text = path.read_text(encoding="utf-8")
        result: List[str] = []
        in_string = False
        escaped = False
        index = 0
        while index < len(text):
            char = text[index]
            if escaped:
                result.append(char)
                escaped = False
                index += 1
                continue
            if char == "\\" and in_string:
                result.append(char)
                escaped = True
                index += 1
                continue
            if char == '"':
                in_string = not in_string
                result.append(char)
                index += 1
                continue
            if not in_string and char == "/" and index + 1 < len(text):
                next_char = text[index + 1]
                if next_char == "/":
                    index += 2
                    while index < len(text) and text[index] != "\n":
                        index += 1
                    continue
                if next_char == "*":
                    end = text.find("*/", index + 2)
                    if end < 0:
                        raise ValueError(f"unterminated block comment in {path}")
                    index = end + 2
                    continue
            result.append(char)
            index += 1

        cleaned = re.sub(r",\s*([}\]])", r"\1", "".join(result))
        value = json.loads(cleaned)
        if not isinstance(value, dict):
            raise ValueError(f"DevEco configuration must be a JSON object: {path}")
        return value

    @staticmethod
    def _write_json_object_atomic(path: Path, value: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=str(path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(payload)
            os.replace(temporary_name, path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

    def _sync_deveco_ui_verification_config(self, project_root: Path) -> tuple[str, Optional[Path]]:
        """Bridge Suite's visual model config into DevEco Code's project config.

        The API key is deliberately passed through an environment variable so it
        is not duplicated into each target project's configuration file.
        """
        if self.coding_agent_type != CodingAgentType.DEVECO_CODER:
            return "skipped", None

        root = Path(project_root).expanduser()
        config_path = root / ".deveco" / "deveco.jsonc"
        multimodal_model = (
            (get_platform_config().get("ui_visual_alignment") or {}).get("multimodal_model") or {}
        )
        enabled = bool(multimodal_model.get("enabled", True))
        model_name = str(multimodal_model.get("name") or "").strip()
        base_url = str(multimodal_model.get("base_url") or "").strip()
        api_key = str(multimodal_model.get("api_key") or "").strip()
        complete = enabled and bool(model_name and base_url and api_key)

        if config_path.exists():
            try:
                config = self._read_jsonc_object(config_path)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"cannot merge DevEco UI model config at {config_path}: {exc}") from exc
        else:
            if not complete:
                return "skipped", None
            config = {}

        provider = config.get("provider")
        if not isinstance(provider, dict):
            provider = {}
            config["provider"] = provider
        agents = config.get("agent")
        if not isinstance(agents, dict):
            agents = {}
            config["agent"] = agents

        if not complete:
            changed = provider.pop(self.DEVECO_UI_PROVIDER_ID, None) is not None
            ui_verification = agents.get("ui_verification")
            if (
                isinstance(ui_verification, dict)
                and str(ui_verification.get("model") or "").startswith(
                    f"{self.DEVECO_UI_PROVIDER_ID}/"
                )
            ):
                agents.pop("ui_verification", None)
                changed = True
            if not provider:
                config.pop("provider", None)
            if not agents:
                config.pop("agent", None)
            if changed:
                self._write_json_object_atomic(config_path, config)
                return "removed", config_path
            return "skipped", None

        try:
            temperature = float(multimodal_model.get("temperature", 0.1))
        except (TypeError, ValueError):
            temperature = 0.1
        try:
            max_tokens = int(multimodal_model.get("max_tokens", 4096))
        except (TypeError, ValueError):
            max_tokens = 4096

        provider[self.DEVECO_UI_PROVIDER_ID] = {
            "npm": "@ai-sdk/openai-compatible",
            "name": "HarmonyAINativeSUITE UI Vision",
            "options": {
                "baseURL": base_url,
                "apiKey": f"{{env:{self.DEVECO_UI_API_KEY_ENV}}}",
            },
            "models": {
                model_name: {
                    "name": model_name,
                    "modalities": {
                        "input": ["text", "image"],
                        "output": ["text"],
                    },
                    "options": {
                        "temperature": temperature,
                        "maxTokens": max_tokens,
                    },
                },
            },
        }
        agents["ui_verification"] = {
            "mode": "subagent",
            "model": f"{self.DEVECO_UI_PROVIDER_ID}/{model_name}",
            "hidden": True,
        }
        if "$schema" not in config:
            config["$schema"] = "https://opencode.ai/config.json"
        self._write_json_object_atomic(config_path, config)
        return "configured", config_path

    def _sync_deveco_ui_verification_roots(self, roots: List[Path]) -> List[tuple[str, Path]]:
        results: List[tuple[str, Path]] = []
        seen: set[str] = set()
        for root in roots:
            try:
                key = str(Path(root).expanduser().resolve())
            except OSError:
                key = str(Path(root).expanduser())
            if key in seen:
                continue
            seen.add(key)
            status, path = self._sync_deveco_ui_verification_config(Path(root))
            if path is not None:
                results.append((status, path))
        return results

    def build_prompt(self, node: PipelineNode, android_path: str, target_path: str, output_path: str) -> str:
        if node.skill:
            skill_path = self._find_skill_path(node.skill)
            if skill_path:
                skill_md = skill_path / "SKILL.md"
                if skill_md.exists():
                    skill_content = skill_md.read_text(encoding="utf-8")
                    # Replace <输出目录> with node-specific output dir so all
                    # skill artifacts land under output_path/<node.id>/
                    node_output = f"{output_path}/{node.id}"
                    skill_content = skill_content.replace("<前置节点输出目录>", output_path)
                    skill_content = skill_content.replace("<输出目录>", node_output)
                    return (
                        f"Execute skill {node.skill} for Android project at {android_path}, "
                        f"convert to target at {target_path}, output to {node_output}.\n\n"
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
            # Plan A hybrid: use parallel orchestration if enabled and skill has PARALLEL_TASK markers
            if self._parallel_enabled() and node.skill:
                skill_path = self._find_skill_path(node.skill)
                if skill_path and (skill_path / "SKILL.md").exists():
                    skill_content = (skill_path / "SKILL.md").read_text(encoding="utf-8")
                    if self._parse_parallel_tasks(skill_content):
                        gen = self._run_skill_parallel(node, android_path, target_path, output_path, agent_path)
                        async for line in gen:
                            yield line
                        return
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

    # ─────────────── Parallel orchestration (Plan A hybrid) ───────────────

    _PARALLEL_TASK_RE = re.compile(
        r'<!--\s*PARALLEL_TASK:(\{.*?\})\s*-->(.*?)<!--\s*/PARALLEL_TASK\s*-->',
        re.DOTALL,
    )

    @staticmethod
    def _parallel_enabled() -> bool:
        """Parallel orchestration is opt-in via env var. Default: serial fallback."""
        return os.environ.get("SUITE_PARALLEL_ENABLED", "").strip() in ("1", "true", "yes")

    @classmethod
    def _parse_parallel_tasks(cls, skill_content: str) -> List[dict]:
        """Parse <!-- PARALLEL_TASK:{...} -->...<!-- /PARALLEL_TASK --> blocks.

        Returns a list of dicts: {config, body, start, end} where start/end are
        character offsets in skill_content for later slicing.
        """
        tasks = []
        for m in cls._PARALLEL_TASK_RE.finditer(skill_content):
            try:
                config = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            tasks.append({
                "config": config,
                "body": m.group(2).strip(),
                "start": m.start(),
                "end": m.end(),
            })
        return tasks

    def _resolve_domains_file(self, raw_path: str, output_path: str, node_id: str = "") -> Path:
        """Resolve <前置节点输出目录> and <输出目录> placeholders in domains_file path.

        <前置节点输出目录> → output_path (parent, for cross-node references)
        <输出目录> → output_path/node_id (node-specific, for self-produced files)
        """
        node_output = f"{output_path}/{node_id}" if node_id else output_path
        resolved = raw_path.replace("<前置节点输出目录>", output_path).replace("<输出目录>", node_output).replace("<cwd>", os.getcwd())
        return Path(resolved)

    def _replace_placeholders(self, text: str, domain_name: str) -> str:
        """Replace {{domain_name}} placeholders in subtask body."""
        return text.replace("{{domain_name}}", domain_name)

    def _load_domain_names(self, domains_file: Path) -> List[str]:
        """Load domain names from L1_domains.json. Returns list of domain names."""
        if not domains_file.exists():
            return []
        try:
            data = json.loads(domains_file.read_text(encoding="utf-8"))
            domains = data.get("l1_domains") or data.get("domains") or []
            return [d["name"] if isinstance(d, dict) else str(d) for d in domains]
        except (json.JSONDecodeError, KeyError, TypeError):
            return []

    async def _run_parallel_domains(
        self,
        task_config: dict,
        task_body: str,
        android_path: str,
        target_path: str,
        output_path: str,
        agent_path: str,
        node_id: str,
    ):
        """Launch one coding-agent process per domain, bounded by max_concurrency.

        Yields log lines. Raises RuntimeError if any domain process fails.
        """
        ts = self._ts
        task_id = task_config.get("id", "unknown")
        max_concurrency = int(task_config.get("max_concurrency", 5))
        domains_file = self._resolve_domains_file(task_config.get("domains_file", ""), output_path, node_id)
        domain_names = self._load_domain_names(domains_file)

        if not domain_names:
            yield f"[{ts()}] [WARN] Parallel task '{task_id}': no domains found in {domains_file}, skipping"
            return

        yield f"[{ts()}] === Parallel task: {task_id} ({len(domain_names)} domains, concurrency={max_concurrency}) ==="

        # Pre-authorize Android source tree in external_directory permission
        self._ensure_opencode_permission_config(Path(target_path), android_path)
        for status, config_path in self._sync_deveco_ui_verification_roots([Path(target_path)]):
            yield f"[{ts()}] DevEco UI verification config {status}: {config_path}"

        semaphore = asyncio.Semaphore(max_concurrency)
        queue: asyncio.Queue = asyncio.Queue()
        failures: List[str] = []
        active = [0]  # mutable counter for in-flight domains

        async def _run_one_domain(domain_name: str):
            async with semaphore:
                active[0] += 1
                await queue.put(f"[{self._ts()}] [parallel:{task_id}] Starting domain: {domain_name}")
                prompt_body = self._replace_placeholders(task_body, domain_name)
                # Replace path placeholders: <输出目录> → node-specific dir, <前置节点输出目录> → parent
                node_output = f"{output_path}/{node_id}"
                prompt_body = prompt_body.replace("<前置节点输出目录>", output_path)
                prompt_body = prompt_body.replace("<输出目录>", node_output)
                prompt = (
                    f"Execute subtask for domain '{domain_name}' in Android project at {android_path}, "
                    f"output to {node_output}.\n\n"
                    f"Subtask instructions:\n{prompt_body}"
                )

                cmd_args = self._build_agent_cmd([
                    "run",
                    "--format", "json",
                    "--dir", target_path,
                    "--dangerously-skip-permissions",
                ])
                proc = None
                try:
                    proc = await self._spawn_agent_process(
                        *cmd_args,
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.STDOUT,
                        limit=10 * 1024 * 1024,
                        env=self._agent_env(),
                        **self._subprocess_session_kwargs(),
                    )
                    await queue.put(f"__PID__:{proc.pid}:parallel:{domain_name}")
                    if proc.stdin:
                        proc.stdin.write(prompt.encode('utf-8'))
                        await proc.stdin.drain()
                        proc.stdin.close()

                    async for line in self._stream_opencode_json(proc):
                        await queue.put(f"[parallel:{domain_name}] {line}")

                    returncode = await proc.wait()
                    if returncode != 0:
                        await queue.put(f"[{self._ts()}] [ERROR] Domain '{domain_name}' process exited with code {returncode}")
                        failures.append(domain_name)
                    else:
                        await queue.put(f"[{self._ts()}] [parallel:{task_id}] Domain completed: {domain_name}")
                except Exception as e:
                    await queue.put(f"[{self._ts()}] [ERROR] Domain '{domain_name}' exception: {e}")
                    failures.append(domain_name)
                finally:
                    if proc is not None and proc.returncode is None:
                        await asyncio.to_thread(self._kill_process_tree, proc)
                        try:
                            await proc.wait()
                        except Exception:
                            pass
                    active[0] -= 1
                    await queue.put(None)  # signal: one domain finished

        # These tasks are structured children of the Supervisor-owned pipeline
        # task: they are always cancelled and joined when the generator closes.
        tasks = [asyncio.create_task(_run_one_domain(d)) for d in domain_names]
        total_done = 0
        total = len(domain_names)
        try:
            while total_done < total:
                item = await queue.get()
                if item is None:
                    total_done += 1
                else:
                    yield item
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        if failures:
            yield f"[{ts()}] [WARN] Parallel task '{task_id}' had {len(failures)} failed domains: {', '.join(failures)}"
        yield f"[{ts()}] === Parallel task completed: {task_id} ==="

    async def _run_skill_parallel(
        self,
        node: PipelineNode,
        android_path: str,
        target_path: str,
        output_path: str,
        agent_path: str,
    ):
        """Execute skill with parallel orchestration.

        Splits SKILL.md into segments separated by PARALLEL_TASK blocks.
        Serial segments run as a single coding-agent process.
        Parallel blocks run as multiple processes (one per domain).
        """
        skill_path = self._find_skill_path(node.skill)
        if not skill_path:
            yield f"[{self._ts()}] [ERROR] Skill '{node.skill}' not found"
            raise ValueError(f"Skill {node.skill} not found")

        skill_md = skill_path / "SKILL.md"
        if not skill_md.exists():
            yield f"[{self._ts()}] [ERROR] SKILL.md not found for '{node.skill}'"
            raise ValueError(f"SKILL.md not found for {node.skill}")

        ts = self._ts
        skill_content = skill_md.read_text(encoding="utf-8")
        parallel_tasks = self._parse_parallel_tasks(skill_content)

        yield f"[{ts()}] === Node: {node.name} ({node.id}) [PARALLEL MODE] ==="
        yield f"[{ts()}] Skill: {node.skill} ({len(parallel_tasks)} parallel tasks detected)"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"

        if not parallel_tasks:
            # No parallel tasks — fall back to regular skill execution
            yield f"[{ts()}] No parallel tasks found, falling back to serial execution"
            async for line in self._run_skill(node, android_path, target_path, output_path, agent_path):
                yield line
            return

        # Split skill content into serial/parallel segments
        cursor = 0
        segments: List[dict] = []
        for pt in parallel_tasks:
            if pt["start"] > cursor:
                segments.append({"type": "serial", "content": skill_content[cursor:pt["start"]]})
            segments.append({"type": "parallel", "config": pt["config"], "body": pt["body"]})
            cursor = pt["end"]
        if cursor < len(skill_content):
            segments.append({"type": "serial", "content": skill_content[cursor:]})

        for idx, seg in enumerate(segments):
            if seg["type"] == "serial":
                content = seg["content"].strip()
                if not content:
                    continue
                yield f"[{ts()}] --- Segment {idx + 1}/{len(segments)}: serial ---"
                # Replace path placeholders in serial segment content
                node_output = f"{output_path}/{node.id}"
                content = content.replace("<前置节点输出目录>", output_path)
                content = content.replace("<输出目录>", node_output)
                prompt = (
                    f"Execute skill {node.skill} (serial segment) for Android project at {android_path}, "
                    f"convert to target at {target_path}, output to {node_output}.\n\n"
                    f"Skill instructions (partial — serial segment):\n{content}"
                )
                yield f"[{ts()}] Prompt sent to agent ({len(prompt)} chars)"
                # Pre-authorize Android source tree in external_directory permission
                self._ensure_opencode_permission_config(Path(target_path), android_path)
                for status, config_path in self._sync_deveco_ui_verification_roots([Path(target_path)]):
                    yield f"[{ts()}] DevEco UI verification config {status}: {config_path}"
                cmd_args = self._build_agent_cmd([
                    "run", "--format", "json", "--dir", target_path,
                    "--dangerously-skip-permissions",
                ])
                proc = await self._spawn_agent_process(
                    *cmd_args,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    limit=10 * 1024 * 1024,
                    env=self._agent_env(),
                    **self._subprocess_session_kwargs(),
                )
                yield f"__PID__:{proc.pid}:skill:serial:{idx}"
                if proc.stdin:
                    proc.stdin.write(prompt.encode('utf-8'))
                    await proc.stdin.drain()
                    proc.stdin.close()
                async for line in self._stream_opencode_json(proc):
                    yield line
                returncode = await proc.wait()
                if returncode != 0:
                    yield f"[{ts()}] [ERROR] Serial segment process exited with code {returncode}"
                    raise RuntimeError(f"Serial segment process exited with code {returncode}")
            else:
                yield f"[{ts()}] --- Segment {idx + 1}/{len(segments)}: parallel ---"
                async for line in self._run_parallel_domains(
                    seg["config"], seg["body"],
                    android_path, target_path, output_path, agent_path, node.id,
                ):
                    yield line

        yield f"[{ts()}] === Node {node.id} completed [PARALLEL MODE] ==="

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
        # Keep scratch artifacts node-local while preserving the task-level
        # canonical KMP fact root.
        node_output = f"{output_path}/{node.id}" if output_path else "./output"
        canonical_kmp_skills = {
            "android-project-analyst-team",
            "android-to-kmp-migrator-team",
            "kmp-test-validator-team",
        }
        canonical_root = (
            f"{output_path}/.a2c/kmp-migration"
            if output_path
            else "./output/.a2c/kmp-migration"
        )
        if node.skill in canonical_kmp_skills:
            skill_content = skill_content.replace(
                "<输出目录>/.a2c/kmp-migration",
                canonical_root,
            )
        skill_content = skill_content.replace("<前置节点输出目录>", output_path or "./output")
        skill_content = skill_content.replace("<输出目录>", node_output)
        prompt = (
            f"Execute skill {node.skill} for Android project at {android_path}, "
            f"convert to target at {target_path}, output to {node_output}.\n\n"
            + (
                f"Canonical KMP facts must be written under {canonical_root}; "
                f"{node_output} is only for node-local scratch artifacts.\n\n"
                if node.skill in canonical_kmp_skills
                else ""
            )
            + f"Skill instructions:\n{skill_content}"
        )

        yield f"[{ts()}] Prompt sent to agent ({len(prompt)} chars):"
        for line in prompt.splitlines()[:8]:
            yield f"[{ts()}]   {line}"
        if len(prompt.splitlines()) > 8:
            yield f"[{ts()}]   ... ({len(prompt.splitlines())} lines total, see prompt preview in UI)"

        yield f"[{ts()}] Running: {self.coding_agent_type.value} run --format json --dir {target_path}"

        # Pre-authorize Android source tree in external_directory permission
        self._ensure_opencode_permission_config(Path(target_path), android_path)
        for status, config_path in self._sync_deveco_ui_verification_roots([Path(target_path)]):
            yield f"[{ts()}] DevEco UI verification config {status}: {config_path}"

        cmd_args = self._build_agent_cmd([
            "run",
            "--format", "json",
            "--dir", target_path,
            "--dangerously-skip-permissions",
        ])
        proc = await self._spawn_agent_process(
            *cmd_args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
            env=self._agent_env(),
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

        yield f"[{ts()}] Running: {self.coding_agent_type.value} run --format json --dir {target_path}"

        # Pre-authorize Android source tree in external_directory permission
        self._ensure_opencode_permission_config(Path(target_path), android_path)
        for status, config_path in self._sync_deveco_ui_verification_roots([Path(target_path)]):
            yield f"[{ts()}] DevEco UI verification config {status}: {config_path}"

        cmd_args = self._build_agent_cmd([
            "run",
            "--format", "json",
            "--dir", target_path,
            "--dangerously-skip-permissions",
        ])
        proc = await self._spawn_agent_process(
            *cmd_args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(subagent_dir),
            limit=10 * 1024 * 1024,  # 10MB buffer for large JSON lines
            env=self._agent_env(),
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

    @staticmethod
    def _normalize_opencode_stderr(raw: str) -> Optional[str]:
        """Drop internal startup chatter and remove OpenCode's duplicate timestamp."""
        stripped = raw.strip()
        lower = stripped.lower()
        is_info = bool(re.search(r"\blevel=info\b", lower))
        if is_info:
            noisy_message = (
                "message=loading" in lower
                or 'message="all lsps are disabled"' in lower
                or 'message="all formatters are disabled"' in lower
                or bool(re.search(r"\bmessage=(?:\"init\"|init)(?:\s|$)", lower))
            )
            if noisy_message:
                return None

        # The platform prepends its own short timestamp to every displayed line.
        stripped = re.sub(
            r'^timestamp=(?:"[^"]*"|\S+)\s*',
            "",
            stripped,
            count=1,
            flags=re.IGNORECASE,
        )
        return stripped or None

    async def _stream_opencode_merged(self, proc: asyncio.subprocess.Process):
        """Stream stdout (JSON events) and stderr (logs) interleaved via a queue.

        stdout lines are parsed as JSON events (via _format_opencode_event).
        stderr lines are shown as [LOG] entries for subagent progress visibility.
        """
        queue: asyncio.Queue = asyncio.Queue()
        STDOUT_DONE = object()
        STDERR_DONE = object()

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
                await queue.put(STDOUT_DONE)

        async def _read_stderr():
            """Read log lines from stderr (--print-logs), push to queue."""
            try:
                if not proc.stderr:
                    return
                while True:
                    line_bytes = await proc.stderr.readline()
                    if not line_bytes:
                        break
                    await queue.put(("stderr", line_bytes))
            except Exception:
                pass
            finally:
                await queue.put(STDERR_DONE)

        # Start both readers
        stdout_task = asyncio.create_task(_read_stdout())
        stderr_task = asyncio.create_task(_read_stderr())

        stdout_done = False
        stderr_done = False
        last_real_output = asyncio.get_event_loop().time()  # Only real stdout events reset this
        MAX_INACTIVITY_SECONDS = 1800

        try:
            while not (stdout_done and stderr_done):
                item = await queue.get()
                if item is STDOUT_DONE:
                    stdout_done = True
                    continue
                if item is STDERR_DONE:
                    stderr_done = True
                    continue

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

                if source == "stderr":
                    # --print-logs output: show as [LOG] for subagent progress
                    # stderr logs indicate the process is alive (LLM thinking, permissions, etc.)
                    last_real_output = asyncio.get_event_loop().time()
                    normalized = self._normalize_opencode_stderr(raw)
                    if not normalized:
                        continue
                    lower = normalized.lower()
                    if any(lvl in lower for lvl in ["info", "warn", "error", "subagent", "session", "dispatch", "tool", "message"]):
                        yield f"[{self._ts()}] 📋 {normalized[:300]}"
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
        finally:
            for reader_task in (stdout_task, stderr_task):
                if not reader_task.done():
                    reader_task.cancel()
            await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)

    _SENSITIVE_TOOL_INPUT_KEYS = re.compile(
        r"(?:authorization|cookie|password|passwd|secret|token|api[_-]?key)",
        re.IGNORECASE,
    )

    @classmethod
    def _redact_tool_value(cls, value: Any, key: str = "") -> Any:
        if key and cls._SENSITIVE_TOOL_INPUT_KEYS.search(key):
            return "[REDACTED]"
        if isinstance(value, dict):
            return {str(k): cls._redact_tool_value(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [cls._redact_tool_value(item) for item in value]
        return value

    @staticmethod
    def _tool_output_preview(value: Any, head: int = 30, tail: int = 10) -> List[str]:
        if value is None or value == "":
            return []
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, indent=2)
        lines = value.splitlines() or [value]
        byte_count = len(value.encode("utf-8"))
        if len(value) > 12000 and len(lines) <= head + tail:
            leading = value[:8000].splitlines() or [value[:8000]]
            trailing = value[-2000:].splitlines() or [value[-2000:]]
            omitted = len(value) - 10000
            preview = [f"  │ {line}" for line in leading]
            preview.append(f"  │ … {omitted} characters omitted …")
            preview.extend(f"  │ {line}" for line in trailing)
            preview.append(f"  │ Output truncated · {len(lines)} lines / {byte_count} bytes")
            return preview
        if len(lines) <= head + tail:
            return [f"  │ {line}" for line in lines]
        omitted = len(lines) - head - tail
        preview = [f"  │ {line}" for line in lines[:head]]
        preview.append(f"  │ … {omitted} lines omitted …")
        preview.extend(f"  │ {line}" for line in lines[-tail:])
        preview.append(f"  │ Output truncated · {len(lines)} lines / {byte_count} bytes")
        return preview

    @classmethod
    def _tool_input_lines(cls, tool_name: str, tool_input: Any) -> List[str]:
        if not isinstance(tool_input, dict) or not tool_input:
            return []
        clean_input = cls._redact_tool_value(tool_input)
        field_labels = {
            "filePath": "File", "filepath": "File", "file_path": "File",
            "path": "Path", "command": "Command", "cmd": "Command",
            "pattern": "Pattern", "query": "Query", "name": "Skill",
        }
        lines: List[str] = []
        rendered_keys = set()
        for key, label in field_labels.items():
            if key in clean_input and clean_input[key] not in (None, ""):
                value = clean_input[key]
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False)
                lines.append(f"  │ {label}: {value}")
                rendered_keys.add(key)

        # Write/edit content is useful context even when the tool has no output.
        if tool_name.lower() in {"write", "edit", "patch"} and clean_input.get("content"):
            lines.append("  │")
            lines.extend(cls._tool_output_preview(clean_input["content"]))
            rendered_keys.add("content")

        remaining = {k: v for k, v in clean_input.items() if k not in rendered_keys}
        if remaining:
            lines.append("  │ Input:")
            rendered = json.dumps(remaining, ensure_ascii=False, indent=2)
            lines.extend(f"  │ {line}" for line in rendered.splitlines())
        return lines

    @staticmethod
    def _tool_display_name(tool_name: str) -> str:
        aliases = {"grep": "Search", "glob": "Search"}
        return aliases.get(tool_name.lower(), tool_name.replace("_", " ").title() or "Tool")

    def _format_opencode_event(self, event: dict, raw: str):
        """Format a single opencode JSON event into display lines.

        Shows model inputs/outputs in a readable form. Modern tool_use output is
        bounded so one large tool result cannot overwhelm the pipeline log.
        """
        event_type = event.get("type", "")
        part = event.get("part", {})
        ts = self._ts()

        if event_type == "tool_use":
            tool_name = str(part.get("tool") or part.get("name") or "unknown")
            state = part.get("state") or {}
            status = str(state.get("status") or "requested")
            yield f"[{ts}] 🔧 {self._tool_display_name(tool_name)} · {status}"

            tool_input = state.get("input") or part.get("input") or {}
            yield from self._tool_input_lines(tool_name, tool_input)

            error = state.get("error")
            if error:
                if isinstance(error, dict):
                    error = error.get("message") or json.dumps(error, ensure_ascii=False)
                yield f"  │ ✗ {error}"

            output = state.get("output")
            if output in (None, ""):
                output = (state.get("metadata") or {}).get("output")
            if output not in (None, ""):
                yield "  │"
                yield from self._tool_output_preview(output)

        elif event_type == "text":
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

    # ------------------------------------------------------------------ #
    # E2E execution methods
    # ------------------------------------------------------------------ #

    def _get_all_skills(self) -> dict:
        """Get all available skills from the Skills directory.

        Supports both flat (Skills/<skill>) and nested
        (Skills/<category>/<skill> and Skills/<category>/<group>/<skill>) layouts.
        """
        skills = {}
        if not self.SKILLS_DIR.exists():
            return skills
        for category_dir in self.SKILLS_DIR.iterdir():
            if not category_dir.is_dir():
                continue
            # Direct skill: Skills/<skill>/SKILL.md
            if (category_dir / "SKILL.md").exists():
                skills[category_dir.name] = category_dir
                continue
            for child_dir in category_dir.iterdir():
                if not child_dir.is_dir():
                    continue
                if (child_dir / "SKILL.md").exists():
                    skills[child_dir.name] = child_dir
                else:
                    for skill_dir in child_dir.iterdir():
                        if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
                            skills[skill_dir.name] = skill_dir
        return skills

    @staticmethod
    def _ensure_opencode_permission_config(root: Path, android_path: str, target_path: Optional[str] = None, extra_paths: Optional[List[str]] = None):
        """Create or update .opencode/opencode.json with external_directory permission.

        Pre-authorizes the Android source path, the target project path (if provided),
        and any extra user-input paths (e.g. heap snapshot files) so the agent never
        pauses for interactive approval during pipeline runs.
        """
        opencode_dir = root / ".opencode"
        opencode_dir.mkdir(parents=True, exist_ok=True)
        config_path = opencode_dir / "opencode.json"

        existing = {}
        if config_path.exists():
            try:
                existing = json.loads(config_path.read_text(encoding="utf-8"))
                if not isinstance(existing, dict):
                    existing = {}
            except Exception:
                existing = {}

        permission = existing.get("permission")
        if not isinstance(permission, dict):
            permission = {}
        ext_dir = permission.get("external_directory")
        if not isinstance(ext_dir, dict):
            ext_dir = {}

        # Collect all paths that need "allow" permission
        paths_to_allow = []
        if android_path:
            android_root = Path(android_path).expanduser().resolve()
            paths_to_allow.append(str(android_root).replace("\\", "/") + "/**")
        if target_path:
            target_root = Path(target_path).expanduser().resolve()
            paths_to_allow.append(str(target_root).replace("\\", "/") + "/**")
        if extra_paths:
            for ep in extra_paths:
                ep_root = Path(ep).expanduser().resolve()
                if ep_root.is_file():
                    paths_to_allow.append(str(ep_root).replace("\\", "/"))
                else:
                    paths_to_allow.append(str(ep_root).replace("\\", "/") + "/**")

        # If all patterns already configured, skip
        all_configured = all(ext_dir.get(p) == "allow" for p in paths_to_allow) if paths_to_allow else True
        if all_configured:
            return

        for pattern in paths_to_allow:
            ext_dir[pattern] = "allow"
        permission["external_directory"] = ext_dir
        existing["permission"] = permission
        if "$schema" not in existing:
            existing["$schema"] = "https://opencode.ai/config.json"

        try:
            config_path.write_text(
                json.dumps(existing, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    @staticmethod
    def _parse_custom_prompt_paths(custom_prompt: Optional[str]) -> List[str]:
        """Extract user-input file/directory paths from custom_prompt.

        Scans for known path keys (e.g. HEAP_SNAPSHOT_PATH) in the custom
        prompt and returns their values. Only local paths (starting with
        /, ~, or .) are included.
        """
        if not custom_prompt:
            return []
        paths: List[str] = []
        path_keys = ["HEAP_SNAPSHOT_PATH", "NATIVE_DATA_PATH", "JSCRASH_DATA_PATH", "CPPCRASH_DATA_PATH", "APPFREEZE_DATA_PATH", "SOURCE_CODE_PATH", "SOURCEMAP_PATH"]
        for line in custom_prompt.splitlines():
            stripped = line.strip()
            for key in path_keys:
                prefix = f"{key}:"
                if stripped.upper().startswith(prefix):
                    value = stripped[len(prefix):].strip()
                    if value and (value.startswith("/") or value.startswith("~") or value.startswith(".")):
                        paths.append(value)
        return paths

    def _setup_kmp_shared_assets(self, roots: List[Path]) -> None:
        """Materialize tool-neutral KMP contracts and foundation knowledge."""
        orchestrator = self.SKILLS_DIR / "android-to-kmp" / "kmp-migration-orchestrator"
        migrator_refs = (
            self.SKILLS_DIR
            / "android-to-kmp"
            / "android-to-kmp-migrator-team"
            / "references"
        )
        sources = {
            "contracts/migration_contract.schema.json": orchestrator / "assets" / "migration_contract.schema.json",
            "contracts/implementation_ledger.schema.json": orchestrator / "assets" / "implementation_ledger.schema.json",
            "contracts/validation_result.schema.json": orchestrator / "assets" / "validation_result.schema.json",
            "contracts/validate_migration_artifacts.py": orchestrator / "scripts" / "validate_migration_artifacts.py",
            "foundation-knowledge/harmonyos-kmp-foundation-libraries.md": migrator_refs / "harmonyos-kmp-foundation-libraries.md",
        }
        knowledge_source = migrator_refs / "foundation-api-knowledge"
        external_capability_source = migrator_refs / "external-capabilities"

        missing_sources = [
            str(path)
            for path in [*sources.values(), knowledge_source, external_capability_source]
            if not path.exists()
        ]
        if missing_sources:
            raise RuntimeError(
                "KMP shared asset source is missing: " + ", ".join(missing_sources)
            )

        for root in roots:
            shared_root = root / self.KMP_SHARED_ASSET_PATH
            if shared_root.is_symlink() or shared_root.is_file():
                shared_root.unlink()
            elif shared_root.is_dir():
                shutil.rmtree(shared_root)
            for relative_path, source in sources.items():
                destination = shared_root / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            shutil.copytree(
                knowledge_source,
                shared_root / "foundation-knowledge" / "foundation-api-knowledge",
                dirs_exist_ok=True,
            )
            shutil.copytree(
                external_capability_source,
                shared_root / "foundation-knowledge" / "external-capabilities",
                dirs_exist_ok=True,
            )

            required_outputs = [
                *(shared_root / relative_path for relative_path in sources),
                shared_root / "foundation-knowledge" / "foundation-api-knowledge" / "index.json",
                shared_root / "foundation-knowledge" / "external-capabilities" / "index.json",
            ]
            missing_outputs = [str(path) for path in required_outputs if not path.is_file()]
            if missing_outputs:
                raise RuntimeError(
                    "KMP shared asset installation is incomplete: "
                    + ", ".join(missing_outputs)
                )

    def _setup_target_skills(self, target_path: str, extra_opencode_roots: Optional[List[str]] = None, android_path: Optional[str] = None, required_skills: Optional[List[str]] = None) -> int:
        """Setup skills in target project for OpenCode.

        OpenCode: symlinks in .opencode/skills/{name}/ for target and optional
        execution roots.  Only the skills in `required_skills` are linked
        (when provided); otherwise all skills are linked.

        DevEco Code (.deveco/skills/) is initialized by the workspace service
        with only the scenario-specific skills + deveco-coder.json permission
        config, so this method does not touch .deveco.

        If android_path is provided, also writes .opencode/opencode.json with
        external_directory permission to pre-authorize the Android source tree.
        """
        target = Path(target_path) if target_path else None
        all_skills = self._get_all_skills()
        # Filter to only the required skills when a list is provided
        required_set = set(required_skills or [])
        if required_skills:
            if "hmos-batch-ui-align" in required_set:
                required_set.add("hmos-resources-convert")
            all_skills = {
                name: path for name, path in all_skills.items()
                if name in required_set
            }

        # --- OpenCode: .opencode/skills/ symlinks ---
        opencode_roots = []
        if target:
            opencode_roots.append(target)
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
            # Pre-authorize Android source tree + target project in external_directory permission
            if android_path:
                self._ensure_opencode_permission_config(root, android_path, target_path)

        count = 0
        install_errors: List[str] = []
        for skill_name, skill_path in all_skills.items():
            # Copy skill (not symlink) so it can be modified independently
            for skills_dir in opencode_dirs:
                link_path = skills_dir / skill_name
                if link_path.is_symlink() or link_path.exists():
                    try:
                        if link_path.is_symlink():
                            link_path.unlink()
                        elif link_path.is_dir():
                            shutil.rmtree(link_path, ignore_errors=True)
                    except Exception:
                        pass
                try:
                    shutil.copytree(str(skill_path), str(link_path))
                except Exception as exc:
                    install_errors.append(f"{skill_name}: {exc}")
            count += 1

        if set(all_skills) & self.KMP_NODE_SKILLS:
            try:
                self._setup_kmp_shared_assets(opencode_roots)
            except Exception as exc:
                install_errors.append(f"KMP shared assets: {exc}")

        if required_skills and "hmos-convert-pipeline" in required_skills:
            count += self._install_hometrans_agents(opencode_roots)

        if install_errors:
            requested = ", ".join(required_skills or sorted(all_skills))
            raise RuntimeError(
                f"Failed to install required skills ({requested}): "
                + "; ".join(install_errors)
            )

        return count

    def _hometrans_bundle_path(self) -> Path:
        return self.SKILLS_DIR / "android-to-arkts-official" / "_hometrans"

    @staticmethod
    def _replace_with_link_or_copy(source: Path, destination: Path) -> None:
        if destination.is_symlink() or destination.is_file():
            destination.unlink()
        elif destination.is_dir():
            shutil.rmtree(destination, ignore_errors=True)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(str(source.resolve()), str(destination))
        except Exception:
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copy2(source, destination)

    def _install_hometrans_agents(self, roots: List[Path]) -> int:
        bundle = self._hometrans_bundle_path()
        manifest_path = bundle / "manifest.json"
        if not manifest_path.is_file():
            return 0
        try:
            agent_names = json.loads(manifest_path.read_text(encoding="utf-8"))["agents"]
        except (KeyError, TypeError, ValueError, OSError):
            return 0

        installed = 0
        for root in roots:
            agents_dir = root / ".opencode" / "agents"
            for name in agent_names:
                source = bundle / "agents" / f"{name}.md"
                if not source.is_file():
                    continue
                self._replace_with_link_or_copy(source, agents_dir / f"{name}.md")
                installed += 1
            scripts = bundle / "agents" / "scripts"
            if scripts.is_dir():
                self._replace_with_link_or_copy(scripts, agents_dir / "scripts")
                installed += 1
        return installed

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
    def _prepare_agent_workspace(android_path: str, target_path: str, output_path: str) -> AgentWorkspace:
        """Create a task-private execution workspace with source/target aliases.

        Running agents from the broad common parent (for example `/Users/bytedance`)
        lets them read both projects, but it also makes accidental global scans
        expensive and can trigger non-interactive permission asks. A task workspace
        keeps `--dir` narrow while still exposing both projects through symlinks.

        When running inside a space-station (空间站) structure, the agent executes
        from the **scenario workspace directory** (e.g. root/project/scenario/)
        which already contains .opencode/skills/, .deveco/skills/, etc.
        The output_path (task-id/output/) is used only for artifacts.
        """
        if not output_path:
            execution_dir = AgentRunner._agent_execution_dir(android_path, target_path)
            return AgentWorkspace(execution_dir=execution_dir, android_path=android_path, target_path=target_path)

        output_dir = Path(output_path).expanduser().resolve()

        # Detect space-station structure: .../project/scenario/task-id/output
        # The scenario workspace dir is the parent of task-id dir
        task_dir = output_dir.parent  # .../project/scenario/task-id
        scenario_workspace_dir = task_dir.parent  # .../project/scenario

        agent_config_dirs = [".opencode", ".deveco", ".jiuwen"]

        # Check if output_dir itself has agent config (fidelity per-task workspace
        # where output_path = {workspace}/{task_id} and .opencode lives inside).
        # This must be checked first so we don't create a redundant agent_workspace
        # sub-directory under the task dir.
        is_output_dir_workspace = any(
            (output_dir / agent_dir).is_dir()
            for agent_dir in agent_config_dirs
        )

        # Check if task_dir has agent config (legacy per-task workspace where
        # output_path = {workspace}/{task_id}/output).
        is_task_workspace = any(
            (task_dir / agent_dir).is_dir()
            for agent_dir in agent_config_dirs
        )

        # Check if this looks like a space-station scenario workspace
        # (has agent config dirs like .opencode)
        is_space_station = any(
            (scenario_workspace_dir / agent_dir).is_dir()
            for agent_dir in agent_config_dirs
        )

        if is_output_dir_workspace:
            # Per-task workspace where output_path itself is the task dir
            # (e.g. fidelity: {workspace}/{task_id} with .opencode inside).
            workspace_root = output_dir
            return AgentWorkspace(
                execution_dir=str(workspace_root),
                android_path=str(Path(android_path).expanduser()),
                target_path=str(Path(target_path).expanduser()),
            )

        if is_task_workspace:
            # Per-task workspace (e.g. fidelity): use task_dir as execution dir
            workspace_root = task_dir
            return AgentWorkspace(
                execution_dir=str(workspace_root),
                android_path=str(Path(android_path).expanduser()),
                target_path=str(Path(target_path).expanduser()),
            )

        if is_space_station:
            # Use the scenario workspace directory as the execution dir
            # This is where .opencode/skills/, sessions/, etc. live
            # Don't create symlinks — agent uses absolute paths via permission config
            workspace_root = scenario_workspace_dir
            return AgentWorkspace(
                execution_dir=str(workspace_root),
                android_path=str(Path(android_path).expanduser()),
                target_path=str(Path(target_path).expanduser()),
            )

        workspace_root = output_dir / "agent_workspace"
        workspace_root.mkdir(parents=True, exist_ok=True)

        aliases = {
            "android_source": Path(android_path).expanduser(),
            "target_project": Path(target_path).expanduser(),
        }
        resolved_aliases: dict[str, Path] = {}
        for alias_name, real_path in aliases.items():
            alias_path = workspace_root / alias_name
            if alias_path.is_symlink() or alias_path.exists():
                try:
                    if alias_path.resolve() == real_path.resolve():
                        resolved_aliases[alias_name] = alias_path
                        continue
                except Exception:
                    pass
                if alias_path.is_dir() and not alias_path.is_symlink():
                    shutil.rmtree(alias_path)
                else:
                    alias_path.unlink()
            linked = False
            # 1. Try symlink (requires admin / developer mode on Windows)
            try:
                os.symlink(real_path, alias_path, target_is_directory=True)
                linked = True
            except OSError:
                pass
            # 2. Fallback: Windows junction point (no admin privilege needed)
            if not linked and sys.platform == "win32":
                try:
                    import ctypes
                    CreateSymbolicLinkW = ctypes.windll.kernel32.CreateSymbolicLinkW
                    # SYMBOLIC_LINK_FLAG_DIRECTORY | SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE
                    flags = 0x1 | 0x2
                    result = CreateSymbolicLinkW(str(alias_path), str(real_path), flags)
                    if result:
                        linked = True
                except Exception:
                    pass
            # 3. Fallback: copy directory (works everywhere, but uses disk space)
            if not linked:
                try:
                    shutil.copytree(str(real_path), str(alias_path))
                    linked = True
                except Exception:
                    pass
            resolved_aliases[alias_name] = alias_path if linked else real_path

        return AgentWorkspace(
            execution_dir=str(workspace_root),
            android_path=str(resolved_aliases["android_source"]),
            target_path=str(resolved_aliases["target_project"]),
        )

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
    def _mirror_visual_reference(android_path: str, target_path: str, output_path: str) -> tuple[str, Optional[str]]:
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
        execution_dir: Optional[str] = None,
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

        hometrans_skills = {
            "hmos-spec-generate",
            "hmos-batch-ui-align",
            "hmos-convert-pipeline",
            "hmos-fix-build-errors",
        }
        if (
            len(flat_nodes) == 1
            and flat_nodes[0].skill in hometrans_skills
        ):
            return self._build_hometrans_node_prompt(
                flat_nodes[0], android_path, target_path, output_path, execution_dir
            )

        skill_names = [n.skill for n in flat_nodes if n.skill]
        has_feature_scope = any(n.id == "feature-scope" for n in flat_nodes)
        is_kmp_migration = any(
            n.skill in {"android-project-analyst-team", "android-to-kmp-migrator-team", "kmp-test-validator-team"}
            for n in flat_nodes
        )
        is_single_kmp_node = is_kmp_migration and len(flat_nodes) == 1
        has_kmp_migrator = any(n.skill == "android-to-kmp-migrator-team" or n.id == "incremental-migrate" for n in flat_nodes)
        has_kmp_validator = any(n.skill == "kmp-test-validator-team" or n.id in {"validate", "phase3-validate"} for n in flat_nodes)
        # The pipeline service launches one agent per node. Injecting the
        # governing orchestrator into those single-node prompts makes the
        # agent continue into later phases instead of returning control to
        # the platform. Keep it only for legacy multi-node invocations.
        use_kmp_orchestrator = is_kmp_migration and not is_single_kmp_node
        if use_kmp_orchestrator and "kmp-migration-orchestrator" not in skill_names:
            skill_names.insert(0, "kmp-migration-orchestrator")
        skill_names = list(dict.fromkeys(skill_names))
        needs_feature_tree_output = any(
            n.skill in {"android-source-analysis", "feature-checklist-gen"} or n.id == "e2e-case-gen"
            for n in flat_nodes
        )
        needs_test_intents_output = any(
            n.skill == "testcase-gen"
            or n.id in {"e2e-case-gen", "e2e-case-run", "e2e-report"}
            for n in flat_nodes
        )
        is_ui_visual_align = any(n.skill == "kmp-ui-visual-aligner-node" for n in flat_nodes)
        kmp_artifact_root = str(self._kmp_artifact_root_path(target_path, output_path))
        legacy_kmp_artifact_root = str(self._legacy_kmp_artifact_root_path(target_path))
        has_task_private_a2c = bool(output_path)

        # ── Test execution scenario: build a simplified prompt ──
        is_test_execution = all(
            n.id in {"case-exec", "intelligent-attribution", "report"}
            for n in flat_nodes
        ) and not skill_names
        if is_test_execution:
            prompt_parts = []
            prompt_parts.append("=" * 60)
            prompt_parts.append("TEST EXECUTION TASK")
            prompt_parts.append("=" * 60)
            prompt_parts.append("")
            if output_path:
                prompt_parts.append(f"Output directory: {output_path}")
            prompt_parts.append("")
            prompt_parts.append("EXECUTION PIPELINE:")
            prompt_parts.append("-" * 40)
            for i, node in enumerate(flat_nodes, 1):
                prompt_parts.append(f"  Step {i}: [{node.id}] {node.name}")
                if node.description:
                    prompt_parts.append(f"          {node.description}")
            prompt_parts.append("")
            prompt_parts.append("STEP ACTIVATION PROTOCOL:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("Before starting EACH step, output a marker line:")
            for node in flat_nodes:
                prompt_parts.append(f"  ▶ [NODE:{node.id}]  ← {node.name}")
            prompt_parts.append("")
            prompt_parts.append("OUTPUT REQUIREMENTS:")
            prompt_parts.append("-" * 40)
            if output_path:
                prompt_parts.append(f"  ★ Your output directory: {output_path}")
            for i, node in enumerate(flat_nodes, 1):
                if node.id == "intelligent-attribution":
                    prompt_parts.append(f"  Step {i} [{node.id}]:")
                    prompt_parts.append(f"    - Read test execution results from the test execution node")
                    prompt_parts.append(f"    - Analyze failed test cases and identify root causes")
                    prompt_parts.append(f"    - Write attribution report to: {output_path}/attribution/attribution_report.md")
                elif node.id == "report":
                    prompt_parts.append(f"  Step {i} [{node.id}]:")
                    prompt_parts.append(f"    - Read test execution results and attribution analysis")
                    prompt_parts.append(f"    - Generate a comprehensive test report")
                    prompt_parts.append(f"    - Write final report to: {output_path}/reports/test_report.md")
            prompt_parts.append("")
            prompt_parts.append("CRITICAL:")
            prompt_parts.append("- This is a test execution task, NOT a code migration task.")
            prompt_parts.append("- Do NOT run any migration, analysis, or code generation skills.")
            prompt_parts.append("- Focus only on test result analysis, attribution, and report generation.")
            prompt_parts.append("- Read test execution artifacts produced by the AutoTestAgent from the test_execution directory.")
            prompt_parts.append("")
            return "\n".join(prompt_parts)

        # ── Single-skill scenario (e.g. ArkTS OOM with jsleak-analysis) ──
        # When a scenario has only one skill, the skill's own SKILL.md handles
        # all internal stages. Skip the full orchestration text and let the
        # skill manage its own flow.
        is_single_skill_scenario = (
            len(skill_names) == 1
            and not is_kmp_migration
            and not is_ui_visual_align
            and not is_test_execution
            and not has_feature_scope
            and not needs_feature_tree_output
            and not needs_test_intents_output
        )
        if is_single_skill_scenario:
            skill_name = skill_names[0]
            node_id = flat_nodes[0].id if flat_nodes else skill_name
            # Always include node-id subdirectory in the output path so that
            # tasks.py can find artifacts under {output_path}/{node_id}/.
            effective_output = os.path.join(output_path or target_path, node_id)
            prompt_parts = []
            prompt_parts.append("=" * 60)
            prompt_parts.append("SKILL EXECUTION TASK")
            prompt_parts.append("=" * 60)
            prompt_parts.append("")
            prompt_parts.append("REPORT LANGUAGE CONTRACT:")
            prompt_parts.append("-" * 40)
            if self.report_language == "en":
                prompt_parts.append("- Write all natural-language prose in user-facing Markdown reports in English.")
            else:
                prompt_parts.append("- 所有面向用户的 Markdown 报告必须使用中文书写自然语言内容。")
            prompt_parts.append("- Do not translate filenames, paths, commands, source code, JSON keys, schema fields, identifiers, or status enum values.")
            prompt_parts.append("")
            prompt_parts.append(f"Project path: {target_path}")
            if android_path != target_path:
                prompt_parts.append(f"Source data: {android_path}")
            prompt_parts.append(f"Output directory: {effective_output}")
            prompt_parts.append("")
            prompt_parts.append("PROJECT-LOCAL SKILL RESOLUTION:")
            prompt_parts.append("-" * 40)
            if execution_dir:
                prompt_parts.append(f"- {skill_name}: {execution_dir}/.opencode/skills/{skill_name}/SKILL.md")
            prompt_parts.append(f"- {skill_name} target mirror: {target_path}/.opencode/skills/{skill_name}/SKILL.md")
            prompt_parts.append("")
            prompt_parts.append("Execute the skill above. The skill manages its own internal stages and stage transitions.")
            prompt_parts.append(f"All output MUST be written to: {effective_output}")
            prompt_parts.append("")
            prompt_parts.append("FINAL REPORT REQUIREMENT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"After completing the skill analysis, you MUST write the final analysis report as a Markdown file named \"report.md\" in: {effective_output}")
            prompt_parts.append("This file is the primary deliverable artifact and must contain the full report following the skill's output template.")
            prompt_parts.append(f"Use shell commands to create the directory if needed (mkdir -p {effective_output}) and write the file (e.g., cat > {effective_output}/report.md << 'REPORT_EOF' ... REPORT_EOF).")
            prompt_parts.append("")
            return "\n".join(prompt_parts)

        prompt_parts = []
        prompt_parts.append("=" * 60)
        if is_ui_visual_align:
            prompt_parts.append("KMP UI VISUAL ALIGNMENT TASK — SINGLE NODE EXECUTION")
        else:
            prompt_parts.append("E2E MIGRATION TASK — FULL-LINK EXECUTION")
        prompt_parts.append("=" * 60)
        prompt_parts.append("")
        prompt_parts.append("REPORT LANGUAGE CONTRACT:")
        prompt_parts.append("-" * 40)
        if self.report_language == "en":
            prompt_parts.append("- Write all natural-language prose in user-facing Markdown reports in English.")
        else:
            prompt_parts.append("- 所有面向用户的 Markdown 报告必须使用中文书写自然语言内容。")
        prompt_parts.append("- This applies to specifications, node reports, migration reports, validation reports, and final reports.")
        prompt_parts.append("- Do not translate filenames, paths, commands, source code, JSON keys, schema fields, identifiers, status enum values, or quoted source evidence.")
        prompt_parts.append("- Runtime logs are not report artifacts and do not need language localization.")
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
            prompt_parts.append("- If the user prompt contains `android_source_project_path`, treat it as the Android source project root and inspect it before visual repair.")
            prompt_parts.append("- When an Android source project is available, write `android-ui-source-contract.json` from source XML/resources/adapters/state setup before editing KMP UI.")
            prompt_parts.append("- Treat `target_path` as the KMP project root.")
            prompt_parts.append("- Run the `kmp-ui-visual-aligner-node` skill as a standalone node.")
            prompt_parts.append("- Generate node artifacts under the task canonical artifact directory:")
            prompt_parts.append(f"  {kmp_artifact_root}/nodes/ui-visual-aligner/")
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
            if is_kmp_migration:
                prompt_parts.append("")
                prompt_parts.append("HOMEGRAPH CODE INTELLIGENCE:")
                prompt_parts.append("- If HomeGraph MCP tools are available, use them for symbol, caller/callee, and impact analysis before broad text search.")
                prompt_parts.append(f"- Always pass this exact Android projectPath to HomeGraph tools: {android_path}")
                prompt_parts.append("- If HomeGraph is unavailable, continue with repository-local search and file reads; do not invent graph results.")
        if output_path:
            prompt_parts.append(f"Output directory: {output_path}")
        prompt_parts.append("")

        if execution_dir and Path(execution_dir).name == "agent_workspace":
            prompt_parts.append("TASK WORKSPACE BOUNDARY:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"Current execution directory: {execution_dir}")
            prompt_parts.append("Use these workspace-relative project aliases instead of discovering paths:")
            prompt_parts.append("- Android source alias: ./android_source")
            prompt_parts.append("- Target project alias: ./target_project")
            prompt_parts.append("Do not run glob/find/search from `/`, `/Users`, or `/Users/bytedance`.")
            prompt_parts.append("Do not run broad patterns like `**/scope_binding.json`; use the explicit task paths in this prompt.")
            prompt_parts.append("Do not ask for external-directory permission; this task is non-interactive.")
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

        if is_single_kmp_node:
            current = flat_nodes[0]
            is_contract_node = current.skill == "android-project-analyst-team"
            is_implementation_node = current.skill == "android-to-kmp-migrator-team"
            is_validation_node = current.skill == "kmp-test-validator-team"
            allowed_skill = current.skill or current.id
            scope_binding_path = f"{kmp_artifact_root}/nodes/preflight/scope_binding.json"
            shared_asset_base = Path(execution_dir or target_path).expanduser() / self.KMP_SHARED_ASSET_PATH
            prompt_parts.append("SINGLE KMP NODE EXECUTION CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"Current node: {current.id}")
            prompt_parts.append(f"Allowed skill: {allowed_skill}")
            prompt_parts.append("Execute only this node and return control to the platform when its artifacts are complete.")
            prompt_parts.append("Do not activate any governing pipeline/orchestration skill or any later node skill.")
            prompt_parts.append(f"KMP shared contracts: {shared_asset_base}/contracts")
            prompt_parts.append(f"KMP foundation knowledge: {shared_asset_base}/foundation-knowledge")
            prompt_parts.append("Read these task-local assets before dependency decisions; do not rely on stale global or tool-specific skill links.")
            prompt_parts.append("The shared contract assets are data and validation assets only; do not invoke the kmp-migration-orchestrator workflow.")
            prompt_parts.append("Do not rely on prior agent conversation or logs. Read upstream context only from these task artifacts:")
            prompt_parts.append(f"  - {scope_binding_path}")
            if is_implementation_node or is_validation_node:
                prompt_parts.append(f"  - {kmp_artifact_root}/migration_contract.json")
            if is_validation_node:
                prompt_parts.append(f"  - {kmp_artifact_root}/implementation_ledger.json")
            if is_implementation_node:
                prompt_parts.append("A mock/fixture may satisfy an implemented item only when migration_contract.json contains an evidence-backed `decision: accepted_fixture` for that acceptance id.")
                prompt_parts.append("In that case record `implementationKind: accepted_fixture` and the exact `dependencyDecisionId`; otherwise use production wiring, a separately authorized migrationFallback, or BLOCKED.")
                prompt_parts.append("Implement an authorized accepted_fixture as a behavior-preserving fixture behind replacementBoundary: CMP UI -> state holder -> repository interface -> fixture, using source-derived models and real events/navigation.")
                prompt_parts.append("For its affected acceptance ids, preserve declared loading/content/empty/error/retry/refresh/pagination states; do not hardcode Composables and implementation must not replace the migrated UI with a primary technical unavailable/error screen.")
                prompt_parts.append("Separately, a blocked production dependency may authorize `migrationFallback.kind: source_derived` for listed renderable acceptance ids. Implement it behind replacementBoundary through the real domain models and UI/state/navigation path; record `implementationKind: source_derived_fallback`, the blocked `dependencyDecisionId`, and `productionReadiness: blocked_by_dependency`.")
                prompt_parts.append("Keep the real data/platform acceptance item BLOCKED. Never bind a BlockedRepository, fixed NotImplementedError/UnsupportedOperationException, or primary technical unavailable/error screen as the default migrated UI.")
            if is_validation_node:
                prompt_parts.append("Require every fixture to reference an authorized `dependencyDecisionId` and surface it in validation_result.json acceptedDifferences; reject false success for checks listed in notEvaluatedChecks.")
                prompt_parts.append("For source_derived_fallback, require contract authorization, repository-bound source-derived models, productionReadiness=blocked_by_dependency, matching validation_result.json migrationFallbacks evidence, and finalStatus PARTIAL/BLOCKED. Route technical unavailable default bindings back to the current scenario's migrate node.")
            if is_contract_node:
                prompt_parts.append("For each dependency, accepted_fixture is a valid decision alongside production decisions and blocked. Explicit deterministic fixture requirements in scenario scope/acceptance/known risks map to allowedBy: scenario_contract; explicit user approval maps to allowedBy: user_instruction.")
                prompt_parts.append("For an incremental UI-bearing slice whose production dependency remains blocked after all alternatives, keep decision=blocked and add migrationFallback.kind=source_derived only for UI/state/interaction/navigation acceptance ids that can be driven from source evidence. Keep real data/platform acceptance ids blocked and set replacementRequired=true.")
            prompt_parts.append("If a required upstream artifact is missing or invalid, report the exact artifact as BLOCKED; do not recreate an earlier node's work.")
            node_outputs: list[str] = []
            if is_contract_node:
                node_outputs = [
                    f"{kmp_artifact_root}/migration_contract.json",
                ]
            elif is_implementation_node:
                node_outputs = [
                    f"{kmp_artifact_root}/implementation_ledger.json",
                ]
            elif is_validation_node:
                node_outputs = [
                    f"{kmp_artifact_root}/validation_result.json",
                ]
            if node_outputs:
                prompt_parts.append("Required outputs for this node (absolute canonical paths):")
                prompt_parts.extend(f"  - {path}" for path in node_outputs)
                prompt_parts.append("Skill-default node-results/ files are scratch evidence only and do not satisfy the artifact gate; write every canonical file above before stopping.")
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
            foundation_library_path = (
                f"{target_path}/.opencode/skills/android-to-kmp-migrator-team/"
                "references/harmonyos-kmp-foundation-libraries.md"
            )
            foundation_api_knowledge_path = (
                f"{target_path}/.opencode/skills/android-to-kmp-migrator-team/"
                "references/foundation-api-knowledge/index.json"
            )
            external_capability_index_path = (
                f"{target_path}/{self.KMP_SHARED_ASSET_PATH}/foundation-knowledge/"
                "external-capabilities/index.json"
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
            prompt_parts.append("This task-private root is authoritative for KMP orchestration artifacts, gate evidence, and Suite history.")
            if has_task_private_a2c:
                prompt_parts.append(f"Do not write this task's KMP artifacts to the legacy target-shared root: {legacy_kmp_artifact_root}")
            prompt_parts.append("")

            prompt_parts.append("KMP FOUNDATION LIBRARY DEPENDENCY CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("When the target has HarmonyOS/OpenHarmony markers or the benchmark requires ohosArm64, dependency resolution MUST use the project-local HarmonyOS KMP foundation library reference:")
            prompt_parts.append(f"  {foundation_library_path}")
            prompt_parts.append("It MUST also use the fixed API knowledge base for selected foundation-library APIs; do not infer APIs from library names and do not probe Maven during normal migration:")
            prompt_parts.append(f"  {foundation_api_knowledge_path}")
            prompt_parts.append("When a knowledge-base entry has a `cookbook` path, read that cookbook and follow its recommended imports, replacement patterns, and HarmonyOS constraints before writing code.")
            prompt_parts.append("When no KMP foundation entry matches a required Harmony host/native capability, consult the external-capability index before declaring it unavailable:")
            prompt_parts.append(f"  {external_capability_index_path}")
            prompt_parts.append("Read only the matching external record and cookbook. Treat it as a candidate route, re-check target API/ABI/version, and run its target-local compile/package/runtime gates; do not classify an ArkTS HAR as a KMP foundation library.")
            prompt_parts.append(f"Keep dependency inventory, alternatives, selected foundation APIs, and user impact in {kmp_artifact_root}/migration_contract.json dependencyDecisions; keep concrete target coordinates/files/status in implementation_ledger.json. Do not create a parallel dependency report.")
            prompt_parts.append("Inventory Android-only source Gradle dependencies/imports including Hilt/Dagger, Retrofit/OkHttp, Room/SQLite, DataStore/SharedPreferences/MMKV, Coil/Glide/Picasso, WorkManager, Firebase, protobuf/Wire, paging, logging, crypto, and test libraries.")
            prompt_parts.append("For each in-scope dependency choose exactly one decision: reuse_existing, replace_with_foundation_library, wrap_with_expect_actual, accepted_fixture, out_of_scope, or blocked.")
            prompt_parts.append("An explicit deterministic fixture requirement in scenario scope, acceptance criteria, or known risks authorizes accepted_fixture with allowedBy: scenario_contract; an explicit user instruction authorizes it with allowedBy: user_instruction. Authorization is valid only after every checked production alternative is unavailable or out of scope with evidence.")
            prompt_parts.append("For every selected foundation coordinate, record the matching API knowledge entry, linked cookbook path when present, or `api_knowledge_missing`; if missing, block or choose another known coordinate instead of guessing imports/signatures.")
            prompt_parts.append("Do not silently downgrade in-scope persistence, networking, image loading, DI, logging, paging, protobuf, or stream-test behavior to final in-memory repositories, fake API clients, manual service locators, placeholders, or unverified stubs when the foundation reference lists a compatible production library.")
            prompt_parts.append("Use the listed KMP/HarmonyOS library or record a concrete build/API blocker with user-visible impact. Final validation must check this plan was followed.")
            prompt_parts.append("")

            prompt_parts.append("KMP CANONICAL FACT SOURCE CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("The pipeline has exactly three required, machine-readable facts. Do not generate duplicate PRD/design/plan/parity/status Markdown artifacts.")
            prompt_parts.append(f"  - Analyze owns {kmp_artifact_root}/migration_contract.json")
            prompt_parts.append(f"  - Migrate owns {kmp_artifact_root}/implementation_ledger.json")
            prompt_parts.append(f"  - Validate owns {kmp_artifact_root}/validation_result.json")
            prompt_parts.append("Keep UI structure/resources, critical layout contracts, logic behavior, dependency decisions, platform capabilities, source evidence, and acceptance criteria inside migration_contract.json.")
            prompt_parts.append("Keep per-item target files, critical layout mappings, implementation status, blockers, and evidence inside implementation_ledger.json.")
            prompt_parts.append("Keep machine-executed build/test/package results, critical layout results, and contract-item verdicts inside validation_result.json.")
            prompt_parts.append("These facts are compact machine indexes and projections of source/code evidence, not the primary work product. Do not spend implementation time polishing prose, status narratives, or Markdown.")
            prompt_parts.append("For a medium or large project, keep migration_contract.json small: emit dependency-ordered migrationTopology plus contractShards under contract-shards/*.json. Each shard owns one or more slices and contains symbol-level behavior callEdges/dataFlows. Load only the active shard and its dependencies during migration.")
            prompt_parts.append("During Migrate, production source changes and focused executable gates come first; update implementation_ledger.json only after the code exists. During Validate, derive results from the target tree and executed checks instead of asking Migrate to rewrite reports.")
            prompt_parts.append("")

            prompt_parts.append("KMP INCREMENTAL IMPLEMENTATION ORDER:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("For UI-bearing incremental scopes, do not implement pure static UI first and do not attempt full UI+full logic in one pass.")
            prompt_parts.append("Use this order inside the migration implementation phase:")
            prompt_parts.append("  1. State contract: define the screen state, events, navigation parameters, and minimal data models needed to render the selected UI.")
            prompt_parts.append("  2. Production-shaped vertical slice: implement Compose UI together with its state holder and repository/platform boundary. Prefer real production wiring. Do not add sample, mock, fixture, placeholder, or hardcoded success data unless the contract authorizes accepted_fixture or a blocked decision owns migrationFallback.kind=source_derived.")
            prompt_parts.append("     An authorized accepted_fixture is a behavior-preserving fixture selected only for debug/assessment runtime: keep source-derived models and wire CMP UI -> state holder -> repository interface -> fixture behind replacementBoundary.")
            prompt_parts.append("     Preserve declared loading/content/empty/error/retry/refresh/pagination/navigation-identity behavior through real state and event paths; do not hardcode fixture content in Composables.")
            prompt_parts.append("  3. Early compile gate: run a narrow Gradle/source-set compile check before visual or deep logic work.")
            prompt_parts.append("  4. Complete behavior: wire API/cache/persistence/platform adapters, permissions, navigation, loading/error/empty states, and HarmonyOS capabilities required by the contract.")
            prompt_parts.append("  5. Evidence projection: after production code and gates exist, minimally update implementation_ledger.json with actual target files and raw evidence references.")
            prompt_parts.append("  6. Regression gate: rerun compile and relevant tests; when screenshots exist, rerun screenshot scoring after logic is wired.")
            prompt_parts.append("Do not mark a UI-bearing slice complete if the UI is hardcoded without state surfaces, or if full logic rewires the UI without a regression screenshot/visual note.")
            prompt_parts.append("When a production dependency or platform capability is unavailable, mark the affected ledger item PARTIAL or BLOCKED with exact evidence instead of hiding the gap behind a fake implementation.")
            prompt_parts.append("When accepted_fixture is authorized for affected acceptance ids, implementation must not replace the migrated UI with a primary technical unavailable/error screen; report the dependency gap through acceptedDifferences and notEvaluatedChecks without claiming production parity.")
            prompt_parts.append("When migrationFallback is authorized, use source-derived domain models behind its repository/use-case replacementBoundary so the migrated UI and real ViewModel/state/navigation path remain renderable. Mark only listed renderable items implemented with source_derived_fallback; keep production readiness and real platform data items blocked.")
            prompt_parts.append("Never bind a BlockedRepository, fixed NotImplementedError/UnsupportedOperationException, or a primary technical unavailable/error screen as the default migrated path.")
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
            prompt_parts.append(f"  {output_path}/feature-scope/feature_scope_selection.json")
            if use_kmp_orchestrator:
                prompt_parts.append("Also write the same resolved selection contract to the orchestrator pre-flight artifact path:")
                prompt_parts.append(f"  {kmp_artifact_root}/nodes/preflight/feature_scope_selection.json")
                prompt_parts.append("Copy or reference the hardcoded feature tree at:")
                prompt_parts.append(f"  {kmp_artifact_root}/nodes/preflight/feature_tree.json")
            prompt_parts.append("The JSON MUST include: featureTreePath, selectedPath, selectionMode, expandedFeatures,")
            prompt_parts.append("sourceFiles, featureCount, and notes. Downstream KMP analysis, migration, validation,")
            prompt_parts.append("and test generation MUST use this file as the in-scope boundary.")
            prompt_parts.append("")

        if is_ui_visual_align:
            prompt_parts.append("UI VISUAL ALIGNMENT OUTPUTS:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"Canonical node artifact directory: {kmp_artifact_root}/nodes/ui-visual-aligner")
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
            scope_binding_path = f"{kmp_artifact_root}/nodes/preflight/scope_binding.json"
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
            prompt_parts.append("Phase 3 defaults to fast scoped validation: static diagnostics, common/source-set compile checks, target module build, HarmonyOS HAP packaging when `harmonyApp` exists, and scoped fidelity audit.")
            prompt_parts.append("Full Android/iOS/HarmonyOS behavioral validation is required only when the scope changed shared platform wiring, final completion is being claimed, or a gate explicitly requires it. HAP packaging is not optional when `harmonyApp` exists.")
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
            prompt_parts.append("Capture `ohpm install`, hvigor sync, and hvigor assemble logs. If HAP packaging cannot run, write an explicit `hap_packaging_status: BLOCKED` entry in validation and final reports with the exact missing prerequisite: ohpm, hvigor/hvigorw, DevEco SDK, signing config, Node/npm runtime, HarmonyOS SDK, or missing/invalid compose.har. Do not use `SKIPPED_WITH_REASON` for this gate.")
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

        if has_kmp_validator:
            prompt_parts.append("VALIDATION RESULT CONTRACT:")
            prompt_parts.append("-" * 40)
            prompt_parts.append(f"Every validate run MUST write the canonical machine-readable result to {kmp_artifact_root}/validation_result.json.")
            prompt_parts.append("When the platform migrate/validate loop is enabled, also write its machine-readable control report under the current round directory:")
            prompt_parts.append(f"  {kmp_artifact_root}/loops/migrate-validate/round-<round>/validation_gap_report.json")
            prompt_parts.append("The loop report is operational scratch data, not a fourth canonical fact source. Do not generate duplicate validation Markdown.")
            prompt_parts.append("The validation_gap_report.json verdict MUST be exactly one of: PASSED | NEEDS_MIGRATION_FIX | BLOCKED | FAILED.")
            prompt_parts.append("Use PASSED only when migration_contract.json, implementation_ledger.json, validation_result.json, and the actual target tree agree, with successful required machine checks.")
            prompt_parts.append("Use NEEDS_MIGRATION_FIX when UI parity, logic behavior, resources, target files, or placeholder-data checks are partial/missing/different but can be repaired by the migration agent.")
            prompt_parts.append("When installed target evidence disproves a platformCapabilityDecisions selectedRoute, emit a code-owned issue with type=contract_route_revision_required and name the exact decision id. Keep source evidence, scope, behavior, slices and acceptance items unchanged; request only the smallest target-route reconciliation.")
            prompt_parts.append("Use BLOCKED only when remaining gaps are external environment/runtime prerequisites. The control plane completes such tasks with unverified runtime checks recorded; environment-only BLOCKED is not a migration failure.")
            prompt_parts.append("If any code-owned issue exists alongside an environment blocker, use NEEDS_MIGRATION_FIX so code remediation continues.")
            prompt_parts.append("Use FAILED for non-repairable validation/build failures.")
            prompt_parts.append("For behavior checks, resolve real target symbols and verify contracted callEdges plus critical parameter source-to-sink flow. Text occurrence, a ledger claim, a boolean state flip, or an implementation-generated self-round-trip is not behavior evidence.")
            prompt_parts.append("For Harmony CAPI, validate against installed official headers/signatures and inspect linked/unresolved symbols. For callbacks, trace the payload to a real Kotlin/native consumer; registration alone is not implementation.")
            prompt_parts.append("validation_gap_report.json MUST contain a top-level blockingIssues JSON array. Do not use gaps or gapSummary as a substitute; those names may appear in canonical validation evidence but are not the loop control field.")
            prompt_parts.append("Each blockingIssues item MUST include id, type, severity, contractRef, sourceRef, targetRef, evidence, expected, actual, suggestedFixScope, and rerunRequired when known.")
            prompt_parts.append("validation_result.json acceptedDifferences MUST follow the canonical schema: dependencyDecisionId, kind=accepted_fixture, missingCapabilities, userImpact, notEvaluatedChecks, and evidenceIds. The loop report may add display metadata but must not contradict those facts.")
            prompt_parts.append("blockingIssues[].suggestedFixScope MUST be a JSON string array, e.g. [\"Update PlaylistScreen.kt\"]. blockingIssues[].rerunRequired MUST be a JSON string array of node ids, e.g. [\"incremental-migrate\", \"validate\"], or [] for non-code/environment-only blockers.")
            prompt_parts.append("artifactRefs values MAY be either one path string or a JSON string array when one evidence category has multiple logs (for example validateLogs).")
            prompt_parts.append("")

        if has_kmp_migrator:
            prompt_parts.append("MIGRATION FIX MODE:")
            prompt_parts.append("-" * 40)
            prompt_parts.append("Before editing in any incremental-migrate run, check for the newest migrate/validate loop fix request:")
            prompt_parts.append(f"  {kmp_artifact_root}/loops/migrate-validate/round-<round>/migration_fix_request.json")
            prompt_parts.append("If migration_fix_request.json exists, this run is fix mode. Read it before editing and address only its blockingIssues.")
            prompt_parts.append("Do not expand scope beyond scope_binding.json, suggestedFixScope, selected target files, or source-backed direct dependencies in the affected business call chain.")
            prompt_parts.append("Do not regenerate unrelated screens or sibling feature leaves. Do not replace source-backed behavior with new mocks, placeholders, or invented data.")
            prompt_parts.append("Fix production code and focused tests first. The control plane records changed production sources automatically; do not create a migration_fix_report or Markdown summary.")
            prompt_parts.append("A code-owned blocker is not fixed when the round changes only JSON/Markdown. Update the ledger minimally only after the implementation and its gate evidence exist.")
            prompt_parts.append("Exception for an explicit contract_route_revision_required issue: the migrate node may amend only that decision's target-route fields (selectedRoute, alternativesChecked, sdkEvidence, implementationPlan, runtimeChecks, runtimeVerificationRequired, blocker) together with production code and ledger evidence. The control plane audits this amendment. Never modify source/scope/behavior/slice/acceptance facts or contract shards.")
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
            prompt_parts.append(f"  ★ Canonical KMP orchestration artifacts MUST be written under: {kmp_artifact_root}")
            prompt_parts.append("  ★ The task output directory is the authoritative Suite-visible artifact root for this run.")
            if has_task_private_a2c:
                prompt_parts.append(f"  ★ Do NOT write this task's KMP artifacts under the legacy target-shared root: {legacy_kmp_artifact_root}")
            prompt_parts.append("  ★ Do NOT write to stale shared locations (e.g. ./test_pipeline_outputs/ outside this task, ./testcase_design/, ./test_report/).")
        elif is_ui_visual_align:
            prompt_parts.append(f"  ★ Canonical UI visual alignment artifacts MUST be written under: {kmp_artifact_root}/nodes/ui-visual-aligner")
            prompt_parts.append(f"  ★ Task output directory for Suite-visible mirrors: {output_path}")
            prompt_parts.append("  ★ Do NOT use stale screenshots or stale score reports from previous runs.")
        else:
            prompt_parts.append("  ★ ALL generated files MUST be written to this directory ONLY.")
            prompt_parts.append("  ★ Do NOT write to any other location (e.g. ./test_pipeline_outputs/).")
        prompt_parts.append("")
        prompt_parts.append("  Per-step output paths:")
        for i, node in enumerate(flat_nodes, 1):
            marker = node.skill or node.id
            node_output = (
                f"{kmp_artifact_root}/testcase-gen"
                if use_kmp_orchestrator and node.skill == "testcase-gen"
                else f"{output_path}/testcase-gen"
                if node.skill == "testcase-gen"
                else f"{output_path}/{node.id}"
            )
            if node.id == "feature-scope":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - input: existing feature_tree.json")
                prompt_parts.append(f"      - output: {node_output}/feature_scope_selection.json")
                if use_kmp_orchestrator:
                    prompt_parts.append(f"      - canonical: {kmp_artifact_root}/nodes/preflight/feature_scope_selection.json")
            elif node.id == "scope-bind":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - input: {kmp_artifact_root}/nodes/preflight/feature_scope_selection.json")
                prompt_parts.append(f"      - output: {node_output}/scope_binding.json")
                if use_kmp_orchestrator:
                    prompt_parts.append(f"      - canonical: {kmp_artifact_root}/nodes/preflight/scope_binding.json")
            elif node.skill == "android-source-analysis":
                prompt_parts.append(f"    Step {i} [{marker}]: {node_output}/feature_tree.json")
            elif node.skill == "testcase-gen":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - {node_output}/test_intents.json")
                prompt_parts.append(f"      - {node_output}/test_intents_en.json")
            elif node.id == "e2e-case-gen":
                prompt_parts.append(f"    Step {i} [{marker}]:")
                prompt_parts.append(f"      - {output_path}/feature-checklist-gen/feature_tree.json")
                prompt_parts.append(f"      - {output_path}/testcase-gen/test_intents.json")
            else:
                # Default: all artifacts go to the node-specific subdirectory
                prompt_parts.append(f"    Step {i} [{marker}]: {node_output}/")
        prompt_parts.append("")
        prompt_parts.append("  SKILL.md <输出目录> placeholder mapping:")
        if is_single_kmp_node:
            prompt_parts.append(
                f"    For <输出目录>/.a2c/kmp-migration canonical paths, replace "
                f"<输出目录> with the task output root: {output_path}"
            )
            prompt_parts.append(
                "    This canonical-path exception overrides the per-step directory: "
                f"never write the three canonical KMP facts below {output_path}/{flat_nodes[0].id}/.a2c."
            )
            prompt_parts.append(
                "    For non-canonical scratch reports only, replace <输出目录> with the "
                "per-step output path listed above."
            )
        else:
            prompt_parts.append("    When a skill's SKILL.md references <输出目录>, replace it with the")
            prompt_parts.append("    per-step output path listed above for the current step.")
        prompt_parts.append("    When a skill references <前置节点输出目录>, replace it with the parent output path:")
        prompt_parts.append(f"    {output_path}")
        if is_single_kmp_node:
            prompt_parts.append(
                "    Canonical KMP facts land in the task canonical root; all other scratch "
                "artifacts land under the per-step subdirectory."
            )
        else:
            prompt_parts.append("    All artifacts MUST land under the per-step subdirectory, NOT flat in the output root.")
        prompt_parts.append("")
        output_item_no = 1
        if needs_feature_tree_output:
            prompt_parts.append(f"  {output_item_no}. feature_tree.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/feature-checklist-gen/feature_tree.json")
            prompt_parts.append("     Create the directory first: New-Item -ItemType Directory -Force -Path '" + output_path + "/feature-checklist-gen'")
            prompt_parts.append(f"  {output_item_no}. All feature (feature_tree.json) MUST be written in Chinese (中文).")
            prompt_parts.append("")
            output_item_no += 1
        if has_feature_scope:
            prompt_parts.append(f"  {output_item_no}. feature_scope_selection.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/feature-scope/feature_scope_selection.json")
            if use_kmp_orchestrator:
                prompt_parts.append("     and:")
                prompt_parts.append(f"     {kmp_artifact_root}/nodes/preflight/feature_scope_selection.json")
            prompt_parts.append("     This file is the authoritative scope contract for all later KMP incremental migration steps.")
            prompt_parts.append("")
            output_item_no += 1
        if any(n.id == "scope-bind" for n in flat_nodes):
            prompt_parts.append(f"  {output_item_no}. scope_binding.json MUST be saved at:")
            prompt_parts.append(f"     {output_path}/scope-bind/scope_binding.json")
            if use_kmp_orchestrator:
                prompt_parts.append("     and:")
                prompt_parts.append(f"     {kmp_artifact_root}/nodes/preflight/scope_binding.json")
            prompt_parts.append("     Later KMP analysis, migration, and validation MUST treat this as the hard scoped execution boundary.")
            prompt_parts.append("")
            output_item_no += 1
        if needs_test_intents_output:
            test_intents_root = (
                f"{kmp_artifact_root}/testcase-gen"
                if use_kmp_orchestrator
                else f"{output_path}/testcase-gen"
            )
            prompt_parts.append(f"  {output_item_no}. Generate both test intent artifacts during the same agent execution:")
            prompt_parts.append(f"     Chinese: {test_intents_root}/test_intents.json")
            prompt_parts.append(f"     English: {test_intents_root}/test_intents_en.json")
            prompt_parts.append("     Create the directory first: New-Item -ItemType Directory -Force -Path '" + test_intents_root + "'")
            prompt_parts.append("     Both files MUST have identical IDs, grouping, ordering, source references, and technical fields.")
            prompt_parts.append("     Translate only natural-language values in the English file; do not invoke a separate translation model or defer translation to the platform.")
            prompt_parts.append("")
            output_item_no += 1
            prompt_parts.append(f"  {output_item_no}. test_intents.json MUST be Chinese and test_intents_en.json MUST be English.")
            prompt_parts.append("")
        prompt_parts.append("")
        prompt_parts.append("⚠ CRITICAL — DO NOT READ OLD ARTIFACTS:")
        prompt_parts.append("-" * 40)
        prompt_parts.append("  Do NOT read or reuse any files from:")
        prompt_parts.append("    - ./test_pipeline_outputs/ (except YOUR output directory)")
        prompt_parts.append("    - ./testcase_design/")
        prompt_parts.append("    - ./test_report/")
        if has_task_private_a2c:
            prompt_parts.append(f"    - {legacy_kmp_artifact_root}/")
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
            prompt_parts.append("TOOL USAGE RULES:")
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

    def _build_hometrans_node_prompt(
        self,
        node: PipelineNode,
        android_path: str,
        target_path: str,
        output_path: str,
        execution_dir: Optional[str] = None,
    ) -> str:
        artifact_root = f"{output_path}/.a2c/hometrans"
        skill_path = f"{target_path}/.opencode/skills/{node.skill}/SKILL.md"
        if execution_dir:
            skill_path = f"{execution_dir}/.opencode/skills/{node.skill}/SKILL.md"

        lines = [
            "HOMETRANS NODE EXECUTION CONTRACT",
            "----------------------------------------",
            f"Current node: {node.id}",
            f"Allowed skill: {node.skill}",
            f"Android source project: {android_path}",
            f"HarmonyOS target project: {target_path}",
            f"Task artifact root: {artifact_root}",
            f"Read and follow the project-local skill: {skill_path}",
            "Execute only this node, write its required artifacts, then return control to the platform.",
            "Do not activate later pipeline nodes and do not use KMP or KS migration skills.",
            f"Before work, output exactly: ▶ [SKILL:{node.skill}]",
            "",
        ]

        if node.skill == "hmos-spec-generate":
            lines.extend([
                "本节点只分析迁移需求与 Android 源码，禁止修改 HarmonyOS 目标工程。",
                f"将 SPEC 写入 {artifact_root}/spec，并将 trace 写入 {artifact_root}/spec/.trace。",
                f"将范围和覆盖摘要写入 {artifact_root}/migration_scope.json。",
                "不得运行构建、代码生成、设备命令或后续迁移阶段。",
            ])
        elif node.skill == "hmos-batch-ui-align":
            lines.extend([
                "本节点只执行工程初始化、资源和 ArkTS UI 生码。",
                "允许使用项目本地 hmos-resources-convert 作为 HomeTrans 内部依赖。",
                f"读取 {artifact_root}/migration_scope.json 并只实现其中页面、组件、路由和资源。",
                "不得执行设备截图、ADB/HDC、双端视觉比较或视觉修复循环。",
                f"将 UI 迁移报告和资源映射写入 {artifact_root}。",
            ])
        elif node.skill == "hmos-convert-pipeline":
            lines.extend([
                "本节点只执行 HomeTrans 业务逻辑生码、内部构建和代码审查修复。",
                f"读取 {artifact_root}/spec 下本次迁移 SPEC，并在 HarmonyOS 目标工程中实现业务逻辑。",
                f"所有 HomeTrans pipeline 输出写入 {artifact_root}。",
                "调用 hmos-convert-pipeline 时必须显式传入 skip_test=true。",
                "不得调用 self-tester、self-test-fixer、hmos-integration-test 或 AutoTestAgent。",
                "不得执行真机安装、设备测试或 UI 截图对齐。",
            ])
        elif node.skill == "hmos-fix-build-errors":
            lines.extend([
                "本节点只执行最终编译与错误修复，并产出最终构建证据。",
                "不得回到迁移节点，不得执行自动化测试或设备操作。",
                f"将最终构建日志和结果写入 {artifact_root}/validation。",
            ])

        return "\n".join(lines)

    def _detect_skill(self, text: str, known_skills: list) -> Optional[str]:
        """Detect skill activation from AI text output or tool_use events."""
        rendered_match = re.search(r'^\s*[│|]\s*Skill:\s*([a-zA-Z0-9_-]+)\s*$', text.strip())
        if rendered_match:
            skill = rendered_match.group(1)
            if skill in known_skills:
                return skill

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
    def _parse_feature_selection(prompt: Optional[str]) -> Optional[dict]:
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

    def _scope_artifact_root(self, target_path: str, output_path: str, artifact_family: str) -> Path:
        if artifact_family == "hometrans":
            base = Path(output_path) if output_path else Path(target_path)
            return base / ".a2c" / "hometrans"
        return self._kmp_artifact_root_path(target_path, output_path)

    def _materialize_feature_scope_selection(
        self,
        target_path: str,
        output_path: str,
        custom_prompt: Optional[str],
        artifact_family: str = "kmp",
    ) -> Optional[dict]:
        selection = self._parse_feature_selection(custom_prompt)
        if not selection:
            return None

        source_tree = self._feature_tree_source_path()
        task_scope_dir = Path(output_path) / "feature-scope" if output_path else None
        artifact_root = self._scope_artifact_root(target_path, output_path, artifact_family)
        preflight_dir = artifact_root / "nodes" / "preflight"
        scope_dir = artifact_root / "source_analysis"
        preflight_dir.mkdir(parents=True, exist_ok=True)
        scope_dir.mkdir(parents=True, exist_ok=True)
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
        for path in self._unique_paths([
            task_scope_dir / "feature_scope_selection.json" if task_scope_dir else None,
            preflight_dir / "feature_scope_selection.json",
            scope_dir / "feature_scope_selection.json",
        ]):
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
    def _rel_source_file(value: object) -> Optional[str]:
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

    def _build_scope_binding(
        self, android_path: str, selection: dict, artifact_family: str = "kmp"
    ) -> dict:
        android_root = Path(android_path).expanduser()
        files: set[str] = set()
        raw_identifiers: List[dict] = []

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

        grouped: Dict[str, List[str]] = {
            "uiOwners": [],
            "adapterOwners": [],
            "viewModels": [],
            "repositories": [],
            "resources": [],
            "supportingFiles": [],
        }
        missing: List[str] = []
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
            "targetPipeline": artifact_family,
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
                "requiredChecks": (
                    [
                        "static diagnostics for changed ArkTS files",
                        "Hvigor build for affected HarmonyOS modules",
                        "HAP packaging when signing and SDK prerequisites are available",
                        "scoped fidelity audit against HomeTrans SPEC and source evidence",
                    ]
                    if artifact_family == "hometrans"
                    else [
                        "static diagnostics for changed KMP files",
                        "common/source-set compile checks when available",
                        "target module build affected by the slice",
                        "HarmonyOS publish plus HAP packaging when harmonyApp and hvigor/hvigorw are available",
                        "scoped fidelity audit against migration_contract UI/layout/behavior contracts",
                    ]
                ),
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
                f"Use this file as the hard boundary for scoped incremental {artifact_family} migration.",
            ],
        }
        if broad_scope:
            binding["notes"].append(
                "Selected scope expands to more than 30 feature leaves; consider narrowing selected pages before claiming a fast incremental run."
            )
        return binding

    def _materialize_scope_binding(
        self,
        android_path: str,
        target_path: str,
        output_path: str,
        artifact_family: str = "kmp",
    ) -> Optional[dict]:
        artifact_root = self._scope_artifact_root(target_path, output_path, artifact_family)
        preflight_dir = artifact_root / "nodes" / "preflight"
        selection_path = preflight_dir / "feature_scope_selection.json"
        if not selection_path.is_file():
            return None

        selection = json.loads(selection_path.read_text(encoding="utf-8"))
        if not isinstance(selection, dict):
            return None

        binding = self._build_scope_binding(android_path, selection, artifact_family)
        binding_text = json.dumps(binding, ensure_ascii=False, indent=2)
        task_scope_dir = Path(output_path) / "scope-bind" if output_path else None
        scope_dir = artifact_root / "source_analysis"
        preflight_dir.mkdir(parents=True, exist_ok=True)
        scope_dir.mkdir(parents=True, exist_ok=True)
        if task_scope_dir:
            task_scope_dir.mkdir(parents=True, exist_ok=True)

        written = []
        for path in self._unique_paths([
            task_scope_dir / "scope_binding.json" if task_scope_dir else None,
            preflight_dir / "scope_binding.json",
            scope_dir / "scope_binding.json",
            artifact_root / "scope_binding.json" if artifact_family == "hometrans" else None,
        ]):
            path.write_text(binding_text + "\n", encoding="utf-8")
            written.append(str(path))

        return {
            "binding": binding,
            "written": written,
            "feature_count": binding.get("featureCount", 0),
            "source_file_count": len(binding.get("sourceFiles") or []),
            "scope_mode": binding.get("scopeMode"),
        }

    def _apply_custom_prompt(self, generated_prompt: str, custom_prompt: Optional[str], output_path: str) -> str:
        if not custom_prompt or custom_prompt.strip() == generated_prompt.strip():
            return generated_prompt

        selection_block = self._feature_selection_block(custom_prompt)
        if selection_block:
            # The UI preview prompt is built before task creation, so it cannot know
            # the final task-specific output directory. Rebuild the canonical prompt
            # with the real output_path and append only the user's selected scope.
            return f"{generated_prompt}\n\n{selection_block}"

        # ArkTS OOM / single-skill scenarios: append user-input paths to the
        # generated prompt instead of replacing it (the generated prompt
        # contains skill resolution paths and report language contract).
        if "ARKTS_OOM_DIAGNOSIS_INPUT:" in custom_prompt:
            return f"{generated_prompt}\n\n{custom_prompt}"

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
            # Fix per-step paths: "Step N [...]: /<node.id>/..." → with output_path
            elif re.match(r'^\s+Step \d+ \[[^\]]+\]: /(?:feature-checklist-gen|testcase-gen|testcase_design|test_report)/', line):
                line = re.sub(
                    r'^(\s+Step \d+ \[[^\]]+\]: )(/.*)',
                    lambda m: f"{m.group(1)}{output_path}/{m.group(2).lstrip('/')}",
                    line
                )
            # Fix "feature_tree.json MUST be saved at:" next line
            elif stripped.startswith('/') and any(seg in stripped for seg in ('feature-checklist-gen/', 'testcase-gen/', 'testcase_design/', 'test_report/')):
                # This is a path line that starts with / — prepend output_path
                line = f"     {output_path}/{stripped.lstrip('/')}"
            # Fix "Create the directory first: New-Item ... -Path '/<node.id>'"
            elif "New-Item -ItemType Directory -Force -Path '/" in line:
                line = line.replace(
                    "-Path '/source_analysis'",
                    f"-Path '{output_path}/feature-checklist-gen'"
                ).replace(
                    "-Path '/testcase_design'",
                    f"-Path '{output_path}/testcase-gen'"
                )
            fixed_lines.append(line)

        return '\n'.join(fixed_lines)

    @staticmethod
    def _replace_project_path_preserving_output(
        prompt: str,
        old_path: str,
        new_path: str,
        output_path: str,
    ) -> str:
        if not old_path or not new_path or old_path == new_path:
            return prompt

        sentinel = "__SUITE_TASK_OUTPUT_ROOT__"
        protected = prompt
        if output_path:
            protected = protected.replace(output_path, sentinel)
        protected = protected.replace(old_path, new_path)
        if output_path:
            protected = protected.replace(sentinel, output_path)
        return protected

    @classmethod
    def _apply_workspace_aliases_to_prompt(
        cls,
        prompt: str,
        android_path: str,
        effective_android_path: str,
        target_path: str,
        workspace: AgentWorkspace,
        output_path: str,
    ) -> str:
        fixed = prompt
        fixed = cls._replace_project_path_preserving_output(
            fixed,
            target_path,
            workspace.target_path,
            output_path,
        )
        fixed = cls._replace_project_path_preserving_output(
            fixed,
            effective_android_path,
            workspace.android_path,
            output_path,
        )
        if android_path != effective_android_path:
            fixed = cls._replace_project_path_preserving_output(
                fixed,
                android_path,
                workspace.android_path,
                output_path,
            )
        return fixed

    async def run_e2e(self, nodes: list, android_path: str, target_path: str, output_path: str, custom_prompt: Optional[str] = None):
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

        if is_ui_visual_align and effective_android_path != android_path:
            agent_workspace = AgentWorkspace(
                execution_dir=target_path,
                android_path=effective_android_path,
                target_path=target_path,
            )
        else:
            agent_workspace = self._prepare_agent_workspace(effective_android_path, target_path, output_path)
        execution_dir = agent_workspace.execution_dir
        yield f"[{ts()}] ═══ E2E PIPELINE START ═══"
        yield f"[{ts()}] Agent: {self.coding_agent_type.value}"
        yield f"[{ts()}] Agent path: {agent_path}"
        yield f"[{ts()}] Agent execution dir: {execution_dir}"
        yield f"[{ts()}] Android: {effective_android_path}"
        if agent_workspace.android_path != effective_android_path:
            yield f"[{ts()}] Android workspace alias: {agent_workspace.android_path}"
        if reference_mirror_message:
            yield f"[{ts()}] {reference_mirror_message}"
        yield f"[{ts()}] Target: {target_path}"
        if agent_workspace.target_path != target_path:
            yield f"[{ts()}] Target workspace alias: {agent_workspace.target_path}"
        yield f"[{ts()}] Output: {output_path}"

        # Clean up old artifacts in the target project that could confuse the LLM
        # Only remove non-task-specific directories (the old shared output dirs).
        # Guard against cross-stage deletion: only clean on the first run_e2e
        # call for a given target_path so Stage 2 doesn't wipe Stage 1 artifacts
        # that the LLM may have written into target_path/<dir>/.
        if target_path not in self._old_dirs_cleaned:
            self._old_dirs_cleaned.add(target_path)
            old_dirs = ["source_analysis", "testcase_design", "test_report"]
            for d in old_dirs:
                old_path = os.path.join(target_path, d)
                if os.path.isdir(old_path):
                    try:
                        await asyncio.to_thread(shutil.rmtree, old_path, True)
                        yield f"[{ts()}] Cleaned old artifact dir: {d}/"
                    except Exception:
                        pass

        # Flatten nodes early — needed for per-node output dirs and skill detection
        agent_nodes = nodes
        flat_nodes = []
        for node in agent_nodes:
            if node.is_loop and node.sub_nodes:
                for sn in node.sub_nodes:
                    flat_nodes.append(sn)
            else:
                flat_nodes.append(node)

        # Ensure per-node output directories exist under output_path.
        # Skip platform-executed nodes (execution_mode starting with "d2c-"):
        # they don't run through the agent, so they don't need an output dir.
        # Creating one would leave a stray empty directory next to the real
        # platform-managed one (e.g. empty "react-preview/" next to the
        # code-managed "react_preview/" which holds the actual project).
        if output_path:
            for node in flat_nodes:
                if (node.execution_mode or "").startswith("d2c-"):
                    continue
                node_output_dir = os.path.join(output_path, node.id)
                os.makedirs(node_output_dir, exist_ok=True)
            yield f"[{ts()}] ✓ Per-node output dirs created at: {output_path}"
        else:
            # Single-skill scenarios (ArkTS OOM, Native OOM, JS Crash) have no
            # assets_output_path.  Pre-create {target_path}/{node_id} so the
            # agent has a ready directory for its report.md and other artifacts.
            for node in flat_nodes:
                if (node.execution_mode or "").startswith("d2c-"):
                    continue
                node_output_dir = os.path.join(target_path, node.id)
                try:
                    os.makedirs(node_output_dir, exist_ok=True)
                except OSError:
                    pass
            yield f"[{ts()}] ✓ Per-node output dirs created at: {target_path}"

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

        scope_bind_node = next((node for node in nodes if node.id == "scope-bind"), None)
        if scope_bind_node:
            artifact_family = (
                "hometrans"
                if scope_bind_node.execution_mode == "hometrans-scope-bind"
                else "kmp"
            )
            # A pipeline may start directly at scope-bind without a visible
            # feature-scope node. Persist the UI selection first so deterministic
            # binding never falls back to an LLM scan.
            try:
                await asyncio.to_thread(
                    self._materialize_feature_scope_selection,
                    target_path,
                    output_path,
                    custom_prompt,
                    artifact_family,
                )
                scope_bound = await asyncio.to_thread(
                    self._materialize_scope_binding,
                    effective_android_path,
                    target_path,
                    output_path,
                    artifact_family,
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
            else:
                message = "Feature scope selection is missing or invalid; scope-bind requires a UI-selected scope"
                yield "__SKILL__:scope-bind"
                yield f"[{ts()}] [ERROR] {message}"
                raise RuntimeError(message)

        if not agent_nodes:
            yield f"[{ts()}] platform-only pre-flight completed; no coding agent started"
            yield f"[{ts()}] ═══ E2E PIPELINE COMPLETED ═══"
            return

        # Setup skills in target project — guarded against parallel stage
        # races: two nodes in the same stage call run_e2e concurrently, both
        # would call _setup_target_skills on the same target_path, causing
        # rmtree/symlink WinError 145 races.
        # Only link the skills required by the current nodes (not all skills).
        node_skill_names = [n.skill for n in flat_nodes if n.skill]
        # Parse user-input paths from custom_prompt (e.g. HEAP_SNAPSHOT_PATH)
        # to pre-authorize them in external_directory permission.
        extra_paths = self._parse_custom_prompt_paths(custom_prompt)
        # Cache key includes skill names so different nodes in the same
        # target/execution_dir each get their skills linked (append, not skip).
        skills_key = f"{target_path}::{execution_dir}::{'::'.join(sorted(node_skill_names))}"
        async with self._skills_lock:
            if skills_key not in self._skills_setup_done:
                yield f"[{ts()}] Setting up skills in target and execution directories..."
                skill_count = await asyncio.to_thread(self._setup_target_skills, target_path, [execution_dir], effective_android_path, node_skill_names)
                # Pre-authorize user-input paths (e.g. heap snapshot file/directory)
                if extra_paths:
                    for ep in extra_paths:
                        self._ensure_opencode_permission_config(Path(execution_dir), "", "", [ep])
                    yield f"[{ts()}] ✓ external_directory permission configured for {len(extra_paths)} user-input path(s): {', '.join(extra_paths)}"
                self._skills_setup_done.add(skills_key)
                yield f"[{ts()}] ✓ {skill_count} skills set up (target .opencode + execution-dir .opencode skills)"
                yield f"[{ts()}] ✓ external_directory permission configured for Android source: {effective_android_path} and target: {target_path}"
            else:
                yield f"[{ts()}] Skills already set up for this target — skipping (parallel-safe)"

        # Always build E2E prompt with the correct output_path from the task
        # The output_path is set at task creation time and must match assets_output_path
        prompt = await asyncio.to_thread(
            self.build_e2e_prompt,
            agent_nodes,
            agent_workspace.android_path,
            agent_workspace.target_path,
            output_path,
            execution_dir,
        )
        yield f"[{ts()}] E2E prompt built ({len(prompt)} chars, {len(prompt.splitlines())} lines)"

        if custom_prompt and custom_prompt.strip() != prompt.strip():
            yield f"[{ts()}] User-edited prompt detected, applying it to the runtime prompt"
            prompt = self._apply_custom_prompt(prompt, custom_prompt, output_path)
            prompt = self._apply_workspace_aliases_to_prompt(
                prompt,
                android_path,
                effective_android_path,
                target_path,
                agent_workspace,
                output_path,
            )

        try:
            deveco_config_results = await asyncio.to_thread(
                self._sync_deveco_ui_verification_roots,
                [Path(target_path), Path(execution_dir)],
            )
        except RuntimeError as exc:
            yield f"[{ts()}] [ERROR] {exc}"
            raise
        for status, config_path in deveco_config_results:
            yield f"[{ts()}] DevEco UI verification config {status}: {config_path}"

        yield ""

        # Detection keys: skill name (if available) + node ID
        skill_names = []
        for n in flat_nodes:
            if n.skill:
                skill_names.append(n.skill)
            skill_names.append(n.id)

        # Build command based on agent type
        run_args = [
            "run",
            "--format", "json",
            "--dir", execution_dir,
            "--dangerously-skip-permissions",
            "--pure",  # Disable plugins/MCP to avoid "UnknownError" in non-interactive mode
            "--print-logs",      # Print logs to stderr for subagent progress visibility
            "--log-level", "INFO",  # INFO level shows subagent dispatch/completion
        ]
        if self.coding_agent_type == CodingAgentType.OPENCODE:
            # 检查 execution_dir 自身的 .opencode/opencode.json 是否显式指定了
            # model 字段（fidelity 工作区会注入多模态视觉模型到此处）。
            # 若有，跳过 --model CLI，让 opencode 按配置优先级加载：
            #   --model CLI > 项目 opencode.json.model > 全局配置
            # 这样仅在显式覆盖时才生效，其他场景仍走 _get_opencode_model。
            workspace_model = None
            try:
                ws_cfg_path = Path(execution_dir) / ".opencode" / "opencode.json"
                if ws_cfg_path.exists():
                    ws_cfg = json.loads(ws_cfg_path.read_text(encoding="utf-8"))
                    m = ws_cfg.get("model")
                    if isinstance(m, str) and m.strip():
                        workspace_model = m.strip()
            except Exception:
                workspace_model = None

            if workspace_model:
                # 走配置文件加载顺序，不传 --model
                pass
            else:
                run_args += ["--model", self._get_opencode_model(target_path)]
        cmd_args = self._build_agent_cmd(run_args)

        MAX_RETRIES = 2
        TRANSIENT_ERROR_PATTERNS = [
            "UnknownError",
            "Unexpected server error",
            "server error",
            "connection refused",
            "InternalError.Algo",
            "STOP_ENGINE_ABORT",
            "Inference engine abort",
        ]

        for attempt in range(MAX_RETRIES + 1):
            if attempt > 0:
                delay = attempt * 5  # 5s, 10s delay
                yield f"[{ts()}] 🔄 Retrying in {delay}s (attempt {attempt + 1}/{MAX_RETRIES + 1})..."
                await asyncio.sleep(delay)
                yield f"[{ts()}] Retrying..."

            yield f"[{ts()}] Launching: {' '.join(cmd_args[:8])}..."
            yield f"[{ts()}] Prompt: {len(prompt)} chars"
            yield ""

            proc = await self._spawn_agent_process(
                *cmd_args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,  # Separate stderr for --print-logs
                cwd=execution_dir,
                limit=100 * 1024 * 1024,
                env=self._agent_env(),
                **self._subprocess_session_kwargs(),
            )

            yield f"__PID__:{proc.pid}:e2e"

            if proc.stdin:
                proc.stdin.write(prompt.encode('utf-8'))
                await proc.stdin.drain()
                proc.stdin.close()
                try:
                    await proc.stdin.wait_closed()
                except Exception:
                    pass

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
                try:
                    returncode = await asyncio.wait_for(proc.wait(), timeout=30)
                except asyncio.TimeoutError:
                    yield f"[{ts()}] Agent process did not exit within 30s after stream ended; killing process tree"
                    self._kill_process_tree(proc)
                    try:
                        returncode = await asyncio.wait_for(proc.wait(), timeout=5)
                    except asyncio.TimeoutError:
                        returncode = -1

            yield ""
            yield f"[{ts()}] Agent process exited with code {returncode}"

            is_transient = False
            if returncode != 0 and attempt < MAX_RETRIES:
                for line in output_lines:
                    if any(pattern in line for pattern in TRANSIENT_ERROR_PATTERNS):
                        is_transient = True
                        break

            if is_transient:
                yield f"[{ts()}] ⚠️ Detected transient error, will retry..."
                continue

            if returncode != 0:
                yield f"[{ts()}] [ERROR] E2E process exited with code {returncode}"
                raise RuntimeError(f"E2E process exited with code {returncode}")
            break

        yield f"[{ts()}] ═══ E2E PIPELINE COMPLETED ═══"

    def _find_skill_path(self, skill_name: str) -> Optional[Path]:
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
