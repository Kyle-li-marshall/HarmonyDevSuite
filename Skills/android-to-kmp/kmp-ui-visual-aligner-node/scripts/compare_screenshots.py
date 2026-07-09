#!/usr/bin/env python3
"""Compare two screenshots and write JSON metrics plus a visual diff image."""

from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Android reference screenshot")
    parser.add_argument("--target", required=True, help="KMP generated screenshot")
    parser.add_argument("--out-json", required=True, help="Output metrics JSON")
    parser.add_argument("--out-diff", required=True, help="Output diff PNG")
    parser.add_argument("--max-changed-pixel-ratio", type=float, default=0.03)
    parser.add_argument("--max-mean-delta", type=float, default=6.0)
    parser.add_argument("--delta-threshold", type=int, default=8)
    parser.add_argument("--resize-target", action="store_true", help="Resize target to source size before comparing")
    return parser.parse_args()


def fail_result(reason: str, source: Path, target: Path, args: argparse.Namespace) -> dict[str, Any]:
    return {
        "source_screenshot": str(source),
        "target_screenshot": str(target),
        "diff_image": str(Path(args.out_diff)),
        "status": "BLOCKED",
        "reason": reason,
        "thresholds": {
            "max_changed_pixel_ratio": args.max_changed_pixel_ratio,
            "max_mean_delta": args.max_mean_delta,
            "delta_threshold": args.delta_threshold,
        },
    }


def main() -> int:
    args = parse_args()
    source = Path(args.source).expanduser().resolve()
    target = Path(args.target).expanduser().resolve()
    out_json = Path(args.out_json).expanduser().resolve()
    out_diff = Path(args.out_diff).expanduser().resolve()
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_diff.parent.mkdir(parents=True, exist_ok=True)

    try:
        from PIL import Image, ImageChops
    except Exception as exc:  # pragma: no cover - environment dependent
        result = fail_result(f"Pillow is required for image comparison: {exc}", source, target, args)
        out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 2

    if not source.exists():
        result = fail_result("source screenshot does not exist", source, target, args)
        out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 2
    if not target.exists():
        result = fail_result("target screenshot does not exist", source, target, args)
        out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return 2

    source_img = Image.open(source).convert("RGBA")
    target_img = Image.open(target).convert("RGBA")

    original_target_size = target_img.size
    if source_img.size != target_img.size:
        if not args.resize_target:
            result = fail_result(
                f"dimension mismatch: source={source_img.size}, target={target_img.size}",
                source,
                target,
                args,
            )
            out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
            return 2
        target_img = target_img.resize(source_img.size)

    diff = ImageChops.difference(source_img, target_img)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        pixels = list(diff.getdata())
    total = len(pixels)
    changed = 0
    delta_sum = 0.0
    max_delta = 0

    for r, g, b, _a in pixels:
        pixel_delta = max(r, g, b)
        max_delta = max(max_delta, pixel_delta)
        delta_sum += (r + g + b) / 3.0
        if pixel_delta > args.delta_threshold:
            changed += 1

    changed_ratio = changed / total if total else 0.0
    mean_delta = delta_sum / total if total else 0.0

    # Amplify visual differences for review.
    amplified = diff.point(lambda value: min(255, value * 4))
    amplified.save(out_diff)

    status = "PASS"
    if changed_ratio > args.max_changed_pixel_ratio or mean_delta > args.max_mean_delta:
        status = "FAIL"

    result = {
        "source_screenshot": str(source),
        "target_screenshot": str(target),
        "diff_image": str(out_diff),
        "source_size": list(source_img.size),
        "target_size": list(original_target_size),
        "compared_size": list(source_img.size),
        "resized_target": bool(args.resize_target and original_target_size != source_img.size),
        "changed_pixel_ratio": changed_ratio,
        "mean_delta": mean_delta,
        "max_delta": max_delta,
        "thresholds": {
            "max_changed_pixel_ratio": args.max_changed_pixel_ratio,
            "max_mean_delta": args.max_mean_delta,
            "delta_threshold": args.delta_threshold,
        },
        "status": status,
    }
    out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
