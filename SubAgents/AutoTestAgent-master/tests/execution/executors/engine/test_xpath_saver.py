"""executors.engine.xpath_saver 搜索框判定、log 脱敏与脚本缓存测试。"""

import pytest

from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.execution.executors.engine.xpath_saver import (
    RecordingContext,
    _desensitize_log,
    _is_search_box_scenario,
    save_click_info,
)


def _ctx(task=""):
    return RecordingContext(current_task=task)


class TestRecordingContext:
    def test_defaults(self):
        ctx = RecordingContext()
        assert ctx.current_screenshot is None
        assert ctx.current_layout_data is None
        assert ctx.current_task == ""
        assert ctx.distance_threshold == 100

    def test_engine_snapshot_fields(self):
        ctx = RecordingContext(current_task="任务", distance_threshold=100)
        assert ctx.current_task == "任务"
        assert ctx.distance_threshold == 100


class TestIsSearchBoxScenario:
    def test_search_box_keyword(self):
        assert _is_search_box_scenario(_ctx("在搜索框中输入文字")) is True

    def test_input_box_keyword(self):
        assert _is_search_box_scenario(_ctx("在输入框内操作")) is True

    def test_no_keyword(self):
        assert _is_search_box_scenario(_ctx("点击播放按钮")) is False

    def test_empty_task(self):
        assert _is_search_box_scenario(_ctx("")) is False


class TestDesensitizeLog:
    def test_search_box_desensitizes_quotes(self):
        ctx = _ctx("在搜索框输入内容")
        result = _desensitize_log(ctx, '点击"华为手机"')
        assert "华为手机" not in result
        assert "文字" in result

    def test_non_search_box_kept(self):
        ctx = _ctx("点击普通按钮")
        result = _desensitize_log(ctx, '点击"华为手机"')
        assert result == '点击"华为手机"'

    def test_empty_log(self):
        ctx = _ctx("搜索框场景")
        assert _desensitize_log(ctx, "") == ""

    def test_non_string_log(self):
        ctx = _ctx("搜索框场景")
        assert _desensitize_log(ctx, None) is None


class TestSaveSkillScriptCache:
    @pytest.fixture(autouse=True)
    def clean_click_caches(self):
        """每个用例独立 click_caches 状态，避免单例跨用例污染。"""
        agent_registry.clear_last_click_cache()
        yield
        agent_registry.clear_last_click_cache()

    def test_run_skill_script_saved_to_click_caches(self):
        ctx = _ctx()
        save_click_info(
            ctx,
            "run_skill_script",
            {"skill_name": "video", "script_name": "swipe.py", "args": "10 20 30 40", "timeout": 60},
        )

        caches = agent_registry.get_last_click_caches()
        assert len(caches) == 1
        assert caches[0] == {
            "action": "run_skill_script",
            "skill_name": "video",
            "script_name": "swipe.py",
            "args": "10 20 30 40",
            "timeout": 60,
            "log": "",
            "use_xpath": False,
        }

    def test_defaults_for_missing_fields(self):
        ctx = _ctx()
        save_click_info(ctx, "run_skill_script", {"skill_name": "video", "script_name": "swipe.py"})

        caches = agent_registry.get_last_click_caches()
        assert caches[0]["args"] == ""
        assert caches[0]["timeout"] == 300

    def test_coords_merged_into_args(self):
        # coords 展开合并进 args（坐标在前），缓存不保留 coords 键
        ctx = _ctx()
        save_click_info(
            ctx,
            "run_skill_script",
            {"skill_name": "video", "script_name": "swipe.py", "args": "3", "coords": [[100, 200]]},
        )

        caches = agent_registry.get_last_click_caches()
        assert caches[0]["args"] == "100 200 3"
        assert "coords" not in caches[0]

    def test_malformed_coords_fallback_to_args(self):
        # coords 畸形时回退为原 args 字符串，缓存不中断
        ctx = _ctx()
        save_click_info(
            ctx,
            "run_skill_script",
            {"skill_name": "video", "script_name": "swipe.py", "args": "3", "coords": [100, 200]},
        )

        caches = agent_registry.get_last_click_caches()
        assert caches[0]["args"] == "3"

    def test_unknown_tool_not_cached(self):
        ctx = _ctx()
        save_click_info(ctx, "list_skill_scripts", {"skill_name": "video"})

        assert agent_registry.get_last_click_caches() == []
