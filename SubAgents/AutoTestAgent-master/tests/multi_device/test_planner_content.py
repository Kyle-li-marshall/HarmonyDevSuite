"""总体 Planner 请求内容构建测试（不调用模型）。

覆盖：多模态 user content 组装、截图标签与附件一致性、
技能加载、系统提示词组装。
"""

import base64
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from AutoTest.multi_device.plan import (  # noqa: E402
    ExecutedSegment,
    SegmentAttempt,
    create_initial_plan,
    merge_planner_decision,
)
from AutoTest.multi_device.planner import (  # noqa: E402
    DEFAULT_SKILL_NAME,
    build_system_prompt,
    build_user_content,
    collect_screenshot_entries,
    load_skill_content,
)


def make_executed_plan(tmp_path, screenshot_relpaths):
    plan = create_initial_plan(
        case_name="双端通话",
        test_steps="A拨打B，B接听",
        app_package="com.demo.call",
        devices=["sn-aaa", "sn-bbb"],
    )
    for idx, relpath in enumerate(screenshot_relpaths, start=1):
        shot = str(tmp_path / relpath)
        os.makedirs(os.path.dirname(shot), exist_ok=True)
        with open(shot, "wb") as f:
            f.write(b"fake-jpeg")
        plan.executed.append(
            ExecutedSegment(
                id=f"seg-{idx:03d}",
                device="sn-aaa" if idx % 2 else "sn-bbb",
                steps=f"段{idx}",
                status="succeeded",
                attempts=[
                    SegmentAttempt(attempt_dir=str(tmp_path), result="PASS", final_screenshot=shot)
                ],
            )
        )
    return plan


class TestScreenshotEntries:
    def test_collects_only_existing(self, tmp_path):
        plan = make_executed_plan(tmp_path, ["a/shot.jpeg", "b/missing.jpeg"])
        # 第二段截图文件不存在 → 不收录
        os.remove(str(tmp_path / "b" / "missing.jpeg"))
        entries = collect_screenshot_entries(plan, 8)
        assert [seg_id for seg_id, _ in entries] == ["seg-001"]

    def test_caps_at_max(self, tmp_path):
        plan = make_executed_plan(tmp_path, [f"a/shot{i}.jpeg" for i in range(5)])
        entries = collect_screenshot_entries(plan, 2)
        assert [seg_id for seg_id, _ in entries] == ["seg-004", "seg-005"]

    def test_zero_max_returns_empty(self, tmp_path):
        plan = make_executed_plan(tmp_path, ["a/shot.jpeg"])
        assert collect_screenshot_entries(plan, 0) == []


class TestUserContent:
    def test_text_and_image_parts_consistent(self, tmp_path):
        plan = make_executed_plan(tmp_path, ["a/shot1.jpeg", "b/shot2.jpeg"])
        parts = build_user_content(plan, 8)
        assert parts[0]["type"] == "text"
        assert "当前计划状态" in parts[0]["text"]
        assert "随附截图" in parts[0]["text"]
        assert "seg-001@sn-aaa" in parts[0]["text"]
        assert "seg-002@sn-bbb" in parts[0]["text"]
        assert len(parts) == 3  # 1 text + 2 images
        for part in parts[1:]:
            assert part["type"] == "image_url"
            url = part["image_url"]["url"]
            assert url.startswith("data:image/jpeg;base64,")
            base64.b64decode(url.split(",", 1)[1])  # 可解码

    def test_no_screenshot_is_text_only(self, tmp_path):
        plan = make_executed_plan(tmp_path, ["a/gone.jpeg"])
        os.remove(str(tmp_path / "a" / "gone.jpeg"))
        parts = build_user_content(plan, 8)
        assert len(parts) == 1
        assert "随附截图" not in parts[0]["text"]

    def test_includes_pending_and_devices(self, tmp_path):
        plan = create_initial_plan("c", "A拨打B", "pkg", ["sn-aaa", "sn-bbb"])
        merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "sn-bbb", "steps": "接听"}]})
        text = build_user_content(plan, 8)[0]["text"]
        assert "sn-aaa" in text and "sn-bbb" in text
        assert "接听" in text


class TestSkillLoading:
    def test_loads_case_split_skill(self):
        content = load_skill_content(DEFAULT_SKILL_NAME)
        assert "拆分原则" in content
        assert "输出契约" in content

    def test_skill_requires_prep_flow_separation(self):
        """契约：前置数据准备必须与业务流转分离拆段（MD-01 超时教训）。"""
        content = load_skill_content(DEFAULT_SKILL_NAME)
        assert "前置数据准备与业务流转分离" in content
        assert "按实体进一步拆分" in content
        assert "单段过重耗尽预算" in content

    def test_skill_requires_future_time_for_scheduled_entities(self):
        """契约：新建预约会议等时间字段必须设为至少 1 小时后的未来时刻。"""
        content = load_skill_content(DEFAULT_SKILL_NAME)
        assert "时间字段必须设未来值" in content
        assert "至少 1 小时以后" in content
        assert "不能早于当前时间" in content

    def test_skill_requires_role_account_mapping(self):
        """契约：角色必须映射到真实账号名；缺失时走读账号探针（搜索空转教训）。"""
        content = load_skill_content(DEFAULT_SKILL_NAME)
        assert "device_accounts" in content
        assert "段步骤必须用真实账号名" in content
        assert "禁止只写抽象角色名" in content
        # 探针机制：自动映射而非直接失败
        assert "读账号探针" in content
        assert "为**每台设备各输出一个探针段**" in content or "每台设备各输出一个探针段" in content
        assert "不得编造" in content
        assert "搜索类操作的失败出口" in content

    def test_missing_skill_raises(self):
        with pytest.raises(Exception):
            load_skill_content("no-such-skill")

    def test_system_prompt_contains_skill_and_devices(self):
        plan = create_initial_plan("c", "A拨打B", "pkg", ["sn-aaa", "sn-bbb"])
        prompt = build_system_prompt("拆分原则与输出契约", plan)
        assert "多设备测试用例执行的总体 Planner" in prompt
        assert "sn-aaa, sn-bbb" in prompt
        assert "拆分原则与输出契约" in prompt

    def test_system_prompt_notes_existing_accounts(self):
        plan = create_initial_plan("c", "A拨打B", "pkg", ["sn-aaa", "sn-bbb"], {"sn-aaa": "陈程02"})
        prompt = build_system_prompt("skill", plan)
        assert "已建立的设备账号映射" in prompt
        assert "sn-aaa → 陈程02" in prompt

    def test_system_prompt_notes_missing_accounts(self):
        plan = create_initial_plan("c", "A拨打B", "pkg", ["sn-aaa"])
        prompt = build_system_prompt("skill", plan)
        assert "尚未建立设备账号映射" in prompt
