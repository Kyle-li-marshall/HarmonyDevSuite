# DOM-first 感知 + 视觉回退 实现计划

> 本计划同步自 HarmonyAgenticTesting，是历史实施存档。当前位于 HarmonyAINativeSUITE 子代理目录：依赖与工具命令以套件根 `pyproject.toml`/`uv.lock` 为准；上游测试套件尚未同步，执行测试命令前需先迁移或补充对应测试。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在纯视觉 GUI 测试之上叠加 DOM 感知：决策层与执行层均先基于 DOM（纯文本 `dom_model`）感知决策，DOM 不足或无法决策时回退到视觉（多模态模型 + 图片）。

**Architecture:** 新增执行层共享感知服务 `execution/perception/`（产出 DOM 观察文本与像素坐标解析），供 Planner（决策层）与 HypiumMCPAgent（执行层）复用。决策层通过新增 `PerceptionAwarePlannerModel` 包装模型做 DOM/视觉双路径路由；执行层在 `_execute_step` 每步先试 DOM，失败回退视觉。配置新增可选 `dom_model`。

**Tech Stack:** Python >=3.10、agents（openai-responses）、openai、lxml（已有）、ruff、pytest。

## Global Constraints

- Python >=3.10；类型注解用 PEP 585/604（`list[X]`、`X | None`），禁止 PEP 695。
- 单文件 ≤600 行；单函数 ≤40 行；可复用逻辑必须抽离函数。
- import 顺序：标准库 → 三方库 → 本地库（`AutoTest`），组间空行，组内字母序；统一绝对导入 `from AutoTest.xxx import yyy`。
- 分层依赖：perception 属 execution 层，可依赖 common，不依赖 report/driver 上层业务。
- 不硬编码密钥；当前默认配置为 `AutoTest/config/config.yaml`，该文件受 Git 跟踪且密钥字段必须保持为空。
- 不新增第三方依赖（DOM 原样 JSON 喂模型）。
- `ruff check .` 0 error、`ruff format --check .` 通过；`python -m pytest` 全绿；新增逻辑必须配套测试。
- 不提交、不 push、不建 PR（除非用户明确要求）。

---

## 文件结构

**新增：**
- `AutoTest/execution/perception/__init__.py`
- `AutoTest/execution/perception/dom_observation.py`
- `AutoTest/execution/perception/dom_resolver.py`
- `AutoTest/execution/perception/dom_parser.py`
- `AutoTest/execution/perception/perception_router.py`
- `AutoTest/execution/planner/perception_aware_model.py`
- `AutoTest/execution/prompts/templates/executor/dom_system_v1.md`
- `tests/execution/perception/test_dom_observation.py`
- `tests/execution/perception/test_dom_resolver.py`
- `tests/execution/perception/test_dom_parser.py`
- `tests/execution/perception/test_perception_router.py`
- `tests/execution/planner/test_perception_aware_model.py`
- `tests/common/test_config_dom.py`

**修改：**
- `AutoTest/common/config.py`：`AppConfig` 加 `dom_models`、`dom_node_min_count`；`ConfigManager.load_file_config` 解析 `dom_model`。
- `AutoTest/execution/planner/decision_hooks.py`：`on_llm_start` DOM 注入 + 存图注册表。
- `AutoTest/execution/planner/planner_agent.py`：组装 `PerceptionAwarePlannerModel`。
- `AutoTest/execution/executors/hypium_mcp_agent/agent.py`：`_execute_step` DOM-first。
- `AutoTest/execution/executors/base_agent.py`：`AgentConfig` 传 `dom_models`/`dom_node_min_count`（经 `common/config.py` 的 `AgentConfig`）。

---

### Task 1: 配置解析（`dom_model`）

**Files:**
- Modify: `AutoTest/common/config.py`
- Test: `tests/common/test_config_dom.py`

**Interfaces:**
- Consumes: 现有 `AppConfig`、`ConfigManager`。
- Produces: `AppConfig.dom_models: list[dict[str, Any]]`（默认空）、`AppConfig.dom_node_min_count: int = 3`；`ConfigManager` 从 `config.yaml` 的 `dom_model`（单 dict 或 list）读取，`dom_model` 下 `node_min_count` 缺省 3。

- [ ] **Step 1: 写失败测试**

```python
# tests/common/test_config_dom.py
import pytest
from AutoTest.common.config import AppConfig, ConfigManager


def test_dom_models_default_empty():
    cfg = AppConfig()
    assert cfg.dom_models == []
    assert cfg.dom_node_min_count == 3


def test_load_dom_model_single_dict(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "dom_model:\n  name: dom-qwen\n  provider: openai\n  base_url: https://x\n  api_key: k\n  node_min_count: 5\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert cfg.dom_models == [
        {"name": "dom-qwen", "provider": "openai", "base_url": "https://x", "api_key": "k", "node_min_count": 5}
    ]
    assert cfg.dom_node_min_count == 5


def test_load_dom_model_list_and_default_min_count(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "dom_model:\n  - name: a\n    provider: openai\n  - name: b\n    provider: openai\n",
        encoding="utf-8",
    )
    manager = ConfigManager()
    manager.load_file_config(str(cfg_file))
    cfg = manager.get_effective_config()
    assert len(cfg.dom_models) == 2
    assert cfg.dom_node_min_count == 3
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/common/test_config_dom.py -v`
Expected: FAIL（`AppConfig` 无 `dom_models` 属性报 AttributeError）。

