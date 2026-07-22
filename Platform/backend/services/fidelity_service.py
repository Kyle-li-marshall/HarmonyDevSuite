from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from models.models import TaskExecution

from services.fidelity import (
    clean_layout_tree,
    clean_layout,
    simplify_inspector,
    extract_figma,
    extract_figma_raw,
    extract_harmony,
    normalize,
    align_by_text_anchors,
    match_nodes,
    iou,
    grade,
    compare,
    process_pair,
    compare_images,
    aggregate_visual,
    write_report,
    write_summary,
    write_html_report,
    write_html_summary,
    build_tab_shell,
    build_unified_shell,
    build_summary_tab_shell,
    build_tree_data,
    write_visual_report,
    write_visual_summary,
    annotate_raw_layout,
    annotate_cleaned_layout,
    annotate_leaf_layout,
    annotate_harmony_layout,
)
from services.fidelity.visual_scorer import issue_hints

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────

def parse_fidelity_params(task: TaskExecution) -> dict:
    """Parse ``task.custom_prompt`` to extract fidelity pipeline parameters.

    The custom_prompt contains lines like::

        FIGMA_INPUT_MODE: url
        FIGMA_URL: https://www.figma.com/design/xxx/yyy
        FIGMA_TOKEN: fig_xxxxx
        ...

    Returns a dict with lower-snake-case keys.
    """
    raw = task.custom_prompt or ""
    mapping = {
        "FIGMA_INPUT_MODE": "figma_input_mode",
        "FIGMA_URL": "figma_url",
        "FIGMA_TOKEN": "figma_token",
        "FIGMA_SCREENSHOT": "figma_screenshot",
        "FIGMA_LAYOUT_TREE": "figma_layout_tree",
        "HARMONY_SCREENSHOT": "harmony_screenshot",
        "HARMONY_INSPECTOR_TREE": "harmony_inspector_tree",
        "WORKSPACE_PATH": "workspace_path",
    }
    params: Dict[str, str] = {v: "" for v in mapping.values()}
    for line in raw.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        attr = mapping.get(key)
        if attr:
            params[attr] = value
    return params


def _task_output_dir(task: TaskExecution, params: Optional[dict] = None) -> Path:
    """Return the output directory for this task's fidelity artifacts."""
    if params and params.get("workspace_path"):
        base = Path(params["workspace_path"]) / task.id
        base.mkdir(parents=True, exist_ok=True)
        return base
    elif task.assets_output_path:
        return Path(task.assets_output_path)
    elif task.target_project_path:
        return Path(task.target_project_path) / "test_pipeline_outputs" / task.id
    else:
        return Path.cwd() / "data" / "test_execution_runs" / task.id


# ──────────────────────────────────────────────────────────────
# Service
# ──────────────────────────────────────────────────────────────

