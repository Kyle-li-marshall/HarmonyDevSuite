"""视频基础操作：ffmpeg 路径、时长、编码、压缩、裁剪。"""

import base64
import mimetypes
import os
from pathlib import Path
import re
import subprocess

import ffmpeg
import imageio_ffmpeg

from AutoTest.common.logger import logger

os.environ["FFMPEG_BINARY"] = imageio_ffmpeg.get_ffmpeg_exe()


def get_ffmpeg_path() -> str:
    """获取 imageio-ffmpeg 提供的 ffmpeg 可执行文件路径。"""
    return imageio_ffmpeg.get_ffmpeg_exe()


def get_video_duration(video_path: str | Path) -> float:
    """使用 ffmpeg 获取视频时长（秒），失败返回 0.0。"""
    video_path = Path(video_path)
    if not video_path.exists():
        return 0.0

    try:
        ffmpeg_path = get_ffmpeg_path()
        result = subprocess.run(
            [ffmpeg_path, "-i", str(video_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=30,
        )
        for line in result.stderr.split("\n"):
            if "Duration" in line:
                duration_str = line.split("Duration:")[1].split(",")[0].strip()
                h, m, s = duration_str.split(":")
                return float(h) * 3600 + float(m) * 60 + float(s)
    except Exception as e:
        logger.warning(f"获取视频时长失败: {video_path}, 错误: {e}")
    return 0.0


def get_video_size(video_path: str | Path) -> tuple[int, int]:
    """获取视频宽高。

    Args:
        video_path: 视频文件路径

    Returns:
        (宽, 高) 元组，失败时返回 (0, 0)
    """
    video_path = Path(video_path)
    if not video_path.exists():
        return 0, 0

    try:
        ffmpeg_path = get_ffmpeg_path()
        result = subprocess.run(
            [ffmpeg_path, "-i", str(video_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=30,
        )
        for line in result.stderr.split("\n"):
            if "Stream #0:" in line and "Video:" in line:
                m = re.search(r"(\d{2,5})x(\d{2,5})", line)
                if m:
                    return int(m.group(1)), int(m.group(2))
    except Exception as e:
        logger.warning(f"获取视频尺寸失败: {video_path}, 错误: {e}")
    return 0, 0


def is_portrait_video(video_path: str | Path) -> bool:
    """判断视频是否为竖屏（高 >= 宽）。

    Args:
        video_path: 视频文件路径

    Returns:
        True 表示竖屏，False 表示横屏或无法判断
    """
    w, h = get_video_size(video_path)
    if w == 0 or h == 0:
        return True  # 默认按竖屏处理
    return h >= w


def encode_video_base64(video_path: str | Path) -> str:
    """将视频文件读取为 base64 字符串。"""
    video_path = Path(video_path)
    if not video_path.exists():
        logger.error(f"视频文件不存在: {video_path}")
        raise FileNotFoundError(f"视频文件不存在: {video_path}")

    with open(video_path, "rb") as video_file:
        return base64.b64encode(video_file.read()).decode("utf-8")


def get_video_mime_type(video_path: str | Path) -> str:
    """根据文件扩展名推断视频 MIME 类型。"""
    mime_type, _ = mimetypes.guess_type(str(video_path))
    if mime_type and mime_type.startswith("video/"):
        return mime_type
    return "video/mp4"


def compress_video(
    input_path: str | Path, output_path: str | Path, target_size_mb: int = 18, crf: int = 28, preset: str = "medium"
) -> Path:
    """压缩视频文件到指定大小以下，使用 H.264 编码。"""
    input_path = Path(input_path)
    output_path = Path(output_path)

    logger.info(f"开始压缩视频: {input_path}")
    logger.debug(f"输出路径: {output_path}")
    logger.debug(f"目标大小: {target_size_mb}MB")
    logger.debug(f"CRF: {crf}, Preset: {preset}")

    if not input_path.exists():
        logger.error(f"视频文件不存在: {input_path}")
        raise FileNotFoundError(f"视频文件不存在: {input_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        ffmpeg_path = get_ffmpeg_path()
        logger.debug(f"使用 ffmpeg: {ffmpeg_path}")

        (
            # 设备录屏常见时间戳错乱，genpts 重新生成 PTS 避免封装失败
            ffmpeg.input(str(input_path), fflags="+genpts")
            .output(
                str(output_path),
                vcodec="libx264",
                acodec="aac",
                crf=crf,
                preset=preset,
                movflags="+faststart",
                avoid_negative_ts="make_zero",
                fps_mode="cfr",
            )
            .overwrite_output()
            .run(cmd=ffmpeg_path, quiet=True)
        )

        compressed_size = output_path.stat().st_size
        target_size = target_size_mb * 1024 * 1024
        current_crf = crf

        while compressed_size > target_size and current_crf < 51:
            current_crf += 2
            logger.info(
                f"压缩后大小({compressed_size / 1024 / 1024:.2f}MB)仍然超过目标，提高CRF到{current_crf}再次压缩"
            )

            (
                ffmpeg.input(str(input_path), fflags="+genpts")
                .output(
                    str(output_path),
                    vcodec="libx264",
                    acodec="aac",
                    crf=current_crf,
                    preset=preset,
                    movflags="+faststart",
                    avoid_negative_ts="make_zero",
                    fps_mode="cfr",
                )
                .overwrite_output()
                .run(cmd=ffmpeg_path, quiet=True)
            )

            compressed_size = output_path.stat().st_size

        logger.debug("ffmpeg 压缩命令执行完成")
        return output_path

    except ffmpeg.Error as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"ffmpeg 压缩视频失败: {error_msg}")
        raise RuntimeError(f"ffmpeg 压缩视频失败: {error_msg}") from e


def _trim_video(
    video_path: Path, output_path: Path, start_seconds: float, end_seconds: float, re_encode: bool = False
) -> None:
    """使用 ffmpeg 裁剪视频。"""
    try:
        ffmpeg_path = get_ffmpeg_path()
        logger.debug(f"使用 ffmpeg: {ffmpeg_path}")

        if re_encode:
            logger.debug("使用重新编码模式裁剪")
            (
                # genpts + make_zero + cfr 规避设备录屏时间戳错乱导致的 pts/dts 封装失败
                ffmpeg.input(str(video_path), ss=start_seconds, t=end_seconds - start_seconds, fflags="+genpts")
                .output(
                    str(output_path),
                    vcodec="libx264",
                    acodec="aac",
                    avoid_negative_ts="make_zero",
                    fps_mode="cfr",
                )
                .overwrite_output()
                .run(cmd=ffmpeg_path, quiet=True)
            )
        else:
            logger.debug("使用无损裁剪模式")
            (
                ffmpeg.input(str(video_path), ss=start_seconds)
                .output(str(output_path), t=end_seconds - start_seconds, c="copy")
                .overwrite_output()
                .run(cmd=ffmpeg_path, quiet=True)
            )

        logger.debug("ffmpeg 命令执行完成")
    except ffmpeg.Error as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"ffmpeg 裁剪视频失败: {error_msg}")
        raise RuntimeError(f"ffmpeg 裁剪视频失败: {error_msg}") from e


def trim_video_by_timestamp(
    video_path: str | Path,
    output_path: str | Path,
    start_timestamp: int | float,
    end_timestamp: int | float,
    video_start_timestamp: int | float | None = None,
    re_encode: bool = False,
) -> str:
    """根据 Unix 时间戳裁剪视频。"""
    video_path = Path(video_path)
    output_path = Path(output_path)

    logger.info(f"开始裁剪视频: {video_path}")
    logger.debug(f"输出路径: {output_path}")
    logger.debug(f"开始时间戳: {start_timestamp}")
    logger.debug(f"结束时间戳: {end_timestamp}")
    logger.debug(f"视频开始时间戳: {video_start_timestamp}")

    if not video_path.exists():
        logger.error(f"视频文件不存在: {video_path}")
        raise FileNotFoundError(f"视频文件不存在: {video_path}")

    if end_timestamp <= start_timestamp:
        logger.error(f"结束时间戳必须大于开始时间戳: {end_timestamp} <= {start_timestamp}")
        raise ValueError("结束时间戳必须大于开始时间戳")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.debug(f"输出目录已创建: {output_path.parent}")

    if video_start_timestamp is not None:
        relative_start = start_timestamp - video_start_timestamp
        relative_end = end_timestamp - video_start_timestamp
    else:
        relative_start = start_timestamp
        relative_end = end_timestamp
        logger.warning("未提供 video_start_timestamp，假设时间戳为相对于视频开始的秒数")

    if relative_start < 0:
        logger.warning("开始时间戳在视频开始之前，调整为 0")
        relative_start = 0

    if relative_end < 0:
        logger.error("结束时间戳在视频开始之前，无法裁剪")
        raise ValueError("结束时间戳在视频开始之前，无法裁剪")

    duration = relative_end - relative_start
    logger.info(f"裁剪时间段: {relative_start:.2f}s - {relative_end:.2f}s (时长: {duration:.2f}s)")

    _trim_video(video_path, output_path, relative_start, relative_end, re_encode)

    logger.info(f"视频裁剪成功: {output_path.absolute()}")
    return str(output_path.absolute())


def trim_video_by_seconds(
    video_path: str | Path,
    output_path: str | Path,
    start_seconds: int | float,
    end_seconds: int | float,
    re_encode: bool = False,
) -> str:
    """根据秒数裁剪视频。"""
    video_path = Path(video_path)
    output_path = Path(output_path)

    logger.info(f"开始裁剪视频: {video_path}")
    logger.debug(f"输出路径: {output_path}")
    logger.debug(f"开始秒数: {start_seconds}")
    logger.debug(f"结束秒数: {end_seconds}")

    if not video_path.exists():
        logger.error(f"视频文件不存在: {video_path}")
        raise FileNotFoundError(f"视频文件不存在: {video_path}")

    if start_seconds < 0:
        logger.error(f"开始秒数不能为负数: {start_seconds}")
        raise ValueError("开始秒数不能为负数")

    if end_seconds <= start_seconds:
        logger.error(f"结束秒数必须大于开始秒数: {end_seconds} <= {start_seconds}")
        raise ValueError("结束秒数必须大于开始秒数")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.debug(f"输出目录已创建: {output_path.parent}")

    duration = end_seconds - start_seconds
    logger.info(f"裁剪时间段: {start_seconds:.2f}s - {end_seconds:.2f}s (时长: {duration:.2f}s)")

    _trim_video(video_path, output_path, start_seconds, end_seconds, re_encode)

    file_size = output_path.stat().st_size
    max_size = 18 * 1024 * 1024
    if file_size > max_size:
        logger.info(f"视频文件大小({file_size / 1024 / 1024:.2f}MB)超过18MB，开始压缩")
        compressed_path = output_path.with_stem(f"{output_path.stem}_compressed")
        try:
            compressed_path = compress_video(output_path, compressed_path)
            output_path.unlink()
            compressed_path.rename(output_path)
            logger.info(f"视频压缩完成，压缩后大小: {output_path.stat().st_size / 1024 / 1024:.2f}MB")
        except Exception as e:
            logger.error(f"视频压缩失败，使用原文件: {str(e)}")

    logger.info(f"视频裁剪成功: {output_path.absolute()}")
    return str(output_path.absolute())
