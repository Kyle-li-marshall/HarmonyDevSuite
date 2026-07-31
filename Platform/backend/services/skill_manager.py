"""Authoritative discovery and loading for repository-owned Skills."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SKILLS_DIR = PROJECT_ROOT / "Skills"


class SkillCatalogError(ValueError):
    """Raised when the on-disk Skill catalog is ambiguous or unreadable."""


_COMPANION_AGENT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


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
            logger.warning("Skills directory not found: %s", self._skills_dir)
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
            discovered[name] = LoadedSkill(
                name=name,
                path=skill_dir,
                instructions=instructions,
                companion_agent_root=companion_root,
                companion_agents=companion_agents,
            )

        self._skills = discovered
        self._loaded = True
        logger.info("SkillManager: loaded %d skills", len(self._skills))

    def resolve(self, skill_name: str) -> Optional[LoadedSkill]:
        """Resolve a loaded Skill by name or from a local path.

        When *skill_name* is not found in the pre-loaded catalog but looks
        like an absolute or ``~``-prefixed path, attempt to load a
        ``SKILL.md`` from that directory on the fly.  This allows users to
        point to ad-hoc skills outside ``Skills/`` without registering them.
        """
        if not self._loaded:
            self.load()
        skill = self._skills.get(skill_name)
        if skill is not None:
            return skill
        return self._resolve_external_path(skill_name)

    def _resolve_external_path(self, skill_name: str) -> Optional[LoadedSkill]:
        """Load a Skill from an arbitrary local path outside Skills/."""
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
                f"Skill {skill_name!r} companion agent root escapes Skills directory"
            ) from exc
        if not companion_root.is_dir():
            raise SkillCatalogError(
                f"Skill {skill_name!r} companion agent root is not a directory: "
                f"{companion_root}"
            )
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
