from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from models.models import CodingAgentType
from utils.task_supervisor import (
    CANCELLED,
    COMPLETED,
    FAILED,
    TIMED_OUT,
    TaskSupervisor,
)

class AgentStatusInfo:
    def __init__(self, agent_type: CodingAgentType, installed: bool, ready: bool,
                 version: Optional[str] = None, path: Optional[str] = None, error: Optional[str] = None):
        self.agent_type = agent_type
        self.installed = installed
        self.ready = ready
        self.version = version
        self.path = path
        self.error = error

    def to_dict(self) -> dict:
        return {
            "agent_type": self.agent_type.value,
            "installed": self.installed,
            "ready": self.ready,
            "version": self.version,
            "path": self.path,
            "error": self.error,
        }


class AgentStatusService:
    _CACHE_TTL = 30.0
    _SUPERVISOR_TASK_ID = "system-agent-status"

    def __init__(self, task_supervisor: TaskSupervisor) -> None:
        self._task_supervisor = task_supervisor
        self._cache: Dict[str, tuple[List[dict], float]] = {}
        self._refresh_lock = asyncio.Lock()

    # ------------------------------------------------------------------ #
    # conda discovery
    # ------------------------------------------------------------------ #

    @staticmethod
    def _find_conda() -> Optional[str]:
        """Locate conda executable — check PATH first, then common install dirs."""
        found = shutil.which("conda")
        if found:
            return found

        # Common Miniconda / Anaconda install locations (Windows + Unix)
        home = Path.home()
        candidates: List[Path] = []

        # Windows common paths
        for base in [
            Path(os.environ.get("LOCALAPPDATA", "")),
            Path(os.environ.get("PROGRAMDATA", "")),
            home,
            Path("E:\\tools"),
            Path("D:\\tools"),
            Path("C:\\tools"),
        ]:
            if not base:
                continue
            for name in ["miniconda3", "Miniconda3", "miniconda", "Miniconda",
                         "Anaconda3", "anaconda3", "Anaconda", "anaconda"]:
                # Prefer conda.exe over conda.bat to avoid Windows authorization prompts
                candidates.append(base / name / "Scripts" / "conda.exe")
                candidates.append(base / name / "condabin" / "conda.exe")
                candidates.append(base / name / "condabin" / "conda.bat")
                candidates.append(base / name / "condabin" / "conda")

        # Unix common paths
        for name in ["miniconda3", "miniconda", "anaconda3", "anaconda"]:
            candidates.append(home / name / "bin" / "conda")
            candidates.append(Path("/opt") / name / "bin" / "conda")

        for p in candidates:
            if p.exists():
                return str(p)
        return None

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    async def check_status(self, agent_type: CodingAgentType) -> AgentStatusInfo:
        if agent_type == CodingAgentType.OPENCODE:
            result = await self._fast_check_opencode()
        elif agent_type == CodingAgentType.COPILOT:
            result = await self._fast_check_copilot()
        elif agent_type == CodingAgentType.DSH:
            result = await self._fast_check_dsh()
        elif agent_type == CodingAgentType.JIUWENSWARM:
            result = await self._fast_check_jiuwenswarm()
        elif agent_type == CodingAgentType.DEVECO_CODER:
            result = await self._fast_check_deveco_coder()
        else:
            return AgentStatusInfo(
                agent_type,
                installed=False,
                ready=False,
                error="Unknown agent type",
            )
        # A targeted validate must not leave the all-agent endpoint serving an
        # older pre-install snapshot for another 30 seconds.
        self._cache.pop("all", None)
        return result

    async def check_all(self) -> List[AgentStatusInfo]:
        cached = self._cache.get("all")
        if cached:
            if (
                time.time() - cached[1] >= self._CACHE_TTL
                and self._task_supervisor.get_async_task(
                    self._SUPERVISOR_TASK_ID
                ) is None
            ):
                self._task_supervisor.submit(
                    self._SUPERVISOR_TASK_ID,
                    self._do_refresh,
                    name="refresh-agent-status",
                    owner="agent-status",
                )
            return self._restore(cached[0])
        return await self._do_refresh()

    async def _do_refresh(self) -> List[AgentStatusInfo]:
        async with self._refresh_lock:
            results = await asyncio.gather(
                self._fast_check_opencode(),
                self._fast_check_copilot(),
                self._fast_check_dsh(),
                self._fast_check_jiuwenswarm(),
                self._fast_check_deveco_coder(),
            )
            data = [r.to_dict() for r in results]
            self._cache["all"] = (data, time.time())
            return list(results)

    @staticmethod
    def _restore(values: List[dict]) -> List[AgentStatusInfo]:
        return [
            AgentStatusInfo(
                agent_type=CodingAgentType(value["agent_type"]),
                installed=value["installed"],
                ready=value["ready"],
                version=value.get("version"),
                path=value.get("path"),
                error=value.get("error"),
            )
            for value in values
        ]

    async def _run_command(
        self,
        *command: str,
        timeout: float,
        merge_stderr: bool = False,
    ) -> tuple[int, bytes, bytes]:
        process_kwargs: dict[str, Any] = (
            {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
            if sys.platform == "win32"
            else {"start_new_session": True}
        )
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=(
                asyncio.subprocess.STDOUT
                if merge_stderr
                else asyncio.subprocess.PIPE
            ),
            **process_kwargs,
        )
        self._task_supervisor.register_pid(
            self._SUPERVISOR_TASK_ID,
            process.pid,
            name=f"probe-{Path(command[0]).name}",
            owner="agent-status",
        )
        outcome = FAILED
        try:
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                outcome = TIMED_OUT
                await self._task_supervisor.terminate_process(
                    self._SUPERVISOR_TASK_ID,
                    process.pid,
                )
                raise
            outcome = COMPLETED if process.returncode == 0 else FAILED
            return process.returncode, stdout or b"", stderr or b""
        except asyncio.CancelledError:
            outcome = CANCELLED
            await self._task_supervisor.terminate_process(
                self._SUPERVISOR_TASK_ID,
                process.pid,
            )
            raise
        finally:
            self._task_supervisor.unregister_process(
                self._SUPERVISOR_TASK_ID,
                process.pid,
                outcome,
            )

    async def _run_install_command(
        self,
        *command: str,
        timeout: float,
    ) -> tuple[int, bytes]:
        """Run a package installer without waiting on inherited pipe handles.

        npm postinstall scripts may spawn platform binaries that briefly retain
        stdout/stderr after the npm parent exits. ``communicate()`` waits for
        those inherited pipes to close and leaves the HTTP install request
        spinning even though the CLI is already installed. A temporary log
        file preserves diagnostics while ``process.wait()`` tracks only the
        supervised installer process.
        """
        process_kwargs: dict[str, Any] = (
            {
                "creationflags": getattr(
                    subprocess,
                    "CREATE_NEW_PROCESS_GROUP",
                    0,
                )
            }
            if sys.platform == "win32"
            else {"start_new_session": True}
        )
        with tempfile.TemporaryFile() as output_file:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=output_file,
                stderr=output_file,
                **process_kwargs,
            )
            self._task_supervisor.register_pid(
                self._SUPERVISOR_TASK_ID,
                process.pid,
                name=f"install-{Path(command[0]).name}",
                owner="agent-status",
            )
            outcome = FAILED
            try:
                try:
                    returncode = await asyncio.wait_for(
                        process.wait(),
                        timeout=timeout,
                    )
                except asyncio.TimeoutError:
                    outcome = TIMED_OUT
                    await self._task_supervisor.terminate_process(
                        self._SUPERVISOR_TASK_ID,
                        process.pid,
                    )
                    raise
                outcome = COMPLETED if returncode == 0 else FAILED
                output_file.seek(0, os.SEEK_END)
                output_size = output_file.tell()
                output_file.seek(max(0, output_size - 16_384))
                return returncode, output_file.read()
            except asyncio.CancelledError:
                outcome = CANCELLED
                await self._task_supervisor.terminate_process(
                    self._SUPERVISOR_TASK_ID,
                    process.pid,
                )
                raise
            finally:
                self._task_supervisor.unregister_process(
                    self._SUPERVISOR_TASK_ID,
                    process.pid,
                    outcome,
                )

    # ------------------------------------------------------------------ #
    # opencode: check via  opencode --version
    # ------------------------------------------------------------------ #

    async def _fast_check_opencode(self) -> AgentStatusInfo:
        opencode_path = shutil.which("opencode")
        if not opencode_path:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False)
        try:
            _, stdout, _ = await self._run_command(
                opencode_path,
                "--version",
                timeout=3,
            )
            version = stdout.decode("utf-8", errors="replace").strip()
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=True, ready=True,
                                   version=version, path=opencode_path)
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=True, ready=False,
                                   path=opencode_path, error=str(e))

    async def _fast_check_copilot(self) -> AgentStatusInfo:
        copilot_path = shutil.which("copilot")
        if not copilot_path:
            return AgentStatusInfo(CodingAgentType.COPILOT, installed=False, ready=False)
        try:
            _, stdout, _ = await self._run_command(
                copilot_path,
                "--version",
                timeout=5,
            )
            version = stdout.decode("utf-8", errors="replace").strip()
            return AgentStatusInfo(
                CodingAgentType.COPILOT,
                installed=True,
                ready=True,
                version=version or None,
                path=copilot_path,
            )
        except Exception as e:
            return AgentStatusInfo(
                CodingAgentType.COPILOT,
                installed=True,
                ready=False,
                path=copilot_path,
                error=str(e),
            )

    async def _fast_check_dsh(self) -> AgentStatusInfo:
        path = shutil.which("dsh")
        if not path:
            return AgentStatusInfo(CodingAgentType.DSH, installed=False, ready=False)
        try:
            returncode, stdout, stderr = await self._run_command(path, "--version", timeout=5)
            if returncode:
                return AgentStatusInfo(
                    CodingAgentType.DSH, installed=True, ready=False, path=path,
                    error=stderr.decode("utf-8", errors="replace").strip()
                    or f"dsh --version exited with code {returncode}",
                )
            return AgentStatusInfo(
                CodingAgentType.DSH, installed=True, ready=True, path=path,
                version=stdout.decode("utf-8", errors="replace").strip() or None,
            )
        except (OSError, asyncio.TimeoutError) as exc:
            return AgentStatusInfo(
                CodingAgentType.DSH, installed=True, ready=False, path=path,
                error=str(exc) or type(exc).__name__,
            )

    # ------------------------------------------------------------------ #
    # jiuwenswarm: check via conda env jiuwenclaw
    #   1. jiuwenswarm-start --help  (exit 0 → installed & ready)
    #   2. pip show jiuwenswarm      (extract version number)
    # ------------------------------------------------------------------ #

    async def _fast_check_jiuwenswarm(self) -> AgentStatusInfo:
        conda_path = self._find_conda()
        if not conda_path:
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                   error="conda not found in PATH or common install locations")
        try:
            # Step 1: verify the command is runnable via --help
            returncode, _, stderr = await self._run_command(
                conda_path,
                "run",
                "-n",
                "jiuwenclaw",
                "jiuwenswarm-start",
                "--help",
                timeout=15,
            )

            if returncode != 0:
                err = stderr.decode("utf-8", errors="replace").strip()
                return AgentStatusInfo(
                    CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                    error=err or "jiuwenswarm-start not available in conda env jiuwenclaw",
                )

            # Step 2: try to grab the version via pip show
            version: Optional[str] = None
            try:
                _, stdout2, _ = await self._run_command(
                    conda_path,
                    "run",
                    "-n",
                    "jiuwenclaw",
                    "pip",
                    "show",
                    "jiuwenswarm",
                    timeout=10,
                )
                for line in stdout2.decode("utf-8", errors="replace").splitlines():
                    if line.startswith("Version:"):
                        version = line.split(":", 1)[1].strip()
                        break
            except Exception:
                pass  # version is nice-to-have, not critical

            return AgentStatusInfo(
                CodingAgentType.JIUWENSWARM,
                installed=True, ready=True,
                version=version, path=conda_path,
            )
        except asyncio.TimeoutError:
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                   error="Check timed out")
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                   error=str(e))

    # ------------------------------------------------------------------ #
    # deveco-coder: check via deveco --version
    # ------------------------------------------------------------------ #

    async def _fast_check_deveco_coder(self) -> AgentStatusInfo:
        deveco_path = shutil.which("deveco")
        if not deveco_path:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False)
        try:
            _, stdout, _ = await self._run_command(
                deveco_path,
                "--version",
                timeout=3,
            )
            version = stdout.decode("utf-8", errors="replace").strip()
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=True, ready=True,
                                   version=version, path=deveco_path)
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=True, ready=False,
                                   path=deveco_path, error=str(e))

    # ------------------------------------------------------------------ #
    # Install helpers
    # ------------------------------------------------------------------ #

    async def install_agent(self, agent_type: CodingAgentType) -> AgentStatusInfo:
        if agent_type == CodingAgentType.OPENCODE:
            result = await self._install_opencode()
        elif agent_type == CodingAgentType.COPILOT:
            result = await self._install_copilot()
        elif agent_type == CodingAgentType.DSH:
            result = await self._install_dsh()
        elif agent_type == CodingAgentType.JIUWENSWARM:
            result = await self._install_jiuwenswarm()
        elif agent_type == CodingAgentType.DEVECO_CODER:
            result = await self._install_deveco_coder()
        else:
            result = AgentStatusInfo(agent_type, installed=False, ready=False, error="Unknown agent type")
        self._cache.pop("all", None)
        return result

    async def _install_dsh(self) -> AgentStatusInfo:
        npm_path = shutil.which("npm")
        if not npm_path:
            return AgentStatusInfo(CodingAgentType.DSH, False, False, error="npm not found")
        try:
            returncode, stdout = await self._run_install_command(
                npm_path, "install", "-g", "--no-audit", "--no-fund",
                "@deepseek-ai/dsh", timeout=180,
            )
            if returncode == 0:
                return await self._fast_check_dsh()
            return AgentStatusInfo(
                CodingAgentType.DSH, False, False,
                error=f"Install failed: {stdout.decode('utf-8', errors='replace')[-200:]}",
            )
        except (OSError, asyncio.TimeoutError) as exc:
            return AgentStatusInfo(
                CodingAgentType.DSH, False, False,
                error=str(exc) or type(exc).__name__,
            )

    async def _install_copilot(self) -> AgentStatusInfo:
        try:
            npm_path = shutil.which("npm")
            if not npm_path:
                return AgentStatusInfo(
                    CodingAgentType.COPILOT,
                    installed=False,
                    ready=False,
                    error="npm not found",
                )
            returncode, stdout = await self._run_install_command(
                npm_path,
                "install",
                "-g",
                "--no-audit",
                "--no-fund",
                "@github/copilot",
                timeout=120,
            )
            output = stdout.decode("utf-8", errors="replace")
            if returncode == 0:
                return await self._fast_check_copilot()
            return AgentStatusInfo(
                CodingAgentType.COPILOT,
                installed=False,
                ready=False,
                error=f"Install failed: {output[-200:]}",
            )
        except asyncio.TimeoutError:
            return AgentStatusInfo(
                CodingAgentType.COPILOT,
                installed=False,
                ready=False,
                error="Install timed out",
            )
        except Exception as e:
            return AgentStatusInfo(
                CodingAgentType.COPILOT,
                installed=False,
                ready=False,
                error=str(e),
            )

    async def _install_opencode(self) -> AgentStatusInfo:
        try:
            npm_path = shutil.which("npm")
            if not npm_path:
                return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False,
                                       error="npm not found")
            returncode, stdout = await self._run_install_command(
                npm_path,
                "install",
                "-g",
                "--no-audit",
                "--no-fund",
                "opencode-ai",
                timeout=120,
            )
            output = stdout.decode("utf-8", errors="replace")
            if returncode == 0:
                return await self._fast_check_opencode()
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False,
                                   error=f"Install failed: {output[-200:]}")
        except asyncio.TimeoutError:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False,
                                   error="Install timed out")
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False, error=str(e))

    async def _install_jiuwenswarm(self) -> AgentStatusInfo:
        try:
            conda_path = self._find_conda()
            if not conda_path:
                return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                       error="conda not found")
            returncode, stdout = await self._run_install_command(
                conda_path,
                "run",
                "-n",
                "jiuwenclaw",
                "pip",
                "install",
                "jiuwenswarm",
                timeout=180,
            )
            output = stdout.decode("utf-8", errors="replace")
            if returncode == 0:
                return await self._fast_check_jiuwenswarm()
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                   error=f"Install failed: {output[-200:]}")
        except asyncio.TimeoutError:
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                                   error="Install timed out")
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.JIUWENSWARM, installed=False, ready=False, error=str(e))

    async def _install_deveco_coder(self) -> AgentStatusInfo:
        try:
            npm_path = shutil.which("npm")
            if not npm_path:
                return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False,
                                       error="npm not found")
            returncode, stdout = await self._run_install_command(
                npm_path,
                "install",
                "-g",
                "--no-audit",
                "--no-fund",
                "@deveco/deveco-code",
                timeout=120,
            )
            output = stdout.decode("utf-8", errors="replace")
            if returncode == 0:
                return await self._fast_check_deveco_coder()
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False,
                                   error=f"Install failed: {output[-200:]}")
        except asyncio.TimeoutError:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False,
                                   error="Install timed out")
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False, error=str(e))
