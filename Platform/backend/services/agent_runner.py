from __future__ import annotations
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path
from models.models import PipelineNode


class AgentRunner:
    SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
    SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"

    async def run_node(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        if node.subagent_type:
            return self._run_subagent(node, android_path, target_path, output_path)
        if node.skill:
            return self._run_skill(node, android_path, target_path, output_path)
        return self._run_mock(node)

    async def _run_skill(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        skill_path = self._find_skill_path(node.skill)
        if not skill_path:
            yield f"[ERROR] Skill '{node.skill}' not found in Skills directory"
            raise ValueError(f"Skill {node.skill} not found")

        skill_md = skill_path / "SKILL.md"
        if not skill_md.exists():
            yield f"[ERROR] SKILL.md not found for '{node.skill}'"
            raise ValueError(f"SKILL.md not found for {node.skill}")

        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node: {node.name} ({node.id}) ==="
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Skill: {node.skill}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Android: {android_path}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Target: {target_path}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Output: {output_path}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Loading SKILL.md from {skill_md}..."

        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "opencode",
            "--skill", node.skill,
            "--args", f"{android_path} {target_path} {output_path}",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        async for line in self._stream_process(proc):
            yield line

        returncode = await proc.wait()
        if returncode != 0:
            yield f"[{datetime.now().strftime('%H:%M:%S')}] Process exited with code {returncode}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node {node.id} completed ==="

    async def _run_subagent(self, node: PipelineNode, android_path: str, target_path: str, output_path: str):
        subagent_dir = self.SUBAGENTS_DIR / node.subagent_type
        if not subagent_dir.exists():
            yield f"[ERROR] SubAgent '{node.subagent_type}' not found"
            raise ValueError(f"SubAgent {node.subagent_type} not found")

        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node: {node.name} ({node.id}) ==="
        yield f"[{datetime.now().strftime('%H:%M:%S')}] SubAgent: {node.subagent_type}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Starting subagent execution..."

        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "AutoTest",
            "--task", f"Test converted app at {target_path}",
            "--report-dir", output_path or "./reports",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=str(subagent_dir),
        )
        async for line in self._stream_process(proc):
            yield line

        returncode = await proc.wait()
        yield f"[{datetime.now().strftime('%H:%M:%S')}] SubAgent exited with code {returncode}"
        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node {node.id} completed ==="

    async def _run_mock(self, node: PipelineNode):
        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node: {node.name} ({node.id}) ==="
        yield f"[{datetime.now().strftime('%H:%M:%S')}] Starting mock execution for '{node.name}'..."

        steps = [
            f"[{datetime.now().strftime('%H:%M:%S')}] Analyzing project structure...",
            f"[{datetime.now().strftime('%H:%M:%S')}] Processing input files...",
            f"[{datetime.now().strftime('%H:%M:%S')}] Generating output artifacts...",
            f"[{datetime.now().strftime('%H:%M:%S')}] Writing reports...",
            f"[{datetime.now().strftime('%H:%M:%S')}] Mock execution completed successfully.",
        ]
        for step in steps:
            yield step
            await asyncio.sleep(0.8)

        yield f"[{datetime.now().strftime('%H:%M:%S')}] === Node {node.id} completed ==="

    async def _stream_process(self, proc: asyncio.subprocess.Process):
        while True:
            line_bytes = await proc.stdout.readline()
            if not line_bytes:
                break
            line = line_bytes.decode("utf-8", errors="replace").rstrip()
            if line:
                yield f"[{datetime.now().strftime('%H:%M:%S')}] {line}"

    def _find_skill_path(self, skill_name: str) -> Path | None:
        for category_dir in self.SKILLS_DIR.iterdir():
            if not category_dir.is_dir():
                continue
            for skill_dir in category_dir.iterdir():
                if not skill_dir.is_dir():
                    continue
                if skill_dir.name == skill_name:
                    return skill_dir
                for sub_dir in skill_dir.iterdir():
                    if sub_dir.is_dir() and sub_dir.name == skill_name:
                        return sub_dir
        return None