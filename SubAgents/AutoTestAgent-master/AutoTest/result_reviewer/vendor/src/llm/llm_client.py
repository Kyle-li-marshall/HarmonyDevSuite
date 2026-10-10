"""llm_client.py — OpenAI-compatible HTTP client for real LLM integration.

No third-party dependencies; uses urllib.request only.
"""

from __future__ import annotations
import json
import os
import ssl
import time
import urllib.error
import urllib.request

from src.core.schemas import LLMResponse, ToolCall


RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

# optional TLS knobs for real endpoints behind a corporate/self-signed CA.
# Default behavior is UNCHANGED (ssl_context stays None → urlopen uses the
# stdlib default); certifi is never auto-used — the CA must be given explicitly.
_CA_BUNDLE_ENV = "HMOS_LLM_CA_BUNDLE"
_SSL_VERIFY_ENV = "HMOS_LLM_SSL_VERIFY"
_VERIFY_OFF_VALUES = frozenset({"0", "false", "False", "no", "off"})

# optional output-length / response-format knobs (issue #10.7). Default omits
# both fields so old behavior and old endpoints are unaffected.
_MAX_TOKENS_ENV = "HMOS_LLM_MAX_TOKENS"
_RESPONSE_FORMAT_ENV = "HMOS_LLM_RESPONSE_FORMAT"


def _env_positive_int(name: str) -> int | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    return val if val > 0 else None


def _env_response_format() -> dict | None:
    if (os.environ.get(_RESPONSE_FORMAT_ENV) or "").strip() == "json_object":
        return {"type": "json_object"}
    return None


def _resolve_ssl_context(
    ssl_context: ssl.SSLContext | None,
    ca_bundle: str | None,
) -> ssl.SSLContext | None:
    """Resolve an optional ssl.SSLContext for chat_completion.

    Precedence (first match wins):
      1. an explicitly passed ssl_context
      2. an explicit CA bundle (ca_bundle arg or HMOS_LLM_CA_BUNDLE env) →
         a verifying context loaded from that file
      3. HMOS_LLM_SSL_VERIFY in {0,false,no,off} → an UNVERIFIED context
         (local-debug escape hatch only; verification stays ON by default)
      4. otherwise None → caller omits context= so stdlib default applies
    """
    if ssl_context is not None:
        return ssl_context
    bundle = ca_bundle or os.environ.get(_CA_BUNDLE_ENV)
    if bundle:
        return ssl.create_default_context(cafile=bundle)
    verify = os.environ.get(_SSL_VERIFY_ENV)
    if verify is not None and verify.strip() in _VERIFY_OFF_VALUES:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return None


