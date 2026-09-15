"""截图收集工具测试：递归 screenPath 发现、mtime 排序、末态截图选取。"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from AutoTest.multi_device.screenshots import find_final_screenshot, list_all_screenshots


def write_shot(path: str, mtime_offset: float = 0.0) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"fake-jpeg-data")
    if mtime_offset:
        past = time.time() - mtime_offset
        os.utime(path, (past, past))


def test_finds_nested_screenshot_dirs(tmp_path):
    # main.py 会在 --report-dir 下再建时间戳子目录，截图在其 screenPath/ 中
    nested = tmp_path / "2026-09-11-10-00-00" / "screenPath" / "screenshot_x.jpeg"
    write_shot(str(nested))
    shots = list_all_screenshots(str(tmp_path))
    assert shots == [str(nested)]


def test_ignores_non_screenshot_files(tmp_path):
    shot = tmp_path / "screenPath" / "shot.jpeg"
    layout = tmp_path / "screenPath" / "layout_x.json"
    write_shot(str(shot))
    write_shot(str(layout))
    shots = list_all_screenshots(str(tmp_path))
    assert [os.path.basename(p) for p in shots] == ["shot.jpeg"]


def test_mtime_ordering_and_final(tmp_path):
    old = tmp_path / "screenPath" / "old.jpeg"
    new = tmp_path / "screenPath" / "new.jpeg"
    write_shot(str(old), mtime_offset=100)
    write_shot(str(new))
    shots = list_all_screenshots(str(tmp_path))
    assert shots[0].endswith("old.jpeg")
    assert shots[-1].endswith("new.jpeg")
    assert find_final_screenshot(str(tmp_path)).endswith("new.jpeg")


def test_missing_dir_returns_empty(tmp_path):
    assert list_all_screenshots(str(tmp_path)) == []
    assert find_final_screenshot(str(tmp_path)) is None
    assert list_all_screenshots(str(tmp_path / "not-exist")) == []
