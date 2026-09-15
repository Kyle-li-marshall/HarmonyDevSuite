"""execution.skill.skill_tools SkillSubAgent 专属技能工具测试。"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from AutoTest.execution.executors.skill_sub_agent import skill_tools


@pytest.fixture(autouse=True)
def clean_skills():
    """每个用例使用独立 skills 状态，避免单例跨用例污染。"""
    saved = skill_tools.skill_manager.skills
    skill_tools.skill_manager.skills = {}
    yield
    skill_tools.skill_manager.skills = saved


def _register_skill(
    tmp_path: Path,
    name: str,
    scripts: list[str] | None = None,
    references: dict[str, str] | None = None,
) -> None:
    """向单例 SkillManager 注册一个技能，脚本/参考文档写入临时目录。"""
    scripts_dir = None
    if scripts is not None:
        scripts_dir = tmp_path / name / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        for script in scripts:
            (scripts_dir / script).write_text("# script", encoding="utf-8")

    references_dir = None
    if references is not None:
        references_dir = tmp_path / name / "references"
        references_dir.mkdir(parents=True, exist_ok=True)
        for filename, content in references.items():
            (references_dir / filename).write_text(content, encoding="utf-8")

    skill_tools.skill_manager.skills[name] = {
        "metadata": {"name": name, "description": "测试技能"},
        "content": "body",
        "file_path": str(tmp_path / name),
        "scripts_dir": str(scripts_dir) if scripts_dir else None,
        "references_dir": str(references_dir) if references_dir else None,
        "assets_dir": None,
    }


class TestListSkillScripts:
    def test_with_scripts(self, tmp_path: Path):
        _register_skill(tmp_path, "skill-a", scripts=["b.py", "a.py"])
        data = json.loads(skill_tools.list_skill_scripts("skill-a"))
        assert data["success"] is True
        assert data["action"] == "list_skill_scripts"
        assert "a.py" in data["message"]
        assert "b.py" in data["message"]
        assert "run_skill_script" in data["message"]

    def test_skill_exists_without_scripts(self, tmp_path: Path):
        _register_skill(tmp_path, "skill-a")
        data = json.loads(skill_tools.list_skill_scripts("skill-a"))
        assert data["success"] is False
        assert "没有可用的脚本文件" in data["error"]

    def test_unknown_skill(self):
        data = json.loads(skill_tools.list_skill_scripts("missing"))
        assert data["success"] is False
        assert "未找到技能 'missing'" in data["error"]


class TestReadSkillReference:
    def test_found(self, tmp_path: Path):
        _register_skill(tmp_path, "skill-a", references={"guide.md": "## 指南\n内容"})
        data = json.loads(skill_tools.read_skill_reference("skill-a", "guide.md"))
        assert data["success"] is True
        assert data["action"] == "read_skill_reference"
        assert "内容" in data["message"]
        assert "guide.md" in data["message"]

    def test_missing_file_skill_exists(self, tmp_path: Path):
        _register_skill(tmp_path, "skill-a", references={"guide.md": "内容"})
        data = json.loads(skill_tools.read_skill_reference("skill-a", "other.md"))
        assert data["success"] is False
        assert "未在技能" in data["error"]
        assert "可用文档: guide.md" in data["error"]

    def test_unknown_skill(self):
        data = json.loads(skill_tools.read_skill_reference("missing", "guide.md"))
        assert data["success"] is False
        assert "未找到技能 'missing'" in data["error"]


class TestGetSkillTools:
    def test_returns_six_tools(self):
        tools = skill_tools.get_skill_tools()
        names = [tool["name"] for tool in tools]
        assert names == [
            "list_skill_scripts",
            "read_skill_reference",
            "run_skill_script",
            "go_back",
            "generate_random_gradient_image_to_device",
            "generate_random_gradient_video_to_device",
        ]

    def test_go_back_schema(self):
        tools = {tool["name"]: tool for tool in skill_tools.get_skill_tools()}
        go_back = tools["go_back"]
        assert go_back["params_schema"]["required"] == []
        assert callable(go_back["func"])

    def test_generate_tools_schema(self):
        tools = {tool["name"]: tool for tool in skill_tools.get_skill_tools()}
        for name in ("generate_random_gradient_image_to_device", "generate_random_gradient_video_to_device"):
            entry = tools[name]
            assert entry["params_schema"]["required"] == []
            assert callable(entry["func"])


class TestBorrowedToolOutputs:
    """借入工具的产出格式与底层实现测试（媒体生成已不在 Planner 注册）。"""

    def test_go_back_output(self):
        with patch("AutoTest.execution.tools.mcp_tools.get_driver", return_value=MagicMock()):
            output = skill_tools.go_back()
        payload = json.loads(output)
        assert payload["success"] is True
        assert payload["action"] == "go_back"

    def test_generate_image_output_unified(self):
        with (
            patch(
                "AutoTest.execution.tools.mcp_tools.custom.media_generator.get_driver",
                return_value=MagicMock(),
            ),
            patch("AutoTest.execution.tools.mcp_tools.custom.media_generator.generate_random_gradient_image"),
        ):
            output = skill_tools.generate_random_gradient_image_to_device()
        payload = json.loads(output)
        assert payload["success"] is True
        assert payload["action"] == "generate_random_gradient_image_to_device"

    def test_generate_video_output_unified(self):
        with (
            patch(
                "AutoTest.execution.tools.mcp_tools.custom.media_generator.get_driver",
                return_value=MagicMock(),
            ),
            patch("AutoTest.execution.tools.mcp_tools.custom.media_generator.generate_random_gradient_video"),
        ):
            output = skill_tools.generate_random_gradient_video_to_device()
        payload = json.loads(output)
        assert payload["success"] is True
        assert payload["action"] == "generate_random_gradient_video_to_device"
