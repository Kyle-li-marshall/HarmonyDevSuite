"""execution.skill.skill_manager 技能加载与解析测试。"""

from pathlib import Path

import pytest

from AutoTest.execution.skill.skill_manager import SkillManager


@pytest.fixture(autouse=True)
def fresh_manager():
    """重置 SkillManager 单例状态，避免跨测试累积。"""
    SkillManager._instance = None
    yield
    SkillManager._instance = None


def _write_skill(root: Path, name: str, body: str, scripts: list[str] | None = None) -> Path:
    skill_dir = root / name
    (skill_dir).mkdir(parents=True, exist_ok=True)
    header = "---\nname: " + name + "\ndescription: 测试技能\n---\n"
    (skill_dir / "SKILL.md").write_text(header + body, encoding="utf-8")
    if scripts:
        scripts_dir = skill_dir / "scripts"
        scripts_dir.mkdir(exist_ok=True)
        for script in scripts:
            (scripts_dir / script).write_text("# script", encoding="utf-8")
    return skill_dir


class TestParseFrontmatter:
    def test_valid_frontmatter(self, tmp_path: Path):
        manager = SkillManager()
        skill_dir = _write_skill(tmp_path, "my-skill", "## 步骤\n1. 打开应用")
        data = manager._parse_skill_file(str(skill_dir / "SKILL.md"))
        assert data["metadata"]["name"] == "my-skill"
        assert "测试技能" in data["metadata"]["description"]
        assert "打开应用" in data["content"]

    def test_missing_name_rejected(self, tmp_path: Path):
        manager = SkillManager()
        f = tmp_path / "bad.md"
        f.write_text("---\ndescription: x\n---\nbody", encoding="utf-8")
        assert manager._parse_skill_file(str(f)) is None

    def test_no_frontmatter_delimiter(self, tmp_path: Path):
        manager = SkillManager()
        f = tmp_path / "plain.md"
        f.write_text("just text", encoding="utf-8")
        assert manager._parse_skill_file(str(f)) is None

    def test_nested_metadata(self, tmp_path: Path):
        manager = SkillManager()
        f = tmp_path / "nested.md"
        f.write_text("---\nname: n\nmetadata:\n  license: MIT\n---\nbody", encoding="utf-8")
        data = manager._parse_skill_file(str(f))
        assert data["metadata"]["metadata"]["license"] == "MIT"


class TestValidateSkillName:
    def test_valid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("my-skill-1") is True

    def test_uppercase_invalid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("MySkill") is False

    def test_leading_hyphen_invalid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("-lead") is False

    def test_consecutive_hyphens_invalid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("a--b") is False

    def test_too_long_invalid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("a" * 65) is False

    def test_empty_invalid(self):
        manager = SkillManager()
        assert manager._validate_skill_name("") is False


class TestLoadSkills:
    def test_loads_valid_skills(self, tmp_path: Path):
        manager = SkillManager()
        _write_skill(tmp_path, "skill-a", "body a")
        _write_skill(tmp_path, "skill-b", "body b")
        manager.load_skills(str(tmp_path))
        assert set(manager.list_skills()) == {"skill-a", "skill-b"}

    def test_missing_dir_no_crash(self, tmp_path: Path):
        manager = SkillManager()
        manager.load_skills(str(tmp_path / "nonexistent"))
        assert manager.list_skills() == []

    def test_get_skill_content(self, tmp_path: Path):
        manager = SkillManager()
        _write_skill(tmp_path, "skill-a", "## 使用场景\n播放")
        manager.load_skills(str(tmp_path))
        content = manager.get_skill_content("skill-a")
        assert "播放" in content

    def test_get_script_path(self, tmp_path: Path):
        manager = SkillManager()
        _write_skill(tmp_path, "skill-a", "body", scripts=["run.py"])
        manager.load_skills(str(tmp_path))
        script_path = manager.get_script_path("skill-a", "run.py")
        assert script_path is not None
        assert script_path.endswith("run.py")

    def test_list_scripts_returns_sorted(self, tmp_path: Path):
        manager = SkillManager()
        _write_skill(tmp_path, "skill-a", "body", scripts=["b.py", "a.py"])
        manager.load_skills(str(tmp_path))
        assert manager.list_scripts("skill-a") == ["a.py", "b.py"]

    def test_get_unknown_skill_returns_none(self, tmp_path: Path):
        manager = SkillManager()
        assert manager.get_skill("missing") is None
        assert manager.get_skill_content("missing") is None
