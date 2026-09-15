"""plan.json 数据模型与 Planner 决策合并的契约测试。

覆盖：
- 初始计划创建与原子读写 roundtrip
- 计划校验（设备重复、未知设备、空 steps、非法结论等）
- Planner 决策解析（代码围栏、JSON 提取、非法输出）
- 决策合并（continue 重写 pending / conclude 终局）与段 id 分配
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from AutoTest.multi_device.plan import (
    FAIL,
    PASS,
    MultiDevicePlan,
    PlanValidationError,
    create_initial_plan,
    load_plan,
    merge_planner_decision,
    next_segment_id,
    parse_planner_decision,
    planner_view,
    save_plan,
)


DEVICES = ["sn-aaa", "sn-bbb"]


def make_plan() -> MultiDevicePlan:
    return create_initial_plan(
        case_name="双端通话",
        test_steps="用户A拨打用户B，B接听后通话10秒，A挂断",
        app_package="com.demo.call",
        devices=DEVICES,
    )


class TestInitialPlan:
    def test_create_initial_plan(self):
        plan = make_plan()
        assert plan.devices == DEVICES
        assert plan.pending == []
        assert plan.executed == []
        assert plan.conclusion is None
        assert plan.version == 1

    def test_rejects_empty_devices(self):
        with pytest.raises(PlanValidationError):
            create_initial_plan("c", "steps", "pkg", [])

    def test_rejects_duplicate_devices(self):
        with pytest.raises(PlanValidationError):
            create_initial_plan("c", "steps", "pkg", ["sn1", "sn1"])


class TestPlanIo:
    def test_roundtrip(self, tmp_path):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "打开通话应用拨打B"}]},
        )
        path = str(tmp_path / "plan.json")
        save_plan(plan, path)
        loaded = load_plan(path)
        assert loaded.case_name == plan.case_name
        assert [s.device for s in loaded.pending] == ["sn-aaa"]
        assert loaded.version == 2

    def test_atomic_write_no_tmp_leftover(self, tmp_path):
        path = str(tmp_path / "plan.json")
        save_plan(make_plan(), path)
        assert not os.path.exists(path + ".tmp")

    def test_load_rejects_unknown_device(self, tmp_path):
        path = str(tmp_path / "plan.json")
        raw = {
            "case_name": "c",
            "test_steps": "s",
            "app_package": "p",
            "devices": ["sn1"],
            "pending": [{"id": "seg-001", "device": "sn-other", "steps": "x"}],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        with pytest.raises(PlanValidationError):
            load_plan(path)


class TestDeviceAccounts:
    def test_roundtrip(self, tmp_path):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {
                "action": "continue",
                "device_accounts": {"sn-aaa": "陈程02", "sn-bbb": "陈程01"},
                "pending": [{"device": "sn-aaa", "steps": "打开与陈程01（用户B）的单聊"}],
            },
        )
        path = str(tmp_path / "plan.json")
        save_plan(plan, path)
        loaded = load_plan(path)
        assert loaded.device_accounts == {"sn-aaa": "陈程02", "sn-bbb": "陈程01"}

    def test_merge_establishes_and_replaces(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "张三"},
             "pending": [{"device": "sn-aaa", "steps": "x"}]},
        )
        assert plan.device_accounts == {"sn-aaa": "张三"}
        # 后续轮次整体替换（Planner 沿用时应原样输出全量映射）
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "张三", "sn-bbb": "李四"},
             "pending": [{"device": "sn-bbb", "steps": "y"}]},
        )
        assert plan.device_accounts == {"sn-aaa": "张三", "sn-bbb": "李四"}

    def test_merge_without_accounts_keeps_existing(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "张三"},
             "pending": [{"device": "sn-aaa", "steps": "x"}]},
        )
        merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "y"}]})
        assert plan.device_accounts == {"sn-aaa": "张三"}

    def test_merge_rejects_unknown_device(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(
                make_plan(),
                {"action": "continue", "device_accounts": {"ghost": "张三"},
                 "pending": [{"device": "sn-aaa", "steps": "x"}]},
            )

    def test_merge_rejects_non_dict(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(
                make_plan(),
                {"action": "continue", "device_accounts": ["sn-aaa=张三"],
                 "pending": [{"device": "sn-aaa", "steps": "x"}]},
            )

    def test_merge_filters_empty_names(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "张三", "sn-bbb": "  "},
             "pending": [{"device": "sn-aaa", "steps": "x"}]},
        )
        assert plan.device_accounts == {"sn-aaa": "张三"}

    def test_conclude_preserves_accounts(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "张三"},
             "pending": [{"device": "sn-aaa", "steps": "x"}]},
        )
        merge_planner_decision(plan, {"action": "conclude", "conclusion": {"status": PASS, "reason": "ok"}})
        assert plan.device_accounts == {"sn-aaa": "张三"}

    def test_load_rejects_unknown_device_key(self, tmp_path):
        path = str(tmp_path / "plan.json")
        raw = {
            "case_name": "c", "test_steps": "s", "app_package": "p",
            "devices": ["sn1"],
            "device_accounts": {"sn-other": "张三"},
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        with pytest.raises(PlanValidationError):
            load_plan(path)

    def test_planner_view_contains_accounts(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {"action": "continue", "device_accounts": {"sn-aaa": "陈程02"},
             "pending": [{"device": "sn-aaa", "steps": "x"}]},
        )
        view = planner_view(plan)
        assert view["device_accounts"] == {"sn-aaa": "陈程02"}

    def test_create_initial_plan_accepts_preset_accounts(self):
        plan = create_initial_plan("c", "s", "p", DEVICES, {"sn-aaa": "张三"})
        assert plan.device_accounts == {"sn-aaa": "张三"}
        with pytest.raises(PlanValidationError):
            create_initial_plan("c", "s", "p", DEVICES, {"ghost": "张三"})


class TestParseDecision:
    def test_plain_json(self):
        d = parse_planner_decision('{"action": "continue", "pending": []}')
        assert d["action"] == "continue"

    def test_markdown_fenced(self):
        raw = "```json\n{\"action\": \"conclude\", \"conclusion\": {\"status\": \"PASS\", \"reason\": \"ok\"}}\n```"
        d = parse_planner_decision(raw)
        assert d["conclusion"]["status"] == "PASS"

    def test_json_with_surrounding_text(self):
        raw = "以下是决策：\n{\"action\": \"continue\", \"pending\": [{\"device\": \"sn-aaa\", \"steps\": \"x\"}]}\n请查收"
        d = parse_planner_decision(raw)
        assert d["action"] == "continue"

    def test_no_json_raises(self):
        with pytest.raises(PlanValidationError):
            parse_planner_decision("完全没有 JSON 的输出")

    def test_broken_json_raises(self):
        with pytest.raises(PlanValidationError):
            parse_planner_decision("{\"action\": continue}")


class TestMergeDecision:
    def test_continue_assigns_incremental_ids(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {
                "action": "continue",
                "pending": [
                    {"device": "sn-aaa", "steps": "段一"},
                    {"device": "sn-bbb", "steps": "段二"},
                    {"device": "sn-aaa", "steps": "段三"},
                ],
            },
        )
        assert [s.id for s in plan.pending] == ["seg-001", "seg-002", "seg-003"]
        assert plan.version == 2

    def test_rewrite_ignores_old_pending_ids(self):
        plan = make_plan()
        merge_planner_decision(
            plan, {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "旧段"}]}
        )
        # 消费旧段后重写，新段 id 必须避开已用的 seg-001
        first = plan.pending.pop(0)
        plan.executed.append(
            __import__("AutoTest.multi_device.plan", fromlist=["ExecutedSegment"]).ExecutedSegment(
                id=first.id, device=first.device, steps=first.steps, status="succeeded"
            )
        )
        merge_planner_decision(
            plan, {"action": "continue", "pending": [{"device": "sn-bbb", "steps": "新段"}]}
        )
        assert [s.id for s in plan.pending] == ["seg-002"]

    def test_rewrite_preserves_unchanged_segment_ids(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {
                "action": "continue",
                "pending": [
                    {"device": "sn-aaa", "steps": "段一"},
                    {"device": "sn-bbb", "steps": "段二"},
                ],
            },
        )
        # 消费段一后重写：段二内容不变应保留原 id，新段分配新 id
        first = plan.pending.pop(0)
        from AutoTest.multi_device.plan import ExecutedSegment, SegmentAttempt

        plan.executed.append(
            ExecutedSegment(
                id=first.id,
                device=first.device,
                steps=first.steps,
                status="succeeded",
                attempts=[SegmentAttempt(attempt_dir="/tmp/x", result="PASS")],
            )
        )
        merge_planner_decision(
            plan,
            {
                "action": "continue",
                "pending": [
                    {"device": "sn-bbb", "steps": "段二"},          # 未变
                    {"device": "sn-aaa", "steps": "插入的修正段"},   # 新增
                ],
            },
        )
        assert [(s.id, s.steps) for s in plan.pending] == [
            ("seg-002", "段二"),
            ("seg-003", "插入的修正段"),
        ]

    def test_rewrite_duplicated_content_gets_distinct_ids(self):
        plan = make_plan()
        merge_planner_decision(
            plan,
            {
                "action": "continue",
                "pending": [
                    {"device": "sn-aaa", "steps": "重复段"},
                    {"device": "sn-aaa", "steps": "重复段"},
                ],
            },
        )
        ids = [s.id for s in plan.pending]
        assert len(set(ids)) == 2

    def test_conclude(self):
        plan = make_plan()
        merge_planner_decision(plan, {"action": "conclude", "conclusion": {"status": FAIL, "reason": "客观不可行"}})
        assert plan.conclusion is not None
        assert plan.conclusion.status == FAIL
        assert plan.pending == []
        assert plan.version == 2

    def test_rejects_bad_action(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "rollback"})

    def test_continue_rejects_empty_pending(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "continue", "pending": []})

    def test_continue_rejects_unknown_device(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "continue", "pending": [{"device": "ghost", "steps": "x"}]})

    def test_continue_rejects_empty_steps(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "  "}]})

    def test_continue_rejects_too_many_segments(self):
        decision = {
            "action": "continue",
            "pending": [{"device": "sn-aaa", "steps": "x"}] * 21,
        }
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), decision)

    def test_conclude_requires_reason(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "conclude", "conclusion": {"status": PASS}})

    def test_conclude_rejects_bad_status(self):
        with pytest.raises(PlanValidationError):
            merge_planner_decision(make_plan(), {"action": "conclude", "conclusion": {"status": "OK", "reason": "r"}})

    def test_failed_merge_keeps_plan_unchanged(self):
        plan = make_plan()
        merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "原段"}]})
        with pytest.raises(PlanValidationError):
            merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "ghost", "steps": "x"}]})
        # 校验失败时计划未被部分修改
        assert [s.steps for s in plan.pending] == ["原段"]
        assert plan.version == 2


class TestHelpers:
    def test_next_segment_id_monotonic(self):
        plan = make_plan()
        assert next_segment_id(plan) == "seg-001"
        merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "x"}]})
        assert next_segment_id(plan) == "seg-002"

    def test_planner_view_contains_essentials(self):
        plan = make_plan()
        merge_planner_decision(plan, {"action": "continue", "pending": [{"device": "sn-aaa", "steps": "x"}]})
        view = planner_view(plan)
        assert view["devices"] == DEVICES
        assert view["test_steps"] == plan.test_steps
        assert view["pending"][0]["device"] == "sn-aaa"
        assert view["executed"] == []
