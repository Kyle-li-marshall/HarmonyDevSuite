from __future__ import annotations

import json
import re


class NodeBoundaryService:
    @staticmethod
    def forbidden_analysis_command(line: str) -> str | None:
        normalized = line.lower()
        if re.search(r"(?:\./)?gradlew?\b[^\n]*(?:assemble|build|publish|compile|test)", normalized):
            return "gradle-build"
        if re.search(r"\bohpm\b[^\n]*(?:install|update)", normalized):
            return "ohpm"
        if re.search(r"\bhvigor(?:w)?(?:\.js)?\b", normalized):
            return "hvigor"
        if re.search(r"\bhdc\b[^\n]*\binstall\b", normalized):
            return "hdc-install"
        return None

    @staticmethod
    def extract_bash_command(line: str) -> str | None:
        """Return the command from a completed bash tool event, never its output."""
        if "[tool_use]" not in line or '"tool":"bash"' not in line.replace(" ", ""):
            return None
        json_start = line.find("{")
        if json_start < 0:
            return None
        try:
            event = json.loads(line[json_start:])
        except (json.JSONDecodeError, TypeError):
            command_match = re.search(
                r'"command"\s*:\s*("(?:\\.|[^"\\])*")',
                line[json_start:],
            )
            if not command_match:
                return None
            try:
                command = json.loads(command_match.group(1))
            except (json.JSONDecodeError, TypeError):
                return None
            return command.strip() if isinstance(command, str) and command.strip() else None
        part = event.get("part") if isinstance(event, dict) else None
        if not isinstance(part, dict) or part.get("tool") != "bash":
            return None
        state = part.get("state")
        tool_input = state.get("input") if isinstance(state, dict) else None
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        return command.strip() if isinstance(command, str) and command.strip() else None

    @classmethod
    def forbidden_command_for_node(cls, node_id: str, command: str) -> str | None:
        normalized = command.lower()
        if re.search(r"\bhdc\b[^\n]*\binstall\b", normalized):
            return "hdc-install"
        if node_id in {"analyze", "diff-analyze"}:
            return cls.forbidden_analysis_command(command)
        return None