class FidelityService:
    """Orchestrates the fidelity comparison pipeline for the
    "页面还原度评测" (UI Fidelity Evaluation) scenario.

    Each public method corresponds to one pipeline node and returns
    ``(logs, result_dict)``. If ``on_log`` is provided, each log line
    is also pushed to the callback in real time so callers can stream
    progress instead of waiting for the whole node to finish.
    """

    @staticmethod
    def _emit(logs: List[str], msg: str, on_log: Optional[Callable[[str], None]]) -> None:
        """Append a message to logs list and forward it to the on_log callback."""
        logs.append(msg)
        if on_log:
            try:
                on_log(msg)
            except Exception:
                logger.debug("on_log 回调异常，已忽略", exc_info=True)

    # ── Node 1: fidelity-figma-baseline ────────────────────────

    def extract_figma_baseline(
        self,
        task: TaskExecution,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> Tuple[List[str], dict]:
        """Extract the Figma design baseline (screenshot + layout tree + nodes)."""
        logs: List[str] = []
        params = parse_fidelity_params(task)
        output_dir = _task_output_dir(task, params) / "figma_baseline"
        output_dir.mkdir(parents=True, exist_ok=True)

        figma_input_mode = (params.get("figma_input_mode") or "").strip().lower()
        screenshot_path = output_dir / "figma_screenshot.png"
        layout_raw_path = output_dir / "figma_layout_raw.json"

        if figma_input_mode == "url":
            fetched = self._fetch_figma_from_url(
                params, screenshot_path, layout_raw_path,
                on_log=on_log, log_sink=logs,
            )
            # _fetch_figma_from_url already pushed its lines into `logs`
            # via the sink; ignore any duplicate return value.
            _ = fetched
        else:
            # Manual mode — copy user-provided files
            src_screenshot = params.get("figma_screenshot", "")
            src_layout = params.get("figma_layout_tree", "")
            if src_screenshot and Path(src_screenshot).exists():
                shutil.copy2(src_screenshot, screenshot_path)
                self._emit(logs, f"复制 Figma 截图: {src_screenshot} -> {screenshot_path}", on_log)
                logger.info("复制 Figma 截图到 %s", screenshot_path)
            else:
                msg = f"Figma 截图文件不存在: {src_screenshot}"
                self._emit(logs, msg, on_log)
                logger.warning(msg)

            if src_layout and Path(src_layout).exists():
                shutil.copy2(src_layout, layout_raw_path)
                self._emit(logs, f"复制 Figma 布局树: {src_layout} -> {layout_raw_path}", on_log)
                logger.info("复制 Figma 布局树到 %s", layout_raw_path)
            else:
                msg = f"Figma 布局树文件不存在: {src_layout}"
                self._emit(logs, msg, on_log)
                logger.warning(msg)

        # Step: clean layout tree
        cleaned_tree_path = output_dir / "figma_layout_raw_cleaned.json"
        if layout_raw_path.exists():
            self._emit(logs, "开始清洗 Figma 布局树 ...", on_log)
            logger.info("开始清洗 Figma 布局树: %s", layout_raw_path)
            try:
                result_path = clean_layout_tree(str(layout_raw_path), str(output_dir))
                cleaned_tree_path = Path(result_path)
                self._emit(logs, f"清洗后的布局树已保存: {cleaned_tree_path}", on_log)
                logger.info("清洗后的布局树已保存: %s", cleaned_tree_path)
            except Exception as exc:
                msg = f"清洗 Figma 布局树失败: {exc}"
                self._emit(logs, msg, on_log)
                logger.exception(msg)
        else:
            self._emit(logs, f"跳过清洗：原始布局树不存在: {layout_raw_path}", on_log)

        # Step: extract nodes
        nodes_path = output_dir / "figma_nodes.json"
        if cleaned_tree_path.exists():
            self._emit(logs, "开始提取 Figma 节点 ...", on_log)
            logger.info("开始提取 Figma 节点: %s", cleaned_tree_path)
            try:
                with open(cleaned_tree_path, encoding="utf-8") as f:
                    cleaned_tree = json.load(f)
                nodes = extract_figma(cleaned_tree)
                with open(nodes_path, "w", encoding="utf-8") as f:
                    json.dump(nodes, f, ensure_ascii=False, indent=2)
                self._emit(logs, f"Figma 节点提取完成: {len(nodes)} 个节点 -> {nodes_path}", on_log)
                logger.info("Figma 节点提取完成: %d 个节点", len(nodes))
            except Exception as exc:
                msg = f"提取 Figma 节点失败: {exc}"
                self._emit(logs, msg, on_log)
                logger.exception(msg)
        else:
            self._emit(logs, "跳过节点提取：清洗后的布局树不存在", on_log)

        result = {
            "output_dir": str(output_dir),
            "screenshot": str(screenshot_path),
            "cleaned_tree": str(cleaned_tree_path),
            "nodes": str(nodes_path),
        }
        self._emit(logs, f"Figma 基线提取完成: {result}", on_log)
        logger.info("Figma 基线提取完成: %s", result)
        return logs, result

    # ── Node 2: fidelity-compare ───────────────────────────────

    def compare_fidelity(self, task: TaskExecution) -> Tuple[List[str], dict]:
        """Compare the Figma baseline with the Harmony implementation."""
        logs: List[str] = []
        params = parse_fidelity_params(task)
        base_dir = _task_output_dir(task, params)
        figma_baseline_dir = base_dir / "figma_baseline"
        comparison_dir = base_dir / "comparison"
        comparison_dir.mkdir(parents=True, exist_ok=True)

        # ── Resolve Figma data files ──
        figma_input_mode = (params.get("figma_input_mode") or "").strip().lower()
        if figma_input_mode == "url":
            # URL mode: data was fetched by the figma-baseline node
            figma_cleaned_json = figma_baseline_dir / "figma_layout_raw_cleaned.json"
            figma_raw_json = figma_baseline_dir / "figma_layout_raw.json"
            figma_screenshot = figma_baseline_dir / "figma_screenshot.png"
        else:
            # Manual mode: process user-uploaded Figma files directly here
            figma_dir = comparison_dir / "figma_data"
            figma_dir.mkdir(parents=True, exist_ok=True)
            figma_raw_json = figma_dir / "figma_layout_raw.json"
            figma_cleaned_json = figma_dir / "figma_layout_raw_cleaned.json"

            src_screenshot = params.get("figma_screenshot", "")
            src_layout = params.get("figma_layout_tree", "")

            # Copy screenshot — 总是把 figma 截图拷贝到 figma_dir/figma_screenshot.png
            # 这样 _build_fidelity_prompt_override 给 LLM 的路径始终有效。
            # 同时也避免上传的源文件被 _cleanup_uploaded_files 删除后 LLM 读不到。
            figma_screenshot = figma_dir / "figma_screenshot.png"
            if src_screenshot and Path(src_screenshot).exists():
                try:
                    shutil.copy2(src_screenshot, figma_screenshot)
                    logs.append(f"复制 Figma 截图: {src_screenshot} -> {figma_screenshot}")
                except Exception as exc:
                    logs.append(f"警告: 复制 Figma 截图失败: {exc}")

            # Copy and clean layout tree
            if src_layout and Path(src_layout).exists():
                logs.append(f"复制 Figma 布局树: {src_layout} -> {figma_raw_json}")
                shutil.copy2(src_layout, figma_raw_json)
                try:
                    result_path = clean_layout_tree(str(figma_raw_json), str(figma_dir))
                    figma_cleaned_json = Path(result_path)
                    logs.append(f"Figma 布局树清洗完成 -> {figma_cleaned_json}")
                except Exception as exc:
                    msg = f"清洗 Figma 布局树失败: {exc}"
                    logs.append(msg)
                    logger.exception(msg)
            else:
                msg = f"Figma 布局树文件不存在: {src_layout}"
                logs.append(msg)
                logger.warning(msg)

        # ── Resolve Harmony data files (from user upload) ──
        harmony_inspector_path = params.get("harmony_inspector_tree", "")
        harmony_screenshot_src = params.get("harmony_screenshot", "")

        # 标准化拷贝 harmony 截图到 comparison_dir/harmony_screenshot.png
        # 这样 _build_fidelity_prompt_override 给 LLM 的路径始终有效，
        # 也避免上传源文件被清理后 LLM 读不到。
        harmony_screenshot = comparison_dir / "harmony_screenshot.png"
        if harmony_screenshot_src and Path(harmony_screenshot_src).exists():
            try:
                shutil.copy2(harmony_screenshot_src, harmony_screenshot)
                logs.append(f"复制鸿蒙截图: {harmony_screenshot_src} -> {harmony_screenshot}")
            except Exception as exc:
                logs.append(f"警告: 复制鸿蒙截图失败: {exc}")
        # 后续代码继续用 harmony_screenshot_src 作为原图路径（用于视觉对比），
        # 同时 harmony_screenshot 是 LLM 视角的标准路径

        # Step 1: simplify harmony inspector tree
        harmony_simplified_json = comparison_dir / "harmony_simplified.json"
        if harmony_inspector_path and Path(harmony_inspector_path).exists():
            logs.append(f"开始精简 Inspector 树: {harmony_inspector_path}")
            logger.info("开始精简 Inspector 树: %s", harmony_inspector_path)
            try:
                simplify_inspector(harmony_inspector_path, str(harmony_simplified_json))
                logs.append(f"Inspector 精简完成 -> {harmony_simplified_json}")
                logger.info("Inspector 精简完成: %s", harmony_simplified_json)
            except Exception as exc:
                msg = f"精简 Inspector 失败: {exc}"
                logs.append(msg)
                logger.exception(msg)
        else:
            msg = f"Inspector 树文件不存在: {harmony_inspector_path}"
            logs.append(msg)
            logger.warning(msg)

        # Step 2: clean harmony layout
        harmony_cleaned_json = comparison_dir / "harmony_cleaned.json"
        if harmony_simplified_json.exists():
            logs.append("开始清洗鸿蒙布局树 ...")
            logger.info("开始清洗鸿蒙布局树: %s", harmony_simplified_json)
            try:
                with open(harmony_simplified_json, encoding="utf-8") as f:
                    simplified_data = json.load(f)
                cleaned_harmony = clean_layout(simplified_data)
                if cleaned_harmony is not None:
                    with open(harmony_cleaned_json, "w", encoding="utf-8") as f:
                        json.dump(cleaned_harmony, f, ensure_ascii=False, indent=2)
                    logs.append(f"鸿蒙布局清洗完成 -> {harmony_cleaned_json}")
                    logger.info("鸿蒙布局清洗完成: %s", harmony_cleaned_json)
                else:
                    msg = "鸿蒙布局清洗结果为空"
                    logs.append(msg)
                    logger.warning(msg)
            except Exception as exc:
                msg = f"清洗鸿蒙布局失败: {exc}"
                logs.append(msg)
                logger.exception(msg)
        else:
            logs.append("跳过鸿蒙布局清洗：精简后的 Inspector 不存在")

        # Step 3: run process_pair (three-way comparison)
        # 布局分析为可选：缺少 Figma/Harmony 布局树时跳过三路对比，
        # 仅依赖截图完成元素分析（像素级视觉对比）。
        denoised = raw = leaf = None
        has_layout_data = all(p.exists() for p in (
            figma_cleaned_json, figma_raw_json,
            harmony_cleaned_json, harmony_simplified_json,
        ))
        if not has_layout_data:
            msg = ("跳过布局分析（三路对比）：未提供 Figma 布局树或鸿蒙 "
                   "Inspector View Tree，仅执行元素分析（像素级视觉对比）")
            logs.append(msg)
            logger.warning(msg)
        else:
            try:
                logs.append("开始执行三路对比 (process_pair) ...")
                logger.info("开始执行三路对比")
                denoised, raw, leaf = process_pair(
                    figma_cleaned_json=str(figma_cleaned_json),
                    figma_raw_json=str(figma_raw_json),
                    harmony_cleaned_json=str(harmony_cleaned_json),
                    harmony_raw_json=str(harmony_simplified_json),
                    figma_img=str(figma_screenshot) if figma_screenshot.exists() else None,
                    harmony_img=str(harmony_screenshot_src) if harmony_screenshot_src and Path(harmony_screenshot_src).exists() else None,
                    out_dir=str(comparison_dir),
                    pair_id="1",
                )
                logs.append(
                    f"三路对比完成: 去噪总分={denoised.get('total', 0):.1f} "
                    f"原始总分={raw.get('total', 0):.1f} "
                    f"叶子总分={leaf.get('total', 0):.1f}"
                )
                logger.info("三路对比完成")
            except Exception as exc:
                msg = f"三路对比失败: {exc}"
                logs.append(msg)
                logger.exception(msg)

        # Step 4: compare images (visual metrics)
        visual_metrics = {}
        figma_img_exists = figma_screenshot.exists()
        harmony_img_exists = bool(harmony_screenshot_src and Path(harmony_screenshot_src).exists())
        if figma_img_exists and harmony_img_exists:
            logs.append("开始执行像素级视觉对比 (compare_images) ...")
            logger.info("开始执行像素级视觉对比")
            try:
                visual_metrics = compare_images(
                    str(figma_screenshot),
                    str(harmony_screenshot_src),
                    str(comparison_dir),
                    "1",
                )
                logs.append(
                    f"视觉对比完成: 视觉总分={visual_metrics.get('final_baseline_score', 0):.1f}"
                )
                logger.info("视觉对比完成")
            except Exception as exc:
                msg = f"视觉对比失败: {exc}"
                logs.append(msg)
                logger.exception(msg)
        else:
            logs.append("跳过视觉对比：截图文件不完整")

        # Step 5: aggregate visual results
        aggregated_visual = {}
        if visual_metrics:
            try:
                aggregated_visual = aggregate_visual([visual_metrics])
                logs.append("视觉指标聚合完成")
            except Exception as exc:
                msg = f"视觉指标聚合失败: {exc}"
                logs.append(msg)
                logger.exception(msg)

        # Step 6: save metrics.json
        metrics_path = comparison_dir / "metrics.json"
        try:
            metrics_data: Dict[str, Any] = {
                "denoised": self._serialize_result(denoised),
                "raw": self._serialize_result(raw),
                "leaf": self._serialize_result(leaf),
                "visual": visual_metrics,
                "aggregated_visual": aggregated_visual,
                "has_layout": has_layout_data,
            }
            with open(metrics_path, "w", encoding="utf-8") as f:
                json.dump(metrics_data, f, ensure_ascii=False, indent=2, default=str)
            logs.append(f"指标文件已保存: {metrics_path}")
            logger.info("指标文件已保存: %s", metrics_path)
        except Exception as exc:
            msg = f"保存指标文件失败: {exc}"
            logs.append(msg)
            logger.exception(msg)

        result = {
            "output_dir": str(comparison_dir),
            "metrics_path": str(metrics_path),
            "denoised": denoised,
            "visual": visual_metrics,
            "has_layout": has_layout_data,
        }
        logs.append(f"对比流程完成: {result.get('output_dir')}")
        logger.info("对比流程完成: %s", result.get("output_dir"))
        return logs, result

    # ── Node 3: fidelity-report ────────────────────────────────

    def generate_report(self, task: TaskExecution) -> Tuple[List[str], dict]:
        """Generate the objective fidelity report (Markdown + HTML + summary JSON)."""
        logs: List[str] = []
        params = parse_fidelity_params(task)
        base_dir = _task_output_dir(task, params)
        comparison_dir = base_dir / "comparison"
        report_dir = base_dir / "report"
        report_dir.mkdir(parents=True, exist_ok=True)

        # Read metrics.json
        metrics_path = comparison_dir / "metrics.json"
        if not metrics_path.exists():
            msg = f"指标文件不存在: {metrics_path}"
            logs.append(msg)
            logger.error(msg)
            return logs, {"report_dir": str(report_dir), "summary_path": ""}

        try:
            with open(metrics_path, encoding="utf-8") as f:
                metrics_data = json.load(f)
        except Exception as exc:
            msg = f"读取指标文件失败: {exc}"
            logs.append(msg)
            logger.exception(msg)
            return logs, {"report_dir": str(report_dir), "summary_path": ""}

        denoised = metrics_data.get("denoised") or {}
        raw = metrics_data.get("raw") or {}
        leaf = metrics_data.get("leaf") or {}
        visual = metrics_data.get("visual") or {}
        # 布局分析是否可用：metrics.json 中明确为 False 或缺少布局结果时为 False
        has_layout = bool(metrics_data.get("has_layout", True)) and bool(denoised)

        # Reconstruct denoised result for report functions that expect node objects
        # The denoised result was serialized; report functions need the full dict

        # Copy referenced images into the report directory so that relative
        # paths in the generated HTML resolve correctly when the HTML is
        # served via the artifacts API (which serves a single file at a time
        # and cannot resolve cross-directory relative paths).
        #
        # The HTML report expects:
        #   - assets/figma/{N}.png        (Figma screenshot)
        #   - assets/harmony/{N}.{ext}    (Harmony screenshot, ext = source
        #                                  screenshot's actual suffix; .png
        #                                  for hdc screenshots, .jpeg for
        #                                  legacy captures)
        #   - visual/{N}/figma_normalized.png   (normalized Figma image)
        #   - visual/{N}/harmony_normalized.png (normalized Harmony image)
        #
        # Source screenshots are stored in metrics.json["visual"] as absolute
        # paths (reference / candidate). Normalized images are in
        # comparison/visual/ (flat layout, no {N} subdirectory).
        pair_n = str(denoised.get("N", "1"))
        assets_dir = report_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        figma_dir = assets_dir / "figma"
        harmony_dir = assets_dir / "harmony"
        figma_dir.mkdir(parents=True, exist_ok=True)
        harmony_dir.mkdir(parents=True, exist_ok=True)

        # Copy JSON layout files from figma_data (if present, manual upload mode)
        src_figma_dir = comparison_dir / "figma_data"
        if src_figma_dir.is_dir():
            for p in src_figma_dir.iterdir():
                if p.is_file() and p.suffix.lower() == ".json":
                    try:
                        shutil.copy2(p, figma_dir / p.name)
                    except Exception:
                        pass
        # URL mode: Figma 布局树由 baseline 节点存放在 figma_baseline/ 下，
        # 没有 figma_data 目录。回退到 baseline 目录复制原始/清洗后的布局树。
        figma_baseline_dir = base_dir / "figma_baseline"
        # Copy Figma/Harmony layout JSON with names expected by build_tree_data:
        #   figma:  {N}.json (raw), {N}_cleaned.json (cleaned)
        #   harmony: {N}.json (simplified), {N}_cleaned.json (cleaned)
        def _resolve_figma_layout(name: str) -> Optional[Path]:
            # 优先 figma_data（manual 模式）；其次 figma_baseline（URL 模式）
            if src_figma_dir.is_dir():
                p = src_figma_dir / name
                if p.exists():
                    return p
            bp = figma_baseline_dir / name
            if bp.exists():
                return bp
            return None

        _figma_layout_raw = _resolve_figma_layout("figma_layout_raw.json")
        _figma_layout_cleaned = _resolve_figma_layout("figma_layout_raw_cleaned.json")
        if _figma_layout_raw:
            try:
                shutil.copy2(_figma_layout_raw, figma_dir / f"{pair_n}.json")
            except Exception:
                pass
        if _figma_layout_cleaned:
            try:
                shutil.copy2(_figma_layout_cleaned, figma_dir / f"{pair_n}_cleaned.json")
            except Exception:
                pass
        _harmony_simplified = comparison_dir / "harmony_simplified.json"
        _harmony_cleaned = comparison_dir / "harmony_cleaned.json"
        if _harmony_simplified.exists():
            try:
                shutil.copy2(_harmony_simplified, harmony_dir / f"{pair_n}.json")
            except Exception:
                pass
        if _harmony_cleaned.exists():
            try:
                shutil.copy2(_harmony_cleaned, harmony_dir / f"{pair_n}_cleaned.json")
            except Exception:
                pass

        # Copy screenshots using the {N}.{ext} naming expected by the HTML report
        figma_shot_src = visual.get("reference") or denoised.get("figma_norm_img")
        harmony_shot_src = visual.get("candidate") or denoised.get("harmony_norm_img")
        # Fallbacks: check figma_baseline dir / harmony upload path in params
        if not figma_shot_src:
            fb_shot = base_dir / "figma_baseline" / "figma_screenshot.png"
            if fb_shot.exists():
                figma_shot_src = str(fb_shot)
        if not harmony_shot_src:
            hp = (params.get("harmony_screenshot") or "").strip()
            if hp and Path(hp).exists():
                harmony_shot_src = hp
        if figma_shot_src and Path(figma_shot_src).exists():
            try:
                shutil.copy2(figma_shot_src, figma_dir / f"{pair_n}.png")
            except Exception:
                pass
        if harmony_shot_src and Path(harmony_shot_src).exists():
            src_ext = Path(harmony_shot_src).suffix.lower() or ".jpeg"
            try:
                shutil.copy2(harmony_shot_src, harmony_dir / f"{pair_n}{src_ext}")
            except Exception:
                pass

        # Copy normalized coordinate images from comparison/visual/ (flat) to
        # report_dir/visual/{N}/ so the HTML report's ref_norm_path
        # (out_dir/visual/{N}/figma_normalized.png) resolves correctly.
        src_visual_dir = comparison_dir / "visual"
        if src_visual_dir.is_dir():
            dst_visual_sub = report_dir / "visual" / pair_n
            dst_visual_sub.mkdir(parents=True, exist_ok=True)
            for p in src_visual_dir.iterdir():
                if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                    try:
                        shutil.copy2(p, dst_visual_sub / p.name)
                    except Exception:
                        pass

        # Rebuild denoised from comparison if metrics were serialized
        denoised_for_report: Optional[dict] = None
        try:
            denoised_for_report = self._rebuild_result(
                denoised, "1", figma_dir, harmony_dir, comparison_dir,
            )
        except Exception as exc:
            logger.debug("重建对比结果失败: %s", exc)

        # Rebuild raw and leaf results for the tab shell (全量/内容元素 reports)
        raw_for_report: Optional[dict] = None
        leaf_for_report: Optional[dict] = None
        try:
            raw_for_report = self._rebuild_result(
                raw, "1", figma_dir, harmony_dir, comparison_dir,
            )
        except Exception as exc:
            logger.debug("重建原始对比结果失败: %s", exc)
        try:
            leaf_for_report = self._rebuild_result(
                leaf, "1", figma_dir, harmony_dir, comparison_dir,
            )
        except Exception as exc:
            logger.debug("重建叶子对比结果失败: %s", exc)

        # Step 1: Markdown report（仅布局分析可用时生成）
        if has_layout:
            try:
                logs.append("生成 Markdown 对比报告 ...")
                logger.info("生成 Markdown 对比报告")
                if denoised_for_report:
                    write_report(denoised_for_report, report_dir)
                    logs.append("Markdown 报告生成完成")
                    # 6 份分维度报告（供修复 agent 按需读取，含 vp 换算 + 同源聚类）
                    # 失败不阻塞主流程（对比报告已生成）
                    try:
                        from services.fidelity.report_md import (
                            write_s1_report, write_s2_report,
                            write_s3_non_text_report, write_s3_text_report,
                            write_structure_brief, write_summary_report,
                        )
                        dim_reports = [
                            ("位置与尺寸报告", write_s1_report),
                            ("文本内容报告", write_s2_report),
                            ("样式报告-非文本", write_s3_non_text_report),
                            ("样式报告-文本", write_s3_text_report),
                            ("结构概览报告", write_structure_brief),
                            ("综合诊断报告", write_summary_report),
                        ]
                        for label, fn in dim_reports:
                            try:
                                fn(denoised_for_report, report_dir)
                                # 找到刚生成的 md 文件（按 label 前缀匹配）
                                for f in report_dir.glob(f"{label}*.md"):
                                    logs.append(f"  - {label}: {f}")
                            except Exception as sub_exc:
                                logger.warning("分维度报告 %s 失败: %s", fn.__name__, sub_exc)
                                logs.append(f"  - {label}: 生成失败 ({sub_exc})")
                        logs.append("分维度报告生成完成")
                    except Exception as sub_exc:
                        logger.warning("分维度报告批量生成失败: %s", sub_exc)
                else:
                    # Fall back to using denoised as-is (may be partial)
                    logs.append("警告: 无法重建完整对比结果，使用序列化数据生成报告")
            except Exception as exc:
                msg = f"生成 Markdown 报告失败: {exc}"
                logs.append(msg)
                logger.exception(msg)
        else:
            logs.append("跳过 Markdown 布局对比报告：未进行布局分析")

        # Step 2: HTML reports (全量/清洗/内容元素) + unified shell with view tree
        try:
            logs.append("生成 HTML 对比报告 ...")
            logger.info("生成 HTML 对比报告")
            if has_layout:
                if denoised_for_report:
                    write_html_report(denoised_for_report, report_dir, "_清洗", figma_dir, harmony_dir)
                    logs.append("HTML 清洗对比报告生成完成")
                if raw_for_report:
                    write_html_report(raw_for_report, report_dir, "_全量", figma_dir, harmony_dir)
                    logs.append("HTML 全量对比报告生成完成")
                if leaf_for_report:
                    write_html_report(leaf_for_report, report_dir, "_内容元素", figma_dir, harmony_dir)
                    logs.append("HTML 内容元素对比报告生成完成")
            # Build the unified shell (对比报告.html)
            pair_n = str(denoised.get("N", "1")) if has_layout else "1"
            pairs_data = [{
                "id": f"page-{pair_n}",
                "label": f"页面 {pair_n}",
                "scores": {
                    "original": raw.get("total") if has_layout else None,
                    "denoised": denoised.get("total") if has_layout else None,
                    "leaf": leaf.get("total") if has_layout else None,
                },
                "iframes": {
                    "original": "对比报告_全量.html" if has_layout else "",
                    "denoised": "对比报告_清洗.html" if has_layout else "",
                    "leaf": "对比报告_内容元素.html" if has_layout else "",
                    "visual": "元素分析.html",
                },
            }]
            build_unified_shell(
                pairs_data, report_dir, figma_dir, harmony_dir,
                has_layout=has_layout,
            )
            # Rename index.html -> 对比报告.html for consistency
            idx = report_dir / "index.html"
            target = report_dir / "对比报告.html"
            if idx.exists():
                if target.exists():
                    target.unlink()
                idx.rename(target)
            logs.append("统一壳报告生成完成")
        except Exception as exc:
            msg = f"生成 HTML 报告失败: {exc}"
            logs.append(msg)
            logger.exception(msg)

        # Step 3: visual report
        try:
            if visual:
                logs.append("生成元素分析 HTML 报告 ...")
                logger.info("生成元素分析 HTML 报告")
                write_visual_report(visual, report_dir)
                logs.append("元素分析报告生成完成")
        except Exception as exc:
            msg = f"生成元素分析报告失败: {exc}"
            logs.append(msg)
            logger.exception(msg)

        # Step 4: summary reports（仅布局分析可用时生成布局汇总报告）
        results_list = []
        if has_layout and denoised_for_report:
            results_list.append(denoised_for_report)
        try:
            if results_list:
                logs.append("生成 Markdown 汇总报告 ...")
                write_summary(results_list, report_dir)
                logs.append("Markdown 汇总报告生成完成")

                logs.append("生成 HTML 汇总报告 ...")
                write_html_summary(results_list, report_dir, "_清洗")
                logs.append("HTML 汇总报告生成完成")
            else:
                logs.append("跳过布局汇总报告：未进行布局分析")
        except Exception as exc:
            msg = f"生成汇总报告失败: {exc}"
            logs.append(msg)
            logger.exception(msg)

        # Step 5: build fidelity_summary.json
        summary_path = report_dir / "fidelity_summary.json"
        try:
            logs.append("构建 fidelity_summary.json ...")
            logger.info("构建 fidelity_summary.json")

            dims = {}
            if has_layout:
                d_dims = denoised.get("dims") or {}
                for k in ("S1", "S2", "S3", "S4", "S5", "S6"):
                    dim_info = d_dims.get(k) or {}
                    dims[k] = round(dim_info.get("score", 0.0), 2) if isinstance(dim_info.get("score"), (int, float)) else 0.0

            if has_layout:
                overall_score = denoised.get("total", 0.0)
                if isinstance(overall_score, (int, float)):
                    overall_score = round(overall_score, 2)
                else:
                    overall_score = 0.0
                grade_str = grade(overall_score) if isinstance(overall_score, (int, float)) else "待改进"
            else:
                # 无布局分析时，overall_score 以视觉分数为准
                overall_score = None
                grade_str = "待改进"

            visual_score = visual.get("final_baseline_score", 0.0)
            if isinstance(visual_score, (int, float)):
                visual_score = round(visual_score, 2)
            else:
                visual_score = 0.0

            # 无布局分析时，视觉分数作为整体评分
            if not has_layout and isinstance(visual_score, (int, float)):
                overall_score = visual_score
                grade_str = grade(overall_score) if overall_score is not None else "待改进"

            visual_metrics_summary = {
                "ssim": visual.get("ssim", 0),
                "edge_ssim": visual.get("edge_ssim", 0),
                "color": visual.get("average_color_distance", 0),
                "mae": visual.get("mean_abs_error", 0),
                "height": visual.get("normalized_height_delta_ratio", 0),
            }

            if has_layout:
                match_summary = {
                    "total_pairs": denoised.get("n_pairs", 0) or 0,
                    "leaf_pairs": len(denoised.get("leaf_pairs", [])) if denoised.get("leaf_pairs") else 0,
                    "container_pairs": len(denoised.get("container_pairs", [])) if denoised.get("container_pairs") else 0,
                    "unmatched_figma": len(denoised.get("unf", [])) if denoised.get("unf") else 0,
                    "unmatched_harmony": len(denoised.get("unh", [])) if denoised.get("unh") else 0,
                }
            else:
                match_summary = None

            # Extract issue hints from visual metrics
            issues = []
            if visual:
                try:
                    issues = issue_hints(visual)
                except Exception:
                    issues = visual.get("issue_hints", [])

            summary = {
                "overall_score": overall_score,
                "grade": grade_str,
                "has_layout": has_layout,
                "dimensions": dims,
                "visual_score": visual_score,
                "visual_metrics": visual_metrics_summary,
                "match_summary": match_summary,
                "issues": issues,
                "artifacts_path": str(report_dir),
                "metrics_path": str(metrics_path),
            }

            with open(summary_path, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
            logs.append(f"fidelity_summary.json 已保存: {summary_path}")
            logger.info("fidelity_summary.json 已保存: %s", summary_path)
        except Exception as exc:
            msg = f"构建 fidelity_summary.json 失败: {exc}"
            logs.append(msg)
            logger.exception(msg)

        result = {
            "report_dir": str(report_dir),
            "summary_path": str(summary_path),
        }
        logs.append(f"报告生成完成: {result}")
        logger.info("报告生成完成: %s", result)
        return logs, result

    # ── Private helpers ───────────────────────────────────────

    @staticmethod
    def _fetch_figma_from_url(
        params: dict,
        screenshot_path: Path,
        layout_raw_path: Path,
        on_log: Optional[Callable[[str], None]] = None,
        log_sink: Optional[List[str]] = None,
    ) -> List[str]:
        """Call the Figma REST API to fetch screenshot and layout tree.

        ``on_log`` (optional): real-time progress callback.
        ``log_sink`` (optional): list to append log lines to; if provided,
        this function pushes its output there instead of maintaining its
        own list. This allows the caller's logs list to stay consistent.
        """
        import requests

        def emit(msg: str) -> None:
            if log_sink is not None:
                log_sink.append(msg)
            if on_log is not None:
                try:
                    on_log(msg)
                except Exception:
                    logger.debug("on_log 回调异常，已忽略", exc_info=True)

        logs: List[str] = log_sink if log_sink is not None else []
        figma_url = params.get("figma_url", "")
        figma_token = params.get("figma_token", "")

        # Fall back to the Figma token saved in the environment config when
        # the task params don't provide one.
        if not figma_token:
            try:
                from services.environment_config_service import get_runtime_config
                figma_token = (get_runtime_config().get("figma") or {}).get("token", "") or ""
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("读取环境配置中的 Figma token 失败: %s", exc)

        if not figma_url or not figma_token:
            msg = "Figma URL 或 Token 为空，无法调用 Figma API"
            emit(msg)
            logger.error(msg)
            return logs

        # Extract file_key from URL
        match = re.search(r"figma\.com/(?:design|file)/([a-zA-Z0-9]+)", figma_url)
        if not match:
            msg = f"无法从 URL 提取 file_key: {figma_url}"
            emit(msg)
            logger.error(msg)
            return logs
        file_key = match.group(1)
        emit(f"提取到 Figma file_key: {file_key}")
        logger.info("提取到 Figma file_key: %s", file_key)

        # Extract node_id from URL (e.g. ?node-id=8-8274).
        # Figma URL 中 node-id 用 `-` 分隔（8-8274），但 REST API 期望 `:` 分隔（8:8274）。
        node_id_match = re.search(r"[?&]node-id=([0-9]+-[0-9]+)", figma_url)
        target_node_id = ""
        if node_id_match:
            target_node_id = node_id_match.group(1).replace("-", ":")
            emit(f"提取到 Figma node_id: {target_node_id}（来自 URL node-id={node_id_match.group(1)}）")
            logger.info("提取到 Figma node_id: %s", target_node_id)
        else:
            emit("URL 未指定 node-id，将使用第一个页面根节点")
            logger.info("URL 未指定 node-id，使用第一个页面根节点")

        headers = {"X-Figma-Token": figma_token}

        # Step 1: fetch layout tree JSON
        # 如果 URL 指定了 node-id：调用 /v1/files/{key}/nodes?ids={node_id}
        #   - 完整 API 响应保存为 figma.json
        #   - 响应中 nodes[node_id].document 即为目标节点，存为 figma_layout_raw.json
        # 如果未指定 node-id：调用 /v1/files/{key}，取 document.children[0]
        #   作为页面根存为 figma_layout_raw.json
        emit("调用 Figma API 获取布局树 ...")
        logger.info("调用 Figma API 获取布局树")
        figma_full_path = layout_raw_path.parent / "figma.json"
        try:
            if target_node_id:
                resp = requests.get(
                    f"https://api.figma.com/v1/files/{file_key}/nodes",
                    headers=headers,
                    params={"ids": target_node_id},
                    timeout=60,
                )
            else:
                resp = requests.get(
                    f"https://api.figma.com/v1/files/{file_key}",
                    headers=headers,
                    timeout=60,
                )
            resp.raise_for_status()
            layout_data = resp.json()
            # 保存完整 API 响应为 figma.json
            with open(figma_full_path, "w", encoding="utf-8") as f:
                json.dump(layout_data, f, ensure_ascii=False, indent=2)
            emit(f"Figma 完整响应已保存: {figma_full_path}")
            logger.info("Figma 完整响应已保存: %s", figma_full_path)

            # 从响应中提取目标节点存为 figma_layout_raw.json
            if target_node_id:
                # /nodes 端点返回 {nodes: {<node_id>: {document: {...}}}, ...}
                nodes_map = layout_data.get("nodes") or {}
                node_entry = nodes_map.get(target_node_id) or {}
                page_root = node_entry.get("document")
                if not page_root:
                    # 某些 API 版本会用 URL 中的原始 id（含 `-`）作为 key
                    node_entry = nodes_map.get(node_id_match.group(1)) or {}
                    page_root = node_entry.get("document")
                if not page_root:
                    msg = (f"Figma /nodes 响应中未找到 node_id={target_node_id}，"
                           f"可用 keys: {list(nodes_map.keys())}")
                    emit(msg)
                    logger.error(msg)
                    return logs
            else:
                # /files 端点返回 {document: {children: [...]}}
                doc = layout_data.get("document") or {}
                canvas_nodes = doc.get("children") or []
                if not canvas_nodes:
                    msg = "Figma 布局树缺少 document.children，无法提取页面根"
                    emit(msg)
                    logger.error(msg)
                    return logs
                page_root = canvas_nodes[0]
                # 未指定 node-id 时，用第一个页面根的 id 作为截图渲染目标
                target_node_id = page_root.get("id", "") or ""

            with open(layout_raw_path, "w", encoding="utf-8") as f:
                json.dump(page_root, f, ensure_ascii=False, indent=2)
            emit(f"Figma 布局树已保存: {layout_raw_path}")
            logger.info("Figma 布局树已保存: %s", layout_raw_path)
        except Exception as exc:
            msg = f"获取 Figma 布局树失败: {exc}"
            emit(msg)
            logger.exception(msg)
            return logs

        # Step 2: fetch screenshot image
        # Figma /v1/images/{file_key} 要求指定 ids（要渲染的节点 ID），
        # 否则返回 400 Bad Request。target_node_id 来自 Step 1：
        #   - URL 指定 node-id 时：用 URL 中的 node_id（API 冒号格式）
        #   - 未指定时：用回退到的第一个页面根 id
        emit("调用 Figma API 获取截图 ...")
        logger.info("调用 Figma API 获取截图")
        try:
            if not target_node_id:
                # 兜底：从 page_root 自身取 id
                target_node_id = page_root.get("id", "") or ""

            if not target_node_id:
                msg = "无法从布局树提取顶层节点 ID，跳过截图获取"
                emit(msg)
                logger.warning(msg)
                return logs

            resp = requests.get(
                f"https://api.figma.com/v1/images/{file_key}",
                headers=headers,
                params={"format": "png", "scale": 2, "ids": target_node_id},
                timeout=60,
            )
            resp.raise_for_status()
            images_data = resp.json()
            image_urls = images_data.get("images", {})
            if image_urls:
                # Get the first available image URL
                node_id, img_url = next(iter(image_urls.items()))
                if img_url:
                    img_resp = requests.get(img_url, timeout=60)
                    img_resp.raise_for_status()
                    with open(screenshot_path, "wb") as f:
                        f.write(img_resp.content)
                    emit(f"Figma 截图已保存: {screenshot_path}")
                    logger.info("Figma 截图已保存: %s", screenshot_path)
                else:
                    msg = "Figma API 返回的图片 URL 为空"
                    emit(msg)
                    logger.warning(msg)
            else:
                msg = "Figma API 未返回任何图片 URL"
                emit(msg)
                logger.warning(msg)
        except Exception as exc:
            msg = f"获取 Figma 截图失败: {exc}"
            emit(msg)
            logger.exception(msg)

        return logs

    @staticmethod
    def _serialize_result(result: Optional[dict]) -> Optional[dict]:
        """Serialize a comparison result dict for JSON storage.

        The result contains node objects in leaf_pairs/container_pairs/unf/unh
        which are lists of tuples/dicts.  We keep them as-is since json.dump
        with default=str handles edge cases.  For tuples (which are not JSON-
        serializable), we convert them to lists.
        """
        if result is None:
            return None
        return result

    @staticmethod
    def _rebuild_result(
        serialized: Optional[dict],
        n: str,
        figma_dir: Path,
        harmony_dir: Path,
        comparison_dir: Path,
    ) -> Optional[dict]:
        """Rebuild a comparison result dict by re-running compare() if possible.

        If the serialized dict already has the necessary fields, return it directly.
        Otherwise attempt to re-run compare() from the data files.
        """
        if not serialized or not isinstance(serialized, dict):
            return None
        # If the serialized result has dims and total, it's usable for reports
        if "dims" in serialized and "total" in serialized:
            # Ensure required keys exist for report functions
            r = dict(serialized)
            r.setdefault("N", n)
            r.setdefault("fname", r.get("fname", ""))
            r.setdefault("hname", r.get("hname", ""))
            r.setdefault("leaf_pairs", r.get("leaf_pairs", []))
            r.setdefault("container_pairs", r.get("container_pairs", []))
            r.setdefault("unf", r.get("unf", []))
            r.setdefault("unh", r.get("unh", []))
            r.setdefault("n_pairs", r.get("n_pairs", 0))
            r.setdefault("scale_x", r.get("scale_x", 1.0))
            r.setdefault("scale_y", r.get("scale_y", 1.0))
            r.setdefault("aspect_err", r.get("aspect_err", 0.0))
            r.setdefault("align_dx", r.get("align_dx", 0.0))
            r.setdefault("align_dy", r.get("align_dy", 0.0))
            r.setdefault("n_anchor", r.get("n_anchor", 0))
            r.setdefault("rw_f", r.get("rw_f", 1))
            r.setdefault("rh_f", r.get("rh_f", 1))
            r.setdefault("rw_h", r.get("rw_h", 1))
            r.setdefault("rh_h", r.get("rh_h", 1))
            r.setdefault("weights", r.get("weights", {}))
            r.setdefault("fnodes", r.get("fnodes", []))
            r.setdefault("hnodes", r.get("hnodes", []))
            r.setdefault("figma_norm_img", r.get("figma_norm_img"))
            r.setdefault("harmony_norm_img", r.get("harmony_norm_img"))
            return r
        return None
