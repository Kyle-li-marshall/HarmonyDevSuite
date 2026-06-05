import os
import re
from typing import Dict, List, Optional
from AutoTest.logger import logger


class SkillManager:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(SkillManager, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, skills_dir: str = None):
        if self._initialized:
            return
        
        # Determine skills directory
        if skills_dir:
            self.skills_dir = skills_dir
        else:
            # Default to sibling 'skills' directory if not provided
            self.skills_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")
             
        self.skills: Dict[str, str] = {}
        self._load_skills()
        self._initialized = True

    def _load_skills(self):
        """Load all markdown skills from the directory, parsing multiple skills per file."""
        if not os.path.exists(self.skills_dir):
            logger.warning(f"Skills directory not found: {self.skills_dir}")
            return

        for filename in os.listdir(self.skills_dir):
            if filename.endswith(".md"):
                file_path = os.path.join(self.skills_dir, filename)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        self._parse_skills_from_content(content)
                except Exception as e:
                    logger.error(f"Failed to load skill file {filename}: {e}")

        logger.info(f"Loaded {len(self.skills)} skills from {self.skills_dir}")

    def _parse_skills_from_content(self, content: str):
        """Parse multiple skills from a single markdown content string."""
        # Split content by lines starting with "# Skill:"
        # We use a regex lookahead to keep the delimiter
        skill_blocks = re.split(r'(?=^# Skill:)', content, flags=re.MULTILINE)

        for block in skill_blocks:
            if not block.strip():
                continue

            # Extract skill name
            match = re.match(r'^# Skill:\s*(.+)$', block.strip(), flags=re.MULTILINE)
            if match:
                skill_name = match.group(1).strip()
                self.skills[skill_name] = block.strip()

    def get_skill_content(self, skill_name: str) -> Optional[str]:
        """Get the full content of a skill."""
        return self.skills.get(skill_name)

    def get_skills_metadata(self) -> str:
        """Return metadata (name and brief description) of all available skills."""
        metadata = []
        for name, content in self.skills.items():
            desc = "No description"

            # Try to extract description from "## Description" section
            desc_match = re.search(r'## Description\s*\n(.*?)(?=\n##|\n$)', content, re.DOTALL)
            if desc_match:
                desc = desc_match.group(1).strip().replace('\n', ' ')[:100] + "..."

            metadata.append(f"- {name}: {desc}")

        if not metadata:
            return "No skills available."
        return "\n".join(metadata)


if __name__ == '__main__':
    skill_manager = SkillManager()
    print(skill_manager.get_skills_metadata())
    print(skill_manager.get_skill_content("取消所有关注"))