- [ ] **Step 3: 实现**

在 `AutoTest/common/config.py` 的 `AppConfig` 中 `decision_models` 之后加字段：

```python
    dom_models: list[dict[str, Any]] = field(default_factory=list)
    dom_node_min_count: int = 3
```

在 `ConfigManager.load_file_config` 中 `decision_model` 解析块之后加：

```python
            # Load DOM perception model config (optional, DOM-first perception)
            dom_models_list = []
            if "dom_model" in data:
                dom_model_data = data["dom_model"]
                if isinstance(dom_model_data, list):
                    dom_models_list = dom_model_data
                else:
                    dom_models_list = [dom_model_data]
            self._config.dom_models = dom_models_list
            if self._config.dom_models:
                self._config.dom_node_min_count = self._config.dom_models[0].get("node_min_count", 3)
```

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/common/test_config_dom.py -v`
Expected: PASS。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/common/config.py tests/common/test_config_dom.py
git commit -m "feat(config): add dom_model config for DOM-first perception"
```

---

### Task 2: 感知模块 — `dom_observation.py`

**Files:**
- Create: `AutoTest/execution/perception/__init__.py`
- Create: `AutoTest/execution/perception/dom_observation.py`
- Test: `tests/execution/perception/test_dom_observation.py`

**Interfaces:**
- Consumes: `layout_data`（`Screenshot.layout_data`，JSON 字符串，根含 `attributes`/`children`）。
- Produces: `DomObservation(available, node_count, text, raw)`；`parse_layout(layout_data) -> dict | None`；`count_nodes(root) -> int`；`build_observation(layout_data, prune=None) -> DomObservation`。

- [ ] **Step 1: 写失败测试**

