"""构建 DOM 观察：直接读取 layout_data（JSON）原样喂给模型。"""

from collections.abc import Callable
from dataclasses import dataclass
import json


@dataclass
class DomObservation:
    """DOM 观察结果。"""

    available: bool
    node_count: int
    text: str
    raw: dict | None


def parse_layout(layout_data: str) -> dict | None:
    """解析 layout_data JSON 字符串；空或非法返回 None。

    兼容 hypium 的双层编码：外层是 JSON 字符串，内层才是真正的布局对象。
    """
    if not layout_data or not layout_data.strip():
        return None
    try:
        root = json.loads(layout_data)
        if isinstance(root, str):  # 双层编码：外层字符串，需再解包一次
            root = json.loads(root)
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


# 保留模型定位/状态判定/内容描述所需属性并映射为短键名，其余（样式/运行态等）全丢以压缩 token
# 布尔 true/false 统一输出 1/0；子节点键 children→c
_FIELD_MAP: tuple[tuple[str, str], ...] = (
    ("type", "t"),
    ("text", "tx"),
    ("bounds", "b"),  # 控件定位
    ("checked", "chk"),
    ("selected", "sel"),
    ("enabled", "en"),
    ("checkable", "ckb"),  # 状态判定（verify）
    ("description", "d"),  # 内容描述
    ("scrollable", "sc"),
    ("clickable", "cl"),
    ("focused", "f"),  # 交互/聚焦状态
)


def _compact_node(node: dict) -> dict:
    """压缩单个节点：平铺保留字段为短键名，丢弃空值与 value，布尔转 1/0。"""
    attrs = node.get("attributes", {})
    out: dict = {}
    for key, alias in _FIELD_MAP:
        value = attrs.get(key)
        if value in ("", None):
            continue
        if isinstance(value, bool):
            value = int(value)
        out[alias] = value
    children = [child for child in node.get("children", []) if isinstance(child, dict)]
    compacts = [_compact_node(child) for child in children]
    if compacts:
        out["c"] = compacts
    return out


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

    # 喂模型的 text 仅保留白名单属性 + 紧凑分隔符，压缩 token；raw 保留完整树供计数/裁剪/调试
    compacted = _compact_node(root)
    return DomObservation(
        available=True,
        node_count=count_nodes(root),
        text=json.dumps(compacted, ensure_ascii=False, separators=(",", ":")),
        raw=root,
    )


def _prune_tree(node: dict, prune: Callable[[dict], bool]) -> dict:
    """递归按 prune 过滤节点。"""
    children = node.get("children", [])
    kept = []
    for child in children:
        if isinstance(child, dict):
            if prune(child):
                kept.append(_prune_tree(child, prune))
    node["children"] = kept
    return node
