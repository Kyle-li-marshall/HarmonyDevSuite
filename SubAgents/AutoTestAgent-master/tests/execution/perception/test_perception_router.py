"""perception.perception_router 感知路由判定测试。"""

from AutoTest.execution.perception.dom_observation import DomObservation
from AutoTest.execution.perception.perception_router import (
    has_task_concluded,
    is_self_declared_fail,
    should_use_dom,
)


def make_obs(available, node_count):
    return DomObservation(available=available, node_count=node_count, text="", raw=None)


def test_should_use_dom_threshold():
    assert should_use_dom(make_obs(True, 3), 3) is True
    assert should_use_dom(make_obs(True, 2), 3) is False
    assert should_use_dom(make_obs(False, 10), 3) is False


def test_should_use_dom_custom_min():
    assert should_use_dom(make_obs(True, 5), 6) is False
    assert should_use_dom(make_obs(True, 5), 4) is True


def test_is_self_declared_fail_text():
    assert is_self_declared_fail("cannot-locate") is True
    assert is_self_declared_fail("无法定位") is True
    assert is_self_declared_fail("点击按钮") is False


def test_is_self_declared_fail_dict():
    assert is_self_declared_fail({"_metadata": "cannot_locate"}) is True
    assert is_self_declared_fail({"_metadata": "do", "action": "Tap"}) is False
    assert is_self_declared_fail(None) is False


def test_has_task_concluded_text():
    assert has_task_concluded("任务结果: 通过") is True
    assert has_task_concluded("任务结果: 不通过，操作失败") is True
    assert has_task_concluded("无法决策：找不到目标控件") is False
    assert has_task_concluded("点击按钮成功") is False
    assert has_task_concluded(None) is False


def test_has_task_concluded_dict():
    assert has_task_concluded({"_metadata": "finish"}) is True
    assert has_task_concluded({"_metadata": "do", "action": "Tap"}) is False