```python
# tests/execution/perception/test_dom_observation.py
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
    assert '"type": "root"' in obs.text
    assert obs.raw is not None


def test_build_observation_prune():
    def prune(node):
        return node.get("attributes", {}).get("type") != "Button"

    obs = build_observation(VALID, prune=prune)
    assert "Button" not in obs.text
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/execution/perception/test_dom_observation.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现**

```python
# AutoTest/execution/perception/__init__.py
"""DOM-first 感知共享服务（执行层）。"""
```

```python
# AutoTest/execution/perception/dom_observation.py
"""构建 DOM 观察：直接读取 layout_data（JSON）原样喂给模型。"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class DomObservation:
    """DOM 观察结果。"""

    available: bool
    node_count: int
    text: str
    raw: dict | None


def parse_layout(layout_data: str) -> dict | None:
    """解析 layout_data JSON 字符串；空或非法返回 None。"""
    if not layout_data or not layout_data.strip():
        return None
    try:
        root = json.loads(layout_data)
    except (json.JSONDecodeError, TypeError):
        return None
    return root if isinstance(root, dict) else None


def count_nodes(root: dict) -> int:
    """递归统计布局树节点总数（含根节点）。"""
    total = 1
    for child in root.get("children", []):
        if isinstance(child, dict):
            total += count_nodes(child)
    return total


def build_observation(layout_data: str, prune: Callable[[dict], bool] | None = None) -> DomObservation:
    """构建 DOM 观察。

    Args:
        layout_data: 屏幕布局 JSON 字符串。
        prune: 可选裁剪器，返回 True 表示保留该节点；默认 None 全量输出。

    Returns:
        DomObservation；不可用时不抛异常。
    """
    root = parse_layout(layout_data)
    if root is None:
        return DomObservation(available=False, node_count=0, text="", raw=None)

    if prune is not None:
        root = _prune_tree(root, prune)

    return DomObservation(
        available=True, node_count=count_nodes(root), text=json.dumps(root, ensure_ascii=False), raw=root
    )


def _prune_tree(node: dict, prune: Callable[[dict], bool]) -> dict:
    """递归按 prune 过滤节点。"""
    children = node.get("children", [])
    kept = []
    for child in children:
        if isinstance(child, dict):
            if prune(child):
                kept.append(_prune_tree(child, prune))
    if kept or not children:
        node["children"] = kept
        return node
    return node
```

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/execution/perception/test_dom_observation.py -v`
Expected: PASS。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/execution/perception tests/execution/perception/test_dom_observation.py
git commit -m "feat(perception): add dom observation builder"
```

---

### Task 3: 感知模块 — `perception_router.py`

**Files:**
- Create: `AutoTest/execution/perception/perception_router.py`
- Test: `tests/execution/perception/test_perception_router.py`

**Interfaces:**
- Consumes: `DomObservation`（Task 2）。
- Produces: `should_use_dom(obs, min_count) -> bool`；`is_self_declared_fail(action_or_text) -> bool`。

- [ ] **Step 1: 写失败测试**

```python
# tests/execution/perception/test_perception_router.py
from AutoTest.execution.perception.dom_observation import DomObservation
from AutoTest.execution.perception.perception_router import is_self_declared_fail, should_use_dom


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
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/execution/perception/test_perception_router.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

```python
# AutoTest/execution/perception/perception_router.py
"""DOM 感知回退判定。"""

from AutoTest.execution.perception.dom_observation import DomObservation

_CANNOT_DECIDE_MARKERS = ("cannot-locate", "cannot_locate", "无法定位", "无法决策", "无法基于")


def should_use_dom(obs: DomObservation, min_count: int) -> bool:
    """是否应使用 DOM 感知：布局可用且节点数达到阈值。"""
    return obs.available and obs.node_count >= min_count


def is_self_declared_fail(payload) -> bool:
    """判断 DOM 模型输出是否自我声明无法定位/决策。

    Args:
        payload: DOM 模型原始文本或 action dict（含 _metadata）。

    Returns:
        True 表示应回退视觉。
    """
    if payload is None:
        return False
    if isinstance(payload, str):
        lowered = payload.lower()
        return any(marker in lowered for marker in _CANNOT_DECIDE_MARKERS)
    if isinstance(payload, dict):
        metadata = str(payload.get("_metadata", "")).lower()
        return "_metadata" in payload and (metadata in ("cannot_locate", "cannot-locate") or "cannot" in metadata)
    return False
```

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/execution/perception/test_perception_router.py -v`
Expected: PASS。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/execution/perception/perception_router.py tests/execution/perception/test_perception_router.py
git commit -m "feat(perception): add dom perception router"
```

---

### Task 4: 感知模块 — `dom_resolver.py`

**Files:**
- Create: `AutoTest/execution/perception/dom_resolver.py`
- Test: `tests/execution/perception/test_dom_resolver.py`

**Interfaces:**
- Consumes: `LayoutToXPath`（`AutoTest/execution/memory/xpath_cache.py`）、`layout_data`。
- Produces: `resolve_point(layout_data, ref, width, height) -> list[int] | None`（控件引用 → 中心像素 `[x, y]`）。

**ref 契约：** `{"text": str}` 或 `{"id": str}` 或 `{"bounds": "[x1,y1][x2,y2]"}` 或 `{"element_type": str, "text": str}`。

- [ ] **Step 1: 写失败测试**

```python
# tests/execution/perception/test_dom_resolver.py
import pytest
from AutoTest.execution.perception.dom_resolver import resolve_point

LAYOUT = (
    '{"attributes": {"type": "root"}, "children": ['
    '{"attributes": {"type": "Text", "text": "登录", "bounds": "[0,0][100,50]"}},'
    '{"attributes": {"type": "Button", "text": "确认", "bounds": "[0,100][200,200]"}}'
    "]}"
)


def test_resolve_by_text():
    point = resolve_point(LAYOUT, {"text": "登录"}, 400, 800)
    assert point == [50, 25]


def test_resolve_by_bounds():
    point = resolve_point(LAYOUT, {"bounds": "[0,100][200,200]"}, 400, 800)
    assert point == [100, 150]


def test_resolve_not_found():
    assert resolve_point(LAYOUT, {"text": "不存在"}, 400, 800) is None


def test_resolve_bad_layout():
    assert resolve_point("not-json", {"text": "登录"}, 400, 800) is None
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/execution/perception/test_dom_resolver.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

```python
# AutoTest/execution/perception/dom_resolver.py
"""控件引用 → 像素坐标解析（复用 LayoutToXPath）。"""

import re
from typing import Any

from AutoTest.execution.memory.xpath_cache import LayoutElement, LayoutToXPath

_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def _element_center(element: LayoutElement) -> list[int]:
    return [element.center_x, element.center_y]


def _match_by_text(elements: list[LayoutElement], text: str) -> LayoutElement | None:
    norm = text.strip()
    matches = [e for e in elements if e.text and e.text.strip() == norm]
    if not matches:
        return None
    return max(matches, key=lambda e: e.depth)


def _match_by_id(elements: list[LayoutElement], elem_id: str) -> LayoutElement | None:
    for e in elements:
        if e.id and e.id == elem_id:
            return e
    return None


def _match_by_bounds(elements: list[LayoutElement], bounds: str) -> LayoutElement | None:
    for e in elements:
        if e.bounds and e.bounds == bounds:
            return e
    return None


def _match_by_type_text(elements: list[LayoutElement], element_type: str, text: str) -> LayoutElement | None:
    norm = text.strip() if text else ""
    matches = [
        e for e in elements if e.element_type == element_type and (not norm or (e.text and e.text.strip() == norm))
    ]
    if not matches:
        return None
    return max(matches, key=lambda e: e.depth)


def resolve_point(layout_data: str, ref: dict[str, Any], width: int, height: int) -> list[int] | None:
    """将控件引用解析为屏幕中心像素坐标。

    Args:
        layout_data: 屏幕布局 JSON 字符串。
        ref: 控件引用，含 text / id / bounds / element_type 之一。
        width: 屏幕逻辑宽度（用于归一化校验，实际返回像素）。
        height: 屏幕逻辑高度。

    Returns:
        [x, y] 中心像素；找不到或被 width/height 挡下返回 None。
    """
    if not layout_data or not ref:
        return None
    try:
        parser = LayoutToXPath(layout_data)
    except Exception:
        return None
    if not parser.elements:
        return None

    element = None
    if "bounds" in ref:
        element = _match_by_bounds(parser.elements, ref["bounds"])
    if element is None and "id" in ref:
        element = _match_by_id(parser.elements, ref["id"])
    if element is None and "text" in ref:
        element = _match_by_text(parser.elements, ref["text"])
    if element is None and "element_type" in ref:
        element = _match_by_type_text(parser.elements, ref["element_type"], ref.get("text", ""))

    if element is None:
        return None

    x, y = _element_center(element)
    if x < 0 or y < 0 or x > width or y > height:
        return None
    return [x, y]
```

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/execution/perception/test_dom_resolver.py -v`
Expected: PASS。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/execution/perception/dom_resolver.py tests/execution/perception/test_dom_resolver.py
git commit -m "feat(perception): add dom reference to coordinate resolver"
```

---

### Task 5: 感知模块 — `dom_parser.py`

**Files:**
- Create: `AutoTest/execution/perception/dom_parser.py`
- Test: `tests/execution/perception/test_dom_parser.py`

**Interfaces:**
- Consumes: `dom_model` 原始输出文本、`layout_data`、`resolve_point`（Task 4）。
- Produces: `parse_dom_output(raw_text, layout_data, width, height) -> dict | None`。
  - 成功：`{"_metadata": "do", "action": str, "tool": str, ...coords}`。
  - 无法定位：`{"_metadata": "cannot_locate", "message": str}`。
  - 无法解析：`None`（触发视觉回退）。

**DOM 输出契约（XML 标签）：**
```
<action-type>Tap|Double Tap|Long Press|Swipe|Drag|Pinch In|Pinch Out</action-type>
<action-param-json>{"element": {"text": "登录"}, "log": "点击登录"}</action-param-json>
```
或 `<cannot-locate>原因</cannot-locate>`。

- [ ] **Step 1: 写失败测试**

```python
# tests/execution/perception/test_dom_parser.py
from AutoTest.execution.perception.dom_parser import parse_dom_output

LAYOUT = (
    '{"attributes": {"type": "root"}, "children": ['
    '{"attributes": {"type": "Text", "text": "登录", "bounds": "[0,0][100,50]"}}'
    "]}"
)


def test_parse_tap():
    out = "<action-type>Tap</action-type><action-param-json>{&quot;element&quot;: {&quot;text&quot;: &quot;登录&quot;}, &quot;log&quot;: &quot;点击登录&quot;}</action-param-json>"
    result = parse_dom_output(out, LAYOUT, 400, 800)
    assert result is not None
    assert result["_metadata"] == "do"
    assert result["action"] == "Tap"
    assert result["element"] == [50, 25]
    assert result["log"] == "点击登录"


def test_parse_cannot_locate():
    result = parse_dom_output("<cannot-locate>找不到按钮</cannot-locate>", LAYOUT, 400, 800)
    assert result is not None
    assert result["_metadata"] == "cannot_locate"


def test_parse_unparseable():
    assert parse_dom_output("随便说的话", LAYOUT, 400, 800) is None
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/execution/perception/test_dom_parser.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

```python
# AutoTest/execution/perception/dom_parser.py
"""解析 dom_model 输出为 action dict（控件引用 → 像素坐标）。"""

import json
import re
from typing import Any

from AutoTest.common.logger import logger
from AutoTest.execution.perception.dom_resolver import resolve_point

_ACTION_RE = re.compile(r"<action-type>(.*?)</action-type>", re.S)
_JSON_RE = re.compile(r"<action-param-json>(.*?)</action-param-json>", re.S)
_CANNOT_RE = re.compile(r"<cannot-locate>(.*?)</cannot-locate>", re.S)

# action-name -> MCP tool 名（供执行层映射）；Tap 等与 ActionHandler 名一致
ACTIONS = {"Tap", "Double Tap", "Long Press", "Swipe", "Drag", "Pinch In", "Pinch Out"}


def _resolve_refs(refs: dict[str, Any], layout_data: str, width: int, height: int) -> dict[str, Any]:
    """解析 element / start / end 控件引用为像素坐标。任一处解析失败返回 None。"""
    resolved: dict[str, Any] = {}

    element = refs.get("element")
    if element is not None:
        point = resolve_point(layout_data, element, width, height)
        if point is None:
            return None
        resolved["element"] = point

    for key in ("start", "end"):
        value = refs.get(key)
        if value is not None:
            point = resolve_point(layout_data, value, width, height)
            if point is None:
                return None
            resolved[key] = point

    return resolved


def parse_dom_output(raw_text: str, layout_data: str, width: int, height: int) -> dict[str, Any] | None:
    """解析 DOM 模型输出。

    Returns:
        action dict；无法定位返回 cannot_locate 元数据；解析失败返回 None。
    """
    if not raw_text:
        return None

    cannot_match = _CANNOT_RE.search(raw_text)
    if cannot_match:
        return {"_metadata": "cannot_locate", "message": cannot_match.group(1).strip()}

    action_match = _ACTION_RE.search(raw_text)
    json_match = _JSON_RE.search(raw_text)
    if not action_match or not json_match:
        logger.warning("[dom_parser] Missing action-type or action-param-json")
        return None

    action_name = action_match.group(1).strip()
    if action_name not in ACTIONS:
        logger.warning(f"[dom_parser] Unknown action: {action_name}")
        return None

    try:
        params = json.loads(json_match.group(1))
    except (json.JSONDecodeError, TypeError) as e:
        logger.warning(f"[dom_parser] Invalid action-param-json: {e}")
        return None

    log = params.get("log", "")
    refs = {
        k: v
        for k, v in params.items()
        if k in {"element", "start", "end", "rect", "direction", "scale", "text", "duration", "press_time", "drag_time"}
    }
    coords = _resolve_refs(refs, layout_data, width, height)
    if coords is None:
        logger.warning("[dom_parser] Cannot resolve control reference to coordinates")
        return {"_metadata": "cannot_locate", "message": "控件引用无法解析为坐标"}

    action = {"_metadata": "do", "action": action_name}
    action.update(coords)
    if log:
        action["log"] = log
    return action
```

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/execution/perception/test_dom_parser.py -v`
Expected: PASS。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/execution/perception/dom_parser.py tests/execution/perception/test_dom_parser.py
git commit -m "feat(perception): parse dom model output into action"
```

---

### Task 6: DOM 系统提示词

**Files:**
- Create: `AutoTest/execution/prompts/templates/executor/dom_system_v1.md`

**Interfaces:**
- Produces: `dom_system_v1` 提示词，供执行层 DOM 感知调用（`load_prompt("dom_system", "v1", "executor")`）。

> 说明：提示词是文本资源，无单测；以 Task 7 集成测试为准。

- [ ] **Step 1: 创建提示词文件**

```markdown
# DOM 感知系统提示词

你是 HarmonyOS 界面自动化测试的控件定位助手。你的输入是一份屏幕布局的 DOM JSON（
字段含 element_type / text / id / key / bounds / hierarchy 等），以及当前任务上下文。

## 目标
根据 DOM 精心选出下一步要操作的控件，输出一个结构化的动作。控件必须真实存在于
给定的 DOM 中，不允许猜测坐标或编造控件。

## 输出格式
- 可定位：输出两个 XML 标签
  <action-type>Tap</action-type>
  <action-param-json>{"element": {"text": "登录"}, "log": "点击登录按钮"}</action-param-json>
  - action-type 取值：Tap / Double Tap / Long Press / Swipe / Drag / Pinch In / Pinch Out
  - element/start/end 用控件引用：优先 {"text": "..."}，其次 {"id": "..."}，必要时 {"bounds": "..."}
  - Swipe/Drag 需同时给出 start 与 end 两个引用
  - log 字段用中文描述本步操作
- 无法定位：若所有候选控件都无法从 DOM 中确定，输出
  <cannot-locate>简短原因</cannot-locate>

## 约束
- 控件引用必须能在给定 DOM JSON 中找到对应节点。
- 不要输出 DOM 中不存在的 text/id/bounds。
- 若无法确定下一步操作，宁可输出 <cannot-locate>，也不要编造控件。
```

- [ ] **Step 2: 无测试；进入 Task 7 集成后验证。**

---

### Task 7: 执行层集成（HypiumMCPAgent `_execute_step`）

**Files:**
- Modify: `AutoTest/execution/executors/hypium_mcp_agent/agent.py`
- Modify: `AutoTest/common/config.py`（`AgentConfig` 加 `dom_models`/`dom_node_min_count`）
- Test: `tests/execution/perception/test_dom_parser.py`（复用）+ 手动冒烟

**Interfaces:**
- Consumes: `build_observation`、`should_use_dom`、`parse_dom_output`、`is_self_declared_fail`、`load_prompt`；`AgentConfig.dom_models`/`dom_node_min_count`。
- Produces: `HypiumMCPAgent` 在 `_execute_step` 前段增加 DOM-first 分支；DOM 成功时设置 `self._pending_tool_calls` 走既有 `_execute_tool` 执行。

**关键设计：** DOM 路径把 `dom_parser` 产出的 action dict 转成一个与视觉路径同构的 `_pending_tool_calls` 条目（name=click/swipe/drag/...，arguments=坐标），复用既有工具调用执行块。

- [ ] **Step 1: 在 `AgentConfig` 加字段**

`AutoTest/common/config.py` 的 `AgentConfig` 末尾加：

```python
    dom_models: list[dict[str, Any]] = field(default_factory=list)
    dom_node_min_count: int = 3
```

- [ ] **Step 2: 在 `_execute_step` 增加 DOM-first 分支**

在 `_execute_step` 中 `self._current_screenshot = self.device.get_screenshot(...)` 之后、`self._context.append(...)` 之前插入 DOM-first 尝试。新增私有方法 `_try_dom_action`：

```python
def _build_dom_client(self):
    """按 dom_models[0] 或 execute 配置构造 dom 同步 client；无配置返回 None。"""
    if not self.agent_config.dom_models:
        return None
    dom_conf = self.agent_config.dom_models[0]
    base_url = dom_conf.get("base_url", self.model_config.base_url)
    api_key = dom_conf.get("api_key", self.model_config.api_key)
    return OpenAI(base_url=base_url, api_key=api_key, timeout=120, max_retries=3)


def _try_dom_action(self) -> bool:
    """尝试 DOM-first 感知。成功执行并返回 True；否则返回 False（回退视觉）。"""
    if not self._current_layout_data:
        return False
    obs = build_observation(self._current_layout_data)
    if not should_use_dom(obs, self.agent_config.dom_node_min_count):
        return False

    dom_client = self._build_dom_client()
    if dom_client is None:
        dom_client = self._dom_client
    if dom_client is None:
        return False

    screen_info = MessageBuilder.build_screen_info(self.device.get_current_app())
    messages = [
        MessageBuilder.create_system_message(DOM_SYSTEM_PROMPT),
        MessageBuilder.create_user_message(text=f"{screen_info}\n\n{obs.text}"),
    ]
    try:
        response = dom_client.chat.completions.create(
            messages=messages,
            model=getattr(self, "dom_model_name", self.model_config.model_name),
            temperature=0.1,
            max_tokens=1024,
        )
    except Exception as e:
        logger.warning(f"[HypiumMCPAgent] DOM model call failed: {e}")
        return False

    raw_text = (response.choices[0].message.content or "") if response.choices else ""
    action = parse_dom_output(
        raw_text, self._current_layout_data, self._current_screenshot.width, self._current_screenshot.height
    )
    if action is None or is_self_declared_fail(action):
        return False
    if action.get("_metadata") != "do":
        return False

    self._pending_tool_calls = [self._action_to_tool_call(action)]
    return True


def _action_to_tool_call(self, action: dict) -> dict:
    """将 dom action dict 转为 _pending_tool_calls 条目。"""
    action_name = action["action"]
    tool_map = {
        "Tap": "click",
        "Double Tap": "double_click",
        "Long Press": "long_click",
        "Swipe": "swipe",
        "Drag": "drag",
        "Pinch In": "pinch_in",
        "Pinch Out": "pinch_out",
    }
    tool = tool_map.get(action_name, "click")
    width = self._current_screenshot.width
    height = self._current_screenshot.height
    args: dict[str, Any] = {}
    if action_name in ("Tap", "Double Tap", "Long Press") and action.get("element"):
        x, y = action["element"]
        args["pos"] = [x / width, y / height]
    elif action_name in ("Swipe", "Drag") and action.get("start") and action.get("end"):
        sx, sy = action["start"]
        ex, ey = action["end"]
        args["start"] = [sx / width, sy / height]
        args["end"] = [ex / width, ey / height]
    elif action_name in ("Pinch In", "Pinch Out") and action.get("rect"):
        args["rect"] = action["rect"]
    if action.get("log"):
        args["log"] = action["log"]
    return {
        "id": f"dom_call_{self._step_count}",
        "type": "function",
        "function": {"name": tool, "arguments": json.dumps(args, ensure_ascii=False)},
    }
```

在 `__init__` 中初始化 `self._dom_client = self._build_dom_client()`，并加载 `DOM_SYSTEM_PROMPT = load_prompt("dom_system", "v1", "executor")`。

在 `_execute_step` 中，`self._current_layout_data` 赋值后追加：

```python
        dom_done = self._try_dom_action()
```

随后把 LLM 调用改为条件分支：`if dom_done: 跳过视觉 LLM 调用`，否则走 `self._call_llm_and_build_action()`。注意复用下方案例中 `_pending_tool_calls` 的既有执行块（`if self._pending_tool_calls:` 循环），保证 DOM 与视觉共用执行/报告/历史逻辑。

> 实现细节由执行者依据现有 `_execute_step` 结构对齐；核心是"DOM 成功时设置 `_pending_tool_calls` 并跳过视觉 LLM 调用，其余逻辑复用"。

- [ ] **Step 3: 依赖注入**
确认 `dom_models`/`dom_node_min_count` 从 `config` 传入 `AgentConfig`（在 `planner_agent.py` 创建 executor 处及 playback 装配处传入 `config.dom_models`、`config.dom_node_min_count`）。

- [ ] **Step 4: 运行既有测试保证不回归**
Run: `python -m pytest -q`
Expected: PASS（无回归）。

- [ ] **Step 5: Commit**
```bash
git add AutoTest/execution/executors/hypium_mcp_agent/agent.py AutoTest/common/config.py
git commit -m "feat(executor): add DOM-first perception to hypium mcp agent"
```

---

### Task 8: 决策层注入（`decision_hooks.on_llm_start`）

**Files:**
- Modify: `AutoTest/execution/planner/decision_hooks.py`

**Interfaces:**
- Consumes: `build_observation`、`should_use_dom`、`config_manager`（`dom_node_min_count`）。
- Produces: `on_llm_start` 在 DOM 可用时注入 DOM 文本（不注入图片），并把 Screenshot 存入模块级注册表供 `PerceptionAwarePlannerModel` 回退复用；DOM 不可用时保持现状（注入图片）。

- [ ] **Step 1: 实现**

在 `decision_hooks.py` 顶部加：

```python
from AutoTest.common.config import config_manager
from AutoTest.execution.perception.dom_observation import build_observation
from AutoTest.execution.perception.perception_router import should_use_dom

# 模块级注册表：on_llm_start 存图，PerceptionAwarePlannerModel 回退取图
_dom_screenshot_registry: dict = {}
```

在 `on_llm_start` 中，`screenshot` 获取后加：

```python
            # 存图供 DOM 回退视觉时复用（避免重复抓图）
            _dom_screenshot_registry[agent.name if agent else "planner"] = screenshot

            current_app = self.device.get_current_app()
            if screenshot and screenshot.layout_data:
                obs = build_observation(screenshot.layout_data)
                config = config_manager.get_effective_config()
                if should_use_dom(obs, config.dom_node_min_count):
                    # DOM 路径：注入 DOM 文本，不注入图片
                    text_content = f"** Screen Info **\n\nCurrent app: {current_app}\n\n** DOM 布局 **\n\n{obs.text}"
                    text_message = {"role": "user", "content": [{"type": "input_text", "text": text_content}]}
                    input_items.append(text_message)
                    await self.session.add_items([text_message])
                    logger.info(f"[{current_time}] [{agent.name}] Injected DOM layout into LLM input")
                    return
```

> 注意：`on_llm_start` 是 `async`，`return` 提前退出避免继续走图片注入。原图片注入逻辑保留为 `else` 分支（DOM 不可用时走）。

- [ ] **Step 2: 运行既有测试保证不回归**
Run: `python -m pytest -q`
Expected: PASS。

- [ ] **Step 3: Commit**
```bash
git add AutoTest/execution/planner/decision_hooks.py
git commit -m "feat(planner): inject DOM layout before visual in decision hooks"
```

---

### Task 9: 决策层模型路由（`PerceptionAwarePlannerModel`）

**Files:**
- Create: `AutoTest/execution/planner/perception_aware_model.py`
- Modify: `AutoTest/execution/planner/planner_agent.py`
- Test: `tests/execution/planner/test_perception_aware_model.py`

**Interfaces:**
- Consumes: `MultiProviderModel`、`PlannerSensitiveContentFallbackModel`、`agent_registry`（取图）、`is_self_declared_fail`。
- Produces: `PerceptionAwarePlannerModel(base_model, dom_model)`，实现 `get_response`/`stream_response`：含图→base_model；纯文本→dom_model；dom 无行动输出或无法决策→取图回退 base_model。

- [ ] **Step 1: 写失败测试**

```python
# tests/execution/planner/test_perception_aware_model.py
import asyncio
import pytest
from types import SimpleNamespace

from AutoTest.execution.planner.perception_aware_model import PerceptionAwarePlannerModel


class FakeModel:
    def __init__(self, name, with_image_response=None):
        self.name = name
        self.calls = []
        self.with_image_response = with_image_response

    async def get_response(self, *args, **kwargs):
        self.calls.append(args)
        return SimpleNamespace(output=[])


def test_text_uses_dom_model():
    dom = FakeModel("dom")
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)
    messages = [{"role": "user", "content": [{"type": "input_text", "text": "DOM..."}]}]
    asyncio.run(model.get_response(messages=messages))
    assert dom.calls and not base.calls


def test_image_uses_base_model():
    dom = FakeModel("dom")
    base = FakeModel("base")
    model = PerceptionAwarePlannerModel(base, dom)
    messages = [{"role": "user", "content": [{"type": "input_image", "image_url": "x"}]}]
    asyncio.run(model.get_response(messages=messages))
    assert base.calls and not dom.calls
```

- [ ] **Step 2: 运行测试验证失败**
Run: `python -m pytest tests/execution/planner/test_perception_aware_model.py -v`
Expected: FAIL。

- [ ] **Step 3: 实现**

```python
# AutoTest/execution/planner/perception_aware_model.py
"""决策层 DOM/视觉双路径路由模型。"""

from typing import Any

from agents.models.interface import Model

from AutoTest.common.logger import logger
from AutoTest.execution.perception.perception_router import is_self_declared_fail


def _has_image(input_items) -> bool:
    for item in input_items or []:
        content = item.get("content") if isinstance(item, dict) else None
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "input_image":
                    return True
    return False


def _has_actionable_tool_call(result) -> bool:
    output = getattr(result, "output", None) or []
    for item in output:
        if getattr(item, "type", None) == "function_call":
            return True
    return False


class PerceptionAwarePlannerModel(Model):
    """按输入是否含图片路由到 dom_model 或 base_model；dom 无法决策时回退视觉。"""

    def __init__(self, base_model: Any, dom_model: Any, screenshot_getter=None):
        self.base_model = base_model
        self.dom_model = dom_model
        self._screenshot_getter = screenshot_getter

    def __getattr__(self, item):
        return getattr(self.base_model, item)

    @staticmethod
    def _extract_text(input_items) -> str:
        parts = []
        for item in input_items or []:
            content = item.get("content") if isinstance(item, dict) else None
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "input_text":
                        parts.append(part.get("text", ""))
            elif isinstance(content, str):
                parts.append(content)
        return "\n".join(parts)

    async def get_response(self, *args, **kwargs):
        input_items = kwargs.get("input_items") or (args[0] if args else None)
        if _has_image(input_items):
            return await self.base_model.get_response(*args, **kwargs)

        # DOM 路径
        try:
            result = await self.dom_model.get_response(*args, **kwargs)
        except Exception as e:
            logger.warning(f"[PerceptionAwarePlannerModel] dom_model failed: {e}, fallback to visual")
            return await self._fallback_visual(*args, **kwargs)

        if _has_actionable_tool_call(result):
            return result

        text = self._extract_text(input_items)
        if is_self_declared_fail(text):
            logger.info("[PerceptionAwarePlannerModel] dom_model declared cannot-decide, fallback to visual")
            return await self._fallback_visual(*args, **kwargs)

        # 无行动输出且非自我声明：仍回退视觉兜底
        logger.info("[PerceptionAwarePlannerModel] dom_model no actionable output, fallback to visual")
        return await self._fallback_visual(*args, **kwargs)

    async def _fallback_visual(self, *args, **kwargs):
        """取回注册表图片并调用 base_model（视觉）。"""
        if self._screenshot_getter is not None:
            screenshot = self._screenshot_getter()
            if screenshot is not None and getattr(screenshot, "base64_data", None):
                new_items = []
                for item in kwargs.get("input_items") or (args[0] if args else []) or []:
                    content = item.get("content") if isinstance(item, dict) else None
                    if isinstance(content, list) and any(
                        isinstance(p, dict) and p.get("type") == "input_image" for p in content
                    ):
                        continue
                    new_items.append(item)
                image_part = {
                    "type": "input_image",
                    "image_url": f"data:image/jpeg;base64,{screenshot.base64_data}",
                }
                if new_items and isinstance(new_items[0].get("content"), list):
                    new_items[0]["content"] = new_items[0]["content"] + [image_part]
                else:
                    new_items.append({"role": "user", "content": [image_part]})
                if "input_items" in kwargs:
                    kwargs["input_items"] = new_items
                elif args:
                    args = (new_items,) + args[1:]
        return await self.base_model.get_response(*args, **kwargs)

    def stream_response(self, *args, **kwargs):
        input_items = kwargs.get("input_items") or (args[0] if args else None)
        if _has_image(input_items):
            return self.base_model.stream_response(*args, **kwargs)
        return self.dom_model.stream_response(*args, **kwargs)
```

在 `planner_agent.py` 的 `create_planner_agent` 中组装（替换 `planner_model = PlannerSensitiveContentFallbackModel(multi_model)` 的使用）：

```python
            from .perception_aware_model import PerceptionAwarePlannerModel

            dom_multi_model, _ = create_multi_model(config.dom_models or config.decision_models)
            planner_model = PerceptionAwarePlannerModel(
                base_model=PlannerSensitiveContentFallbackModel(multi_model),
                dom_model=dom_multi_model,
                screenshot_getter=lambda: _dom_registry_get(),
            )
```

> `_dom_registry_get()` 从 `decision_hooks` 的注册表读取最近一次截图；实现时暴露一个模块级 getter。

- [ ] **Step 4: 运行测试验证通过**
Run: `python -m pytest tests/execution/planner/test_perception_aware_model.py -v`
Expected: PASS。

- [ ] **Step 5: 运行全量测试**
Run: `python -m pytest -q`
Expected: PASS。

- [ ] **Step 6: Commit**
```bash
git add AutoTest/execution/planner/perception_aware_model.py AutoTest/execution/planner/planner_agent.py tests/execution/planner/test_perception_aware_model.py
git commit -m "feat(planner): add perception-aware dom/visual routing model"
```

---

## 自检清单

- [ ] Spec 06 每节均有对应 Task（§3→T2/3/4/5，§4→T5，§5→T1，§6→T7，§7→T8/9，§8→T7/9，§9→各 Task 测试）。
- [ ] 无占位符；每个代码 Task 含实际可运行代码与测试。
- [ ] 类型/签名跨 Task 一致（`DomObservation`、`resolve_point`、`parse_dom_output`、`should_use_dom`、`is_self_declared_fail`）。
- [ ] 单文件 ≤600 行；`ruff check .` 0 error；`ruff format --check .` 通过。
- [ ] `python -m pytest` 全绿。

## 执行交接

计划已保存到 `docs/superpowers/plans/2026-08-11-dom-first-perception.md`。两种执行方式：

1. **Subagent-Driven（推荐）** — 每个 Task 派发新 subagent，任务间 review，迭代快。
2. **Inline 执行** — 本会话用 executing-plans 批量执行，带检查点。

你选哪种？
