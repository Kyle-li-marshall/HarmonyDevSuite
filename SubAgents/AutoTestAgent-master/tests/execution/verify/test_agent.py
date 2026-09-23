"""verify.agent 验证工具选择与时间线过滤测试。"""

from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

from AutoTest.common.config import AppConfig
from AutoTest.execution.verify.agent import VerifyAgent, build_verify_output


def _make_agent(video_enable=False):
    config = AppConfig(verify_video_enable=video_enable)
    report = SimpleNamespace(
        step_content=[],
        video_dir="",
        get_layout_path=lambda p: "",
        verify_start=lambda **kw: None,
        token_usage=MagicMock(),
    )
    device = SimpleNamespace()
    return VerifyAgent(report=report, config=config, device=device)


def _make_step(index, title="", black=False, screenshot_path="", post_action_check="", post_action_shot=""):
    return SimpleNamespace(
        index=index,
        title=title,
        step_type="execute_agent_start",
        is_black_screen=black,
        screenshot_path=screenshot_path,
        post_action_check=post_action_check,
        post_action_screenshot_path=post_action_shot,
    )


def _write_image(tmp_path, name: str, color: tuple[int, int, int]) -> str:
    img = Image.new("RGB", (64, 64), color=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    p = tmp_path / name
    p.write_bytes(buf.getvalue())
    return str(p)


class TestShouldSkipVerifyTimelineStep:
    def test_execute_tool_skipped(self):
        agent = _make_agent()
        step = SimpleNamespace(title="调用execute工具", index=1)
        assert agent._should_skip_verify_timeline_step(step) is True

    def test_delegate_skill_tool_skipped(self):
        agent = _make_agent()
        for title in ("调用delegate_skill工具", "结束delegate_skill工具调用"):
            step = SimpleNamespace(title=title, index=1)
            assert agent._should_skip_verify_timeline_step(step) is True

    def test_verify_tool_kept(self):
        agent = _make_agent()
        step = SimpleNamespace(title="调用verify工具", index=2)
        assert agent._should_skip_verify_timeline_step(step) is False

    def test_normal_step_kept(self):
        agent = _make_agent()
        step = SimpleNamespace(title="启动视频应用", index=3)
        assert agent._should_skip_verify_timeline_step(step) is False

    def test_empty_title_not_skipped(self):
        agent = _make_agent()
        step = SimpleNamespace(title="", index=4)
        assert agent._should_skip_verify_timeline_step(step) is False


class TestFallbackSelect:
    def test_video_keywords(self):
        agent = _make_agent(video_enable=True)
        result = agent._fallback_select("视频播放一段时间后检查")
        assert result["tool"] == "video_assert"

    def test_video_disabled_falls_to_image(self):
        agent = _make_agent(video_enable=False)
        result = agent._fallback_select("toast 弹出")
        assert result["tool"] != "video_assert"

    def test_compare_keywords(self):
        agent = _make_agent()
        result = agent._fallback_select("点击前后页面有变化吗")
        assert result["tool"] == "multi_image_assert"

    def test_cross_step_keywords(self):
        agent = _make_agent()
        result = agent._fallback_select("跨步骤验证这个场景")
        assert result["tool"] == "cross_step_image_assert"

    def test_refer_keywords(self):
        agent = _make_agent()
        result = agent._fallback_select("用参考图来核对")
        assert result["tool"] == "refer_image_assert"

    def test_default_single_image(self):
        agent = _make_agent()
        result = agent._fallback_select("页面展示正常")
        assert result["tool"] == "one_image_assert"

    def test_skip_verify_tools_in_timeline(self):
        agent = _make_agent()
        steps = [
            SimpleNamespace(index=0, title="启动视频应用"),
            SimpleNamespace(index=1, title="调用execute工具"),
            SimpleNamespace(index=2, title="页面展示正常"),
        ]
        agent.report.step_content = steps
        timeline = agent._get_verify_timeline_steps()
        assert [s.index for s in timeline] == [0, 2]


class TestIsStepBlack:
    """步骤黑屏判定：标记快查 + 像素兜底 + 缓存。"""

    def test_marked_step_returns_true(self):
        agent = _make_agent()
        assert agent._is_step_black(_make_step(1, black=True)) is True

    def test_pixel_black_image_returns_true(self, tmp_path):
        agent = _make_agent()
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        assert agent._is_step_black(_make_step(1, screenshot_path=path)) is True

    def test_pixel_white_image_returns_false(self, tmp_path):
        agent = _make_agent()
        path = _write_image(tmp_path, "white.png", (255, 255, 255))
        assert agent._is_step_black(_make_step(1, screenshot_path=path)) is False

    def test_no_screenshot_path_returns_false(self):
        agent = _make_agent()
        assert agent._is_step_black(_make_step(1)) is False

    def test_pixel_result_cached_per_path(self, tmp_path):
        agent = _make_agent()
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        step = _make_step(1, screenshot_path=path)
        agent._is_step_black(step)
        agent._is_step_black(step)
        assert agent._black_screen_cache == {path: True}


class TestDegradeForBlackScreen:
    """黑屏守卫：涉及黑屏步骤的视觉断言确定性降级为 dom_assert。"""

    def _agent_with_steps(self, steps):
        agent = _make_agent(video_enable=True)
        agent.report.step_content = steps
        return agent

    def test_one_image_current_black_degrades(self):
        agent = self._agent_with_steps([_make_step(1, black=True)])
        result = agent._degrade_for_black_screen({"tool": "one_image_assert", "current_step_index": 1})
        assert result["tool"] == "dom_assert"
        assert result["dom_step_indexes"] == [1]
        assert "黑屏" in result["reason"]

    def test_multi_image_prev_black_degrades_with_both_indexes(self):
        # 仅"之前步骤"黑屏也整体降级，DOM 路径保留前后对比语义（current 在前）
        agent = self._agent_with_steps([_make_step(1), _make_step(2, black=True)])
        result = agent._degrade_for_black_screen(
            {"tool": "multi_image_assert", "current_step_index": 1, "prev_step_index": 2}
        )
        assert result["tool"] == "dom_assert"
        assert result["dom_step_indexes"] == [1, 2]

    def test_video_end_black_degrades(self):
        agent = self._agent_with_steps([_make_step(1), _make_step(2, black=True), _make_step(3, black=True)])
        result = agent._degrade_for_black_screen(
            {"tool": "video_assert", "current_step_index": 1, "start_step_index": 0, "end_step_index": 3}
        )
        assert result["tool"] == "dom_assert"
        assert result["dom_step_indexes"] == [3]

    def test_video_only_middle_black_not_degrades(self):
        # 仅区间中间黑屏（如启动闪屏）：宽松规则，视频验证不受影响
        agent = self._agent_with_steps([_make_step(0, black=True), _make_step(1), _make_step(2)])
        select = {"tool": "video_assert", "current_step_index": 2, "start_step_index": 0, "end_step_index": 2}
        result = agent._degrade_for_black_screen(select)
        assert result == select

    def test_no_black_steps_unchanged(self):
        agent = self._agent_with_steps([_make_step(1), _make_step(2)])
        select = {"tool": "multi_image_assert", "current_step_index": 2, "prev_step_index": 1}
        result = agent._degrade_for_black_screen(select)
        assert result == select

    def test_already_dom_assert_unchanged(self):
        agent = self._agent_with_steps([_make_step(1, black=True)])
        select = {"tool": "dom_assert", "current_step_index": 1}
        result = agent._degrade_for_black_screen(select)
        assert result is select

    def test_unmarked_black_step_detected_by_pixel(self, tmp_path):
        # 标记缺失的步骤走像素兜底（覆盖 planner/tool 步骤）
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        agent = self._agent_with_steps([_make_step(1, screenshot_path=path)])
        result = agent._degrade_for_black_screen({"tool": "one_image_assert", "current_step_index": 1})
        assert result["tool"] == "dom_assert"


class TestSelectGuardIntegration:
    """守卫集成：LLM 选择与 fallback 选择的结果均经过黑屏守卫。"""

    def test_llm_select_result_degraded(self, tmp_path):
        agent = _make_agent()
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        agent.report.step_content = [_make_step(1, screenshot_path=path)]
        llm_json = '{"tool": "one_image_assert", "current_step_index": 1, "reason": "单图"}'
        with patch.object(agent, "get_respond", return_value=llm_json):
            result = agent._select_tool_and_steps("验证页面展示")
        assert result["tool"] == "dom_assert"
        assert result["dom_step_indexes"] == [1]

    def test_fallback_select_result_degraded(self, tmp_path):
        # LLM 调用失败走规则 fallback，当前步骤黑屏 → 直接选 dom_assert
        agent = _make_agent()
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        agent.report.step_content = [_make_step(1, screenshot_path=path)]
        with patch.object(agent, "get_respond", side_effect=RuntimeError("llm down")):
            result = agent._select_tool_and_steps("页面展示正常")
        assert result["tool"] == "dom_assert"

    def test_timeline_contains_black_screen_flag(self, tmp_path):
        # 时间线为选择 LLM 标注 black_screen 字段
        agent = _make_agent()
        path = _write_image(tmp_path, "black.png", (0, 0, 0))
        agent.report.step_content = [_make_step(1, screenshot_path=path), _make_step(2)]
        captured = {}

        def fake_respond(prompt):
            captured["prompt"] = prompt
            return '{"tool": "one_image_assert", "current_step_index": 2, "reason": "单图"}'

        with patch.object(agent, "get_respond", side_effect=fake_respond):
            agent._select_tool_and_steps("页面展示正常")
        assert "black_screen: true" in captured["prompt"]
        assert "black_screen: false" in captured["prompt"]


class TestBuildVerifyOutput:
    """verify 工具返回值构造：失败时附带决策层指令（阻断恢复性重验），成功时保持原字段。"""

    def test_fail_output_contains_directive(self):
        output = json.loads(build_verify_output(False, "结论：失败"))
        assert output["result"] is False
        assert output["reason"] == "结论：失败"
        assert "恢复操作" in output["directive"]
        assert "禁止重复验证同一预期结果" in output["directive"]

    def test_pass_output_has_no_directive(self):
        output = json.loads(build_verify_output(True, "结论：通过"))
        assert output == {"result": True, "reason": "结论：通过"}


class TestVerifyDomAssertBranch:
    """_verify 的 dom_assert 路由分支。"""

    def test_dom_assert_called_with_resolved_paths(self):
        agent = _make_agent()
        agent.report.step_content = [_make_step(1, black=True, screenshot_path="shot_1.png")]
        agent.report.get_layout_path = lambda p: f"layout_of_{p}"
        select = {"tool": "dom_assert", "current_step_index": 1, "dom_step_indexes": [1]}
        with (
            patch.object(agent, "_select_tool_and_steps", return_value=select),
            patch("AutoTest.execution.verify.agent.dom_assert", return_value=(True, "结论：通过")) as mock_dom,
        ):
            result, msg = agent.verify("验证标题展示")
        assert result is True
        assert msg == "结论：通过"
        mock_dom.assert_called_once_with("验证标题展示", ["layout_of_shot_1.png"], report=agent.report)

    def test_report_token_usage_uses_usage_keyword(self):
        agent = _make_agent()
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)

        agent._report_token_usage(usage)

        agent.report.token_usage.assert_called_once_with(
            usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
            source="Verify",
        )

    def test_dom_assert_without_layout_fails_honestly(self):
        agent = _make_agent()
        agent.report.step_content = [_make_step(1, black=True)]
        select = {"tool": "dom_assert", "current_step_index": 1, "dom_step_indexes": [1]}
        with (
            patch.object(agent, "_select_tool_and_steps", return_value=select),
            patch("AutoTest.execution.verify.agent.dom_assert") as mock_dom,
        ):
            result, msg = agent.verify("验证标题展示")
        assert result is False
        assert "无可用DOM布局文件" in msg
        mock_dom.assert_not_called()


