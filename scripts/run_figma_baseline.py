#!/usr/bin/env python3
"""figma-baseline 节点脚本 — 提取 Figma 参考截图和布局树。

两种模式：
  url 模式（--figma-url 非空）：调 anchor-d2c-mcp CLI 获取截图和元信息
  manual 模式（--figma-url 为空）：直接复制用户提供的截图和布局树

产物（写入 --out-dir 指定目录）：
  preview.png              — 参考截图
  figma_layout_tree.json    — Figma 布局树 JSON
  result.json               — 汇总信息
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Windows 控制台中文输出乱码修复
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')


def _write_result(out_dir: Path, mode: str, figma_url: str,
                  screenshot_src: str, tree_src: str) -> None:
    result = {
        "mode": mode,
        "figma_url": figma_url,
        "screenshot_source": screenshot_src,
        "layout_tree_source": tree_src,
        "preview_path": str(out_dir / "preview.png"),
        "figma_layout_tree_path": str(out_dir / "figma_layout_tree.json"),
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _run_manual(out_dir: Path, figma_screenshot: str, figma_layout_tree: str) -> int:
    print("[figma-baseline] manual 模式：复制用户文件")
    if not figma_screenshot:
        print("错误: manual 模式需要 --figma-screenshot", file=sys.stderr)
        return 1
    if not figma_layout_tree:
        print("错误: manual 模式需要 --figma-layout-tree", file=sys.stderr)
        return 1
    if not Path(figma_screenshot).is_file():
        print(f"错误: 截图文件不存在: {figma_screenshot}", file=sys.stderr)
        return 1
    if not Path(figma_layout_tree).is_file():
        print(f"错误: 布局树文件不存在: {figma_layout_tree}", file=sys.stderr)
        return 1
    shutil.copy2(figma_screenshot, out_dir / "preview.png")
    shutil.copy2(figma_layout_tree, out_dir / "figma_layout_tree.json")
    _write_result(out_dir, "manual", "", figma_screenshot, figma_layout_tree)
    print("[figma-baseline] manual 模式完成")
    return 0


def _ensure_anchor_d2c_mcp() -> bool:
    """确保 anchor-d2c-mcp CLI 可用，不可用时尝试安装。"""
    try:
        subprocess.run(
            "anchor-d2c-mcp --help",
            shell=True, capture_output=True, check=False, timeout=10,
        )
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    print("[figma-baseline] anchor-d2c-mcp 未安装，尝试安装...")
    try:
        subprocess.run(
            "npm install -g anchor-d2c-mcp",
            shell=True, check=True, timeout=120,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"错误: anchor-d2c-mcp 安装失败: {exc}", file=sys.stderr)
        return False
    try:
        subprocess.run(
            "anchor-d2c-mcp --help",
            shell=True, capture_output=True, check=False, timeout=10,
        )
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _find_file(root: Path, pattern: str) -> Path | None:
    """在 root 下按 glob pattern 查找第一个匹配文件。"""
    matches = list(root.glob(pattern))
    return matches[0] if matches else None


def _convert_meta_to_layout_tree(meta_src: Path, dest: Path) -> None:
    """从 anchor-d2c-mcp 缓存提取 document 节点树，写入 figma_layout_tree.json。

    anchor-d2c-mcp 缓存: {fileKey, documents:[{nodeId, document:{...}}]}
    输出格式（与 manual 模式一致）: 直接是 document 节点树对象
      {id, name, type, scrollBehavior, children: [...]}
    下游 figma_cleaner.clean_layout_tree 无 nodes key 时会把整个 JSON
    当 document 节点处理，与 manual 模式行为一致。
    """
    with open(meta_src, "r", encoding="utf-8") as f:
        data = json.load(f)
    documents = data.get("documents", [])
    if documents and isinstance(documents[0], dict) and "document" in documents[0]:
        tree = documents[0]["document"]
    else:
        tree = data
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(tree, f, ensure_ascii=False, indent=2)


def _run_url(out_dir: Path, figma_url: str) -> int:
    print(f"[figma-baseline] url 模式：调 anchor-d2c-mcp CLI")

    if not os.environ.get("FIGMA_ACCESS_TOKEN"):
        print("错误: FIGMA_ACCESS_TOKEN 未设置", file=sys.stderr)
        return 1

    if not _ensure_anchor_d2c_mcp():
        return 1

    # 获取截图
    print("[figma-baseline] 获取截图...")
    screenshot_result = subprocess.run(
        f'anchor-d2c-mcp screenshot "{figma_url}" '
        f'--workspace-root "{out_dir}" --scale 2',
        shell=True, capture_output=True, text=True, timeout=300,
    )
    if screenshot_result.returncode != 0:
        print(f"错误: 获取截图失败: {screenshot_result.stderr}", file=sys.stderr)
        return 1

    # 获取 JSX（同时会缓存元信息）
    print("[figma-baseline] 获取 JSX 和元信息...")
    convert_result = subprocess.run(
        f'anchor-d2c-mcp convert "{figma_url}" '
        f'--workspace-root "{out_dir}" '
        f'--framework Tailwind --generation-mode jsx',
        shell=True, capture_output=True, text=True, timeout=300,
    )
    if convert_result.returncode != 0:
        print(f"错误: 获取 JSX 失败: {convert_result.stderr}", file=sys.stderr)
        return 1

    # 复制截图到 outputs 根目录
    cache_dir = out_dir / ".figma-to-code" / "cache"
    preview_src = _find_file(cache_dir / "screenshot", "**/preview_2x.png")
    if preview_src is None or not preview_src.is_file():
        print("错误: 找不到截图文件 preview_2x.png", file=sys.stderr)
        return 1
    shutil.copy2(preview_src, out_dir / "preview.png")

    # 复制元信息 JSON 到 outputs 根目录（作为布局树）
    # anchor-d2c-mcp 缓存格式为 {fileKey, documents:[{nodeId, document}]}
    # 下游 figma_cleaner 期望 Figma /nodes API 格式 {nodes:{nodeId:{document}}}
    meta_src = _find_file(cache_dir / "rest" / "nodes", "**/*.json")
    if meta_src is None or not meta_src.is_file():
        print("错误: 找不到元信息 JSON 文件", file=sys.stderr)
        return 1
    _convert_meta_to_layout_tree(meta_src, out_dir / "figma_layout_tree.json")

    _write_result(out_dir, "url", figma_url, str(preview_src), str(meta_src))
    print("[figma-baseline] url 模式完成")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figma-url", default="", help="Figma URL（url 模式）")
    parser.add_argument("--figma-screenshot", default="", help="Figma 截图路径（manual 模式）")
    parser.add_argument("--figma-layout-tree", default="", help="Figma 布局树路径（manual 模式）")
    parser.add_argument("--out-dir", required=True, help="输出目录（节点 outputs 目录绝对路径）")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.figma_url:
        return _run_url(out_dir, args.figma_url)
    else:
        return _run_manual(out_dir, args.figma_screenshot, args.figma_layout_tree)


if __name__ == "__main__":
    sys.exit(main())
