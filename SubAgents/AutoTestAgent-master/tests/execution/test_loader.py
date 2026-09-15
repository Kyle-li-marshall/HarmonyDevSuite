"""prompt loader 测试。"""

import pytest

from AutoTest.execution.prompts.loader import load_prompt, load_prompt_by_key


class TestLoadPrompt:
    def test_load_executor_prompt(self):
        p = load_prompt("hypium_mcp_system", version="v1", category="executor")
        assert "今天的日期是" in p
        assert len(p) > 100

    def test_formatted_date_injected(self):
        p = load_prompt("hypium_mcp_system", version="v1", category="executor")
        assert "年" in p
        assert "月" in p
        assert "星期" in p
        assert "{formatted_date}" not in p

    def test_format_vars_skills_metadata(self):
        p = load_prompt("planner_instructions", category="planner", skills_metadata="test_skill: desc")
        assert "test_skill" in p
        assert "{skills_metadata}" not in p

    def test_version_selection(self):
        v1 = load_prompt("hypium_mcp_system", version="v1", category="executor")
        v2 = load_prompt("hypium_mcp_system", version="v2", category="executor")
        assert v1 != v2
        assert "两步" in v2

    def test_v3_boundary_anchored_prompt(self):
        """v3 边界锚定版：任务边界=指令原文，含越界反例与结构化汇报。"""
        v1 = load_prompt("hypium_mcp_system", version="v1", category="executor")
        v3 = load_prompt("hypium_mcp_system", version="v3", category="executor")
        assert v1 != v3
        assert "边界规则" in v3  # 越界反例警示必须存在
        assert "[SUCCESS]" in v3 and "[FAILED_STEP]" in v3
        assert "{formatted_date}" not in v3

    def test_category_selection(self):
        executor_p = load_prompt("hypium_mcp_system", category="executor")
        verifier_p = load_prompt("one_image_system", category="verify")
        planner_p = load_prompt("planner_instructions", category="planner")
        assert executor_p != verifier_p != planner_p

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            load_prompt("nonexistent", category="executor")

    def test_missing_category_raises(self):
        with pytest.raises(FileNotFoundError):
            load_prompt("hypium_mcp_system", category="nonexistent_category")

    def test_default_version_v1(self):
        explicit = load_prompt("hypium_mcp_system", version="v1", category="executor")
        default = load_prompt("hypium_mcp_system", category="executor")
        assert explicit == default

    def test_prompt_by_key_reads_config_version(self):
        """load_prompt_by_key 不传 version 时按 conftest 预置映射取 v1。"""
        by_key = load_prompt_by_key("hypium_mcp_system", category="executor")
        assert by_key == load_prompt("hypium_mcp_system", version="v1", category="executor")

    def test_dom_system_prompt_by_key_reads_config(self):
        """执行层 DOM 感知提示词同样走 config 映射。"""
        by_key = load_prompt_by_key("dom_system", category="executor")
        assert by_key == load_prompt("dom_system", version="v1", category="executor")

    def test_prompt_by_key_explicit_version_overrides_config(self):
        """显式 version 参数优先于 config 配置的默认版本。"""
        explicit_v2 = load_prompt_by_key("hypium_mcp_system", version="v2", category="executor")
        assert "两步" in explicit_v2

    def test_prompt_by_key_unconfigured_falls_back_to_key_name(self):
        """未配置的 key 回退为 (name=key, version=v1)，不抛异常。"""
        by_key = load_prompt_by_key("planner_dom_system", category="planner")
        assert by_key == load_prompt("planner_dom_system", version="v1", category="planner")

    def test_compression_prompt_with_conversation_history(self):
        p = load_prompt(
            "compression_prompt",
            category="summarizer",
            conversation_history="用户：打开设置",
        )
        assert "用户：打开设置" in p
        assert "{conversation_history}" not in p

    def test_literal_braces_preserved(self):
        """prompt 里的字面 { } 不应被 replace 破坏。"""
        base = load_prompt(
            "verify_base_system",
            category="verify",
            video_tool_section="",
            video_priority_section="",
            video_field_section="",
            allowed_tools="one_image_assert",
        )
        assert '"tool"' in base
        assert "{allowed_tools}" not in base