class TestResolveDomPaths:
    """dom_assert 证据路径解析：动作后取证布局并入（置于主布局前，保留时间顺序）。"""

    def test_probe_layout_prepended_before_main(self):
        agent = _make_agent()
        agent.report.step_content = [_make_step(1, screenshot_path="shot_1.png", post_action_shot="post_1.png")]
        agent.report.get_layout_path = lambda p: f"layout_of_{p}"
        paths = agent._resolve_dom_paths([1])
        assert paths == ["layout_of_post_1.png", "layout_of_shot_1.png"]

    def test_step_without_probe_kept_untouched(self):
        # 无取证截图的步骤不额外查询布局，路径列表与主布局一致
        agent = _make_agent()
        agent.report.step_content = [_make_step(1, screenshot_path="shot_1.png")]
        queries = []

        def fake_get_layout(screenshot):
            queries.append(screenshot)
            return f"layout_of_{screenshot}"

        agent.report.get_layout_path = fake_get_layout
        assert agent._resolve_dom_paths([1]) == ["layout_of_shot_1.png"]
        assert queries == ["shot_1.png"]

    def test_probe_layout_missing_registration_skipped(self):
        # 取证截图未注册布局文件（落盘失败等）时仅保留主布局
        agent = _make_agent()
        agent.report.step_content = [_make_step(1, screenshot_path="shot_1.png", post_action_shot="post_1.png")]
        agent.report.get_layout_path = lambda p: "layout_of_shot_1.png" if p == "shot_1.png" else ""
        assert agent._resolve_dom_paths([1]) == ["layout_of_shot_1.png"]

    def test_dom_assert_receives_probe_layout(self):
        # 端到端：dom_assert 拿到 [取证布局, 主布局] 的完整证据序列
        agent = _make_agent()
        agent.report.step_content = [
            _make_step(1, black=True, screenshot_path="shot_1.png", post_action_shot="post_1.png")
        ]
        agent.report.get_layout_path = lambda p: f"layout_of_{p}"
        select = {"tool": "dom_assert", "current_step_index": 1, "dom_step_indexes": [1]}
        with (
            patch.object(agent, "_select_tool_and_steps", return_value=select),
            patch("AutoTest.execution.verify.agent.dom_assert", return_value=(True, "结论：通过")) as mock_dom,
        ):
            agent.verify("验证点击后出现toast")
        mock_dom.assert_called_once_with(
            "验证点击后出现toast",
            ["layout_of_post_1.png", "layout_of_shot_1.png"],
            report=agent.report,
        )


class TestTimelinePostActionCheck:
    """时间线展示动作后取证结论，供选择 LLM 参考瞬时反馈证据。"""

    def test_post_action_check_shown_in_timeline(self):
        agent = _make_agent()
        agent.report.step_content = [
            _make_step(1, title="点击下载按钮", post_action_check="动作后页面已变化（出现新元素: [Toast]'开始下载'）"),
            _make_step(2, title="等待下载完成"),
        ]
        captured = {}

        def fake_respond(prompt):
            captured["prompt"] = prompt
            return '{"tool": "dom_assert", "current_step_index": 1, "dom_step_indexes": [1], "reason": "toast"}'

        with patch.object(agent, "get_respond", side_effect=fake_respond):
            agent._select_tool_and_steps("验证点击下载后出现toast")
        assert "post_action_check: 动作后页面已变化" in captured["prompt"]
        # 无取证结论的步骤不追加该字段
        assert "post_action_check" not in captured["prompt"].split("等待下载完成")[1]
