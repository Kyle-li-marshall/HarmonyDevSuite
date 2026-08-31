"""视频片段元数据管理：记录各片段的开始时间戳。"""

import json
from pathlib import Path

from AutoTest.common.logger import logger


def _get_segment_metadata_path(dir_path: str) -> Path:
    """获取片段元数据文件路径。"""
    return Path(dir_path) / "_segment_starts.json"


def _load_segment_metadata(dir_path: str) -> dict:
    """加载片段元数据。"""
    meta_path = _get_segment_metadata_path(dir_path)
    if meta_path.exists():
        try:
            with open(meta_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载片段元数据失败: {e}")
    return {"segments": [], "next_segment_start": None}


def _save_segment_metadata(dir_path: str, metadata: dict) -> None:
    """保存片段元数据。"""
    meta_path = _get_segment_metadata_path(dir_path)
    try:
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"保存片段元数据失败: {e}")


def record_segment_start(
    dir_path: str, segment_file: str, default_start_timestamp: float, next_segment_start: float | None = None
) -> None:
    """记录片段元数据：已停止片段的开始时间戳和新片段的开始时间戳。

    自动使用上一片段记录的 next_segment_start 作为当前片段的开始时间，
    如果不存在则使用 default_start_timestamp。
    """
    meta = _load_segment_metadata(dir_path)
    segments = meta.get("segments", [])
    prev_next_segment_start = meta.get("next_segment_start")

    if prev_next_segment_start is not None:
        seg_start = prev_next_segment_start
    else:
        seg_start = default_start_timestamp

    if not any(s["file"] == segment_file for s in segments):
        segments.append({"file": segment_file, "start_timestamp": seg_start})

    meta = {"segments": segments, "next_segment_start": next_segment_start}
    _save_segment_metadata(dir_path, meta)
    logger.debug(f"记录片段元数据: file={segment_file}, start={seg_start}, next_start={next_segment_start}")
