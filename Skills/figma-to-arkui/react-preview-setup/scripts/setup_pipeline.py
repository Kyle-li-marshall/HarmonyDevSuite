#!/usr/bin/env python3
"""React 预览工程编排脚本（自包含，零 tools.* 依赖）。

提供四个子命令：
  prepare  — clone ReactDomeTemplate + 包装 JSX + 复制资源/元信息 + npm install
  build    — npm run build 构建验证
  capture  — 启动 dev server + Playwright 采集 + 关闭进程树
  all      — prepare → build → capture 全流程

设计原则：
  - 自包含：不依赖 Platform/backend/tools/ 下任何模块
  - 唯一外部依赖：Node.js + npm（工程自身依赖）
  - dev server 采集在同一条命令内启动→就绪→采集→关闭，不遗留进程
  - Windows 优先使用 msedge，回退 chrome/chromium
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

TEMPLATE_REPO = "https://gitcode.com/OpenHarmonyToolkitsPlaza/ReactDomeTemplate.git"
DEFAULT_VIEWPORT = {"width": 393, "height": 852}
DEV_PORT_RANGE = range(5173, 5181)
READY_TIMEOUT = 30


# ── 通用工具 ──────────────────────────────────────────────────


def _log(msg: str) -> None:
    print(f"[react-preview] {msg}", flush=True)


def _run(
    cmd: list[str] | str,
    *,
    cwd: Optional[Path] = None,
    timeout: Optional[float] = None,
    check: bool = True,
) -> tuple[int, str, str]:
    """运行命令，返回 (exit_code, stdout, stderr)。"""
    if isinstance(cmd, str):
        shell_cmd = cmd
    else:
        shell_cmd = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    _log(f"运行: {shell_cmd}")
    kwargs: dict = {
        "shell": True,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": str(cwd) if cwd else None,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    if timeout:
        kwargs["timeout"] = timeout
    try:
        result = subprocess.run(shell_cmd, **kwargs)
        if check and result.returncode != 0:
            _log(f"命令失败 (exit {result.returncode}): {result.stderr[:500]}")
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as exc:
        _log(f"命令超时 ({timeout}s): {exc}")
        return -1, "", str(exc)


def _read_text_no_bom(path: Path) -> str:
    """读取文本文件，剥离 UTF-8 BOM。"""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    return raw.decode("utf-8")


def _write_text_no_bom(path: Path, content: str) -> None:
    """写入 UTF-8 无 BOM 文本。"""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


# ── prepare: clone + 接入 + install ───────────────────────────


def _clone_template(target_dir: Path) -> bool:
    """clone ReactDomeTemplate 到 target_dir。"""
    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    code, _out, _err = _run(
        f'git clone "{TEMPLATE_REPO}" "{target_dir}"',
        timeout=120,
    )
    return code == 0 and target_dir.is_dir()


def _wrap_jsx(jsx_path: Path) -> str:
    """读取裸 JSX，包装为函数组件，返回包装后内容。"""
    content = _read_text_no_bom(jsx_path)
    # 检查是否已经是函数组件
    stripped = content.strip()
    if "export default" in stripped or "function FigmaComponent" in stripped:
        return content
    # 裸 DOM，包装
    wrapped = (
        "function FigmaComponent() {\n"
        "  return (\n"
        f"{content}\n"
        "  );\n"
        "}\n\n"
        "export default FigmaComponent;\n"
    )
    return wrapped


def _load_canvas_size(meta_path: Path) -> dict:
    """从 figma_meta.json 读取画布尺寸（不加载全文到内存）。"""
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        root = data.get("documents", [{}])[0].get("document", {})
        bbox = root.get("absoluteBoundingBox", {})
        w = int(bbox.get("width", DEFAULT_VIEWPORT["width"]))
        h = int(bbox.get("height", DEFAULT_VIEWPORT["height"]))
        return {"width": w, "height": h}
    except Exception:
        return dict(DEFAULT_VIEWPORT)


def cmd_prepare(args: argparse.Namespace) -> int:
    """clone + 包装 JSX + 复制资源/元信息 + npm install。"""
    jsx_path = Path(args.jsx).resolve()
    cache_path = Path(args.cache).resolve()
    meta_path = Path(args.metadata).resolve()
    target_dir = Path(args.target_dir).resolve()

    # 校验输入
    for name, p in [("jsx", jsx_path), ("cache", cache_path), ("metadata", meta_path)]:
        if not p.exists():
            _log(f"输入缺失: {name} = {p}")
            return 1

    _log(f"目标工程: {target_dir}")

    # 1. clone
    if not _clone_template(target_dir):
        _log("git clone 失败")
        return 1

    # 2. 包装 JSX
    fc_path = target_dir / "src" / "figma" / "FigmaComponent.jsx"
    fc_path.parent.mkdir(parents=True, exist_ok=True)
    wrapped = _wrap_jsx(jsx_path)
    _write_text_no_bom(fc_path, wrapped)
    _log(f"JSX 已包装写入: {fc_path} ({fc_path.stat().st_size} bytes)")

    # 3. 复制 .figma-to-code 资源
    cache_dst = target_dir / ".figma-to-code"
    if cache_dst.exists():
        shutil.rmtree(cache_dst)
    shutil.copytree(cache_path, cache_dst)
    asset_count = sum(1 for _ in cache_dst.rglob("*") if _.is_file())
    _log(f".figma-to-code 已复制: {asset_count} 个文件")

    # 4. 复制 figma_meta.json → public/figma-meta.json
    pub_dir = target_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    meta_dst = pub_dir / "figma-meta.json"
    shutil.copy2(meta_path, meta_dst)
    _log(f"figma-meta.json 已复制: {meta_dst.stat().st_size} bytes")

    # 5. npm install
    code, _out, _err = _run(
        "npm install --no-audit --no-fund",
        cwd=target_dir,
        timeout=120,
    )
    if code != 0:
        _log(f"npm install 失败 (exit {code})")
        return 1
    _log("npm install 完成")

    # 输出 result JSON
    result = {
        "project_path": str(target_dir),
        "jsx_path": str(fc_path),
        "cache_dir": str(cache_dst),
        "npm_installed": True,
    }
    if args.result_json:
        _write_text_no_bom(Path(args.result_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    _log("prepare 完成")
    return 0


# ── build: npm run build ──────────────────────────────────────


def cmd_build(args: argparse.Namespace) -> int:
    """npm run build 构建验证。"""
    project_dir = Path(args.project_dir).resolve()
    code, stdout, stderr = _run(
        "npm run build",
        cwd=project_dir,
        timeout=60,
        check=False,
    )
    dist_dir = project_dir / "dist"
    build_passed = code == 0 and dist_dir.is_dir()
    result = {
        "build_passed": build_passed,
        "build_exit_code": code,
        "build_dir": str(dist_dir) if build_passed else None,
        "build_stdout_tail": stdout[-500:] if stdout else "",
        "build_stderr_tail": stderr[-500:] if stderr else "",
    }
    if args.result_json:
        _write_text_no_bom(Path(args.result_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    if build_passed:
        _log(f"build 通过, dist: {dist_dir}")
    else:
        _log(f"build 失败 (exit {code})")
    return 0 if build_passed else 1


# ── capture: dev server + screenshot + kill ───────────────────


def _kill_port_holders() -> None:
    """清理 5173-5180 端口残留进程。"""
    if os.name == "nt":
        for port in DEV_PORT_RANGE:
            try:
                conns = subprocess.run(
                    f'netstat -ano | findstr ":{port} " | findstr "LISTENING"',
                    shell=True,
                    capture_output=True,
                    text=True,
                )
                for line in conns.stdout.strip().splitlines():
                    parts = line.split()
                    if len(parts) >= 5:
                        pid = parts[-1]
                        subprocess.run(f'taskkill /PID {pid} /T /F', shell=True, capture_output=True)
            except Exception:
                pass
    else:
        for port in DEV_PORT_RANGE:
            try:
                result = subprocess.run(
                    f'lsof -ti :{port}',
                    shell=True,
                    capture_output=True,
                    text=True,
                )
                pids = result.stdout.strip().split()
                for pid in pids:
                    if pid:
                        subprocess.run(f'kill {pid}', shell=True, capture_output=True)
            except Exception:
                pass


def _wait_dev_server(project_dir: Path) -> Optional[str]:
    """启动 dev server 并等待就绪，返回 URL。

    通过读取 dev server stdout 检测实际端口，避免误连到其他残留 server。
    """
    import re
    import threading
    import queue as queue_mod
    import urllib.request

    stdout_kwargs: dict = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
    if os.name == "nt":
        proc = subprocess.Popen(
            ["cmd", "/c", "npm run dev"],
            cwd=str(project_dir),
            **stdout_kwargs,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    else:
        proc = subprocess.Popen(
            ["npm", "run", "dev"],
            cwd=str(project_dir),
            **stdout_kwargs,
            start_new_session=True,
        )
    _log(f"dev server PID: {proc.pid}")

    # 后台线程读取 stdout，解析 Vite 输出的端口号
    line_queue: queue_mod.Queue = queue_mod.Queue()
    port_re = re.compile(r'localhost:(\d{4,5})')

    def _stdout_reader() -> None:
        try:
            for line in iter(proc.stdout.readline, b''):
                line_queue.put(line.decode("utf-8", errors="replace"))
        finally:
            proc.stdout.close()

    reader = threading.Thread(target=_stdout_reader, daemon=True)
    reader.start()

    detected_port: Optional[int] = None
    url = None

    for _ in range(READY_TIMEOUT):
        time.sleep(1)

        # 从 stdout 提取端口
        while not line_queue.empty():
            try:
                line = line_queue.get_nowait()
                m = port_re.search(line)
                if m:
                    p = int(m.group(1))
                    if p in DEV_PORT_RANGE:
                        detected_port = p
                        _log(f"从 dev server 输出检测到端口: {detected_port}")
            except Exception:
                break

        # 优先检测已知的端口
        ports_to_check = [detected_port] if detected_port else list(DEV_PORT_RANGE)
        for port in ports_to_check:
            if port is None:
                continue
            try:
                req = urllib.request.Request(f"http://localhost:{port}/")
                resp = urllib.request.urlopen(req, timeout=2)
                if resp.status == 200:
                    url = f"http://localhost:{port}/"
                    break
            except Exception:
                continue
        if url:
            break

    if not url:
        _log("dev server 未就绪")
        _kill_process_tree(proc.pid)
        return None
    _log(f"dev server 就绪: {url}")
    return url


def _kill_process_tree(pid: int) -> None:
    """终止整个进程树。"""
    if os.name == "nt":
        subprocess.run(f"taskkill /PID {pid} /T /F", shell=True, capture_output=True)
    else:
        try:
            import signal

            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except Exception:
            proc = subprocess.Popen(["kill", "-9", str(pid)])
            proc.wait()


def cmd_capture(args: argparse.Namespace) -> int:
    """启动 dev server + 采集 + 关闭进程树。"""
    project_dir = Path(args.project_dir).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else project_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    _kill_port_holders()

    url = _wait_dev_server(project_dir)
    if not url:
        return 1

    # 采集
    code, stdout, stderr = _run(
        f'npm run capture -- "{url}"',
        cwd=project_dir,
        timeout=120,
        check=False,
    )
    _log(f"capture exit: {code}")

    # 关闭 dev server
    # 重新探测端口找到 dev server 进程
    _kill_port_holders()

    if code != 0:
        _log(f"capture 失败: {stderr[:500]}")
        return 1

    # 复制产出
    copied = {}
    for name in ("page-screenshot-mobile.png", "layout-tree-arch-mobile.json", "layout-viewer.html"):
        src = project_dir / name
        if src.exists():
            dst = output_dir / name
            shutil.copy2(src, dst)
            copied[name] = dst.stat().st_size
            _log(f"复制 {name}: {copied[name]} bytes")

    # 将布局树 JSON 内联到 layout-viewer.html，使其支持 file:// 直接打开
    viewer_dst = output_dir / "layout-viewer.html"
    tree_dst = output_dir / "layout-tree-arch-mobile.json"
    if viewer_dst.exists() and tree_dst.exists():
        viewer_html = _read_text_no_bom(viewer_dst)
        tree_raw = _read_text_no_bom(tree_dst).strip()
        # 转义 </ 防止 HTML script 标签提前闭合
        tree_safe = tree_raw.replace("</", "<\\/")
        old_fetch = "fetch('./layout-tree-arch-mobile.json')\n    .then(r => r.json())"
        new_inline = f"Promise.resolve({tree_safe})"
        if old_fetch in viewer_html:
            viewer_html = viewer_html.replace(old_fetch, new_inline)
            _write_text_no_bom(viewer_dst, viewer_html)
            _log("layout-viewer.html 已内联 JSON, 支持 file:// 打开")
        else:
            _log("layout-viewer.html 未找到 fetch 调用, 跳过内联")

    result = {
        "capture_passed": code == 0,
        "preview_url": url,
        "screenshot": str(output_dir / "page-screenshot-mobile.png"),
        "layout_tree": str(output_dir / "layout-tree-arch-mobile.json"),
        "layout_viewer": str(output_dir / "layout-viewer.html"),
        "files_copied": copied,
    }
    if args.result_json:
        _write_text_no_bom(Path(args.result_json), json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    _log("capture 完成")
    return 0


# ── all: prepare → build → capture ───────────────────────────


def cmd_all(args: argparse.Namespace) -> int:
    """prepare → build → capture 全流程。"""
    project_dir = Path(args.target_dir).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else project_dir / "outputs"

    # prepare
    prep_args = argparse.Namespace(
        jsx=args.jsx,
        cache=args.cache,
        metadata=args.metadata,
        target_dir=args.target_dir,
        result_json=None,
    )
    if cmd_prepare(prep_args) != 0:
        return 1

    # build
    build_args = argparse.Namespace(
        project_dir=str(project_dir),
        result_json=None,
    )
    if cmd_build(build_args) != 0:
        _log("build 失败，请检查 JSX 语法或资源路径")
        return 1

    # capture
    cap_args = argparse.Namespace(
        project_dir=str(project_dir),
        output_dir=str(output_dir),
        result_json=args.result_json,
    )
    if cmd_capture(cap_args) != 0:
        return 1

    _log("全流程完成")
    return 0


# ── CLI ───────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(
        description="React 预览工程编排：clone + 接入 + build + capture"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # prepare
    p_prep = sub.add_parser("prepare", help="clone + 包装 JSX + 复制资源 + npm install")
    p_prep.add_argument("--jsx", required=True, help="上游 figma-fetch 产出的 jsx 路径")
    p_prep.add_argument("--cache", required=True, help=".figma-to-code 资源目录路径")
    p_prep.add_argument("--metadata", required=True, help="Figma 元信息 JSON 路径")
    p_prep.add_argument("--target-dir", required=True, help="React 工程目标目录")
    p_prep.add_argument("--result-json", default=None, help="结果 JSON 输出路径")

    # build
    p_build = sub.add_parser("build", help="npm run build 构建验证")
    p_build.add_argument("--project-dir", required=True, help="React 工程目录")
    p_build.add_argument("--result-json", default=None, help="结果 JSON 输出路径")

    # capture
    p_cap = sub.add_parser("capture", help="dev server + 采集 + 关闭")
    p_cap.add_argument("--project-dir", required=True, help="React 工程目录")
    p_cap.add_argument("--output-dir", default=None, help="采集产出目录（默认工程根目录）")
    p_cap.add_argument("--result-json", default=None, help="结果 JSON 输出路径")

    # all
    p_all = sub.add_parser("all", help="prepare → build → capture 全流程")
    p_all.add_argument("--jsx", required=True, help="上游 figma-fetch 产出的 jsx 路径")
    p_all.add_argument("--cache", required=True, help=".figma-to-code 资源目录路径")
    p_all.add_argument("--metadata", required=True, help="Figma 元信息 JSON 路径")
    p_all.add_argument("--target-dir", required=True, help="React 工程目标目录")
    p_all.add_argument("--output-dir", default=None, help="采集产出目录")
    p_all.add_argument("--result-json", default=None, help="结果 JSON 输出路径")

    args = parser.parse_args()

    if args.command == "prepare":
        return cmd_prepare(args)
    elif args.command == "build":
        return cmd_build(args)
    elif args.command == "capture":
        return cmd_capture(args)
    elif args.command == "all":
        return cmd_all(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())
