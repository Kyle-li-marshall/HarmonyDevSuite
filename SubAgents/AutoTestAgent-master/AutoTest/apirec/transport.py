"""HTTP transport layer for recording raw API requests and responses."""

import asyncio
import json
import time
from typing import Optional, AsyncIterator

import httpx

from AutoTest.logger import logger
from AutoTest.apirec.recorder import APIRecorder
from AutoTest.apirec.context import get_step_number


class RecordingAsyncByteStream(httpx.AsyncByteStream):
    """Wraps the original byte stream, accumulates chunks, records on completion."""

    def __init__(
        self,
        original_stream: httpx.AsyncByteStream,
        recorder: APIRecorder,
        source: str,
        run_id: Optional[str],
        model: str,
        request_body: dict,
        start_time: float,
        step_number: Optional[int] = None,
    ):
        self._original_stream = original_stream
        self._recorder = recorder
        self._source = source
        self._run_id = run_id
        self._model = model
        self._request_body = request_body
        self._start_time = start_time
        self._step_number = step_number
        self._chunks: list[bytes] = []
        self._recorded = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        try:
            async for chunk in self._original_stream:
                self._chunks.append(chunk)
                yield chunk
        finally:
            if not self._recorded:
                await self._record_stream_response()
                self._recorded = True

    async def aclose(self) -> None:
        if not self._recorded and self._chunks:
            await self._record_stream_response()
            self._recorded = True
        if hasattr(self._original_stream, 'aclose'):
            await self._original_stream.aclose()

    async def _record_stream_response(self):
        """Record the accumulated stream response."""
        duration_ms = int((time.time() - self._start_time) * 1000)

        full_response = b"".join(self._chunks)
        response_text = full_response.decode('utf-8', errors='replace')

        # 从 SSE chunks 中提取 token 用量
        prompt_tokens = None
        completion_tokens = None
        total_tokens = None

        for line in response_text.split('\n'):
            if line.startswith('data: '):
                data_str = line[6:]
                if data_str == '[DONE]':
                    continue
                try:
                    data = json.loads(data_str)
                    if 'usage' in data and data['usage']:
                        usage = data['usage']
                        prompt_tokens = usage.get('prompt_tokens')
                        completion_tokens = usage.get('completion_tokens')
                        total_tokens = usage.get('total_tokens')
                except json.JSONDecodeError:
                    continue

        # 检测截断
        is_truncated = len(response_text) > 50000
        truncated_text = response_text[:50000] if is_truncated else response_text
        
        # 直接录制，不用 create_task
        await self._recorder.record(
            source=self._source,
            model=self._model,
            request_params=self._request_body,
            response_data={"_stream": truncated_text, "_truncated": is_truncated},
            duration_ms=duration_ms,
            is_stream=True,
            run_id=self._run_id,
            step_number=self._step_number,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )


