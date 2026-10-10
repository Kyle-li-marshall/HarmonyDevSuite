from __future__ import annotations

import urllib.error

from src.core.exceptions import LLMFailureError
from src.llm.llm_client import LLMClient
from src.llm.prompt_templates import build_t45_messages, parse_llm_json_response


_MAX_T45_ATTEMPTS = 3


def t45_classify(
    spec: str,
    agent_observations: list[dict],
    layout_info: dict,
    vl_available: bool,
    llm_client: LLMClient,
) -> dict:
    messages = build_t45_messages(spec, agent_observations, layout_info, vl_available)
    last_error: Exception | None = None
    for _ in range(_MAX_T45_ATTEMPTS):
        try:
            response = llm_client.chat_completion_with_tools(messages, tools=[])
            content = response.content or ""
            parsed = parse_llm_json_response(
                content, required_keys=["assertion_semantics"]
            )
            if "assertion_semantics" not in parsed:
                raise ValueError("response missing assertion_semantics key")
            parsed.setdefault("step_mapping", [])
            return parsed
        except (ValueError, urllib.error.URLError) as e:
            last_error = e
            continue
    raise LLMFailureError(
        f"T4.5 classification failed after {_MAX_T45_ATTEMPTS} attempts: {last_error}"
    )


def _t45_deterministic_default() -> dict:
    return {
        "step_mapping": [],
        "assertion_semantics": [
            {
                "assertion": "T4.5 LLM unavailable — assertion semantics not classified",
                "assertion_type": "unknown",
                "verification_method": "unavailable",
                "hit": None,
                "sub_assertions": [],
            }
        ],
    }
