"""时间映射：真实时间戳 → 合并视频中的位置，及基于映射的裁剪。"""

import json
from pathlib import Path
import tempfile

from AutoTest.common.logger import logger
from AutoTest.execution.verify.video_tools.recorder import _load_segment_metadata
from AutoTest.execution.verify.video_tools.video_ops import get_video_duration, trim_video_by_seconds


def build_time_mapping(segment_files: list[Path], segment_starts: dict, task_start_timestamp: float) -> dict:
    """构建时间映射表：真实时间戳 → 合并视频中的位置（秒）。"""
    segments = []
    merged_offset = 0.0

    for seg_path in segment_files:
        seg_name = seg_path.name
        start_ts = segment_starts.get(seg_name, task_start_timestamp)
        duration = get_video_duration(seg_path)

        if duration <= 0:
            logger.warning(f"片段 {seg_name} 时长探测失败（{duration}），放弃时间映射表，回退到时间戳差值计算")
            return None

        segments.append(
            {
                "file": seg_name,
                "start_timestamp": start_ts,
                "duration": duration,
                "merged_start": merged_offset,
                "merged_end": merged_offset + duration,
            }
        )
        merged_offset += duration

    logger.info(f"构建时间映射表: {len(segments)} 个片段, 合并后总时长 {merged_offset:.2f}s")
    for seg in segments:
        logger.debug(
            f"  片段 {seg['file']}: 真实开始={seg['start_timestamp']:.2f}, "
            f"时长={seg['duration']:.2f}s, 合并位置={seg['merged_start']:.2f}-{seg['merged_end']:.2f}"
        )

    return {"task_start_timestamp": task_start_timestamp, "segments": segments}


def _get_mapping_sidecar_path(merged_video_path: str | Path) -> Path:
    """获取映射表 sidecar 文件路径。"""
    video_path = Path(merged_video_path)
    return video_path.with_suffix(".mapping.json")


def _save_time_mapping(mapping: dict, merged_video_path: str | Path) -> None:
    """保存时间映射表到 sidecar 文件。"""
    mapping_path = _get_mapping_sidecar_path(merged_video_path)
    try:
        with open(mapping_path, "w", encoding="utf-8") as f:
            json.dump(mapping, f, ensure_ascii=False, indent=2)
        logger.debug(f"时间映射表已保存: {mapping_path}")
    except Exception as e:
        logger.warning(f"保存时间映射表失败: {e}")


