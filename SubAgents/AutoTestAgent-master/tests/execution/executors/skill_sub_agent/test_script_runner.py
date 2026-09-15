"""execution.executors.skill_sub_agent.script_runner 技能脚本上下文与入口判定测试。"""

from pathlib import Path

import pytest

from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.skill_sub_agent.script_runner import (
    _build_skill_script_context,
    _json_safe,
    _python_skill_has_in_process_entrypoint,
    merge_script_args,
)


class TestBuildSkillScriptContext:
    def test_basic_context(self):
        agent_registry.set_executor_agent(None)
        ctx = _build_skill_script_context("my-skill", "run.py", "/tmp/run.py", "/tmp", '--flag "a b"')
        assert ctx.skill_name == "my-skill"
        assert ctx.script_name == "run.py"
        assert ctx.argv == ["--flag", "a b"]

    def test_argv_empty(self):
        agent_registry.set_executor_agent(None)
        ctx = _build_skill_script_context("s", "x.py", "/tmp/x.py", None, "")
        assert ctx.argv == []


class TestJsonSafe:
    def test_serializable_passthrough(self):
        assert _json_safe({"a": 1}) == {"a": 1}
        assert _json_safe("text") == "text"

    def test_non_serializable_returns_repr(self):
        class Unserializable:
            pass

        result = _json_safe(Unserializable())
        assert isinstance(result, str)
        assert "Unserializable" in result


class TestMergeScriptArgs:
    def test_none_coords_keeps_args(self):
        assert merge_script_args("3", None) == "3"

    def test_empty_coords_and_args(self):
        assert merge_script_args("", []) == ""
        assert merge_script_args("  ", None) == ""

    def test_coords_only(self):
        assert merge_script_args("", [[100, 200]]) == "100 200"

    def test_coords_before_args(self):
        # 坐标展开在前、非坐标参数在后，保证与脚本 argv 顺序一致
        assert merge_script_args("3", [[100, 200], [300, 400]]) == "100 200 300 400 3"

    def test_float_coords_rounded(self):
        # 浮点坐标取整，避免脚本 int("500.0") 解析失败
        assert merge_script_args("", [[500.4, 499.6]]) == "500 500"

    def test_malformed_coords_raises(self):
        with pytest.raises(ValueError):
            merge_script_args("", [500, 400])
        with pytest.raises(ValueError):
            merge_script_args("", [[100, 200], 3])


class TestPythonSkillHasEntrypoint:
    def test_has_run(self, tmp_path: Path):
        p = tmp_path / "run.py"
        p.write_text("def run(context):\n    return 'ok'\n", encoding="utf-8")
        assert _python_skill_has_in_process_entrypoint(str(p)) is True

    def test_has_main_async(self, tmp_path: Path):
        p = tmp_path / "main.py"
        p.write_text("async def main(context):\n    pass\n", encoding="utf-8")
        assert _python_skill_has_in_process_entrypoint(str(p)) is True

    def test_no_entrypoint(self, tmp_path: Path):
        p = tmp_path / "noop.py"
        p.write_text("x = 1\n", encoding="utf-8")
        assert _python_skill_has_in_process_entrypoint(str(p)) is False

    def test_invalid_file(self, tmp_path: Path):
        p = tmp_path / "bad.py"
        p.write_text("def (", encoding="utf-8")
        assert _python_skill_has_in_process_entrypoint(str(p)) is False
