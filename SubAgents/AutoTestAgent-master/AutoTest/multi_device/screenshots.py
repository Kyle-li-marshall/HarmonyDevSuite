"""多设备执行截图收集工具。

段执行报告目录结构遵循 ReportGenerator 约定：main.py 会在 ``--report-dir``
下再创建时间戳子目录，截图落盘在其 ``screenPath/`` 中。因此截图收集必须
递归查找 ``**/screenPath/*``。

编排循环在每个段执行完成后：

- 成功段：取 mtime 最新的 1 张作为末态截图回传总体 Planner；
- 失败段：全量截图链保留在报告中供归因（Planner 不消费，用例已判 FAIL）。
"""

from __future__ import annotations

import os

SCREENSHOT_DIRNAME = "screenPath"
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")


def list_all_screenshots(report_dir: str) -> list[str]:
    """递归查找报告目录下 screenPath 子目录中的截图，按 mtime 升序返回。"""
    if not os.path.isdir(report_dir):
        return []
    entries: list[tuple[float, str]] = []
    for root, dirs, _files in os.walk(report_dir):
        if os.path.basename(root) != SCREENSHOT_DIRNAME:
            continue
        dirs[:] = []  # screenPath 下不再递归
        for name in os.listdir(root):
            path = os.path.join(root, name)
            if not os.path.isfile(path):
                continue
            if not name.lower().endswith(IMAGE_EXTENSIONS):
                continue
            try:
                entries.append((os.path.getmtime(path), path))
            except OSError:
                continue
    entries.sort(key=lambda item: item[0])
    return [path for _, path in entries]


def find_final_screenshot(report_dir: str) -> str | None:
    """取报告目录中 mtime 最新的截图作为末态截图。"""
    screenshots = list_all_screenshots(report_dir)
    return screenshots[-1] if screenshots else None