def _load_time_mapping(merged_video_path: str | Path) -> dict | None:
    """从 sidecar 文件加载时间映射表。"""
    mapping_path = _get_mapping_sidecar_path(merged_video_path)
    if mapping_path.exists():
        try:
            with open(mapping_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载时间映射表失败: {e}")
    return None


def map_timestamp_to_position(timestamp: float, mapping: dict) -> float:
    """将真实时间戳映射到合并视频中的位置（秒）。"""
    segments = mapping.get("segments", [])
    if not segments:
        task_start = mapping.get("task_start_timestamp", 0)
        return max(0.0, timestamp - task_start)

    for seg in segments:
        seg_start = seg["start_timestamp"]
        seg_end = seg_start + seg["duration"]
        if seg_start <= timestamp <= seg_end:
            return seg["merged_start"] + (timestamp - seg_start)

    for i in range(1, len(segments)):
        prev_end = segments[i - 1]["start_timestamp"] + segments[i - 1]["duration"]
        curr_start = segments[i]["start_timestamp"]
        if prev_end < timestamp < curr_start:
            logger.debug(
                f"时间戳 {timestamp} 落在间隙中 (gap: {prev_end:.2f}-{curr_start:.2f})，"
                f"使用前一片段结束位置 {segments[i - 1]['merged_end']:.2f}"
            )
            return segments[i - 1]["merged_end"]

    if timestamp < segments[0]["start_timestamp"]:
        logger.debug(f"时间戳 {timestamp} 在第一个片段之前，使用位置 0")
        return 0.0

    logger.debug(f"时间戳 {timestamp} 在最后一个片段之后，使用末尾位置 {segments[-1]['merged_end']:.2f}")
    return segments[-1]["merged_end"]


def trim_video_by_timestamps(
    video_path: str | Path,
    output_path: str | Path,
    task_start_timestamp: int | float,
    trim_start_timestamp: int | float,
    trim_end_timestamp: int | float,
    re_encode: bool = False,
) -> str:
    """根据三个 Unix 时间戳裁剪视频（结合时间映射表）。"""
    logger.info(f"开始根据时间戳裁剪视频: {video_path}")
    logger.debug(f"任务开始时间戳: {task_start_timestamp}")
    logger.debug(f"裁剪开始时间戳: {trim_start_timestamp}")
    logger.debug(f"裁剪结束时间戳: {trim_end_timestamp}")

    mapping = _load_time_mapping(video_path)
    if mapping:
        start_seconds = map_timestamp_to_position(trim_start_timestamp, mapping)
        end_seconds = map_timestamp_to_position(trim_end_timestamp, mapping)
        logger.info(
            f"使用时间映射表计算裁剪位置: {start_seconds:.2f}s - {end_seconds:.2f}s "
            f"(原简单计算: {(trim_start_timestamp - task_start_timestamp):.2f}s - "
            f"{(trim_end_timestamp - task_start_timestamp):.2f}s)"
        )
    else:
        start_seconds = trim_start_timestamp - task_start_timestamp
        end_seconds = trim_end_timestamp - task_start_timestamp
        logger.debug(f"无映射表，使用简单计算: 开始秒数={start_seconds:.2f}s, 结束秒数={end_seconds:.2f}s")

    if start_seconds < 0:
        logger.warning("裁剪开始时间戳在任务开始之前，调整为 0 秒")
        start_seconds = 0

    if end_seconds <= start_seconds:
        logger.error("结束时间戳必须大于开始时间戳")
        raise ValueError("结束时间戳必须大于开始时间戳")

    return trim_video_by_seconds(video_path, output_path, start_seconds, end_seconds, re_encode)


def prepare_video_for_verification(
    video_path: str | Path,
    start_time: int | float | None = None,
    end_time: int | float | None = None,
    task_start_timestamp: int | float | None = None,
    output_path: str | Path | None = None,
    re_encode: bool = True,
) -> str:
    """为视频验证准备输入视频（可选裁剪）。"""
    video_path = Path(video_path)
    if not video_path.exists():
        logger.error(f"视频文件不存在: {video_path}")
        raise FileNotFoundError(f"视频文件不存在: {video_path}")

    if start_time is None or end_time is None:
        return str(video_path.absolute())

    if output_path is None:
        with tempfile.NamedTemporaryFile(suffix=video_path.suffix or ".mp4", delete=False) as temp_file:
            output_path = temp_file.name

    if task_start_timestamp is not None:
        return trim_video_by_timestamps(
            video_path=video_path,
            output_path=output_path,
            task_start_timestamp=task_start_timestamp,
            trim_start_timestamp=start_time,
            trim_end_timestamp=end_time,
            re_encode=re_encode,
        )

    return trim_video_by_seconds(
        video_path=video_path,
        output_path=output_path,
        start_seconds=start_time,
        end_seconds=end_time,
        re_encode=re_encode,
    )


def _build_and_save_mapping(
    candidates: list[Path], dir_path: str, task_start_timestamp: float | None, merged_video_path: str
) -> None:
    """构建时间映射表并保存到 sidecar 文件。"""
    if task_start_timestamp is None:
        return

    segment_metadata = _load_segment_metadata(dir_path)
    segment_starts = {}
    for seg in segment_metadata.get("segments", []):
        segment_starts[seg["file"]] = seg["start_timestamp"]

    for p in candidates:
        if p.name not in segment_starts:
            segment_starts[p.name] = task_start_timestamp
            logger.debug(f"片段 {p.name} 无元数据，使用 task_start_timestamp 作为开始时间")

    mapping = build_time_mapping(candidates, segment_starts, task_start_timestamp)
    if mapping:
        _save_time_mapping(mapping, merged_video_path)
