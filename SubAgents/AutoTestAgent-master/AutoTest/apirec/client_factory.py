"""Unified LLM client factory with optional API recording."""

from typing import Optional, Tuple, Any

import httpx
from openai import AsyncOpenAI, AsyncAzureOpenAI, OpenAI, AzureOpenAI
from agents import ModelSettings

from AutoTest.config import AppConfig
from AutoTest.logger import logger
from AutoTest.apirec.recorder import APIRecorder
from AutoTest.apirec.transport import RecordingTransport, RecordingSyncTransport


def create_llm_client(
    config: AppConfig,
    source: str,
    sync: bool = False,
    run_id: Optional[str] = None,
    report_dir: Optional[str] = None,
    timeout: int = 600,
    max_retries: int = 3,
) -> Tuple[Any, ModelSettings]:
    """
    Create an LLM client with optional HTTP-level recording.
    
    Args:
        config: Application configuration
        source: Recording source identifier (e.g., "single_agent")
        sync: If True, create sync client; otherwise async
        run_id: Optional run ID for tagging records
        report_dir: Optional report directory for storing api_records.db
        timeout: Request timeout in seconds
        max_retries: Maximum number of retries
    
    Returns:
        Tuple of (client, model_settings)
    """
    provider = config.unified_provider.lower()
    
    # 准备 http_client（如果启用录制）
    http_client = None
    if config.apirec:
        from pathlib import Path
        if report_dir:
            db_path = str(Path(report_dir) / "api_records.db")
        else:
            db_path = "api_records.db"
        
        recorder = APIRecorder(db_path)
        
        if sync:
            http_client = httpx.Client(
                transport=RecordingSyncTransport(recorder=recorder, source=source, run_id=run_id),
                timeout=timeout,
            )
        else:
            http_client = httpx.AsyncClient(
                transport=RecordingTransport(recorder=recorder, source=source, run_id=run_id),
                timeout=timeout,
            )
        
        logger.debug(f"API recording enabled for {source}: {db_path}")
    
    # 创建客户端
    if sync:
        if provider == "azure":
            client = AzureOpenAI(
                azure_endpoint=config.unified_base_url,
                api_version="2024-02-15-preview",
                api_key=config.unified_api_key,
                timeout=timeout,
                max_retries=max_retries,
                http_client=http_client,
            )
        else:
            client = OpenAI(
                base_url=config.unified_base_url,
                api_key=config.unified_api_key,
                timeout=timeout,
                max_retries=max_retries,
                http_client=http_client,
            )
    else:
        if provider == "azure":
            client = AsyncAzureOpenAI(
                azure_endpoint=config.unified_base_url,
                api_version="2024-02-15-preview",
                api_key=config.unified_api_key,
                timeout=timeout,
                max_retries=max_retries,
                http_client=http_client,
            )
        else:
            client = AsyncOpenAI(
                base_url=config.unified_base_url,
                api_key=config.unified_api_key,
                timeout=timeout,
                max_retries=max_retries,
                http_client=http_client,
            )
    
    model_settings = ModelSettings(
        temperature=config.unified_temperature,
        top_p=config.unified_top_p,
        frequency_penalty=config.unified_frequency_penalty,
    )
    
    return client, model_settings
