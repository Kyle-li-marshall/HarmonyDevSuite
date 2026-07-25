"""SkillManager: unified skill discovery and loading.

Step 11: scans the Skills directory, resolves skill by name, and
provides skills to AgentAdapters for injection. No version locking,
no digest, no runtime download — those are explicitly out of scope.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import logging

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SKILLS_DIR = PROJECT_ROOT / "Skills"


class SkillManager:
    """Discovers and resolves skills from the Skills/ directory.

    Skills are plain directories with a SKILL.md file. SkillManager
    scans once at startup and provides path resolution by name.
    """

    def __init__(self, skills_dir: Path = SKILLS_DIR) -> None:
        self._skills_dir = skills_dir
        self._skills: Dict[str, Path] = {}
        self._loaded = False

    def load(self) -> None:
        """Scan the Skills directory and index all skills by name."""
        self._skills.clear()
        if not self._skills_dir.is_dir():
            logger.warning("Skills directory not found: %s", self._skills_dir)
            self._loaded = True
            return
        for entry in sorted(self._skills_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            if (entry / "SKILL.md").exists():
                self._skills[entry.name] = entry
            # Also scan one level deep for grouped skills
            for sub in sorted(entry.iterdir()) if entry.is_dir() else []:
                if sub.is_dir() and not sub.name.startswith("."):
                    if (sub / "SKILL.md").exists():
                        self._skills[sub.name] = sub
        self._loaded = True
        logger.info("SkillManager: loaded %d skills", len(self._skills))

    def resolve(self, skill_name: str) -> Optional[Path]:
        """Resolve a skill by name, returning its directory path."""
        if not self._loaded:
            self.load()
        return self._skills.get(skill_name)

    def list_all(self) -> List[str]:
        """Return all skill names."""
        if not self._loaded:
            self.load()
        return sorted(self._skills.keys())

    def is_available(self, skill_name: str) -> bool:
        if not self._loaded:
            self.load()
        return skill_name in self._skills
