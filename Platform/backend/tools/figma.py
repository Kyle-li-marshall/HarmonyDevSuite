"""Low-level Figma reference parsing and Anchor MCP calls."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.mcp import McpStdioClient


class FigmaToolError(ValueError):
    pass


@dataclass(frozen=True)
class FigmaReference:
    url: str
    file_key: str
    node_id: Optional[str]

    @property
    def api_node_id(self) -> Optional[str]:
        return self.node_id.replace("-", ":") if self.node_id else None


def parse_figma_reference(url: str) -> FigmaReference:
    normalized = str(url or "").strip()
    file_match = re.search(
        r"/(?:design|file)/([A-Za-z0-9]+)(?:/|$)",
        normalized,
    )
    if not file_match:
        raise FigmaToolError("Figma URL is missing a design/file key")
    node_match = re.search(r"[?&]node-id=([0-9]+(?:-|%3A|:)[0-9]+)", normalized)
    node_id = (
        node_match.group(1).replace("%3A", "-", 1).replace(":", "-", 1)
        if node_match
        else None
    )
    return FigmaReference(normalized, file_match.group(1), node_id)


class AnchorFigmaTool:
    """Typed boundary around the two Anchor MCP tools used by the platform."""

    def __init__(self, mcp_client: McpStdioClient) -> None:
        self._mcp = mcp_client

    async def convert_to_jsx(
        self,
        mcp_configs: List[Dict[str, Any]],
        reference: FigmaReference,
        workspace_root: Path,
        *,
        timeout: int = 600,
        on_log=None,
    ) -> Dict[str, Any]:
        return await self._mcp.call_tool_by_key(
            mcp_configs,
            "anchor-d2c-mcp",
            "figma_to_code_convert",
            {
                "figmaUrl": reference.url,
                "framework": "Tailwind",
                "generationMode": "jsx",
                "workspaceRoot": str(Path(workspace_root).resolve()),
            },
            timeout=timeout,
            on_log=on_log,
        )
    async def fetch_screenshot(
        self,
        mcp_configs: List[Dict[str, Any]],
        reference: FigmaReference,
        workspace_root: Path,
        *,
        timeout: int = 600,
        on_log=None,
    ) -> Dict[str, Any]:
        return await self._mcp.call_tool_by_key(
            mcp_configs,
            "anchor-d2c-mcp",
            "figma_to_code_fetch_screenshot",
            {
                "figmaUrl": reference.url,
                "workspaceRoot": str(Path(workspace_root).resolve()),
            },
            timeout=timeout,
            on_log=on_log,
        )
