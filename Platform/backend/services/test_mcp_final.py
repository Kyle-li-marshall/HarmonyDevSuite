"""Final verification: test that stderr streams in real time and the call completes."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services.mcp_client import McpStdioClient

FIGMA_URL = "https://www.figma.com/design/NmXUtaxzYTztdOfskc6yJI/D2C_case?node-id=8-8274&t=52Rj0soBNAgAFtnz-0"
FIGMA_TOKEN = "figd_bsL6Md1cVq-9A9uuOPSQwfmJCl5EvobWAnZaxcVy"
WORKSPACE = r"D:\harmony_suit_workspace\task-test-final\figma_fetch"

os.makedirs(WORKSPACE, exist_ok=True)

COMMAND = [
    r"C:\Users\Nick\AppData\Roaming\npm\pnpm.cmd",
    "--dir",
    r"D:\code\anchor-d2c-mcp\apps\figma-rest-mcp-server",
    "exec",
    "tsx",
    "src/stdio.ts",
]


async def on_log(msg: str):
    print(f"[log] {msg}", flush=True)


async def main():
    client = McpStdioClient()
    print("Starting test...", flush=True)

    result = await client.call_tool(
        command=COMMAND,
        tool_name="figma_to_code_convert",
        arguments={
            "figmaUrl": FIGMA_URL,
            "framework": "Tailwind",
            "generationMode": "jsx",
            "workspaceRoot": WORKSPACE,
        },
        env={"FIGMA_ACCESS_TOKEN": FIGMA_TOKEN},
        timeout=600,
        on_log=on_log,
    )

    print(f"\nResult: framework={result.get('framework')} code_len={len(str(result.get('code','')))} warnings={len(result.get('warnings',[]))}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