class RecordingTransport(httpx.AsyncHTTPTransport):
    """Intercepts HTTP requests/responses at the transport layer."""

    def __init__(self, recorder: APIRecorder, source: str, run_id: Optional[str] = None, **kwargs):
        super().__init__(**kwargs)
        self._recorder = recorder
        self._source = source
        self._run_id = run_id

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        start_time = time.time()

        # 读取原始请求体
        request_body = None
        if request.content:
            try:
                request_body = json.loads(request.content.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError):
                request_body = {"_raw": request.content.decode('utf-8', errors='replace')}

        model = "unknown"
        is_stream = False
        if request_body and isinstance(request_body, dict):
            model = request_body.get("model", "unknown")
            is_stream = bool(request_body.get("stream", False))

        # 读取当前步骤号（由 hooks 通过 contextvars 设置）
        step_number = get_step_number()
        logger.info(f"[RecordingTransport] step_number from contextvar: {step_number}")

        try:
            response = await super().handle_async_request(request)
            duration_ms = int((time.time() - start_time) * 1000)

            if is_stream:
                # 流式：保存原始流，替换为录制包装器
                original_stream = response.stream
                wrapper = RecordingAsyncByteStream(
                    original_stream=original_stream,
                    recorder=self._recorder,
                    source=self._source,
                    run_id=self._run_id,
                    model=model,
                    request_body=request_body or {},
                    start_time=start_time,
                    step_number=step_number,
                )
                response.stream = wrapper
                return response
            else:
                # 非流式：读取完整响应
                await response.aread()
                response_body = None
                if response.content:
                    try:
                        response_body = json.loads(response.content.decode('utf-8'))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        response_body = {"_raw": response.content.decode('utf-8', errors='replace')}

                prompt_tokens = None
                completion_tokens = None
                total_tokens = None
                if response_body and isinstance(response_body, dict):
                    usage = response_body.get("usage", {})
                    if usage:
                        prompt_tokens = usage.get("prompt_tokens")
                        completion_tokens = usage.get("completion_tokens")
                        total_tokens = usage.get("total_tokens")

                await self._record_async(
                    model=model,
                    request_params=request_body or {},
                    response_data=response_body or {},
                    duration_ms=duration_ms,
                    is_stream=False,
                    step_number=step_number,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                )

                return response

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            error_msg = str(e) if str(e) else f"{type(e).__name__}"

            await self._record_async(
                model=model,
                request_params=request_body or {},
                response_data={},
                duration_ms=duration_ms,
                is_stream=is_stream,
                step_number=step_number,
                error=error_msg,
            )

            raise

    async def _record_async(
        self,
        model: str,
        request_params: dict,
        response_data: dict,
        duration_ms: int,
        is_stream: bool,
        step_number: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        error: Optional[str] = None,
    ):
        try:
            await self._recorder.record(
                source=self._source,
                model=model,
                request_params=request_params,
                response_data=response_data,
                duration_ms=duration_ms,
                is_stream=is_stream,
                run_id=self._run_id,
                step_number=step_number,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                error=error,
            )
        except Exception as e:
            logger.warning(f"Failed to record API call: {e}")


class RecordingSyncTransport(httpx.HTTPTransport):
    """Sync version of recording transport."""

    def __init__(self, recorder: APIRecorder, source: str, run_id: Optional[str] = None, **kwargs):
        super().__init__(**kwargs)
        self._recorder = recorder
        self._source = source
        self._run_id = run_id

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        start_time = time.time()

        request_body = None
        if request.content:
            try:
                request_body = json.loads(request.content.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError):
                request_body = {"_raw": request.content.decode('utf-8', errors='replace')}

        model = "unknown"
        is_stream = False
        if request_body and isinstance(request_body, dict):
            model = request_body.get("model", "unknown")
            is_stream = bool(request_body.get("stream", False))

        # 读取当前步骤号
        step_number = get_step_number()

        try:
            response = super().handle_request(request)
            duration_ms = int((time.time() - start_time) * 1000)

            response_body = None
            if not is_stream:
                response.read()
                if response.content:
                    try:
                        response_body = json.loads(response.content.decode('utf-8'))
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        response_body = {"_raw": response.content.decode('utf-8', errors='replace')}

            prompt_tokens = None
            completion_tokens = None
            total_tokens = None
            if response_body and isinstance(response_body, dict):
                usage = response_body.get("usage", {})
                if usage:
                    prompt_tokens = usage.get("prompt_tokens")
                    completion_tokens = usage.get("completion_tokens")
                    total_tokens = usage.get("total_tokens")

            self._recorder.record_sync(
                source=self._source,
                model=model,
                request_params=request_body or {},
                response_data=response_body or {},
                duration_ms=duration_ms,
                is_stream=is_stream,
                run_id=self._run_id,
                step_number=step_number,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
            )

            return response

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            error_msg = str(e) if str(e) else f"{type(e).__name__}"

            self._recorder.record_sync(
                source=self._source,
                model=model,
                request_params=request_body or {},
                response_data={},
                duration_ms=duration_ms,
                is_stream=is_stream,
                run_id=self._run_id,
                step_number=step_number,
                error=error_msg,
            )

            raise
