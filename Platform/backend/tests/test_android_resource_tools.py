from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.android_resource_tools import (
    audit_referenced_media,
    convert_vector_drawable,
    repair_empty_vectors,
    svg_has_drawing_content,
)


class AndroidResourceToolsTests(unittest.TestCase):
    def test_namespaced_vector_attributes_produce_non_empty_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "icon.xml"
            source.write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="24dp" android:height="24dp"
                    android:viewportWidth="24" android:viewportHeight="24">
                  <path android:fillColor="#FF112233" android:pathData="M0,0h24v24z"/>
                </vector>""",
                encoding="utf-8",
            )
            svg = convert_vector_drawable(source)
            self.assertIn('viewBox="0 0 24 24"', svg)
            self.assertIn('d="M0,0h24v24z"', svg)
            self.assertIn('fill="#112233"', svg)

    def test_repair_only_overwrites_empty_same_name_vectors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            android_res = root / "res"
            drawable = android_res / "drawable"
            values_night = android_res / "values-night"
            media = root / "media"
            drawable.mkdir(parents=True)
            values_night.mkdir(parents=True)
            media.mkdir()
            (values_night / "colors.xml").write_text(
                '<resources><color name="icon_tint">@android:color/white</color></resources>',
                encoding="utf-8",
            )
            (drawable / "icon.xml").write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="24dp" android:height="24dp"
                    android:viewportWidth="24" android:viewportHeight="24"
                    android:tint="@color/icon_tint">
                  <path android:fillColor="#FF000000" android:pathData="M1,1h22v22z"/>
                </vector>""",
                encoding="utf-8",
            )
            target = media / "icon.svg"
            target.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"></svg>',
                encoding="utf-8",
            )

            result = repair_empty_vectors(android_res, media, qualifier="night")

            self.assertEqual(["icon"], result["repaired"])
            self.assertEqual(0, result["empty_after"])
            self.assertTrue(svg_has_drawing_content(target))
            self.assertIn('fill="#FFFFFF"', target.read_text(encoding="utf-8"))

    def test_theme_tint_uses_qualified_default_icon_tint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "icon.xml"
            source.write_text(
                """<vector xmlns:android="http://schemas.android.com/apk/res/android"
                    android:width="24dp" android:height="24dp"
                    android:viewportWidth="24" android:viewportHeight="24"
                    android:tint="?attr/colorControlNormal">
                  <path android:fillColor="@android:color/black" android:pathData="M1,1h22v22z"/>
                </vector>""",
                encoding="utf-8",
            )
            svg = convert_vector_drawable(source, {"defaultIconTint": "#FFFFFFFF"})
            self.assertIn('fill="#FFFFFF"', svg)

    def test_audit_reports_only_referenced_missing_or_empty_media(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ets_root = root / "ets"
            media = root / "media"
            ets_root.mkdir()
            media.mkdir()
            (ets_root / "Page.ets").write_text(
                """Image($r('app.media.good'))\n"
                "Image($r('app.media.empty'))\n"
                "Image($r('app.media.missing'))""",
                encoding="utf-8",
            )
            (media / "good.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0,0h1v1z"/></svg>',
                encoding="utf-8",
            )
            (media / "empty.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                encoding="utf-8",
            )
            (media / "unused-empty.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                encoding="utf-8",
            )

            result = audit_referenced_media(ets_root, media)

            self.assertEqual(
                [{"name": "missing", "referenced_in": ["Page.ets"]}],
                result["missing_referenced_media"],
            )
            self.assertEqual(
                [{"name": "empty", "referenced_in": ["Page.ets"]}],
                result["empty_referenced_svg"],
            )


if __name__ == "__main__":
    unittest.main()
