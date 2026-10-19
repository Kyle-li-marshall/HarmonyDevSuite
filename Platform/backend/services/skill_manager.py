"""Authoritative discovery and loading for repository-owned Skills."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SKILLS_DIR = PROJECT_ROOT / ".skills"

SOURCE_METADATA_FILE = ".skill-source.json"

# Platforms that support remote skill pulling and their trusted Git domains.
REMOTE_PLATFORMS: Dict[str, Tuple[str, ...]] = {
    "matrix": ("gitcode.com",),
    "modelscope": ("modelscope.cn", "gitcode.com"),
    "github": ("github.com",),
}


class SkillCatalogError(ValueError):
    """Raised when the on-disk Skill catalog is ambiguous or unreadable."""


class SkillPullError(RuntimeError):
    """Raised when a remote skill pull fails."""


_COMPANION_AGENT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_SAFE_SKILL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def _filesystem_path(path: Path) -> str:
    """Return a path that supports deep remote Skill trees on Windows."""
    resolved = str(Path(path).resolve())
    if os.name == "nt" and not resolved.startswith("\\\\?\\"):
        if resolved.startswith("\\\\"):
            return f"\\\\?\\UNC\\{resolved[2:]}"
        return f"\\\\?\\{resolved}"
    return resolved


def _remove_tree(path: Path, *, ignore_errors: bool = False) -> None:
    """Remove a Skill tree, including read-only Git files on Windows."""
    def _make_writable_and_retry(function, item, _exc) -> None:
        try:
            os.chmod(item, os.stat(item).st_mode | stat.S_IWRITE)
            function(item)
        except OSError:
            if not ignore_errors:
                raise

    shutil.rmtree(
        _filesystem_path(path),
        ignore_errors=False,
        onexc=_make_writable_and_retry,
    )


@dataclass(frozen=True)
class LoadedCompanionAgent:
    """Immutable named-agent definition associated with one loaded Skill."""

    name: str
    instructions: str


@dataclass(frozen=True)
class LoadedSkill:
    """Immutable Skill content supplied to AgentAdapters."""

    name: str
    path: Path
    instructions: str
    companion_agent_root: Optional[Path] = None
    companion_agents: Tuple[LoadedCompanionAgent, ...] = ()
    source: str = "local"


class SkillManager:
    """Load every visible ``SKILL.md`` once and index it by directory name."""

    def __init__(self, skills_dir: Path = SKILLS_DIR) -> None:
        self._skills_dir = Path(skills_dir)
        self._skills: Dict[str, LoadedSkill] = {}
        self._loaded = False

    def load(self) -> None:
        """Atomically replace the catalog after a complete successful scan."""
        discovered: Dict[str, LoadedSkill] = {}
        if not self._skills_dir.is_dir():
            logger.warning(".skills directory not found: %s", self._skills_dir)
            self._skills = discovered
            self._loaded = True
            return

        root = self._skills_dir.resolve()
        candidates = {
            *root.glob("*/SKILL.md"),
            *root.glob("*/*/SKILL.md"),
        }
        for skill_file in sorted(candidates):
            relative = skill_file.relative_to(root)
            if any(part.startswith(".") for part in relative.parts):
                continue
            skill_dir = skill_file.parent
            name = skill_dir.name
            previous = discovered.get(name)
            if previous is not None:
                raise SkillCatalogError(
                    f"Duplicate Skill name {name!r}: "
                    f"{previous.path} and {skill_dir}"
                )
            try:
                instructions = skill_file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise SkillCatalogError(
                    f"Failed to read Skill {name!r} from {skill_file}: {exc}"
                ) from exc
            companion_root, companion_agents = self._load_companion_agents(
                root,
                skill_dir,
                name,
            )
            source = self._detect_source(skill_dir, relative)
            discovered[name] = LoadedSkill(
                name=name,
                path=skill_dir,
                instructions=instructions,
                companion_agent_root=companion_root,
                companion_agents=companion_agents,
                source=source,
            )

        self._skills = discovered
        self._loaded = True
        logger.info("SkillManager: loaded %d skills", len(self._skills))

    def resolve(self, skill_name: str) -> Optional[LoadedSkill]:
        """Resolve a loaded Skill by name or from a local path.

        When *skill_name* is not found in the pre-loaded catalog but looks
        like an absolute or ``~``-prefixed path, attempt to load a
        ``SKILL.md`` from that directory on the fly.  This allows users to
        point to ad-hoc skills outside ``.skills/`` without registering them.
        """
        if not self._loaded:
            self.load()
        skill = self._skills.get(skill_name)
        if skill is not None:
            return skill
        return self._resolve_external_path(skill_name)

    def _resolve_external_path(self, skill_name: str) -> Optional[LoadedSkill]:
        """Load a Skill from an arbitrary local path outside .skills/."""
        if not skill_name or skill_name.startswith("${"):
            return None
        path = Path(skill_name).expanduser()
        if not path.is_absolute():
            return None
        skill_file = path / "SKILL.md"
        if not skill_file.is_file():
            return None
        try:
            instructions = skill_file.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return None
        return LoadedSkill(
            name=path.name,
            path=path,
            instructions=instructions,
        )

    def require(self, skill_name: str) -> LoadedSkill:
        """Resolve a Skill or fail with a stable catalog error."""
        skill = self.resolve(skill_name)
        if skill is None:
            raise SkillCatalogError(f"Skill not found: {skill_name}")
        return skill

    def loaded_skills(self) -> Tuple[LoadedSkill, ...]:
        """Return the immutable loaded catalog in deterministic name order."""
        if not self._loaded:
            self.load()
        return tuple(self._skills[name] for name in sorted(self._skills))

    def list_all(self) -> List[str]:
        """Return all skill names."""
        if not self._loaded:
            self.load()
        return sorted(self._skills.keys())

    def is_available(self, skill_name: str) -> bool:
        if not self._loaded:
            self.load()
        if skill_name in self._skills:
            return True
        return self._resolve_external_path(skill_name) is not None

    @staticmethod
    def _detect_source(skill_dir: Path, relative: Path) -> str:
        """Determine the source of a Skill.

        Priority:
        1. ``.skill-source.json`` metadata file (authoritative)
        2. Parent directory name matching a known remote platform
        3. Default ``"local"``
        """
        metadata_path = skill_dir / SOURCE_METADATA_FILE
        if metadata_path.is_file():
            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )
                if isinstance(metadata, dict):
                    platform = metadata.get("platform", "")
                    if isinstance(platform, str) and platform.strip():
                        return platform.strip()
            except (OSError, UnicodeError, json.JSONDecodeError):
                logger.warning(
                    "Failed to read source metadata for %s",
                    skill_dir.name,
                )
        if len(relative.parts) > 1:
            top = relative.parts[0]
            if top in REMOTE_PLATFORMS:
                return top
        return "local"

    def pull_skill(
        self,
        platform: str,
        name: str,
        repository: str,
        *,
        remote_id: str = "",
        subdir: str = "",
        force: bool = False,
        on_progress: Optional[Callable[[int, str], None]] = None,
    ) -> LoadedSkill:
        """Pull a Skill from a remote platform to the local .skills/ directory.

        Clones the Git repository, copies the Skill content to
        ``.skills/<platform>/<name>/``, writes a source metadata file, and
        reloads the catalog.  When *force* is True, an existing copy is
        removed first.  This is a user-initiated install, not a runtime
        download.
        """
        def _report(pct: int, msg: str) -> None:
            if on_progress:
                on_progress(pct, msg)

        _report(5, f"开始拉取: {platform}/{name}")
        logger.info(
            "Pulling skill: platform=%s name=%s repository=%s remote_id=%s",
            platform, name, repository, remote_id or "(none)",
        )
        if platform not in REMOTE_PLATFORMS:
            logger.warning("Pull rejected: unsupported platform %s", platform)
            raise SkillPullError(
                f"Unsupported remote platform: {platform}"
            )
        if not _SAFE_SKILL_NAME.fullmatch(name):
            logger.warning("Pull rejected: invalid skill name %r", name)
            raise SkillPullError(
                f"Invalid skill name: {name!r}"
            )
        self._validate_repository_url(platform, repository)

        if not self._loaded:
            self.load()

        existing = self._skills.get(name)
        if existing is not None and existing.source == platform and not force:
            logger.info(
                "Skill %s already pulled from %s, returning existing copy",
                name, platform,
            )
            _report(100, "已安装，跳过拉取")
            return existing

        target_dir = self._skills_dir / platform / name
        if target_dir.exists():
            if not force:
                logger.warning(
                    "Pull rejected: target directory already exists: %s",
                    target_dir,
                )
                raise SkillPullError(
                    f"Skill directory already exists: {platform}/{name}"
                )
            logger.info("Force pull: removing existing %s", target_dir)
            _report(8, "正在删除旧版本...")
            _remove_tree(target_dir)

        temp_clone = Path(
            tempfile.mkdtemp(prefix="skill-pull-")
        )
        _report(10, f"正在克隆仓库: {repository}")
        logger.info("Cloning repository %s -> %s", repository, temp_clone)
        try:
            self._clone_repository(
                repository, temp_clone,
                on_progress=lambda pct, msg: _report(
                    10 + int(pct * 0.45), f"克隆中: {msg}"
                ),
            )
            logger.info("Clone completed for %s", repository)
            _report(58, "克隆完成，正在定位 SKILL.md")
            source_dir = self._find_skill_dir(temp_clone, name, subdir)
            logger.info(
                "Skill directory located: %s (relative: %s)",
                source_dir,
                source_dir.relative_to(temp_clone) if source_dir != temp_clone else "(root)",
            )
            skill_file = source_dir / "SKILL.md"
            if not skill_file.is_file():
                logger.warning(
                    "Pull failed: no SKILL.md found in %s", source_dir
                )
                raise SkillPullError(
                    "No SKILL.md found in the repository"
                )

            _report(65, "正在复制文件到本地目录")
            target_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(
                _filesystem_path(source_dir),
                _filesystem_path(target_dir),
                dirs_exist_ok=False,
            )
            logger.info("Skill files copied to %s", target_dir)

            _report(80, "正在写入来源元数据")
            metadata = {
                "platform": platform,
                "remote_id": remote_id,
                "repository": repository,
                "pulled_at": datetime.now(timezone.utc).isoformat(),
            }
            (target_dir / SOURCE_METADATA_FILE).write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            logger.info("Source metadata written to %s", target_dir / SOURCE_METADATA_FILE)

            # Remove any .git directory copied from the clone.
            git_dir = target_dir / ".git"
            if git_dir.exists():
                _remove_tree(git_dir, ignore_errors=True)

            _report(90, "正在重新加载 Skill 目录")
            self.load()
            pulled = self._skills.get(name)
            if pulled is None:
                logger.warning(
                    "Skill %s was copied but not loaded after reload",
                    name,
                )
                raise SkillPullError(
                    f"Skill {name!r} was copied but not loaded; "
                    "check SKILL.md for errors"
                )
            logger.info(
                "Skill %s successfully pulled and loaded (source=%s, path=%s)",
                name, pulled.source, pulled.path,
            )
            _report(100, f"拉取完成: {name}")
            return pulled
        finally:
            _remove_tree(temp_clone, ignore_errors=True)

    @staticmethod
    def _validate_repository_url(platform: str, url: str) -> None:
        """Ensure the repository URL is HTTPS and from a trusted domain."""
        parsed = urlparse(url)
        if parsed.scheme != "https":
            raise SkillPullError(
                f"Repository URL must use HTTPS: {url}"
            )
        hostname = parsed.hostname or ""
        trusted = REMOTE_PLATFORMS[platform]
        if not any(
            hostname == domain or hostname.endswith(f".{domain}")
            for domain in trusted
        ):
            raise SkillPullError(
                f"Repository domain {hostname!r} is not trusted for "
                f"platform {platform!r}"
            )

    @staticmethod
    def _clone_repository(
        repository: str,
        dest: Path,
        *,
        on_progress: Optional[Callable[[int, str], None]] = None,
    ) -> None:
        """Clone the repository with --depth 1 into *dest*."""
        logger.info("Running git clone --depth 1 %s -> %s", repository, dest)
        try:
            process = subprocess.Popen(
                [
                    "git", "-c", "core.longpaths=true", "clone", "--depth", "1",
                    "--progress",
                    repository, str(dest),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except FileNotFoundError as exc:
            logger.error("git executable not found")
            raise SkillPullError(
                "git executable not found; please install Git"
            ) from exc

        last_pct = 0
        assert process.stderr is not None
        try:
            for line in process.stderr:
                line = line.strip()
                if not line:
                    continue
                logger.debug("git: %s", line)
                m = re.search(r"(\d+)%", line)
                if m and on_progress:
                    git_pct = int(m.group(1))
                    if git_pct > last_pct:
                        last_pct = git_pct
                        phase = ""
                        if "Receiving" in line:
                            phase = f"接收对象 {git_pct}%"
                        elif "Resolving" in line:
                            phase = f"解析引用 {git_pct}%"
                        elif "Counting" in line:
                            phase = f"计数对象 {git_pct}%"
                        elif "Compressing" in line:
                            phase = f"压缩对象 {git_pct}%"
                        else:
                            phase = f"{git_pct}%"
                        on_progress(git_pct, phase)
            process.wait(timeout=120)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            logger.error("git clone timed out for %s", repository)
            raise SkillPullError(
                "Git clone timed out after 120 seconds"
            ) from None

        if process.returncode != 0 or not dest.is_dir() or not (dest / ".git").exists():
            logger.error(
                "git clone failed for %s: exit code %s",
                repository, process.returncode,
            )
            raise SkillPullError(
                f"Git clone failed for {repository}"
            )
        logger.info("git clone succeeded for %s", repository)

    @staticmethod
    def _find_skill_dir(
        clone_root: Path, skill_name: str, subdir: str
    ) -> Path:
        """Locate the Skill directory within a cloned repository."""
        if subdir:
            candidate = clone_root / subdir
            if candidate.is_dir():
                return candidate
        if (clone_root / "SKILL.md").is_file():
            return clone_root
        candidate = clone_root / skill_name
        if candidate.is_dir() and (candidate / "SKILL.md").is_file():
            return candidate
        for child in sorted(clone_root.iterdir()):
            if (
                child.is_dir()
                and not child.name.startswith(".")
                and (child / "SKILL.md").is_file()
            ):
                return child
        return clone_root

    @staticmethod
    def _load_companion_agents(
        skills_root: Path,
        skill_dir: Path,
        skill_name: str,
    ) -> tuple[Optional[Path], Tuple[LoadedCompanionAgent, ...]]:
        manifest_path = skill_dir / "companion-agents.json"
        if not manifest_path.is_file():
            return None, ()
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise SkillCatalogError(
                f"Failed to read companion agents for Skill {skill_name!r}: {exc}"
            ) from exc
        if not isinstance(manifest, dict) or set(manifest) != {
            "version",
            "root",
            "agents",
        }:
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion-agents.json must contain only "
                "version, root and agents"
            )
        if manifest.get("version") != 1:
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion agent manifest version must be 1"
            )
        raw_root = manifest.get("root")
        if not isinstance(raw_root, str) or not raw_root.strip():
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion agent root must be a path"
            )
        companion_root = (skill_dir / raw_root).resolve()
        try:
            companion_root.relative_to(skills_root)
        except ValueError as exc:
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion agent root escapes .skills directory"
            ) from exc
        if not companion_root.is_dir():
            logger.warning(
                "Skill %r companion agent root not found: %s "
                "(companion agents disabled for this skill)",
                skill_name, companion_root,
            )
            return None, ()
        names = manifest.get("agents")
        if (
            not isinstance(names, list)
            or not names
            or any(
                not isinstance(item, str)
                or not _COMPANION_AGENT_NAME.fullmatch(item)
                for item in names
            )
            or len(names) != len(set(names))
        ):
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion agents must be unique safe names"
            )
        agents: list[LoadedCompanionAgent] = []
        for agent_name in names:
            agent_file = (companion_root / f"{agent_name}.md").resolve()
            if agent_file.parent != companion_root or not agent_file.is_file():
                raise SkillCatalogError(
                    f"Skill {skill_name!r} companion agent not found: {agent_name}"
                )
            try:
                instructions = agent_file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise SkillCatalogError(
                    f"Failed to read companion agent {agent_name!r} for "
                    f"Skill {skill_name!r}: {exc}"
                ) from exc
            agents.append(
                LoadedCompanionAgent(
                    name=agent_name,
                    instructions=instructions,
                )
            )
        return companion_root, tuple(agents)
