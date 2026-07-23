from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
import os
import shutil
import subprocess
import time
from pathlib import Path
from models.models import CodingAgentType
from utils.which import which

# Windows: prevent console window popups for subprocess calls
_SUBPROCESS_KWARGS = {}
if os.name == 'nt':
    _SUBPROCESS_KWARGS = {"creationflags": subprocess.CREATE_NO_WINDOW}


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
    _cache: Dict[str, tuple[List[dict], float]] = {}
    _CACHE_TTL = 30.0
    _refreshing = False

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
        results = await self.check_all()
        for r in results:
            if r.agent_type == agent_type:
                return r
        return AgentStatusInfo(agent_type, installed=False, ready=False, error="Unknown agent type")

    async def check_all(self) -> List[AgentStatusInfo]:
        cached = self._cache.get("all")
        if cached and time.time() - cached[1] < self._CACHE_TTL:
            if not self._refreshing:
                self._refreshing = True
                asyncio.create_task(self._do_refresh())
            return [AgentStatusInfo(
                agent_type=CodingAgentType(r["agent_type"]),
                installed=r["installed"], ready=r["ready"],
                version=r.get("version"), path=r.get("path"), error=r.get("error"),
            ) for r in cached[0]]
        return await self._do_refresh()

    async def _do_refresh(self) -> List[AgentStatusInfo]:
        try:
            results = await asyncio.gather(
                self._fast_check_opencode(),
                self._fast_check_jiuwenswarm(),
                self._fast_check_deveco_coder(),
            )
            data = [r.to_dict() for r in results]
            self._cache["all"] = (data, time.time())
            return list(results)
        finally:
            self._refreshing = False

    # ------------------------------------------------------------------ #
    # opencode: check via  opencode --version
    # ------------------------------------------------------------------ #

    async def _fast_check_opencode(self) -> AgentStatusInfo:
        opencode_path = shutil.which("opencode")
        if not opencode_path:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False)
        try:
            proc = await asyncio.create_subprocess_shell(
                f'"{opencode_path}" --version',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **_SUBPROCESS_KWARGS,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=3)
            version = stdout.decode("utf-8", errors="replace").strip()
            await proc.wait()
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=True, ready=True,
                                   version=version, path=opencode_path)
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.OPENCODE, installed=True, ready=False,
                                   path=opencode_path, error=str(e))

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
            proc = await asyncio.create_subprocess_shell(
                f'"{conda_path}" run -n jiuwenclaw jiuwenswarm-start --help',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **_SUBPROCESS_KWARGS,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
            returncode = await proc.wait()

            if returncode != 0:
                err = stderr.decode("utf-8", errors="replace").strip()
                return AgentStatusInfo(
                    CodingAgentType.JIUWENSWARM, installed=False, ready=False,
                    error=err or "jiuwenswarm-start not available in conda env jiuwenclaw",
                )

            # Step 2: try to grab the version via pip show
            version: Optional[str] = None
            try:
                proc2 = await asyncio.create_subprocess_shell(
                    f'"{conda_path}" run -n jiuwenclaw pip show jiuwenswarm',
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    **_SUBPROCESS_KWARGS,
                )
                stdout2, _ = await asyncio.wait_for(proc2.communicate(), timeout=10)
                await proc2.wait()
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
            proc = await asyncio.create_subprocess_shell(
                f'"{deveco_path}" --version',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                **_SUBPROCESS_KWARGS,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=3)
            version = stdout.decode("utf-8", errors="replace").strip()
            await proc.wait()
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
        elif agent_type == CodingAgentType.JIUWENSWARM:
            result = await self._install_jiuwenswarm()
        elif agent_type == CodingAgentType.DEVECO_CODER:
            result = await self._install_deveco_coder()
        else:
            result = AgentStatusInfo(agent_type, installed=False, ready=False, error="Unknown agent type")
        self._cache.pop("all", None)
        return result

    async def _install_opencode(self) -> AgentStatusInfo:
        try:
            npm_path = shutil.which("npm")
            if not npm_path:
                return AgentStatusInfo(CodingAgentType.OPENCODE, installed=False, ready=False,
                                       error="npm not found")
            proc = await asyncio.create_subprocess_shell(
                f'"{npm_path}" install -g opencode',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
            output = stdout.decode("utf-8", errors="replace")
            if await self._process_exit_ok(proc):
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
            proc = await asyncio.create_subprocess_shell(
                f'"{conda_path}" run -n jiuwenclaw pip install jiuwenswarm',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=180)
            output = stdout.decode("utf-8", errors="replace")
            if await self._process_exit_ok(proc):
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
            proc = await asyncio.create_subprocess_shell(
                f'"{npm_path}" install -g @deveco/deveco-code',
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
            output = stdout.decode("utf-8", errors="replace")
            if await self._process_exit_ok(proc):
                return await self._fast_check_deveco_coder()
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False,
                                   error=f"Install failed: {output[-200:]}")
        except asyncio.TimeoutError:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False,
                                   error="Install timed out")
        except Exception as e:
            return AgentStatusInfo(CodingAgentType.DEVECO_CODER, installed=False, ready=False, error=str(e))

    async def _process_exit_ok(self, proc: asyncio.subprocess.Process) -> bool:
        returncode = await proc.wait()
        return returncode == 0