class LLMClient:
    """OpenAI-compatible chat completion client.

    Usage:
        client = LLMClient(api_key="sk-...", base_url="https://...", model="qwen3.5-plus")
        response = client.chat_completion(messages=[{"role": "user", "content": "hi"}])
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float = 0.0,
        top_p: float = 0.1,
        max_retries: int = 3,
        timeout: float = 300.0,
        retry_backoff: float = 1.0,
        ssl_context: ssl.SSLContext | None = None,
        ca_bundle: str | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.top_p = top_p
        self.max_retries = max_retries
        self.timeout = timeout
        self.retry_backoff = retry_backoff
        # None keeps the exact prior behavior (urlopen called without context=)
        self.ssl_context = _resolve_ssl_context(ssl_context, ca_bundle)

    def _build_chat_request(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> urllib.request.Request:
        url = f"{self.base_url}/chat/completions"
        body_dict: dict = {
            "model": model or self.model,
            "messages": messages,
            "temperature": self.temperature,
            "top_p": self.top_p,
        }
        if tools is not None:
            body_dict["tools"] = tools
        resolved_max = max_tokens if max_tokens is not None else _env_positive_int(
            _MAX_TOKENS_ENV
        )
        if resolved_max:
            body_dict["max_tokens"] = resolved_max
        resolved_rf = response_format if response_format is not None else (
            _env_response_format()
        )
        if resolved_rf:
            body_dict["response_format"] = resolved_rf
        body = json.dumps(body_dict, ensure_ascii=False).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        return urllib.request.Request(url, data=body, headers=headers, method="POST")

    def _do_single_request(self, req: urllib.request.Request) -> dict:
        open_kwargs: dict = {"timeout": self.timeout}
        if self.ssl_context is not None:
            open_kwargs["context"] = self.ssl_context
        with urllib.request.urlopen(req, **open_kwargs) as resp:
            raw = resp.read()
        return json.loads(raw)

    def chat_completion(
        self,
        messages: list[dict],
        model: str | None = None,
        max_tokens: int | None = None,
        response_format: dict | None = None,
    ) -> dict:
        """Make a single chat completion request.

        Args:
            messages: OpenAI messages format [{role, content}, ...]
            model: optional per-call model override (e.g. a VL model for visual
                review); falls back to the client's configured model.
            max_tokens: optional per-call output cap; falls back to
                HMOS_LLM_MAX_TOKENS. Only written to the body when resolved > 0
                (avoids truncated long JSON on the attribution stage).
            response_format: optional OpenAI response_format; falls back to
                HMOS_LLM_RESPONSE_FORMAT=json_object. Only written when set, so
                endpoints that reject the field are unaffected by default.

        Returns:
            Parsed JSON response dict (OpenAI-compatible shape).

        Raises:
            urllib.error.HTTPError: on non-retryable HTTP errors (4xx except 429)
            RuntimeError: on max retries exhausted for retryable errors
        """
        req = self._build_chat_request(
            messages, model=model, max_tokens=max_tokens, response_format=response_format
        )

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return self._do_single_request(req)
            except urllib.error.HTTPError as e:
                last_error = e
                if e.code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    time.sleep(self.retry_backoff * (2 ** attempt))
                    continue
                if e.code in RETRYABLE_STATUS_CODES:
                    raise RuntimeError(
                        f"Max retries ({self.max_retries}) exhausted for HTTP {e.code}"
                    ) from e
                raise
            except urllib.error.URLError as e:
                last_error = e
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff * (2 ** attempt))
                    continue
                raise RuntimeError(
                    f"Max retries ({self.max_retries}) exhausted for URLError: {e}"
                ) from e

        raise RuntimeError(
            f"Max retries ({self.max_retries}) exhausted: {last_error}"
        )

    def chat_completion_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
    ) -> LLMResponse:
        """Make a chat completion request with tool-calling enabled.

        Used by T7/T9.5 agent loops. Does NOT retry on HTTP errors — the agent
        loop handles retries via re-dispatch. Returns an LLMResponse; when the
        model invokes a tool, content is None and tool_calls is non-empty.

        Args:
            messages: OpenAI messages format; may include prior assistant
                tool_calls and tool-result messages.
            tools: OpenAI tools schema (e.g. GET_STEP_SCREENSHOT_TOOL wrapped in
                a list).

        Returns:
            LLMResponse with content (str | None) and parsed tool_calls.

        Raises:
            urllib.error.HTTPError / URLError: on transport errors (no retry).
            ValueError: if the response is missing choices or a tool_call is
                malformed (missing function.name / invalid arguments JSON).
        """
        req = self._build_chat_request(messages, tools=tools)
        data = self._do_single_request(req)
        return _parse_llm_response(data)


def _parse_llm_response(data: dict) -> LLMResponse:
    choices = data.get("choices") or []
    if not choices:
        raise ValueError(f"LLM response missing choices: {data}")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    raw_tool_calls = msg.get("tool_calls") or []
    parsed_calls: list[ToolCall] = []
    for tc in raw_tool_calls:
        tc_id = tc.get("id") or ""
        fn = tc.get("function") or {}
        name = fn.get("name") or ""
        if not name:
            raise ValueError(f"tool_call missing function.name: {tc}")
        args_str = fn.get("arguments")
        if args_str is None:
            args: dict = {}
        elif isinstance(args_str, str):
            try:
                args = json.loads(args_str)
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"malformed tool_call arguments: {e.msg}"
                ) from e
        else:
            args = args_str
        parsed_calls.append(ToolCall(id=tc_id, name=name, arguments=args))
    return LLMResponse(content=content, tool_calls=parsed_calls)
