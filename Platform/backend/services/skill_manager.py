"""Authoritative discovery and loading for repository-owned Skills."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SKILLS_DIR = PROJECT_ROOT / "Skills"


class SkillCatalogError(ValueError):
    """Raised when the on-disk Skill catalog is ambiguous or unreadable."""


@dataclass(frozen=True)
class LoadedSkill:
    """Immutable Skill content supplied to AgentAdapters."""

    name: str
    path: Path
    instructions: str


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
            discovered[name] = LoadedSkill(
                name=name,
                path=skill_dir,
                instructions=instructions,
            )

        self._skills = discovered
        self._loaded = True
        logger.info("SkillManager: loaded %d skills", len(self._skills))

    def resolve(self, skill_name: str) -> Optional[LoadedSkill]:
        """Resolve a loaded Skill by its exact directory name."""
        if not self._loaded:
            self.load()
        return self._skills.get(skill_name)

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
        return skill_name in self._skills
