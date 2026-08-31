"""视频合并：concat/re-encode 合并及按目录查找合并。"""

from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import ffmpeg

from AutoTest.common.logger import logger
from AutoTest.execution.verify.video_tools.mapping import _build_and_save_mapping
from AutoTest.execution.verify.video_tools.video_ops import get_ffmpeg_path, is_portrait_video


def merge_videos(
    video_paths: list[str | Path], output_path: str | Path, re_encode: bool = False, delete_temp: bool = False
) -> str:
    """合并多个视频文件为一个视频。"""
    if not video_paths:
        raise ValueError("视频路径列表不能为空")

    video_paths = [Path(p) for p in video_paths]
    output_path = Path(output_path)

    logger.info(f"开始合并视频，共 {len(video_paths)} 个文件")
    logger.debug(f"输入视频: {[str(p) for p in video_paths]}")
    logger.debug(f"输出路径: {output_path}")
    logger.debug(f"重新编码: {re_encode}")

    for video_path in video_paths:
        if not video_path.exists():
            logger.error(f"视频文件不存在: {video_path}")
            raise FileNotFoundError(f"视频文件不存在: {video_path}")
        logger.debug(f"验证文件存在: {video_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.debug(f"输出目录已创建: {output_path.parent}")

    if re_encode:
        logger.info("使用重新编码模式合并视频")
        _merge_with_re_encode(video_paths, output_path)
    else:
        # 检测各片段方向是否一致；不一致则强制统一方向（旋转+重编码）后再合并
        orientations = [is_portrait_video(vp) for vp in video_paths]
        if len(set(orientations)) > 1:
            logger.info(
                f"检测到片段方向不一致（竖屏{sum(orientations)}个/横屏{len(orientations) - sum(orientations)}个混用），"
                f"使用统一竖屏方向合并（横屏片段将旋转90度）"
            )
            _merge_unified_orientation(video_paths, output_path, target_orientation="portrait")
        else:
            logger.info("使用无损合并模式（concat demuxer）")
            _merge_with_concat(video_paths, output_path)

    if delete_temp:
        logger.info("删除临时视频文件")
        for video_path in video_paths:
            video_path.unlink()
            logger.debug(f"已删除: {video_path}")

    logger.info(f"视频合并成功: {output_path.absolute()}")

    return str(output_path.absolute())


def _merge_with_concat(video_paths: list[Path], output_path: Path) -> None:
    """使用 concat demuxer 方法合并视频（无损，速度快）。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        for video_path in video_paths:
            abs_path = video_path.absolute()
            path_str = str(abs_path).replace("\\", "/")
            f.write(f"file '{path_str}'\n")
        temp_file = f.name

    logger.debug(f"创建临时文件列表: {temp_file}")

    try:
        ffmpeg_path = get_ffmpeg_path()
        logger.debug(f"使用 ffmpeg: {ffmpeg_path}")

        (
            ffmpeg.input(temp_file, format="concat", safe=0)
            .output(str(output_path), c="copy")
            .overwrite_output()
            .run(cmd=ffmpeg_path, quiet=True)
        )
        logger.debug("ffmpeg 命令执行完成")
    except ffmpeg.Error as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"ffmpeg 合并视频失败: {error_msg}")
        raise RuntimeError(f"ffmpeg 合并视频失败: {error_msg}") from e
    finally:
        os.unlink(temp_file)
        logger.debug(f"已清理临时文件: {temp_file}")


def _merge_with_re_encode(video_paths: list[Path], output_path: Path) -> None:
    """重新编码并合并视频（适用于不同编码格式）。"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        for video_path in video_paths:
            abs_path = video_path.absolute()
            path_str = str(abs_path).replace("\\", "/")
            f.write(f"file '{path_str}'\n")
        temp_file = f.name

    logger.debug(f"创建临时文件列表: {temp_file}")

    try:
        ffmpeg_path = get_ffmpeg_path()
        logger.debug(f"使用 ffmpeg: {ffmpeg_path}")

        (
            ffmpeg.input(temp_file, format="concat", safe=0)
            .output(str(output_path), vcodec="libx264", acodec="aac")
            .overwrite_output()
            .run(cmd=ffmpeg_path, quiet=True)
        )
        logger.debug("ffmpeg 命令执行完成")
    except ffmpeg.Error as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"ffmpeg 合并视频失败: {error_msg}")
        raise RuntimeError(f"ffmpeg 合并视频失败: {error_msg}") from e
    finally:
        os.unlink(temp_file)
        logger.debug(f"已清理临时文件: {temp_file}")


