"""测试模型调用时长统计：分层累加、平均、上下文管理器与重置。"""

import pytest

from AutoTest.common.model_call_stats import (
    LAYER_EXECUTOR,
    LAYER_PLANNER,
    LAYER_VERIFY,
    format_model_call_summary,
    get_model_call_stats,
    measure_model_call,
    record_model_call,
    reset_model_call_stats,
)


@pytest.fixture(autouse=True)
def _reset_stats():
    reset_model_call_stats()
    yield
    reset_model_call_stats()


def test_empty_summary():
    """无调用记录时返回占位文案。"""
    assert format_model_call_summary() == "模型调用统计：无调用记录"


def test_record_accumulates_per_layer():
    """多次上报后，汇总按 planner/executor/verify 分层统计并提供合计。"""
    record_model_call(1.0, LAYER_PLANNER)
    record_model_call(2.0, LAYER_PLANNER)
    record_model_call(3.0, LAYER_VERIFY)
    record_model_call(5.0, LAYER_EXECUTOR)

    summary = format_model_call_summary()
    assert "planner: 2 次，总时长 3.00s，平均 1.50s" in summary
    assert "verify: 1 次，总时长 3.00s，平均 3.00s" in summary
    assert "executor: 1 次，总时长 5.00s，平均 5.00s" in summary
    assert "合计: 4 次，总时长 11.00s，平均 2.75s" in summary


def test_default_layer_is_executor():
    """未指定 layer 时默认计入 executor。"""
    record_model_call(2.0)

    summary = format_model_call_summary()
    assert "executor: 1 次，总时长 2.00s，平均 2.00s" in summary


def test_negative_duration_clamped_to_zero():
    """负值按 0 处理，不污染统计。"""
    record_model_call(-5.0, LAYER_VERIFY)
    record_model_call(1.0, LAYER_VERIFY)

    summary = format_model_call_summary()
    assert "verify: 2 次，总时长 1.00s，平均 0.50s" in summary


def test_measure_context_manager_records_layer():
    """上下文管理器在退出时按指定 layer 自动累加一次耗时。"""
    with measure_model_call(LAYER_VERIFY):
        pass

    summary = format_model_call_summary()
    assert "verify: 1 次" in summary


def test_reset_clears_stats():
    """reset 之后统计归零。"""
    record_model_call(1.0, LAYER_PLANNER)
    reset_model_call_stats()

    assert format_model_call_summary() == "模型调用统计：无调用记录"


def test_get_model_call_stats_returns_snapshot():
    """get_model_call_stats 返回当前窗口快照，reset 后为空。"""
    record_model_call(2.0, LAYER_PLANNER)
    record_model_call(3.0, LAYER_VERIFY)

    snapshot = get_model_call_stats()
    assert snapshot[LAYER_PLANNER] == {"total": 2.0, "count": 1}
    assert snapshot[LAYER_VERIFY] == {"total": 3.0, "count": 1}
    assert snapshot[LAYER_EXECUTOR] == {"total": 0.0, "count": 0}

    reset_model_call_stats()
    assert get_model_call_stats()[LAYER_PLANNER] == {"total": 0.0, "count": 0}


def test_format_model_call_summary_accepts_stats():
    """传入累计 stats 可格式化聚合结果，不影响当前窗口。"""
    record_model_call(1.0, LAYER_EXECUTOR)
    aggregated = {
        LAYER_PLANNER: {"total": 4.0, "count": 2},
        LAYER_EXECUTOR: {"total": 2.0, "count": 1},
        LAYER_VERIFY: {"total": 6.0, "count": 2},
    }

    summary = format_model_call_summary(aggregated)
    assert "合计: 5 次，总时长 12.00s，平均 2.40s" in summary
    # 传入 stats 不会改变当前窗口的累加值
    assert "executor: 1 次" in format_model_call_summary()
