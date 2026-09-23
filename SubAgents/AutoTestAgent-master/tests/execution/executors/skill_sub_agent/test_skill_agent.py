"""execution.executors.skill_sub_agent 技能子代理 system prompt 组装与配置派生测试。"""

from AutoTest.common.config import AgentConfig
from AutoTest.execution.executors.skill_sub_agent.agent import (
    build_skill_agent_config,
    build_skill_dom_system_prompt,
    build_skill_system_prompt,
)


class TestBuildSkillSystemPrompt:
    def test_contains_skill_name(self):
        result = build_skill_system_prompt("search-input", "第一步")
        assert "search-input" in result

    def test_contains_skill_content(self):
        result = build_skill_system_prompt("search-input", "点击输入框唤出键盘")
        assert "点击输入框唤出键盘" in result

    def test_contains_role_declaration(self):
        result = build_skill_system_prompt("video-play-control-operate", "步骤")
        assert "全权执行子代理" in result
        assert "技能操作流程" in result

    def test_empty_content_still_has_name(self):
        result = build_skill_system_prompt("dismiss-popups", "")
        assert "dismiss-popups" in result

    def test_contains_coordinate_system(self):
        result = build_skill_system_prompt("search-input", "步骤")
        assert "0-1000" in result

    def test_excludes_executor_single_step_semantics(self):
        """独立 prompt 不应携带 executor 单步任务语义。"""
        result = build_skill_system_prompt("search-input", "步骤")
        assert "只调用一次工具" not in result
        assert "最多只能调用一次工具" not in result
        assert "高层目标" not in result


class TestBuildSkillDomSystemPrompt:
    def test_contains_skill_name_and_content(self):
        result = build_skill_dom_system_prompt("search-input", "第一步：点击输入框")
        assert "search-input" in result
        assert "第一步：点击输入框" in result

    def test_contains_dom_mechanics(self):
        """DOM 机制性约束必须保留（DomExecutor 三态判定与像素坐标转换依赖）。"""
        result = build_skill_dom_system_prompt("search-input", "步骤")
        # 短键名说明
        assert "`b`=bounds" in result
        # 像素坐标契约：模型直接输出像素，系统统一转换（禁止 0-1000 归一化输出）
        assert "像素绝对坐标" in result
        assert "禁止" in result and "0-1000" in result
        # 无法决策标记（DomExecutor 依赖其判定回退视觉）
        assert "无法决策：" in result

    def test_excludes_executor_single_step_semantics(self):
        """技能 DOM prompt 不应携带 executor 单步任务语义。"""
        result = build_skill_dom_system_prompt("search-input", "步骤")
        assert "明确指令" not in result
        assert "高层目标" not in result
        assert "只调用一次工具" not in result


class TestBuildSkillAgentConfig:
    def test_override_applies(self):
        base = AgentConfig(max_steps=5)
        derived = build_skill_agent_config(base, 15, system_prompt="PROMPT")
        assert derived.max_steps == 15
        assert derived.system_prompt == "PROMPT"

    def test_override_keeps_other_fields(self):
        base = AgentConfig(max_steps=5, mode="mcp", dom_node_min_count=3)
        derived = build_skill_agent_config(base, 15, system_prompt="PROMPT")
        assert derived.mode == "mcp"
        assert derived.dom_node_min_count == 3

    def test_override_does_not_mutate_base(self):
        base = AgentConfig(max_steps=5)
        build_skill_agent_config(base, 15, system_prompt="PROMPT")
        assert base.max_steps == 5
        assert base.system_prompt is None

    def test_zero_falls_back_to_base_steps(self):
        base = AgentConfig(max_steps=5)
        derived = build_skill_agent_config(base, 0, system_prompt="PROMPT")
        assert derived.max_steps == 5
        assert derived.system_prompt == "PROMPT"

    def test_negative_falls_back_to_base_steps(self):
        base = AgentConfig(max_steps=5)
        derived = build_skill_agent_config(base, -1, system_prompt="PROMPT")
        assert derived.max_steps == 5
        assert derived.system_prompt == "PROMPT"

    def test_override_disables_task_restate(self):
        """技能子代理为多步全权执行语义，派生时须关闭任务锚定注入且不污染基实例。"""
        base = AgentConfig(max_steps=5)
        derived = build_skill_agent_config(base, 15, system_prompt="PROMPT")
        assert derived.restate_task_per_step is False
        assert base.restate_task_per_step is True