def _merge_unified_orientation(
    video_paths: list[Path], output_path: Path, target_orientation: str = "portrait"
) -> None:
    """统一所有片段方向后合并（重编码模式）。

    横屏片段旋转90度，统一帧率和分辨率，使用 concat 滤镜拼接。
    适用于录屏过程中设备旋转导致片段方向不一致（横竖屏混用）的场景。
    """
    from AutoTest.execution.verify.video_tools.video_ops import get_video_size

    # 获取每个片段的尺寸，判断方向
    seg_infos = []
    for vp in video_paths:
        w, h = get_video_size(vp)
        is_portrait = h >= w
        seg_infos.append((vp, w, h, is_portrait))
        logger.debug(f"片段 {vp.name}: {w}x{h}, {'竖屏' if is_portrait else '横屏'}")

    # 确定目标尺寸：取与目标方向一致的首个片段尺寸；若没有则用首个片段旋转后的尺寸
    target_w, target_h = 0, 0
    for _, w, h, is_portrait in seg_infos:
        if (target_orientation == "portrait" and is_portrait) or (
            target_orientation == "landscape" and not is_portrait
        ):
            target_w, target_h = w, h
            break
    if target_w == 0 or target_h == 0:
        _, w0, h0, _ = seg_infos[0]
        if target_orientation == "portrait":
            target_w, target_h = min(w0, h0), max(w0, h0)
        else:
            target_w, target_h = max(w0, h0), min(w0, h0)

    target_fps = 30
    logger.info(
        f"统一方向合并: 目标方向={'竖屏' if target_orientation == 'portrait' else '横屏'}, "
        f"目标尺寸={target_w}x{target_h}, 目标fps={target_fps}"
    )

    # 构造 filter_complex：对每个输入旋转+统一尺寸+统一帧率
    v_filter_parts = []
    v_labels = []
    for idx, (_, _, _, is_portrait) in enumerate(seg_infos):
        need_rotate = (target_orientation == "portrait" and not is_portrait) or (
            target_orientation == "landscape" and is_portrait
        )
        parts = [f"[{idx}:v]"]
        if need_rotate:
            parts.append("transpose=1,")  # 顺时针旋转90度
        parts.append(f"scale={target_w}:{target_h}:flags=bicubic,setsar=1,fps={target_fps},format=yuv420p")
        v_filter_parts.append("".join(parts) + f"[v{idx}]")
        v_labels.append(f"[v{idx}]")

    # 视频拼接
    v_concat = "".join(v_labels) + f"concat=n={len(video_paths)}:v=1:a=0[vout]"

    # 音频拼接（重采样对齐，避免时间戳错乱）
    a_filter_parts = []
    a_labels = []
    for idx in range(len(video_paths)):
        a_filter_parts.append(f"[{idx}:a]aresample=async=1:first_pts=0[a{idx}]")
        a_labels.append(f"[a{idx}]")
    a_concat = "".join(a_labels) + f"concat=n={len(video_paths)}:v=0:a=1[aout]"

    filter_complex = ";".join(v_filter_parts + [v_concat] + a_filter_parts + [a_concat])

    # 构造 ffmpeg 命令
    cmd = [get_ffmpeg_path()]
    for vp in video_paths:
        cmd.extend(["-i", str(vp)])
    cmd.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-crf",
            "23",
            "-preset",
            "medium",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(output_path),
            "-y",
        ]
    )

    logger.debug(f"ffmpeg 统一方向合并命令构造完成，共 {len(video_paths)} 个输入")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        if result.returncode != 0:
            error_msg = result.stderr[-3000:] if result.stderr else "未知错误"
            logger.error(f"统一方向合并失败: {error_msg}")
            raise RuntimeError(f"统一方向合并失败: {error_msg[-500:]}")
        logger.debug("统一方向合并命令执行完成")
    except subprocess.TimeoutExpired:
        logger.error("统一方向合并超时")
        raise RuntimeError("统一方向合并超时") from None


def merge_videos_simple(video_paths: list[str | Path], output_path: str | Path) -> str:
    """简单合并视频的便捷方法。"""
    return merge_videos(video_paths, output_path, re_encode=False)


def find_video_and_merge(dir_path: str, keep_raw: bool = False, task_start_timestamp: float | None = None):
    """搜索目录下 screen_record 开头的 mp4 文件并合并。"""
    candidates: list[Path] = []
    search_dir = Path(dir_path)

    candidates.extend(p for p in search_dir.rglob("*.mp4") if p.name.startswith("screen_record"))

    if not candidates:
        logger.error("[VerifyAgent] 未找到任何视频文件")
        return ""

    candidates = sorted(candidates, key=lambda path: path.stat().st_mtime)
    logger.info(f"[VerifyAgent] 找到 {len(candidates)} 个视频文件")

    if len(candidates) == 1:
        video_path = candidates[0]
        logger.info(f"[VerifyAgent] 使用单个视频文件: {video_path}")
        if keep_raw:
            _build_and_save_mapping(candidates, dir_path, task_start_timestamp, str(video_path))
            return str(video_path)
        merge_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        merged_output = Path(dir_path) / f"merged_video_{merge_timestamp}.mp4"
        try:
            shutil.copy2(str(video_path), str(merged_output))
            logger.info(f"[VerifyAgent] 复制: {video_path} -> {merged_output}")
            _build_and_save_mapping(candidates, dir_path, task_start_timestamp, str(merged_output))
            return str(merged_output)
        except Exception as e:
            logger.error(f"[VerifyAgent] 复制失败: {str(e)}，使用原始文件")
            _build_and_save_mapping(candidates, dir_path, task_start_timestamp, str(video_path))
            return str(video_path)
    elif len(candidates) >= 2:
        merge_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        merge_output = Path(dir_path) / f"merged_video_{merge_timestamp}.mp4"
        try:
            merged_path = merge_videos(candidates, str(merge_output), delete_temp=False)
            logger.info(f"[VerifyAgent] 合并{len(candidates)}个视频文件成功: {merged_path}")
            _build_and_save_mapping(candidates, dir_path, task_start_timestamp, merged_path)
            return merged_path
        except Exception as e:
            logger.error(f"[VerifyAgent] 合并视频失败: {str(e)}，使用最新的单个视频")
            fallback_path = str(candidates[-1])
            _build_and_save_mapping(candidates, dir_path, task_start_timestamp, fallback_path)
            return fallback_path

    return ""
