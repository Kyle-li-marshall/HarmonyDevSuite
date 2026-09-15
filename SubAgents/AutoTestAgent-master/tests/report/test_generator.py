"""report.generator ReportGenerator 状态判定与事件上报测试。"""

import base64
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from AutoTest.common.types.reporter_types import EventType, Step, TimeCalculate
from AutoTest.report.generator import ReportGenerator


def _make_generator(tmp_path: Path) -> ReportGenerator:
    return ReportGenerator(task="打开设置", task_name="TC-001", output_dir=str(tmp_path))


class TestEndTaskStatus:
    def test_error_prefix_is_fail(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.end_task("Error: 任务结果: 不通过")
        assert gen.status == "FAIL"

    def test_pass_result(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.end_task("任务结果: 通过")
        assert gen.status == "PASS"

    def test_fail_result(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.end_task("任务结果: 不通过")
        assert gen.status == "FAIL"

    def test_unknown_result(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.end_task("完成了")
        assert gen.status == "UNKNOWN"

    def test_end_task_adds_event(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.end_task("任务结果: 通过")
        assert gen.events[-1].event_type == EventType.TASK_END


class TestAddTokenUsage:
    def test_accumulates_total_and_source(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.add_token_usage({"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}, source="Planner")
        gen.add_token_usage({"total_tokens": 4}, source="Executor")
        assert gen.total_tokens["total"] == 7
        assert gen.total_tokens["Planner"] == 3
        assert gen.total_tokens["Executor"] == 4

    def test_empty_usage_ignored(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.add_token_usage({}, source="X")
        assert gen.total_tokens["total"] == 0

    def test_judge_source_merged_into_verify_bucket(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.add_token_usage({"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}, source="Judge")
        assert gen.total_tokens["Judge"] == 15
        assert gen.token_summary_buckets() == {"Verify": {"input": 10, "output": 5, "total": 15}}


class TestSaveScreenshot:
    def test_saves_image_and_layout(self, tmp_path):
        gen = _make_generator(tmp_path)
        png_bytes = base64.b64encode(b"fake-image-data").decode()
        saved = gen.save_screenshot(png_bytes, layout_data='{"a": 1}', prefix="step_1")
        saved_path = Path(saved)
        assert saved_path.exists()
        assert saved_path.suffix == ".jpeg"
        assert saved_path.read_bytes() == b"fake-image-data"
        layout_files = list(gen.layout_dir.glob("step_1_*.json"))
        assert len(layout_files) == 1
        assert layout_files[0].read_text(encoding="utf-8") == '{"a": 1}'

    def test_screenshot_dir_uninitialized_raises(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.screenshot_dir = None

        with pytest.raises(RuntimeError):
            gen.save_screenshot("aGVsbG8=")

    def test_layout_path_mapped_and_queryable(self, tmp_path):
        # save_screenshot 落盘时记录截图→布局映射，get_layout_path 可反查
        gen = _make_generator(tmp_path)
        saved = gen.save_screenshot("aGVsbG8=", layout_data='{"a": 1}', prefix="step_1")
        layout_path = gen.get_layout_path(saved)
        assert layout_path != ""
        assert Path(layout_path).exists()
        assert Path(layout_path).read_text(encoding="utf-8") == '{"a": 1}'

    def test_get_layout_path_unknown_returns_empty(self, tmp_path):
        gen = _make_generator(tmp_path)
        assert gen.get_layout_path("not_saved.png") == ""


class TestEventReporting:
    def test_task_start_sets_start_time(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.task_start()
        assert gen.start_time is not None
        assert gen.events[0].event_type == EventType.TASK_START

    def test_planner_agent_start_adds_event(self, tmp_path):
        gen = _make_generator(tmp_path)
        agent = type("Agent", (), {"name": "planner"})()
        gen.planner_agent_start(agent=agent)
        assert gen.events[-1].event_type == EventType.PLANNER_START

    def test_planner_llm_start_appends_step(self, tmp_path):
        gen = _make_generator(tmp_path)
        screenshot = type("S", (), {"screenshot_path": "s.png"})()
        gen.planner_llm_start(screenshot=screenshot, turn_count=0)
        assert gen.step_content[-1].step_type == "planner"
        assert len(gen.events) == 1

    def test_execute_step_start_adds_event(self, tmp_path):
        gen = _make_generator(tmp_path)
        gen.execute_agent_step_start(step_count=1)
        assert gen.events[-1].event_type == EventType.GLM_STEP_START
        assert gen.events[-1].step_number == 1

    def test_execute_do_start_records_black_screen_flag(self, tmp_path):
        # 黑屏标记透传到 Step，供 verify 时间线感知
        gen = _make_generator(tmp_path)
        screenshot = type("S", (), {"screenshot_path": "s.png", "width": 1080, "height": 2400})()
        gen.execute_agent_do_start(
            time_calculate=type("T", (), {"start_time": datetime.now(), "duration": 0.5})(),
            thinking="",
            screenshot=screenshot,
            action={"_metadata": "do", "log": "点击按钮"},
            step_count=1,
            is_black_screen=True,
        )
        assert gen.step_content[-1].is_black_screen is True

    def test_execute_do_start_black_screen_defaults_false(self, tmp_path):
        gen = _make_generator(tmp_path)
        screenshot = type("S", (), {"screenshot_path": "s.png", "width": 1080, "height": 2400})()
        gen.execute_agent_do_start(
            time_calculate=type("T", (), {"start_time": datetime.now(), "duration": 0.5})(),
            thinking="",
            screenshot=screenshot,
            action={"_metadata": "do", "log": "点击按钮"},
            step_count=1,
        )
        assert gen.step_content[-1].is_black_screen is False

    def test_planner_llm_end_skips_when_last_step_not_planner(self, tmp_path):
        # 黑屏/DOM 模式下 planner 轮次无 planner 步骤，不得覆盖其他步骤的标题
        gen = _make_generator(tmp_path)
        gen.step_content.append(Step(index=1, step_type="execute_agent_start", title="原步骤标题"))
        response = type(
            "R",
            (),
            {"output": [], "usage": None},
        )()
        gen.planner_llm_end(
            response=response, agent=type("A", (), {"name": "planner"})(), turn_count=1, time_calculate=TimeCalculate()
        )
        assert gen.step_content[-1].title == "原步骤标题"

    def test_planner_llm_end_updates_planner_step_title(self, tmp_path):
        from openai.types.responses import ResponseFunctionToolCall

        gen = _make_generator(tmp_path)
        screenshot = type("S", (), {"screenshot_path": "s.png"})()
        gen.planner_llm_start(screenshot=screenshot, turn_count=0)
        response = type(
            "R",
            (),
            {
                "output": [
                    ResponseFunctionToolCall(
                        arguments='{"message": "点击设置"}',
                        call_id="c1",
                        name="execute",
                        type="function_call",
                        id="fc1",
                        status="completed",
                    )
                ],
                "usage": None,
            },
        )()
        gen.planner_llm_end(
            response=response, agent=type("A", (), {"name": "planner"})(), turn_count=0, time_calculate=TimeCalculate()
        )
        assert gen.step_content[-1].step_type == "planner"
        assert gen.step_content[-1].title == "调用执行Agent执行: 点击设置"

    def test_set_task_appends_initial_step(self, tmp_path):
        gen = _make_generator(tmp_path)
        assert gen.step_content[0].step_type == "task"
        assert gen.task == "打开设置"


class TestStepContent:
    def test_step_defaults(self):
        s = Step()
        assert s.index == -1
        assert s.step_type == ""
        assert s.timestamp == 0
        assert s.post_action_check == ""
        assert s.post_action_screenshot_path == ""


class TestPostActionProbes:
    """do_end 取证证据落盘：结论拼接 + 最后一份快照落盘并可反查布局。"""

    @staticmethod
    def _probe(conclusion, layout='{"a": 1}', shot=""):
        return type("P", (), {"conclusion": conclusion, "layout_data": layout, "screenshot_base64": shot})()

    @staticmethod
    def _do_end(gen, probes):
        screenshot = type("S", (), {"screenshot_path": "s.png"})()
        gen.execute_agent_do_end(
            time_calculate=type("T", (), {"start_time": datetime.now(), "end_time": datetime.now(), "duration": 0.5})(),
            result=type("R", (), {"message": "ok", "success": True})(),
            screenshot=screenshot,
            step_count=1,
            post_action_probes=probes,
        )
        return gen.step_content[-1]

    def test_conclusions_joined_and_last_snapshot_saved(self, tmp_path):
        # 多份取证：结论拼接；只落盘最后一份快照（最接近步骤末状态）
        gen = _make_generator(tmp_path)
        shot = base64.b64encode(b"probe-img").decode()
        step = self._do_end(gen, [self._probe("结论一"), self._probe("结论二", '{"toast": 1}', shot)])
        assert step.post_action_check == "结论一；结论二"
        saved = Path(step.post_action_screenshot_path)
        assert saved.exists()
        assert saved.read_bytes() == b"probe-img"
        # 布局文件经 save_screenshot 注册，verify 可 get_layout_path 反查
        layout_path = gen.get_layout_path(step.post_action_screenshot_path)
        assert Path(layout_path).read_text(encoding="utf-8") == '{"toast": 1}'

    def test_without_probes_keeps_empty_fields(self, tmp_path):
        gen = _make_generator(tmp_path)
        step = self._do_end(gen, [])
        assert step.post_action_check == ""
        assert step.post_action_screenshot_path == ""

    def test_probe_without_screenshot_keeps_conclusion_only(self, tmp_path):
        # 证据本体缺失（如设备截图字段为空）时仅记录结论
        gen = _make_generator(tmp_path)
        step = self._do_end(gen, [self._probe("结论")])
        assert step.post_action_check == "结论"
        assert step.post_action_screenshot_path == ""

    def test_screenshot_save_failure_only_warns(self, tmp_path):
        # 落盘失败仅告警：结论仍记录，不抛异常不影响步骤
        gen = _make_generator(tmp_path)
        with patch.object(gen, "save_screenshot", side_effect=RuntimeError("disk full")):
            step = self._do_end(gen, [self._probe("结论", shot="aGVsbG8=")])
        assert step.post_action_check == "结论"
        assert step.post_action_screenshot_path == ""
