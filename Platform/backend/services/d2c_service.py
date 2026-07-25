"""Platform-side service for Figma-to-ArkUI D2C scenario.

Provides:
  - fetch_figma_design: Call anchor-d2c-mcp to get Figma screenshot + React JSX + layout tree
  - prepare_react_preview: Create a Vite+React+Tailwind project with the MCP-generated JSX
  - prepare_arkui_shell: Clone the ArkUI shell project (with InspectorTreeDumper)
  - build_project: Call deveco-mcp to build the HarmonyOS project
  - fetch_harmony_output: Pull screenshot + Inspector Tree from device via hdc
  - score_fidelity: Reuse FidelityService for comparison analysis + report generation
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Constants
MAX_BUILD_ROUNDS = 3
MAX_FIDELITY_ROUNDS = 3


def _spawn(command: List[str], **kwargs):
    """Cross-platform subprocess spawn helper.

    On Windows, `npm`/`npx` are `.cmd` shims that `create_subprocess_exec`
    cannot find directly (WinError 2). We resolve the executable path via
    `shutil.which`; if that fails on Windows, we fall back to shell mode.

    When a new process group is requested (via `creationflags`), Windows
    spawns the process in its own group so that the entire tree can be
    terminated later via `kill_process_tree`.
    """
    from services.mcp_client import _resolve_command
    resolved_cmd, use_shell, creationflags = _resolve_command(command)
    # On Windows, run the process in a new process group so that we can
    # later kill the whole tree (npm.cmd spawns a child node.exe that
    # survives kill() on the parent alone).
    if sys.platform == "win32":
        base_flags = creationflags or 0
        creationflags = base_flags | subprocess.CREATE_NEW_PROCESS_GROUP
        kwargs.setdefault("creationflags", creationflags)
    else:
        kwargs.setdefault("start_new_session", True)
    if use_shell:
        return asyncio.create_subprocess_shell(
            " ".join(resolved_cmd), **kwargs,
        )
    return asyncio.create_subprocess_exec(*resolved_cmd, **kwargs)


async def kill_process_tree(proc: asyncio.subprocess.Process, timeout: float = 5.0) -> None:
    """Terminate a subprocess AND its children.

    On Windows, `npm run dev` launches a `.cmd` shim that spawns a child
    `node.exe` (the actual Vite server). Calling `proc.kill()` only kills
    the top-level shim; the node.exe process survives and holds port
    5173. `taskkill /T /F` walks the process tree and kills every
    descendant, so the Vite server is properly released.
    """
    if proc.returncode is not None:
        return
    try:
        if sys.platform == "win32":
            # /T = tree (include children), /F = force
            tk = await asyncio.create_subprocess_exec(
                "taskkill", "/PID", str(proc.pid), "/T", "/F",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(tk.wait(), timeout=timeout)
        else:
            # POSIX: send SIGTERM to the whole process group.
            try:
                os.killpg(os.getpgid(proc.pid), subprocess.SIGTERM)
            except ProcessLookupError:
                pass
        # Reap the top-level proc so we don't leave a zombie.
        await asyncio.wait_for(proc.wait(), timeout=timeout)
    except Exception:
        # Last-resort: try a direct kill on the parent process.
        try:
            proc.kill()
        except Exception:
            pass


FIDELITY_THRESHOLD = 80
HDC_RETRY_COUNT = 3
REACT_DEV_PORT = 5173
BUNDLE_NAME = "com.example.myapplication"


# ─── hvigor output parsing ────────────────────────────────────────
# The DevEco MCP `build_project` tool wraps hvigor output in a plain
# text string (content[0].text + isError=true) rather than a structured
# JSON object. These helpers turn that text into the structured error
# records the arkui-build-fix Agent consumes.

# hvigor markers that indicate a build failure even if isError wasn't
# set by the MCP server (defense-in-depth).
_HVIGOR_FAILURE_MARKERS = (
    "BUILD FAILED",
    "hvigor ERROR:",
    "COMPILE RESULT:FAIL",
    "ArkTS Compiler Error",
)

# Matches hvigor error blocks like:
#   1 ERROR: 10505001 ArkTS Compiler Error
#   Error Message: Declaration or statement expected. At File: <path>:<line>:<col>
#
# NOTE: file paths in hvigor output use forward slashes and contain a
# drive-letter colon (e.g. "D:/harmony_suit_workspace/.../Index.ets"), so
# we can't use `[^:]+` for the file group — that would stop at the first
# colon. Instead we use a lazy `.+?` and anchor on `:<digits>:<digits>`
# at end-of-line via MULTILINE so the file group only ends at the last
# `:line:col` on that line.
_HVIGOR_ERROR_RE = re.compile(
    r"\d+\s+ERROR:\s+(?P<code>\S+)\s+(?P<title>.+?)\s*\n"
    r"\s*Error Message:\s*(?P<message>.+?)\s+At File:\s*(?P<file>.+?):(?P<line>\d+):(?P<col>\d+)\s*$",
    re.DOTALL | re.MULTILINE,
)

# Matches hvigor warning blocks like:
#   1 WARN: ArkTS:WARN File: <path>:<line>:<col>
#    <indented message lines>
_HVIGOR_WARN_RE = re.compile(
    r"\d+\s+WARN:\s+ArkTS:WARN\s+File:\s*(?P<file>.+?):(?P<line>\d+):(?P<col>\d+)\s*\n"
    r"(?P<message>(?:[ \t]+.*\n?)+)",
    re.MULTILINE,
)


def _has_hvigor_failure_markers(text: str) -> bool:
    """Quick check: does this hvigor output text indicate a failure?"""
    if not text:
        return False
    return any(marker in text for marker in _HVIGOR_FAILURE_MARKERS)


def _parse_hvigor_text_errors(text: str) -> Dict[str, Any]:
    """Parse the hvigor text output from `build_project` into structured errors.

    Returns a dict with `errors` (list of {file,line,col,severity,code,message,
    suggestion}) and `warnings` (same shape, severity=warning).
    """
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    if not isinstance(text, str) or not text:
        return {"errors": errors, "warnings": warnings}

    # Errors (ERROR: blocks)
    for m in _HVIGOR_ERROR_RE.finditer(text):
        errors.append({
            "file": m.group("file").strip(),
            "line": int(m.group("line") or 0),
            "col": int(m.group("col") or 0),
            "severity": "error",
            "code": m.group("code").strip(),
            "message": (m.group("message") or "").strip().rstrip("."),
            "suggestion": "",
        })

    # Warnings (WARN: blocks)
    for m in _HVIGOR_WARN_RE.finditer(text):
        raw_msg = (m.group("message") or "").strip()
        # Collapse multi-line indented messages into a single line.
        msg = " ".join(line.strip() for line in raw_msg.splitlines() if line.strip())
        warnings.append({
            "file": m.group("file").strip(),
            "line": int(m.group("line") or 0),
            "col": int(m.group("col") or 0),
            "severity": "warning",
            "code": "ArkTS:WARN",
            "message": msg,
            "suggestion": "",
        })

    # If we saw "BUILD FAILED" but no structured ERROR: blocks, surface a
    # catch-all so the Agent still gets a fixable error. Pull a few lines
    # of context around "BUILD FAILED" to help diagnosis.
    if not errors and "BUILD FAILED" in text:
        idx = text.find("BUILD FAILED")
        snippet = text[max(0, idx - 400):idx + 200]
        errors.append({
            "file": "", "line": 0, "col": 0,
            "severity": "error", "code": "",
            "message": f"hvigor BUILD FAILED. Context:\n{snippet}",
            "suggestion": "",
        })

    return {"errors": errors, "warnings": warnings}


class D2cFigmaService:
    """Platform-side service for Figma-to-ArkUI D2C scenario."""

    def __init__(
        self,
        task_supervisor=None,
        task_id: Optional[str] = None,
        node_id: Optional[str] = None,
    ) -> None:
        self._task_supervisor = task_supervisor
        self._task_id = task_id
        self._node_id = node_id

    def _mcp_client(self):
        from services.mcp_client import McpStdioClient

        if self._task_supervisor is None or not self._task_id:
            return McpStdioClient()
        return McpStdioClient(
            task_supervisor=self._task_supervisor,
            task_id=self._task_id,
            node_id=self._node_id,
        )

    async def _spawn_command(self, command: List[str], name: str, **kwargs):
        spawn_task = asyncio.create_task(_spawn(command, **kwargs))
        try:
            proc = await asyncio.shield(spawn_task)
        except asyncio.CancelledError:
            proc = await spawn_task
            if self._task_supervisor is not None and self._task_id:
                self._task_supervisor.register_pid(
                    self._task_id,
                    proc.pid,
                    node_id=self._node_id,
                    name=name,
                    owner="command",
                )
            await self.stop_process(proc, "cancelled")
            raise
        if self._task_supervisor is not None and self._task_id:
            self._task_supervisor.register_pid(
                self._task_id,
                proc.pid,
                node_id=self._node_id,
                name=name,
                owner="command",
            )
        return proc

    async def stop_process(self, proc, outcome: str = "completed") -> None:
        if self._task_supervisor is not None and self._task_id:
            terminated = await self._task_supervisor.terminate_process(
                self._task_id,
                proc.pid,
            )
            self._task_supervisor.unregister_process(
                self._task_id,
                proc.pid,
                outcome,
            )
            if terminated:
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2)
                except (asyncio.TimeoutError, ProcessLookupError):
                    pass
                return
        await kill_process_tree(proc)

    def _release_process(self, proc, outcome: str = "completed") -> None:
        if self._task_supervisor is not None and self._task_id:
            self._task_supervisor.unregister_process(
                self._task_id,
                proc.pid,
                outcome,
            )

    # ─── Figma Fetch ───────────────────────────────────────────────

    async def fetch_figma_design(
        self,
        task_id: str,
        task_dir: Path,
        figma_url: str,
        figma_token: str,
        mcp_configs: List[Dict[str, Any]],
        on_log=None,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Call anchor-d2c-mcp to get Figma screenshot + React JSX + layout tree.

        Returns (logs, result_dict) where result_dict has keys:
            preview_png, figma_jsx, figma_layout, figma_meta
        """
        logs: List[str] = []
        client = self._mcp_client()

        figma_fetch_dir = task_dir / "figma_fetch"
        figma_fetch_dir.mkdir(parents=True, exist_ok=True)

        preview_path = figma_fetch_dir / "preview.png"
        jsx_path = figma_fetch_dir / "FigmaNode.jsx"
        layout_path = figma_fetch_dir / "figma_layout_raw.json"

        # Cache short-circuit: if .figma-to-code already exists from a previous run,
        # skip MCP calls and load JSX + screenshot directly from local cache
        cache_dir = figma_fetch_dir / ".figma-to-code"
        if cache_dir.exists():
            logs.append("Found existing .figma-to-code cache, skipping MCP calls...")
            if on_log:
                await on_log("[d2c-fetch] Cache hit: .figma-to-code exists, loading from local cache...")

            # Load JSX from generated cache (UUID dir is unpredictable, glob for it)
            jsx_code = ""
            generated_dir = cache_dir / "cache" / "generated"
            if generated_dir.exists():
                jsx_candidates = sorted(generated_dir.glob("*/tailwind.jsx"), key=lambda p: p.stat().st_mtime, reverse=True)
                if jsx_candidates:
                    jsx_code = jsx_candidates[0].read_text(encoding="utf-8")
                    logs.append(f"Loaded JSX from cache: {jsx_candidates[0]}")
                    if on_log:
                        await on_log(f"[d2c-fetch] Loaded JSX from cache: {jsx_candidates[0].name}")

            if not jsx_code:
                raise RuntimeError("Cache exists but no JSX found in .figma-to-code/cache/generated/*/tailwind.jsx")

            jsx_path.write_text(jsx_code, encoding="utf-8")
            logs.append(f"Saved React JSX: {jsx_path}")

            # Load Figma layout tree from cached node JSON.
            # anchor-d2c-mcp 把 /v1/files/{key}/nodes?ids={node_id} 的完整响应
            # 写到 .figma-to-code/cache/assets/{file_key}/{node_id}/figma_node_*.json
            # 其结构为 {"nodes": {"<node_id with ':'>": {"document": {...}}}}，
            # 取 document 字段作为布局树写入 figma_layout_raw.json（与
            # FidelityService._fetch_figma_from_url 的 URL 模式产出一致）。
            layout_tree: dict = {}
            assets_dir = cache_dir / "cache" / "assets"
            if assets_dir.exists():
                node_json_candidates = sorted(
                    assets_dir.glob("**/figma_node_*.json"),
                    key=lambda p: p.stat().st_mtime, reverse=True,
                )
                if node_json_candidates:
                    try:
                        node_data = json.loads(
                            node_json_candidates[0].read_text(encoding="utf-8")
                        )
                        # node_id 来自 URL，格式 "8-8274"；API 响应里 key
                        # 是冒号格式 "8:8274"。
                        target_node_id = (
                            re.search(r"node-id=([0-9]+-[0-9]+)", figma_url)
                        )
                        target_node_id_colon = (
                            target_node_id.group(1).replace("-", ":")
                            if target_node_id else ""
                        )
                        nodes_map = node_data.get("nodes") or {}
                        # 优先按冒号格式 node_id 取；否则取第一个 entry
                        node_entry = (
                            nodes_map.get(target_node_id_colon)
                            or (next(iter(nodes_map.values())) if nodes_map else {})
                        )
                        document = node_entry.get("document") if isinstance(node_entry, dict) else None
                        if isinstance(document, dict):
                            layout_tree = document
                            logs.append(
                                f"Loaded Figma layout tree from cache: {node_json_candidates[0]}"
                            )
                            if on_log:
                                await on_log(
                                    f"[d2c-fetch] Loaded layout tree from cache: "
                                    f"{node_json_candidates[0].name}"
                                )
                        else:
                            logs.append(
                                f"figma_node cache missing 'document' field: "
                                f"{node_json_candidates[0]}"
                            )
                    except (json.JSONDecodeError, OSError) as e:
                        logs.append(f"Failed to read figma_node cache: {e}")

            layout_path.write_text(
                json.dumps(layout_tree, ensure_ascii=False, indent=2) if layout_tree else "{}",
                encoding="utf-8",
            )
            logs.append(f"Saved Figma layout tree: {layout_path}")

            # Load screenshot from screenshot cache
            image_data = None
            screenshot_dir = cache_dir / "cache" / "screenshot"
            if screenshot_dir.exists():
                preview_candidates = sorted(screenshot_dir.rglob("preview.png"), key=lambda p: p.stat().st_mtime, reverse=True)
                if preview_candidates:
                    import shutil as _shutil
                    _shutil.copy2(str(preview_candidates[0]), str(preview_path))
                    image_data = "CACHED"
                    logs.append(f"Loaded screenshot from cache: {preview_candidates[0]}")
                    if on_log:
                        await on_log(f"[d2c-fetch] Loaded screenshot from cache: {preview_candidates[0].name}")

            # Fallback: check assets dir for cached PNG images
            if not image_data:
                assets_dir = cache_dir / "cache" / "assets"
                if assets_dir.exists():
                    png_candidates = sorted(assets_dir.glob("**/figma_image_*.png"), key=lambda p: p.stat().st_size, reverse=True)
                    if png_candidates:
                        import shutil as _shutil
                        _shutil.copy2(str(png_candidates[0]), str(preview_path))
                        image_data = "CACHED"
                        logs.append(f"Loaded screenshot from cached assets: {png_candidates[0]}")
                        if on_log:
                            await on_log(f"[d2c-fetch] Loaded screenshot from cached assets")

            if not image_data:
                raise RuntimeError("Cache exists but no screenshot found in .figma-to-code/cache/screenshot/ or assets/")

            logs.append(f"Saved Figma screenshot: {preview_path}")

            # Write figma meta
            node_id_match = re.search(r"node-id=([0-9]+-[0-9]+)", figma_url)
            file_key_match = re.search(r"/design/([a-zA-Z0-9]+)", figma_url)
            meta = {
                "figma_url": figma_url,
                "node_id": node_id_match.group(1) if node_id_match else "",
                "file_key": file_key_match.group(1) if file_key_match else "",
            }
            meta_path = figma_fetch_dir / "figma_meta.json"
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            logs.append(f"Saved Figma meta: {meta_path}")

            return logs, {
                "preview_png": str(preview_path),
                "figma_jsx": str(jsx_path),
                "figma_layout": str(layout_path),
                "figma_meta": str(meta_path),
            }

        # 1. Call figma_to_code_convert
        logs.append("Calling anchor-d2c-mcp figma_to_code_convert...")
        if on_log:
            await on_log("Calling anchor-d2c-mcp figma_to_code_convert...")

        convert_result = {}
        try:
            convert_result = await client.call_tool_by_key(
                mcp_configs,
                "anchor-d2c-mcp",
                "figma_to_code_convert",
                {
                    "figmaUrl": figma_url,
                    "framework": "Tailwind",
                    "generationMode": "jsx",
                    "workspaceRoot": str(figma_fetch_dir),
                },
                timeout=600,
                on_log=on_log,
            )
        except RuntimeError as e:
            # MCP server may time out due to Figma API issues, but it may have
            # already written generated files to figma_fetch_dir/.figma-to-code/generated/
            if on_log:
                await on_log(f"figma_to_code_convert failed: {e}. Checking for partial generated files...")
            logs.append(f"figma_to_code_convert failed: {e}")

        # Extract JSX code and layout tree from structuredContent
        jsx_code = ""
        layout_tree = {}

        if isinstance(convert_result, dict):
            # structuredContent may have various keys depending on MCP version
            jsx_code = (
                convert_result.get("jsx")
                or convert_result.get("code")
                or convert_result.get("source")
                or ""
            )
            if not jsx_code:
                # Try content array
                content = convert_result.get("content", [])
                if content and isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("text"):
                            jsx_code = item["text"]
                            break

            layout_tree = (
                convert_result.get("layoutTree")
                or convert_result.get("layout_tree")
                or convert_result.get("figmaLayout")
                or {}
            )

        if not jsx_code:
            # Fallback: try to extract from raw result
            jsx_code = str(convert_result.get("text", "")) if isinstance(convert_result, dict) else ""

        if not jsx_code:
            # Fallback: check .figma-to-code/generated/ for tailwind.jsx files
            # (MCP server may have timed out after writing them)
            generated_dir = figma_fetch_dir / ".figma-to-code" / "cache" / "generated"
            jsx_candidates = sorted(generated_dir.glob("*/tailwind.jsx"), key=lambda p: p.stat().st_mtime, reverse=True) if generated_dir.exists() else []
            if jsx_candidates:
                jsx_code = jsx_candidates[0].read_text(encoding="utf-8")
                logs.append(f"Recovered JSX from generated cache: {jsx_candidates[0]}")
                if on_log:
                    await on_log(f"Recovered JSX from generated cache (convert had timed out)")

        if not jsx_code:
            raise RuntimeError("anchor-d2c-mcp returned empty JSX code (convert timed out and no cached files found)")

        # Write JSX
        jsx_path.write_text(jsx_code, encoding="utf-8")
        logs.append(f"Saved React JSX: {jsx_path}")

        # Fallback: if MCP didn't return a layoutTree, load it from the
        # cached figma_node_*.json (written by anchor-d2c-mcp during convert).
        if not layout_tree:
            assets_dir = figma_fetch_dir / ".figma-to-code" / "cache" / "assets"
            if assets_dir.exists():
                node_json_candidates = sorted(
                    assets_dir.glob("**/figma_node_*.json"),
                    key=lambda p: p.stat().st_mtime, reverse=True,
                )
                if node_json_candidates:
                    try:
                        node_data = json.loads(
                            node_json_candidates[0].read_text(encoding="utf-8")
                        )
                        target_node_id = re.search(r"node-id=([0-9]+-[0-9]+)", figma_url)
                        target_node_id_colon = (
                            target_node_id.group(1).replace("-", ":")
                            if target_node_id else ""
                        )
                        nodes_map = node_data.get("nodes") or {}
                        node_entry = (
                            nodes_map.get(target_node_id_colon)
                            or (next(iter(nodes_map.values())) if nodes_map else {})
                        )
                        document = node_entry.get("document") if isinstance(node_entry, dict) else None
                        if isinstance(document, dict):
                            layout_tree = document
                            logs.append(
                                f"Recovered layout tree from figma_node cache: {node_json_candidates[0]}"
                            )
                            if on_log:
                                await on_log(
                                    f"[d2c-fetch] Recovered layout tree from cache: "
                                    f"{node_json_candidates[0].name}"
                                )
                    except (json.JSONDecodeError, OSError) as e:
                        logs.append(f"Failed to read figma_node cache: {e}")

        # Write layout tree
        layout_path.write_text(
            json.dumps(layout_tree, ensure_ascii=False, indent=2) if layout_tree else "{}",
            encoding="utf-8",
        )
        logs.append(f"Saved Figma layout tree: {layout_path}")

        # 2. Call figma_to_code_fetch_screenshot
        logs.append("Calling anchor-d2c-mcp figma_to_code_fetch_screenshot...")
        if on_log:
            await on_log("Calling anchor-d2c-mcp figma_to_code_fetch_screenshot...")

        screenshot_result = {}
        try:
            screenshot_result = await client.call_tool_by_key(
                mcp_configs,
                "anchor-d2c-mcp",
                "figma_to_code_fetch_screenshot",
                {
                    "figmaUrl": figma_url,
                    "workspaceRoot": str(figma_fetch_dir),
                },
                timeout=600,
                on_log=on_log,
            )
        except RuntimeError as e:
            if on_log:
                await on_log(f"figma_to_code_fetch_screenshot failed: {e}. Checking for cached images...")
            logs.append(f"figma_to_code_fetch_screenshot failed: {e}")

        # Extract screenshot image data
        image_data = None

        # Debug: save the raw screenshot result for inspection
        debug_path = figma_fetch_dir / "screenshot_result_debug.json"
        try:
            debug_path.write_text(json.dumps(screenshot_result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            logs.append(f"Debug: raw screenshot result saved to {debug_path}")
            if on_log:
                await on_log(f"Debug: screenshot_result keys = {list(screenshot_result.keys()) if isinstance(screenshot_result, dict) else type(screenshot_result).__name__}")
        except Exception as e:
            logs.append(f"Debug: failed to save screenshot result: {e}")

        if isinstance(screenshot_result, dict):
            # structuredContent may have image as base64, URL, or file path
            image_data = (
                screenshot_result.get("image")
                or screenshot_result.get("screenshot")
                or screenshot_result.get("data")
                or screenshot_result.get("url")
            )
            # MCP server may return a local file path instead of base64/URL
            if not image_data:
                screenshot_path_str = screenshot_result.get("screenshotPath")
                if screenshot_path_str:
                    from pathlib import Path as _P
                    sp = _P(screenshot_path_str)
                    # screenshotPath may be relative to workspaceRoot
                    if not sp.is_absolute():
                        sp = figma_fetch_dir / sp
                    if sp.is_file():
                        import shutil as _shutil
                        _shutil.copy2(str(sp), str(preview_path))
                        image_data = "CACHED"
                        logs.append(f"Loaded screenshot from path: {sp}")
                        if on_log:
                            await on_log(f"Loaded screenshot from path: {sp}")

            if not image_data:
                content = screenshot_result.get("content", [])
                if content and isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict):
                            # Check for image content type
                            if item.get("type") == "image":
                                image_data = item.get("data") or item.get("url")
                                if image_data:
                                    break
                            if item.get("data"):
                                image_data = item["data"]
                                break
                            elif item.get("text"):
                                # Might be a URL or base64
                                text = item["text"]
                                if text.startswith("http") or text.startswith("data:"):
                                    image_data = text
                                    break
                                # Try to parse as JSON containing image
                                try:
                                    parsed = json.loads(text)
                                    if isinstance(parsed, dict):
                                        img = parsed.get("image") or parsed.get("screenshot") or parsed.get("data") or parsed.get("url")
                                        if img:
                                            image_data = img
                                            break
                                except (json.JSONDecodeError, TypeError):
                                    pass

        if not image_data:
            # Fallback: check .figma-to-code/cache/assets/ for cached PNG images
            assets_dir = figma_fetch_dir / ".figma-to-code" / "cache" / "assets"
            png_candidates = []
            if assets_dir.exists():
                png_candidates = sorted(assets_dir.glob("**/figma_image_*.png"), key=lambda p: p.stat().st_size, reverse=True)
            if png_candidates:
                # Use the largest PNG as the preview (likely the main screenshot)
                import shutil as _shutil
                _shutil.copy2(str(png_candidates[0]), str(preview_path))
                image_data = "CACHED"
                logs.append(f"Recovered screenshot from cached assets: {png_candidates[0]}")
                if on_log:
                    await on_log(f"Recovered screenshot from cached assets (screenshot call had failed)")

        if not image_data:
            raise RuntimeError("anchor-d2c-mcp returned empty screenshot (and no cached images found)")

        # Save screenshot (skip if already copied from cache)
        if image_data == "CACHED":
            pass  # Already copied in fallback above
        elif isinstance(image_data, str) and image_data.startswith("http"):
            # Download URL
            import urllib.request
            urllib.request.urlretrieve(image_data, str(preview_path))
        elif isinstance(image_data, str):
            # Base64 encoded
            import base64
            preview_path.write_bytes(base64.b64decode(image_data))
        else:
            raise RuntimeError(f"Unexpected screenshot format: {type(image_data)}")

        logs.append(f"Saved Figma screenshot: {preview_path}")

        # 3. Write figma meta
        node_id_match = re.search(r"node-id=([0-9]+-[0-9]+)", figma_url)
        file_key_match = re.search(r"/design/([a-zA-Z0-9]+)", figma_url)
        meta = {
            "figma_url": figma_url,
            "node_id": node_id_match.group(1) if node_id_match else "",
            "file_key": file_key_match.group(1) if file_key_match else "",
        }
        meta_path = figma_fetch_dir / "figma_meta.json"
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        logs.append(f"Saved Figma meta: {meta_path}")

        return logs, {
            "preview_png": str(preview_path),
            "figma_jsx": str(jsx_path),
            "figma_layout": str(layout_path),
            "figma_meta": str(meta_path),
        }

    # ─── React Preview ─────────────────────────────────────────────

    async def _create_react_template(self, output_dir: Path, react_jsx_path: Path) -> List[str]:
        """Create Vite+React+Tailwind template files and copy JSX."""
        logs: List[str] = []
        output_dir.mkdir(parents=True, exist_ok=True)

        (output_dir / "package.json").write_text(json.dumps({
            "name": "figma-preview",
            "private": True,
            "version": "0.0.0",
            "type": "module",
            "scripts": {
                "dev": "vite",
                "build": "vite build",
                "preview": "vite preview",
            },
            "dependencies": {
                "react": "^18.3.1",
                "react-dom": "^18.3.1",
            },
            "devDependencies": {
                "@vitejs/plugin-react": "^4.3.4",
                "vite": "^6.0.5",
                "tailwindcss": "^3.4.17",
                "postcss": "^8.4.49",
                "autoprefixer": "^10.4.20",
            },
        }, indent=2), encoding="utf-8")

        (output_dir / "vite.config.js").write_text(
            "import { defineConfig } from 'vite'\n"
            "import react from '@vitejs/plugin-react'\n"
            "\n"
            "export default defineConfig({\n"
            "  plugins: [react()],\n"
            "  server: { port: 5173, host: true },\n"
            "})\n",
            encoding="utf-8",
        )

        (output_dir / "tailwind.config.js").write_text(
            "/** @type {import('tailwindcss').Config} */\n"
            "export default {\n"
            "  content: ['./src/**/*.{js,jsx,ts,tsx}', './index.html'],\n"
            "  theme: { extend: {} },\n"
            "  plugins: [],\n"
            "}\n",
            encoding="utf-8",
        )

        (output_dir / "postcss.config.js").write_text(
            "export default {\n"
            "  plugins: {\n"
            "    tailwindcss: {},\n"
            "    autoprefixer: {},\n"
            "  },\n"
            "}\n",
            encoding="utf-8",
        )

        (output_dir / "index.html").write_text(
            '<!DOCTYPE html>\n'
            '<html lang="en">\n'
            '  <head>\n'
            '    <meta charset="UTF-8" />\n'
            '    <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
            '    <title>Figma Preview</title>\n'
            '  </head>\n'
            '  <body>\n'
            '    <div id="root"></div>\n'
            '    <script type="module" src="/src/main.jsx"></script>\n'
            '  </body>\n'
            '</html>\n',
            encoding="utf-8",
        )

        src_dir = output_dir / "src"
        src_dir.mkdir(exist_ok=True)

        (src_dir / "main.jsx").write_text(
            "import React from 'react'\n"
            "import ReactDOM from 'react-dom/client'\n"
            "import App from './App.jsx'\n"
            "import './index.css'\n"
            "\n"
            "ReactDOM.createRoot(document.getElementById('root')).render(\n"
            "  <React.StrictMode>\n"
            "    <App />\n"
            "  </React.StrictMode>\n"
            ")\n",
            encoding="utf-8",
        )

        (src_dir / "index.css").write_text(
            "@tailwind base;\n"
            "@tailwind components;\n"
            "@tailwind utilities;\n",
            encoding="utf-8",
        )

        # Copy the MCP-generated JSX into the preview project
        figma_dir = src_dir / "figma"
        figma_dir.mkdir(exist_ok=True)
        shutil.copy2(str(react_jsx_path), str(figma_dir / "FigmaNode.jsx"))

        # Generate App.jsx that imports FigmaNode
        (src_dir / "App.jsx").write_text(
            "import FigmaNode from './figma/FigmaNode.jsx'\n"
            "\n"
            "function App() {\n"
            "  return (\n"
            "    <div style={{ display: 'flex', justifyContent: 'center', background: '#f5f5f5', minHeight: '100vh' }}>\n"
            "      <FigmaNode />\n"
            "    </div>\n"
            "  )\n"
            "}\n"
            "\n"
            "export default App\n",
            encoding="utf-8",
        )

        logs.append(f"Created React preview project at {output_dir}")
        return logs

    async def _copy_react_assets(self, figma_fetch_dir: Path, output_dir: Path) -> List[str]:
        """Copy static assets (images/SVGs) from figma cache to react project's public/assets/."""
        logs: List[str] = []
        assets_src = figma_fetch_dir / ".figma-to-code" / "cache" / "assets"
        assets_dst = output_dir / "public" / "assets"

        if not assets_src.exists():
            logs.append(f"No assets cache found at {assets_src}")
            return logs

        assets_dst.mkdir(parents=True, exist_ok=True)
        copied = 0
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif", "*.svg"):
            for f in assets_src.rglob(ext):
                shutil.copy2(str(f), str(assets_dst / f.name))
                copied += 1
        logs.append(f"Copied {copied} static assets to {assets_dst}")
        return logs

    async def _npm_install(self, output_dir: Path, on_log=None) -> Tuple[bool, str]:
        """Run npm install with real-time log output. Returns (success, error_message)."""
        if on_log:
            await on_log("Running npm install for React preview...")
        proc = None
        try:
            proc = await self._spawn_command(
                ["npm", "install"],
                "d2c-npm-install",
                cwd=str(output_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,  # merge stderr into stdout
            )
            all_output = []
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors='replace').rstrip('\r\n')
                if text.strip():
                    if on_log:
                        await on_log(text)
                    all_output.append(text)
            await asyncio.wait_for(proc.wait(), timeout=120)
            if proc.returncode != 0:
                err = "\n".join(all_output[-10:])[:500]
                return False, f"npm install failed: {err}"
            return True, ""
        except asyncio.TimeoutError:
            if proc is not None:
                await self.stop_process(proc, "timed_out")
                proc = None
            return False, "npm install timed out (120s)"
        except asyncio.CancelledError:
            if proc is not None:
                await self.stop_process(proc, "cancelled")
                proc = None
            raise
        except Exception as e:
            if proc is not None and proc.returncode is None:
                await self.stop_process(proc, "failed")
                proc = None
            return False, f"npm install error: {e}"
        finally:
            if proc is not None:
                self._release_process(proc)

    async def _npm_build_validate(self, output_dir: Path, on_log=None) -> Tuple[bool, List[str]]:
        """Run npm run build with real-time log output. Returns (success, errors)."""
        if on_log:
            await on_log("Running npm run build to validate React compilation...")
        proc = None
        try:
            proc = await self._spawn_command(
                ["npm", "run", "build"],
                "d2c-npm-build",
                cwd=str(output_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,  # merge stderr into stdout
            )
            all_output = []
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors='replace').rstrip('\r\n')
                if text.strip():
                    if on_log:
                        await on_log(text)
                    all_output.append(text)
            await asyncio.wait_for(proc.wait(), timeout=120)
            if proc.returncode == 0:
                return True, []
            # Parse errors from output
            output = "\n".join(all_output)
            errors = [line.strip() for line in all_output if line.strip() and ("error" in line.lower() or "Error" in line)]
            if not errors:
                errors = [output[:500]]
            return False, errors[:20]
        except asyncio.TimeoutError:
            if proc is not None:
                await self.stop_process(proc, "timed_out")
                proc = None
            return False, ["npm run build timed out (120s)"]
        except asyncio.CancelledError:
            if proc is not None:
                await self.stop_process(proc, "cancelled")
                proc = None
            raise
        except Exception as e:
            if proc is not None and proc.returncode is None:
                await self.stop_process(proc, "failed")
                proc = None
            return False, [f"npm run build error: {e}"]
        finally:
            if proc is not None:
                self._release_process(proc)

    async def _start_dev_server(self, output_dir: Path, on_log=None) -> Tuple[Optional[str], Optional[asyncio.subprocess.Process]]:
        """Start Vite dev server in background. Returns (url, process).

        The caller MUST terminate the returned process when verification
        is done, otherwise the Vite server will linger and hold port 5173.
        """
        if on_log:
            await on_log("Starting Vite dev server for runtime verification...")
        proc = None
        try:
            proc = await self._spawn_command(
                ["npm", "run", "dev"],
                "d2c-vite",
                cwd=str(output_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            # Give Vite ~4s to bind. If it exits in this window, it failed.
            await asyncio.sleep(4)
            if proc.returncode is not None:
                self._release_process(proc, "failed")
                if on_log:
                    await on_log("Vite dev server failed to start")
                return None, None
            url = f"http://localhost:{REACT_DEV_PORT}"
            if on_log:
                await on_log(f"React preview running at {url}")
            return url, proc
        except asyncio.CancelledError:
            if proc is not None:
                await self.stop_process(proc, "cancelled")
            raise
        except Exception as e:
            if proc is not None and proc.returncode is None:
                await self.stop_process(proc, "failed")
            if on_log:
                await on_log(f"Vite dev server error: {e}")
            return None, None

    async def prepare_arkui_shell(
        self,
        task_dir: Path,
        on_log=None,
    ) -> Path:
        """Clone the ArkUI shell project (with InspectorTreeDumper) into task_dir.

        Always clones from gitcode to ensure a clean, reproducible source tree.
        A local path override may be provided via the D2C_ARKUI_SHELL_PATH
        environment variable for offline development; in that case the local
        tree is copied as-is.
        """
        target = task_dir / "Myapplication"
        if target.exists():
            # Already exists (e.g. from a previous run)
            return target

        # Optional local override for offline development
        local_shell_env = os.environ.get("D2C_ARKUI_SHELL_PATH", "").strip()
        if local_shell_env:
            local_shell = Path(local_shell_env)
            if local_shell.exists():
                shutil.copytree(str(local_shell), str(target))
                if on_log:
                    await on_log(f"Copied ArkUI shell from local override: {local_shell}")
                return target
            if on_log:
                await on_log(f"D2C_ARKUI_SHELL_PATH={local_shell} not found, falling back to git clone")

        # Default: git clone from gitcode
        if on_log:
            await on_log("Cloning ArkUI shell from gitcode...")
        proc = None
        try:
            proc = await self._spawn_command(
                [
                    "git",
                    "clone",
                    "https://gitcode.com/OpenHarmonyToolkitsPlaza/Myapplication.git",
                    str(target),
                ],
                "d2c-git-clone",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Failed to clone ArkUI shell: {stderr.decode(errors='replace')[:500]}"
                )
        except asyncio.TimeoutError:
            if proc is not None:
                await self.stop_process(proc, "timed_out")
                proc = None
            raise
        except asyncio.CancelledError:
            if proc is not None:
                await self.stop_process(proc, "cancelled")
                proc = None
            raise
        finally:
            if proc is not None:
                self._release_process(proc)
        return target

    # ─── Build (via DevEco MCP) ────────────────────────────────────

    @staticmethod
    def _resolve_deveco_mcp_config(
        mcp_configs: List[Dict[str, Any]],
        project_path: Path,
    ) -> Dict[str, Any]:
        """Pick the deveco-mcp config out of mcp_configs and inject
        PROJECT_PATH (env) pointing at the given project root.

        The DevEco MCP server (`@deveco-codegenie/mcp`) uses roots/list to
        resolve project paths, and our mcp_client auto-replies to roots/list
        with env.PROJECT_PATH (falling back to the Python process cwd). If
        we don't inject the right PROJECT_PATH, the server replies with the
        Python cwd (e.g. Platform/backend) and build_project fails with
        "Project path not found."
        """
        cfg = None
        for c in mcp_configs:
            if "deveco-mcp" in c.get("key", ""):
                cfg = dict(c)  # shallow-copy so we don't mutate caller
                break
        if not cfg:
            raise RuntimeError(
                "deveco-mcp not found in mcp_configs — configure it in the "
                "MCP Library and bind it to the scenario."
            )
        merged_env = dict(cfg.get("env", {}) or {})
        merged_env["PROJECT_PATH"] = str(project_path)
        cfg["env"] = merged_env
        return cfg

    async def build_project(
        self,
        task_dir: Path,
        mcp_configs: Optional[List[Dict[str, Any]]] = None,
        on_log=None,
        log_path: Optional[str] = None,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Build the HarmonyOS project via the DevEco MCP server.

        Spawns the `deveco-mcp` server (`@deveco-codegenie/mcp`) with
        `PROJECT_PATH` env pointing at `task_dir/Myapplication` so the
        server's roots/list reply correctly identifies the project root
        (the previous bug where it replied with the Python cwd caused
        `Project path not found.` errors).

        In a single MCP session we run three steps in order:
          1. __list__   — tools/list (sanity-check server is alive)
          2. project_sync — configure hvigor + run ohpm install
          3. build_project — hvigor assembleApp with buildMode=debug

        The `logPath` arg of build_project tells the MCP server to write
        the full hvigor log to that path on disk.

        Returns (logs, result_dict) with keys:
            success, errors (list of structured dicts), hap_path
        """
        logs: List[str] = []
        project_path = task_dir / "Myapplication"
        if not project_path.exists():
            raise RuntimeError(f"HarmonyOS project not found at {project_path}")

        if not mcp_configs:
            raise RuntimeError(
                "MCP configs are required for build_project (deveco-mcp must "
                "be configured in the MCP Library and bound to the scenario)."
            )

        # Inject the project root into the deveco-mcp config's env.PROJECT_PATH
        # + cwd so the MCP server finds our project (otherwise it falls back
        # to the Python process cwd and fails with "Project path not found.").
        deveco_cfg = self._resolve_deveco_mcp_config(mcp_configs, project_path)

        build_log_path = Path(log_path) if log_path else (task_dir / "build" / "hvigor_build.log")
        build_log_path.parent.mkdir(parents=True, exist_ok=True)

        logs.append(
            f"Calling deveco-mcp: __list__ → project_sync → build_project "
            f"(PROJECT_PATH={project_path}, logPath={build_log_path})"
        )
        if on_log:
            await on_log("Calling deveco-mcp: list → project_sync → build_project...")
            await on_log(f"PROJECT_PATH injected: {project_path}")
            await on_log(f"Build log will be written to: {build_log_path}")

        client = self._mcp_client()
        try:
            results = await client.call_tools(
                deveco_cfg["command"],
                [
                    # Step 1: tools/list — sanity-check server is alive and
                    # see what tools are available (logged via on_log).
                    {"tool_name": "__list__", "timeout": 120},
                    # Step 2: project_sync — hvigor configure + ohpm install.
                    # Required before build_project, otherwise the project
                    # graph isn't materialized and build_project fails with
                    # "Project path not found."
                    # NOTE: arg name is `log_path` (snake_case) per the
                    # tools/list schema, NOT `logPath`.
                    {"tool_name": "project_sync",
                     "arguments": {"log_path": str(build_log_path)},
                     "timeout": 600},
                    # Step 3: build_project — hvigor assembleApp.
                    # NOTE: arg names are snake_case (`build_mode`, `log_path`)
                    # per the tools/list schema. Earlier code passed camelCase
                    # (`buildMode`, `logPath`) which the server silently
                    # ignored — that's why no hvigor_build.log file appeared.
                    {"tool_name": "build_project",
                     "arguments": {"build_mode": "debug", "log_path": str(build_log_path)},
                     "timeout": 1800},
                ],
                env=deveco_cfg.get("env", {}),
                on_log=on_log,
            )
        except Exception as e:
            raise RuntimeError(f"deveco-mcp session failed: {e}")

        # results is a list: [list_result, sync_result, build_result]
        list_result = results[0] if len(results) > 0 else {}
        sync_result = results[1] if len(results) > 1 else {}
        build_result = results[2] if len(results) > 2 else {}

        # project_sync failing is a hard failure (can't build without sync).
        # Sync failure is almost always ohpm install / hvigor configure /
        # dependency issue — none of which the arkui-build-fix Agent can
        # fix by editing ArkTS code. So we tag it with `failure_type:
        # "sync"` and the pipeline layer will abort the node outright
        # (no loop-back to ui-generate).
        sync_ok = self._is_mcp_call_ok(sync_result)
        if not sync_ok:
            sync_err = self._extract_mcp_errors(sync_result) or [{
                "file": "", "line": 0, "col": 0,
                "severity": "error", "code": "",
                "message": f"project_sync failed: {json.dumps(sync_result, ensure_ascii=False)[:300]}",
                "suggestion": "",
            }]
            logs.append(f"project_sync failed — aborting build_project (not a code-fixable error)")
            return logs, {
                "success": False,
                "errors": sync_err,
                "hap_path": "",
                "failure_type": "sync",
            }

        # ─── Parse build_project result ─────────────────────────────
        # Per MCP spec, `tools/call` returns `isError: true` on tool-level
        # failure (the tool ran but reported an error). Absence of `isError`
        # (or `isError: false`) means success. The DevEco MCP server
        # (`@deveco-codegenie/mcp`) follows this convention strictly:
        # build_project failure -> result.isError=true; success -> no
        # isError field. So we use `isError` as the PRIMARY success signal,
        # and only fall back to text-marker / structured-field heuristics
        # when `isError` is absent (e.g. other MCP servers, future-proof).
        result = build_result
        success = False
        errors: List[Any] = []

        if isinstance(result, dict):
            # Case 1: MCP transport-level error (server didn't run the
            # tool at all — e.g. "Project path not found." -32603).
            # Shape: {"error": {"code": -32603, "message": "..."}}
            if "error" in result:
                err_obj = result["error"]
                msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
                errors = [{
                    "file": "", "line": 0, "col": 0,
                    "severity": "error",
                    "code": str(err_obj.get("code", "")) if isinstance(err_obj, dict) else "",
                    "message": f"build_project MCP error: {msg}",
                    "suggestion": "",
                }]
            # Case 2: isError=true — tool ran but reported failure. This
            # is the typical hvigor failure path. Parse the wrapped text
            # output for structured ArkTS errors (file/line/col/code) so
            # the arkui-build-fix Agent gets precise pointers.
            elif result.get("isError") is True:
                text = result.get("text", "") or ""
                parsed = _parse_hvigor_text_errors(text)
                # Surface errors first, then warnings so the Agent fixes
                # blocking errors before addressing warnings.
                errors = parsed["errors"] + parsed["warnings"]
                # If parsing produced no structured records but isError=True,
                # fall back to a single error with the raw text so the Agent
                # still has *something* to work with.
                if not errors:
                    errors = [{
                        "file": "", "line": 0, "col": 0,
                        "severity": "error", "code": "",
                        "message": f"build_project failed (isError=True). Raw output:\n{text[-1500:]}",
                        "suggestion": "",
                    }]
                # success stays False
            # Case 3: isError=False (explicit) — server told us success.
            # Even if the text contains "ERROR"-looking words (e.g. some
            # log line), trust the server's isError=false signal.
            elif result.get("isError") is False:
                success = True
            # Case 4: isError absent — fall back to legacy heuristics for
            # other MCP servers that don't follow the isError convention.
            # Check structural fields first, then text markers.
            elif "success" in result or "errors" in result or "diagnostics" in result or "issues" in result:
                if "success" in result:
                    success = bool(result["success"])
                elif "status" in result:
                    success = str(result["status"]).lower() in ("ok", "success", "completed", "0")
                else:
                    err_list = result.get("errors") or result.get("diagnostics") or result.get("issues") or []
                    success = not err_list

                raw_errors = (
                    result.get("errors")
                    or result.get("diagnostics")
                    or result.get("issues")
                    or []
                )
                if isinstance(raw_errors, list):
                    for e in raw_errors:
                        if isinstance(e, dict):
                            errors.append({
                                "file": e.get("file") or e.get("path") or "",
                                "line": e.get("line") or e.get("lineNumber") or 0,
                                "col": e.get("col") or e.get("column") or 0,
                                "severity": e.get("severity") or "error",
                                "code": e.get("code") or e.get("errorCode") or "",
                                "message": e.get("message") or e.get("msg") or str(e),
                                "suggestion": e.get("suggestion") or "",
                            })
                        else:
                            errors.append({
                                "file": "", "line": 0, "col": 0,
                                "severity": "error", "code": "",
                                "message": str(e), "suggestion": "",
                            })
            # Case 5: no signal at all. Defense-in-depth: scan text for
            # hvigor failure markers; if found, treat as failure.
            elif isinstance(result.get("text"), str) and _has_hvigor_failure_markers(result["text"]):
                text = result.get("text", "") or ""
                parsed = _parse_hvigor_text_errors(text)
                errors = parsed["errors"] + parsed["warnings"]
                if not errors:
                    errors = [{
                        "file": "", "line": 0, "col": 0,
                        "severity": "error", "code": "",
                        "message": f"build_project failed (hvigor markers found in text). Raw output:\n{text[-1500:]}",
                        "suggestion": "",
                    }]
            # Case 6: nothing to classify — assume success (the server
            # returned a result without isError, which conventionally
            # means "no error").
            else:
                success = True
        else:
            errors = [{
                "file": "", "line": 0, "col": 0,
                "severity": "error", "code": "",
                "message": f"build_project returned non-dict: {type(result).__name__}: {str(result)[:300]}",
                "suggestion": "",
            }]

        # If the tool reported failure but no structured errors, surface
        # the raw result + tail of the build log so the Agent has context.
        if not success and not errors:
            log_tail = ""
            try:
                if build_log_path.exists():
                    lines = build_log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                    log_tail = "\n".join(lines[-20:])
            except Exception:
                pass
            errors = [{
                "file": "", "line": 0, "col": 0,
                "severity": "error", "code": "",
                "message": f"build_project failed. Tool result: {json.dumps(result, ensure_ascii=False)[:300]}. Log tail:\n{log_tail}",
                "suggestion": "",
            }]

        # Locate build artifact (.app/.hap) on disk — used to populate
        # hap_path for downstream nodes (NOT a success fallback).
        hap_path = ""
        outputs_dir = project_path / "build" / "outputs"
        if outputs_dir.exists():
            artifacts = list(outputs_dir.rglob("*.app")) + list(outputs_dir.rglob("*.hap"))
            if artifacts:
                hap_path = str(artifacts[0])
                logs.append(f"Build artifact on disk: {artifacts[0]}")
                if on_log:
                    await on_log(f"[d2c-build] Build artifact: {artifacts[0].name}")

        logs.append(f"build_project success={success}, errors={len(errors)}")
        return logs, {
            "success": success,
            "errors": errors,
            "hap_path": hap_path,
        }

    @staticmethod
    def _is_mcp_call_ok(result: Any) -> bool:
        """Did an MCP tool call succeed?

        Per MCP spec, `tools/call` returns `isError: true` on tool-level
        failure. We use `isError` as the primary signal, then fall back
        to structural checks for servers that don't follow the convention.
        """
        if not isinstance(result, dict):
            return False
        # Transport-level error (server didn't run the tool).
        if "error" in result:
            return False
        # isError explicit signal — trust it.
        if result.get("isError") is True:
            return False
        if result.get("isError") is False:
            return True
        # Legacy servers without isError — fall back to structured fields.
        if result.get("success") is False:
            return False
        err_list = result.get("errors") or result.get("diagnostics") or result.get("issues") or []
        return not err_list

    @staticmethod
    def _extract_mcp_errors(result: Any) -> List[Dict[str, Any]]:
        """Pull a list of structured error records out of an MCP tool result."""
        if not isinstance(result, dict):
            return []
        out: List[Dict[str, Any]] = []
        if "error" in result:
            err = result["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            out.append({
                "file": "", "line": 0, "col": 0,
                "severity": "error", "code": str(err.get("code", "")) if isinstance(err, dict) else "",
                "message": msg, "suggestion": "",
            })
        for k in ("errors", "diagnostics", "issues"):
            v = result.get(k)
            if isinstance(v, list):
                for e in v:
                    if isinstance(e, dict):
                        out.append({
                            "file": e.get("file") or e.get("path") or "",
                            "line": e.get("line") or e.get("lineNumber") or 0,
                            "col": e.get("col") or e.get("column") or 0,
                            "severity": e.get("severity") or "error",
                            "code": e.get("code") or e.get("errorCode") or "",
                            "message": e.get("message") or e.get("msg") or str(e),
                            "suggestion": e.get("suggestion") or "",
                        })
                    else:
                        out.append({
                            "file": "", "line": 0, "col": 0,
                            "severity": "error", "code": "",
                            "message": str(e), "suggestion": "",
                        })
        return out

    # ─── Run Project (deveco-mcp start_app) ───────────────────────

    async def run_and_capture(
        self,
        task_dir: Path,
        round_dir: Path,
        mcp_configs: Optional[List[Dict[str, Any]]] = None,
        on_log=None,
        log_path: Optional[str] = None,
        # DevEco MCP `start_app` schema field is `hvd` (HarmonyOS Virtual
        # Device). Hardcoded default for now; later this should come from
        # the task creation form on the frontend so users can pick the
        # target device per task.
        hvd: Optional[str] = "Pura 90",
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Install + launch the app, then capture screenshot + UI tree, all
        in ONE MCP session.

        Why one session: `start_app` boots the emulator if it isn't running
        yet (e.g. Pura 90 goes from "installed but not running" to "booted
        + app launched"). The DevEco MCP server caches the "device ready"
        state inside the process. If we kill the server after start_app
        and re-spawn for screenshot / get_app_ui_tree, the new server
        process has to re-discover the device — and on a cold emulator
        that re-discovery times out (`Device error: Timeout waiting for
        emulator to start`). Keeping all three calls in one session
        preserves the server's internal device state across them.

        Four sequential `tools/call` in one MCP session:
          1. tools/list (__list__)              — confirm server is alive
          2. start_app(hvd=Pura 90)             — install + launch entry
          3. perform_ui_action(screenshot, localPath=<host path>)
               — capture the device frame buffer to the host path
          4. get_app_ui_tree(mode=full, outputDirectory=<host dir>)
               — dump the full ArkUI component tree as a JSON file

        Returns (logs, result_dict) where result_dict has keys:
            success, errors, launch_log_path, screenshot_path,
            inspector_tree_path
        """
        logs: List[str] = []

        # Inject PROJECT_PATH so the deveco-mcp server roots/list reply
        # points at our project (same fix as build_project).
        project_path = task_dir / "Myapplication"
        deveco_cfg = self._resolve_deveco_mcp_config(mcp_configs, project_path)

        launch_log_path = Path(log_path) if log_path else (round_dir / "deveco_mcp_run.log")
        launch_log_path.parent.mkdir(parents=True, exist_ok=True)

        harmony_output_dir = round_dir / "harmony_output"
        harmony_output_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = harmony_output_dir / "screenshot.png"
        # get_app_ui_tree writes a timestamped JSON directly into
        # harmony_output/ (its outputDirectory arg). We then read the
        # newest such file, persist it as inspector_tree.json (the full
        # MCP response wrapper), and extract its inner `content` field
        # (the actual ArkUI component tree) into inspector_tree_content.json
        # — which is what the fidelity scorer actually consumes.
        inspector_path = harmony_output_dir / "inspector_tree.json"
        inspector_content_path = harmony_output_dir / "inspector_tree_content.json"

        if on_log:
            await on_log(f"Calling deveco-mcp: list → start_app → screenshot → get_app_ui_tree (device={hvd})...")
            await on_log(f"PROJECT_PATH injected: {project_path}")

        # ─── Single MCP session: list → start_app (retry on cold-boot
        # timeout) → screenshot → get_app_ui_tree.
        # CRITICAL: must all run in ONE MCP server process. Re-spawning
        # the server between calls kills the emulator it booted (the
        # DevEco MCP server manages the emulator lifecycle in-process),
        # so we'd get "Device error: Timeout waiting for emulator to
        # start" again on the next call. Instead, we give `start_app`
        # a `retry_on` config — if it returns that specific timeout
        # error, the client sleeps `retry_delay` and re-sends the same
        # tools/call in the same session, giving the emulator time to
        # finish booting. The emulator keeps booting in the background
        # while the server gave up; a retry a few seconds later catches
        # it ready, all without killing the session.
        client = self._mcp_client()
        try:
            results = await client.call_tools(
                deveco_cfg["command"],
                [
                    # Step 1: tools/list — confirm server alive + tools available
                    {"tool_name": "__list__", "timeout": 120},
                    # Step 2: start_app — install + launch entry ability.
                    # If the emulator isn't running yet, this boots it
                    # (can take ~30-60s). On cold-boot timeout, retry
                    # up to 2 more times in the SAME session — the
                    # emulator keeps booting in the background and the
                    # next attempt usually catches it ready.
                    # retry_on covers BOTH failure shapes start_app can
                    # return:
                    #   - JSON-RPC error "Timeout waiting for emulator to
                    #     start" (cold boot)
                    #   - content-text "failed to start ability" /
                    #     "Error Code" (install OK but launch blocked,
                    #     e.g. screen locked in developer mode).
                    # Retrying start_app in the same session gives the
                    # device a chance to settle; if it still fails after
                    # retry_max, _parse_run_result will report failure
                    # and run_and_capture returns success=False, so the
                    # caller skips screenshot + get_app_ui_tree.
                    {"tool_name": "start_app",
                     "arguments": {"hvd": hvd} if hvd else {},
                     "timeout": 600,
                     "retry_on": [
                         "Timeout waiting for emulator to start",
                         "failed to start ability",
                         "Error Code",
                     ],
                     "retry_delay": 5,
                     "retry_max": 2},
                    # Step 3: perform_ui_action(actionType=screenshot) —
                    # capture the device's current frame buffer and write
                    # the PNG to the host path via `localPath`.
                    # pre_delay=10 gives the app 10s to fully draw its
                    # first frame after start_app returns "launched" —
                    # without it, the screenshot may be a blank/black
                    # screen because the ability hasn't finished rendering.
                    {"tool_name": "perform_ui_action",
                     "arguments": {
                         "actionType": "screenshot",
                         "localPath": str(screenshot_path),
                         **({"hvd": hvd} if hvd else {}),
                     },
                     "pre_delay": 10,
                     "timeout": 180},
                    # Step 4: get_app_ui_tree(mode=full, outputDirectory) —
                    # dump the full ArkUI component tree as a JSON file
                    # inside outputDirectory. Both fields are required per
                    # the MCP schema. Writes a timestamped .json directly
                    # into harmony_output/; we pick the newest one and
                    # extract its `content` field below.
                    {"tool_name": "get_app_ui_tree",
                     "arguments": {
                         "mode": "full",
                         "outputDirectory": str(harmony_output_dir),
                         **({"hvd": hvd} if hvd else {}),
                     },
                     "pre_delay": 2,
                     "timeout": 180},
                ],
                env=deveco_cfg.get("env", {}),
                on_log=on_log,
            )
        except Exception as e:
            raise RuntimeError(f"run_and_capture MCP session failed: {e}")
        # call_tools kills the server in its finally block; no manual close.

        # Defensive: results may have fewer than 4 entries if the session
        # died mid-way; pad with empty dicts.
        while len(results) < 4:
            results.append({})
        list_result, start_result, ss_result, tree_result = (
            results[0], results[1], results[2], results[3]
        )

        # ─── Parse start_app result ───────────────────────────────────
        # isError=true or a text prompt asking the user to specify a device
        # both mean "start_app didn't actually launch". Real success looks
        # like: content[0].text contains "started successfully" /
        # "start ability successfully" with no isError flag.
        run_success, run_errors = self._parse_run_result(start_result)
        logs.append(f"run_and_capture: start_app success={run_success}, errors={len(run_errors)}")
        if on_log:
            await on_log(f"[d2c-run] start_app success={run_success}, errors={len(run_errors)}")
            if run_errors:
                for err in run_errors:
                    await on_log(f"[d2c-run]   error: {err.get('message', err)}")

        # If start_app failed, no point in parsing screenshot/tree — they'll
        # be empty anyway. Still return what we have so the caller can log.
        if not run_success:
            return logs, {
                "success": False,
                "errors": run_errors,
                "launch_log_path": str(launch_log_path),
                "screenshot_path": "",
                "inspector_tree_path": "",
            }

        # ─── Parse screenshot result ───────────────────────────────────
        # The MCP tool writes the PNG to localPath; we verify it landed
        # on disk. If it didn't (e.g. "Device error: Timeout..."), the
        # ss_result carries the error message — treat as non-fatal:
        # screenshot is optional, but UI tree likely also won't work.
        screenshot_ok = screenshot_path.exists()
        if screenshot_ok:
            logs.append(f"Screenshot: {screenshot_path}")
            if on_log:
                await on_log(f"[d2c-fetch] Screenshot saved: {screenshot_path.name}")
        else:
            ss_err = ""
            if isinstance(ss_result, dict):
                if ss_result.get("error"):
                    ss_err = str(ss_result["error"])
                elif isinstance(ss_result.get("text"), str):
                    ss_err = ss_result["text"][:300]
            logs.append(f"Screenshot capture failed (non-fatal): {ss_err}")
            if on_log:
                await on_log(f"[d2c-fetch] Screenshot capture failed (non-fatal): {ss_err}")

        # ─── Parse get_app_ui_tree result ──────────────────────────────
        # `get_app_ui_tree` writes a timestamped JSON file directly into
        # harmony_output/ (its outputDirectory arg). The JSON envelope has
        # the MCP `content` wrapper — the actual ArkUI component tree
        # lives under .content[0].text (which is itself a JSON string) or
        # .content directly. We persist the full envelope as
        # inspector_tree.json (for debugging) AND extract just the
        # component tree into inspector_tree_content.json for the fidelity
        # scorer to consume.
        tree_payload = None
        json_files = sorted(
            harmony_output_dir.glob("*.json"),
            key=lambda p: p.stat().st_mtime, reverse=True,
        ) if harmony_output_dir.exists() else []
        # Exclude our own stable-named files so we don't pick up the one
        # we wrote last round.
        json_files = [p for p in json_files if p.name not in (
            "inspector_tree.json", "inspector_tree_content.json"
        )]
        if json_files:
            newest = json_files[0]
            try:
                tree_payload = json.loads(newest.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                tree_payload = {"text": newest.read_text(encoding="utf-8", errors="replace")}
            # Remove the timestamped file so the dir stays clean and we
            # don't accidentally pick it up again next round.
            try:
                newest.unlink()
            except Exception:
                pass
        else:
            # Fall back to whatever the tool returned inline (older MCP
            # versions returned content[0].text instead of writing a file).
            if isinstance(tree_result, dict):
                content = tree_result.get("content", [])
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "text":
                            text = item.get("text", "")
                            try:
                                tree_payload = json.loads(text)
                            except Exception:
                                tree_payload = {"text": text}
                            break
                if tree_payload is None:
                    tree_payload = tree_result
            else:
                tree_payload = tree_result

        # Persist the full envelope for debugging.
        inspector_path.write_text(
            json.dumps(tree_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logs.append(f"Inspector tree: {inspector_path}")
        if on_log:
            await on_log(f"[d2c-fetch] UI tree saved: {inspector_path.name}")

        # Extract the `content` field from the dump into a separate file.
        # `get_app_ui_tree` writes a JSON file whose top level is the
        # device's window dump:
        #   {
        #     "ProcessID": 3055,
        #     "VsyncID": 63,
        #     "WindowID": 31,
        #     "content": { "$children": [...], "$attrs": {...}, ... },
        #     ...
        #   }
        # The `content` field IS the ArkUI component tree (a nested
        # object with $children / $attrs / $ID keys). Downstream fidelity
        # scoring only needs this tree, not the ProcessID/VsyncID wrapper.
        # So inspector_tree_content.json should contain JUST the value of
        # the `content` key — i.e. the tree object itself:
        #   { "$children": [...], "$attrs": {...}, ... }
        tree_content = None
        if isinstance(tree_payload, dict):
            if "content" in tree_payload:
                tree_content = tree_payload["content"]
            else:
                # No content field — persist the whole payload as-is so
                # downstream still has something to read.
                tree_content = tree_payload
        else:
            tree_content = {"raw": tree_payload}
        inspector_content_path.write_text(
            json.dumps(tree_content, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logs.append(f"Inspector tree content: {inspector_content_path}")
        if on_log:
            await on_log(f"[d2c-fetch] UI tree content saved: {inspector_content_path.name}")

        return logs, {
            "success": run_success,
            "errors": run_errors,
            "launch_log_path": str(launch_log_path),
            "screenshot_path": str(screenshot_path) if screenshot_ok else "",
            "inspector_tree_path": str(inspector_path),
            "inspector_tree_content_path": str(inspector_content_path),
        }

    def _parse_run_result(self, result: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
        """Parse a `start_app` MCP result into (success, errors).

        DevEco MCP `start_app` returns:
          - On success: content[0].text = "Application installed and
            started successfully on emulator..." with no isError flag.
          - On failure: either isError=true + an error message in
            content[0].text, OR a plain-text prompt asking the user to
            pick a device (no isError flag, just text starting with
            "请指定" / "hvd="). Both failure shapes need to be caught
            because the second one would otherwise be misclassified as
            success (the MCP spec says missing isError = success).
        """
        if not isinstance(result, dict):
            return False, [{"message": f"start_app returned non-dict: {result!r}"}]

        # MCP transport error (e.g. -32603 "Project path not found.")
        if result.get("error"):
            err = result["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return False, [{"message": f"start_app MCP error: {msg}"}]

        text = ""
        if isinstance(result.get("content"), list):
            for item in result["content"]:
                if isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text", "")
                    break
        elif isinstance(result.get("text"), str):
            text = result["text"]

        # Server says it failed
        if result.get("isError") is True:
            return False, [{"message": f"start_app failed: {text[:500]}"}]

        # No isError flag but the text is actually a "please specify a
        # device" prompt — treat as failure. DevEco MCP's start_app does
        # this when no device is specified; it returns plain text listing
        # available devices + "请使用 hvd 参数指定设备名称", with no
        # isError flag. Match on distinctive substrings.
        text_lower = text.lower()
        user_action_markers = ("请指定", "请使用", "available device", "hvd=")
        if any(m.lower() in text_lower for m in user_action_markers):
            return False, [{"message": f"start_app needs user input: {text[:500]}"}]

        # Mixed success/failure text: DevEco MCP's start_app returns a
        # single content[0].text that bundles "Install Output: ... install
        # bundle successfully" with "Start Output: error: failed to start
        # ability. Error Code:10106102 ...". The success markers ("started
        # successfully") appear in the install summary header, but the
        # ability launch actually failed. Detect the failure markers
        # FIRST so we don't get fooled by the install-only success line.
        # This runs AFTER mcp_client's content-text retry loop has already
        # exhausted its retry_max attempts, so if we still see these
        # markers here the launch genuinely failed.
        failure_markers = (
            "error: failed to start ability",
            "error code:",
            "error message:",
            "failed to start ability",
        )
        if any(m in text_lower for m in failure_markers):
            return False, [{"message": f"start_app launch failed: {text[:500]}"}]

        # Explicit success flag or isError=False — look for the actual
        # success markers in the text ("installed and started successfully"
        # / "start ability successfully"). If the text is empty but isError
        # is explicitly False, trust the flag.
        success_markers = (
            "started successfully",
            "start ability successfully",
            "installed and started",
        )
        if any(m in text_lower for m in success_markers):
            return True, []
        if result.get("isError") is False and not text:
            return True, []

        # Unknown shape — be conservative and treat as failure so the
        # caller doesn't silently skip the run+screenshot step.
        return False, [{"message": f"start_app unrecognized response: {text[:500]}"}]

    def _find_hdc(self) -> Optional[str]:
        """Find hdc binary."""
        try:
            from services.environment_config_service import get_platform_config
            hdc_dir = (get_platform_config().get("hdc") or {}).get("path", "")
            if hdc_dir:
                hdc_path = str(Path(hdc_dir) / "hdc")
                if Path(hdc_path).exists():
                    return hdc_path
        except Exception:
            pass
        # Try PATH
        try:
            import shutil as _shutil
            return _shutil.which("hdc")
        except Exception:
            return None

    def _run_hdc_command(self, hdc_path: str, args: List[str]) -> subprocess.CompletedProcess:
        """Run hdc command synchronously."""
        return subprocess.run(
            [hdc_path] + args,
            capture_output=True,
            text=True,
            timeout=60,
        )

    # ─── Score Fidelity ────────────────────────────────────────────

    async def score_fidelity(
        self,
        task,
        round_dir: Path,
        figma_screenshot: Path,
        figma_layout: Path,
        harmony_screenshot: Path,
        harmony_inspector_tree: Path,
        on_log=None,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Reuse FidelityService for comparison analysis + report generation.

        Returns (logs, result_dict) with keys:
            metrics_path, report_dir, summary_path, overall_score, issues
        """
        from services.fidelity_service import FidelityService, _task_output_dir, parse_fidelity_params

        logs: List[str] = []
        round_dir.mkdir(parents=True, exist_ok=True)

        # Copy Figma baseline to round_dir/figma_baseline and pre-generate
        # the cleaned layout tree so FidelityService's url-mode compare can
        # find figma_layout_raw_cleaned.json.
        figma_baseline_dir = round_dir / "figma_baseline"
        figma_baseline_dir.mkdir(parents=True, exist_ok=True)
        figma_screenshot_dst = figma_baseline_dir / "figma_screenshot.png"
        figma_layout_raw_dst = figma_baseline_dir / "figma_layout_raw.json"
        figma_layout_cleaned_dst = figma_baseline_dir / "figma_layout_raw_cleaned.json"
        shutil.copy2(str(figma_screenshot), str(figma_screenshot_dst))
        shutil.copy2(str(figma_layout), str(figma_layout_raw_dst))
        # Pre-generate cleaned tree so compare_fidelity (url mode) finds it
        # and has_layout_data becomes True.
        if figma_layout_raw_dst.exists():
            try:
                from services.fidelity import clean_layout_tree
                clean_layout_tree(str(figma_layout_raw_dst), str(figma_baseline_dir))
                logs.append(f"Pre-generated cleaned layout tree: {figma_layout_cleaned_dst}")
                if on_log:
                    await on_log("[d2c-fidelity] Pre-generated cleaned layout tree")
            except Exception as exc:
                logs.append(f"Warning: pre-generating cleaned layout failed: {exc}")

        # Create a task copy and REWRITE custom_prompt so that the fidelity
        # params resolve to this round_dir (not the user's workspace_path).
        # Key point: parse_fidelity_params uses the LAST occurrence of each
        # key, so we append our own values at the end. We explicitly override
        # WORKSPACE_PATH to empty so _task_output_dir falls through to
        # task_copy.assets_output_path = round_dir.
        import copy
        task_copy = copy.deepcopy(task)
        task_copy.assets_output_path = str(round_dir)

        prompt = task_copy.custom_prompt or ""
        prompt += f"\n\nD2C FIDELITY CONTEXT:\n"
        prompt += f"FIGMA_INPUT_MODE: url\n"
        prompt += f"FIGMA_SCREENSHOT: {figma_screenshot_dst}\n"
        prompt += f"FIGMA_LAYOUT_TREE: {figma_layout_raw_dst}\n"
        prompt += f"HARMONY_SCREENSHOT: {harmony_screenshot}\n"
        prompt += f"HARMONY_INSPECTOR_TREE: {harmony_inspector_tree}\n"
        # Override the user's WORKSPACE_PATH so _task_output_dir returns
        # round_dir (via task_copy.assets_output_path) instead of the
        # user's workspace / task.id.
        prompt += f"WORKSPACE_PATH: \n"
        task_copy.custom_prompt = prompt

        # Step 1: compare_fidelity
        logs.append("Running FidelityService.compare_fidelity...")
        if on_log:
            await on_log("Comparing Figma baseline with HarmonyOS rendering...")

        comp_logs, comp_result = await asyncio.to_thread(FidelityService().compare_fidelity, task_copy)
        logs.extend(comp_logs)

        metrics_path = comp_result.get("metrics_path", str(round_dir / "comparison" / "metrics.json"))
        logs.append(f"Metrics: {metrics_path}")

        # Step 2: generate_report
        logs.append("Running FidelityService.generate_report...")
        if on_log:
            await on_log("Generating fidelity report...")

        rep_logs, rep_result = await asyncio.to_thread(FidelityService().generate_report, task_copy)
        logs.extend(rep_logs)

        report_dir = rep_result.get("report_dir", str(round_dir / "report"))
        summary_path = rep_result.get("summary_path", str(Path(report_dir) / "fidelity_summary.json"))

        logs.append(f"Report: {report_dir}")
        logs.append(f"Summary: {summary_path}")

        # Read summary for score and issues
        overall_score = 0
        issues: List[Dict] = []
        try:
            summary = json.loads(Path(summary_path).read_text(encoding="utf-8"))
            overall_score = summary.get("overall_score", 0)
            issues = summary.get("issues", [])
        except Exception as e:
            logs.append(f"Warning: failed to read summary: {e}")

        return logs, {
            "metrics_path": metrics_path,
            "report_dir": report_dir,
            "summary_path": summary_path,
            "overall_score": overall_score,
            "issues": issues,
        }
