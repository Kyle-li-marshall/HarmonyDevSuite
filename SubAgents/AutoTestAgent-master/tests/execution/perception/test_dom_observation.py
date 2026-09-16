"""perception.dom_observation 布局解析与观察构建测试。"""

import json

from AutoTest.execution.perception.dom_observation import (
    DomObservation,
    build_observation,
    count_nodes,
    parse_layout,
)

VALID = '{"attributes": {"type": "root"}, "children": [{"attributes": {"type": "Text", "text": "a"}}, {"attributes": {"type": "Stack"}, "children": [{"attributes": {"type": "Button", "text": "b"}}]}]}'


def test_parse_layout_empty():
    assert parse_layout("") is None
    assert parse_layout("not-json") is None


def test_parse_layout_valid():
    root = parse_layout(VALID)
    assert root is not None
    assert root["attributes"]["type"] == "root"


def test_count_nodes():
    root = parse_layout(VALID)
    assert count_nodes(root) == 4  # root + 2 children + 1 grandchild


def test_build_observation_unavailable():
    obs = build_observation("")
    assert isinstance(obs, DomObservation)
    assert obs.available is False
    assert obs.node_count == 0
    assert obs.text == ""


def test_build_observation_valid():
    obs = build_observation(VALID)
    assert obs.available is True
    assert obs.node_count == 4
    assert '"t":"root"' in obs.text
    assert obs.raw is not None


def test_build_observation_prune():
    def prune(node):
        return node.get("attributes", {}).get("type") != "Button"

    obs = build_observation(VALID, prune=prune)
    assert "Button" not in obs.text


def test_parse_layout_double_encoded():
    # hypium 双层编码：外层是 JSON 字符串，内层才是布局对象
    double = json.dumps(VALID)
    root = parse_layout(double)
    assert root is not None
    assert root["attributes"]["type"] == "root"


def test_build_observation_filters_attrs():
    layout = (
        '{"attributes": {"type": "Text", "text": "首页", "bounds": "[0,0][100,50]",'
        ' "backgroundColor": "#fff", "zIndex": "10"}, "children": []}'
    )
    obs = build_observation(layout)
    assert '"tx":"首页"' in obs.text
    assert '"b":"[0,0][100,50]"' in obs.text
    assert "backgroundColor" not in obs.text
    assert "zIndex" not in obs.text


def test_build_observation_compact_separators():
    obs = build_observation(VALID)
    # 紧凑分隔符：不得出现 "key": "value" 或 "k1", "k2" 这类带空格的结构
    assert '": "' not in obs.text
    assert '", "' not in obs.text


def test_build_observation_keeps_raw_full():
    layout = '{"attributes": {"type": "Text", "text": "首页", "backgroundColor": "#fff"}, "children": []}'
    obs = build_observation(layout)
    assert '"backgroundColor": "#fff"' in json.dumps(obs.raw, ensure_ascii=False)


def test_build_observation_bool_to_int():
    layout = '{"attributes": {"type": "Checkbox", "checked": true, "selected": false, "enabled": true}, "children": []}'
    obs = build_observation(layout)
    assert '"chk":1' in obs.text
    assert '"sel":0' in obs.text
    assert '"en":1' in obs.text
