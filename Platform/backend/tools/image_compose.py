"""Scenario-agnostic image composition helpers.

Provides low-level, dependency-light operations for reading image dimensions
and composing multiple screenshots into a labelled contact sheet. Pillow is
used when available; otherwise the module falls back to a minimal PNG-header
parser for dimensions only.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

try:
    from PIL import Image, ImageDraw  # type: ignore

    _PILLOW_AVAILABLE = True
except Exception:  # pragma: no cover - exercised only when Pillow missing
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    _PILLOW_AVAILABLE = False


@dataclass(frozen=True)
class ImageInfo:
    width: int
    height: int


def read_image_info(path: Path) -> ImageInfo:
    """Return image pixel dimensions without loading the full image.

    Uses Pillow when available; otherwise parses PNG/JPEG headers.
    """
    path = Path(path)
    if _PILLOW_AVAILABLE:
        with Image.open(path) as img:  # type: ignore[union-attr]
            return ImageInfo(width=img.width, height=img.height)
    return _read_dimensions_from_header(path)


def _read_dimensions_from_header(path: Path) -> ImageInfo:
    """Minimal PNG/JPEG dimension parser used when Pillow is unavailable."""
    with path.open("rb") as fh:
        header = fh.read(32)
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        # PNG: IHDR starts at byte 16; width and height are 4-byte big-endian
        width = struct.unpack(">I", header[16:20])[0]
        height = struct.unpack(">I", header[20:24])[0]
        return ImageInfo(width=width, height=height)
    if header[:3] == b"\xff\xd8\xff":
        # JPEG: scan SOF0/SOF2 markers
        return _read_jpeg_dimensions(path)
    raise ValueError(f"unsupported image format for dimensions: {path}")


def _read_jpeg_dimensions(path: Path) -> ImageInfo:
    with path.open("rb") as fh:
        fh.read(2)  # SOI
        while True:
            marker = fh.read(2)
            if len(marker) < 2:
                break
            if marker[0] != 0xFF:
                continue
            if marker[1] in (0xC0, 0xC2):
                fh.read(3)  # length + precision
                height = struct.unpack(">H", fh.read(2))[0]
                width = struct.unpack(">H", fh.read(2))[0]
                return ImageInfo(width=width, height=height)
            else:
                length = struct.unpack(">H", fh.read(2))[0]
                fh.read(length - 2)
    raise ValueError(f"could not parse JPEG dimensions: {path}")


def compose_contact_sheet(
    images: Sequence[Path],
    labels: Sequence[str],
    output_path: Path,
    *,
    gap: int = 16,
    label_bar_height: int = 32,
    background: str = "#FFFFFF",
    label_color: str = "#000000",
) -> Path:
    """Compose screenshots vertically with a labelled bar above each image.

    Each entry in ``images`` is paired with a label from ``labels`` (e.g.
    "第 1 轮"). Requires Pillow; raises if Pillow is unavailable.
    """
    if not _PILLOW_AVAILABLE:
        raise RuntimeError("Pillow is required for compose_contact_sheet")
    if len(images) != len(labels):
        raise ValueError("images and labels must have the same length")
    if not images:
        raise ValueError("at least one image is required")

    images = [Path(p) for p in images]
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    opened = [Image.open(p).convert("RGB") for p in images]  # type: ignore[union-attr]
    max_width = max(img.width for img in opened)
    total_height = sum(
        img.height + label_bar_height for img in opened
    ) + gap * (len(opened) - 1)

    sheet = Image.new(  # type: ignore[union-attr]
        "RGB", (max_width, total_height), background
    )
    draw = ImageDraw.Draw(sheet)  # type: ignore[union-attr]

    y = 0
    for img, label in zip(opened, labels):
        # Label bar
        draw.rectangle(
            [(0, y), (max_width, y + label_bar_height)], fill=background
        )
        font = _load_font(int(label_bar_height * 0.7))
        # 把分辨率追加到标签（如 "第 1 轮  (786×1704)"）
        full_label = f"{label}  ({img.width}×{img.height})"
        # Center the label text in the bar
        text_bbox = draw.textbbox((0, 0), full_label, font=font)
        text_w = text_bbox[2] - text_bbox[0]
        text_h = text_bbox[3] - text_bbox[1]
        text_x = (max_width - text_w) // 2
        text_y = y + (label_bar_height - text_h) // 2
        draw.text((text_x, text_y), full_label, fill=label_color, font=font)
        y += label_bar_height
        # Image
        sheet.paste(img, (0, y))
        y += img.height + gap

    sheet.save(output_path)
    for img in opened:
        img.close()
    return output_path


def _load_font(size: int):
    """Load a default font; falls back to Pillow's bitmap font."""
    if not _PILLOW_AVAILABLE:
        return None
    try:
        from PIL import ImageFont  # type: ignore
        import sys

        # Platform-specific CJK-capable font candidates
        if sys.platform == "win32":
            candidates = (
                "C:/Windows/Fonts/msyh.ttc",
                "C:/Windows/Fonts/simhei.ttf",
                "C:/Windows/Fonts/arial.ttf",
            )
        elif sys.platform == "darwin":
            candidates = (
                "/System/Library/Fonts/PingFang.ttc",
                "/System/Library/Fonts/STHeiti Light.ttc",
                "/Library/Fonts/Arial Unicode.ttf",
            )
        else:
            candidates = (
                "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            )
        for candidate in candidates:
            try:
                return ImageFont.truetype(candidate, size=size)
            except (OSError, IOError):
                continue
        return ImageFont.load_default()
    except Exception:
        return None


def build_round_label(round_number: int) -> str:
    """Build a human-readable round label for contact sheets."""
    return f"第 {round_number} 轮"
