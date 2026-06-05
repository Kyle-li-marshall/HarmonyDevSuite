import ast
import json
import re
from typing import Any, Dict


class MaiUiParser:
    @property
    def coordinate_scale(self) -> int:
        return 1000

    def parse(self, llm_output: str, screen_width: int, screen_height: int) -> tuple[str, dict]:
        result = self.parse_tagged_text(llm_output)
        return result["tool_call"]["name"], result["tool_call"]["arguments"]

    def parse_tagged_text(self, text: str) -> Dict[str, Any]:
        """
        Parse text containing XML-style tags to extract thinking and tool_call content.

        Args:
            text: Text containing <thinking> and <tool_call> tags.

        Returns:
            Dictionary with keys:
                - "thinking": Content inside <thinking> tags (str or None)
                - "tool_call": Parsed JSON content inside <tool_call> tags (dict or None)

        Raises:
            ValueError: If tool_call content is not valid JSON.
        """
        # Handle thinking model output format (uses </think> instead of </thinking>)
        if "</think>" in text and "</thinking>" not in text:
            text = text.replace("</think>", "</thinking>")
            text = "<thinking>" + text

        # Define regex pattern with non-greedy matching
        pattern = r"<thinking>(.*?)</thinking>.*?<tool_call>(.*?)</tool_call>"

        result: Dict[str, Any] = {
            "thinking": None,
            "tool_call": None,
        }

        # Use re.DOTALL to match newlines
        match = re.search(pattern, text, re.DOTALL)
        if match:
            result = {
                "thinking": match.group(1).strip().strip('"'),
                "tool_call": match.group(2).strip().strip('"'),
            }

        # Parse tool_call as JSON
        if result["tool_call"]:
            try:
                result["tool_call"] = json.loads(result["tool_call"])
            except json.JSONDecodeError as e:
                raise ValueError(f"Invalid JSON in tool_call: {e}")

        return result

    def _parse_finish(self, action_str: str) -> dict[str, Any]:
        try:
            params = self._extract_params(action_str, "finish")
            return {
                "_metadata": "finish",
                "message": params.get("message", "Task completed"),
            }
        except Exception as e:
            raise ValueError(f"Failed to parse finish action: {e}") from e

    def _parse_do(self, action_str: str, screen_width: int, screen_height: int) -> dict[str, Any]:
        try:
            params = self._extract_params(action_str, "do")
            action_name = params.get("action", "")

            result = {
                "_metadata": "do",
                "action": action_name,
            }

            for key, value in params.items():
                if key != "action":
                    if key in ["element", "start", "end"] and isinstance(value, (list, tuple)):
                        result[key] = self._convert_relative_to_absolute(
                            value, screen_width, screen_height
                        )
                    else:
                        result[key] = value

            return result
        except Exception as e:
            raise ValueError(f"Failed to parse do action: {e}") from e

    def _convert_relative_to_absolute(
            self, element: list[int] | tuple[int, ...], screen_width: int, screen_height: int
    ) -> list[int]:
        if len(element) != 2:
            return list(element)
        x = int(element[0] / 1000 * screen_width)
        y = int(element[1] / 1000 * screen_height)
        return [x, y]

    def _extract_params(self, action_str: str, function_name: str) -> dict[str, Any]:
        prefix = f"{function_name}("
        if not action_str.startswith(prefix):
            raise ValueError(f"Action does not start with {prefix}")

        params_str = action_str[len(prefix): -1]

        params: dict[str, Any] = {}
        current_key = None
        current_value = ""
        in_quotes = False
        quote_char = None
        bracket_depth = 0
        i = 0

        while i < len(params_str):
            char = params_str[i]

            if char in ('"', "'") and (i == 0 or params_str[i - 1] != "\\"):
                if not in_quotes:
                    in_quotes = True
                    quote_char = char
                elif char == quote_char:
                    in_quotes = False
                    quote_char = None

            if not in_quotes:
                if char in ("[", "{"):
                    bracket_depth += 1
                elif char in ("]", "}"):
                    bracket_depth -= 1

                if char == "=" and bracket_depth == 0:
                    current_key = current_value.strip()
                    current_value = ""
                    i += 1
                    continue

                if char == "," and bracket_depth == 0:
                    if current_key:
                        params[current_key] = self._parse_value(current_value.strip())
                        current_key = None
                        current_value = ""
                    i += 1
                    continue

            current_value += char
            i += 1

        if current_key:
            params[current_key] = self._parse_value(current_value.strip())

        return params

    def _parse_value(
            self, value_str: str
    ) -> str | int | float | bool | list | dict | None:
        value_str = value_str.strip()

        if not value_str:
            return ""

        try:
            return ast.literal_eval(value_str)  # type: ignore[no-any-return]
        except (ValueError, SyntaxError):
            return value_str
