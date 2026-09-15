"""replanner 重规划提示与结果评判测试。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.memory.replanner import build_replan_prompt, judge_result, trigger_replan


class TestBuildReplanPrompt:
    def test_includes_original_task(self):
        prompt = build_replan_prompt("打开微信", [], {"failure_reason": "x"})
        assert "打开微信" in prompt
        assert "x" in prompt

    def test_empty_history_shown(self):
        prompt = build_replan_prompt("t", [], {"failure_reason": "r"})
        assert "无执行历史" in prompt

    def test_history_summary_execute(self):
        history = [{"tool_name": "execute", "arguments": {"message": "点击A"}, "result": "ok"}]
        prompt = build_replan_prompt("t", history, {"failure_reason": "r"})
        assert "点击A" in prompt

    def test_history_summary_verify(self):
        history = [{"tool_name": "verify", "arguments": {"description": "检查状态"}, "result": "通过"}]
        prompt = build_replan_prompt("t", history, {"failure_reason": "r"})
        assert "检查状态" in prompt

    def test_failure_step_included(self):
        prompt = build_replan_prompt("t", [], {"failure_reason": "r", "failed_step": "step5"})
        assert "step5" in prompt

    def test_suggestion_included(self):
        prompt = build_replan_prompt("t", [], {"failure_reason": "r", "suggestion": "改用滑动"})
        assert "改用滑动" in prompt


class TestJudgeResultUsage:
    async def test_reports_judge_model_usage(self):
        player = SimpleNamespace(
            _current_session=SimpleNamespace(task="打开设置", recordings=[]),
            _last_playback_results=[],
            report_generator=MagicMock(),
        )
        config = SimpleNamespace(
            decision_api_version="",
            decision_api_key="key",
            decision_base_url="http://fake",
            verify_api_version="",
            verify_api_key="",
            verify_base_url="",
            verify_model_name="verify-model",
            decision_model_name="judge-model",
        )
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="任务结果: 通过"))],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
        )
        client = MagicMock()
        client.chat.completions.create = AsyncMock(return_value=response)

        with patch("AutoTest.execution.memory.replanner.AsyncOpenAI", return_value=client):
            result = await judge_result(player, config)

        assert result["pass"] is True
        player.report_generator.token_usage.assert_called_once_with(
            usage={"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
            source="Judge",
        )


class TestTriggerReplanClickCacheBoundary:
    async def test_runner_does_not_see_stale_click_caches(self, monkeypatch):
        """重规划启动 Runner 前应清空回放 fallback 残留的点击缓存。"""
        agent_registry.clear_last_click_cache()
        agent_registry.set_last_click_caches({"action": "click", "xpath": "//old"})
        cache_snapshots = []

        class _FakeRunner:
            @staticmethod
            async def run(*args, **kwargs):
                cache_snapshots.append(agent_registry.get_last_click_caches())
                return SimpleNamespace(final_output="任务结果: 不通过")

        monkeypatch.setattr("AutoTest.execution.memory.replanner.Runner", _FakeRunner)
        player = SimpleNamespace(
            _replan_triggered=False,
            planner_agent=object(),
            config=SimpleNamespace(task_timeout=1, max_steps=1),
            _current_session=None,
            _current_recordings=[],
            _last_playback_results=None,
            _replan_input_filter_factory=None,
            _replan_hooks_factory=None,
            device=object(),
            report_generator=None,
        )

        await trigger_replan(player, {"original_task": "打开应用"})

        assert cache_snapshots == [[]]

        agent_registry.clear_last_click_cache()
