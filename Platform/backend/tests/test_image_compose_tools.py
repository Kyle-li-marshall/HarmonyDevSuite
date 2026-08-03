"""Contract tests for the scenario-agnostic image composition helpers."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from tools.image_compose import (  # noqa: E402
    ImageInfo,
    build_round_label,
    compose_contact_sheet,
    read_image_info,
)


def _make_png(path: Path, width: int, height: int) -> Path:
    """Write a minimal valid PNG of the given pixel dimensions."""
    # Minimal 1x1 transparent PNG; we synthesise a header-only PNG that Pillow
    # treats as the requested size via the IHDR, even with no pixel data.
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00"
    import zlib

    ihdr_chunk = _chunk(b"IHDR", ihdr_data)
    # One empty IDAT chunk so decoders accept the file.
    idat_data = zlib.compress(b"")
    idat_chunk = _chunk(b"IDAT", idat_data)
    iend_chunk = _chunk(b"IEND", b"")
    with path.open("wb") as fh:
        fh.write(signature + ihdr_chunk + idat_chunk + iend_chunk)
    return path


def _chunk(kind: bytes, data: bytes) -> bytes:
    import zlib

    length = struct.pack(">I", len(data))
    ctype = kind
    crc = struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return length + ctype + data + crc


class ReadImageInfoTests(unittest.TestCase):
    def test_reads_png_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            png = _make_png(Path(tmp) / "a.png", 720, 1560)
            info = read_image_info(png)
        self.assertEqual(info, ImageInfo(width=720, height=1560))

    def test_raises_on_unsupported_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.bin"
            p.write_bytes(b"\x00" * 32)
            # Pillow raises UnidentifiedImageError (subclass of Exception);
            # the header parser raises ValueError. Either is acceptable as
            # long as it is not silently accepted.
            with self.assertRaises(Exception):
                read_image_info(p)


class BuildRoundLabelTests(unittest.TestCase):
    def test_label_format(self):
        self.assertEqual(build_round_label(1), "第 1 轮")
        self.assertEqual(build_round_label(3), "第 3 轮")


class ComposeContactSheetTests(unittest.TestCase):
    def test_requires_pillow(self):
        # Skip-style guard: if Pillow unavailable the call must raise a clear
        # RuntimeError, not an ImportError buried inside.
        try:
            import PIL  # noqa: F401
        except Exception:
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(RuntimeError):
                    compose_contact_sheet(
                        [], [], Path(tmp) / "out.png"
                    )
            return

    def test_mismatched_lengths_raise(self):
        try:
            import PIL  # noqa: F401
        except Exception:
            return
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                compose_contact_sheet(
                    [Path(tmp) / "a.png"],
                    [],
                    Path(tmp) / "out.png",
                )

    def test_empty_images_raise(self):
        try:
            import PIL  # noqa: F401
        except Exception:
            return
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                compose_contact_sheet(
                    [], [], Path(tmp) / "out.png"
                )

    def test_composes_two_images_with_labels(self):
        try:
            import PIL  # noqa: F401
        except Exception:
            return
        from PIL import Image  # type: ignore

        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a.png"
            b = Path(tmp) / "b.png"
            Image.new("RGB", (100, 50), "red").save(a)
            Image.new("RGB", (100, 50), "blue").save(b)
            out = compose_contact_sheet(
                [a, b],
                [build_round_label(1), build_round_label(2)],
                Path(tmp) / "sheet.png",
            )
            self.assertTrue(out.is_file())
            with Image.open(out) as sheet:
                # Total width = 2 * 100 + gap; height = 50 + label_bar
                self.assertEqual(sheet.width, 216)
                self.assertGreater(sheet.height, 50)
                self.assertLess(sheet.height, 100)


if __name__ == "__main__":
    unittest.main()
