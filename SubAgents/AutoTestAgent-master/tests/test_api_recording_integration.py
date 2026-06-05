"""Comprehensive test for API recording integration using HTTP transport."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
from AutoTest.config import AppConfig
from AutoTest.apirec.client_factory import create_llm_client
from AutoTest.apirec.recorder import APIRecorder
from AutoTest.apirec.transport import RecordingTransport, RecordingSyncTransport


async def test_transport_injection():
    """Test that the recording transport is correctly injected."""
    print("测试 transport 注入...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test.db")
        
        # 创建配置
        config = AppConfig()
        config.unified_base_url = "http://test.com/v1"
        config.unified_api_key = "test-key"
        config.unified_provider = "openai"
        config.apirec = True
        
        # 创建客户端
        client, settings = create_llm_client(config, source="test_source")
        
        # 验证客户端有 http_client
        assert hasattr(client, '_client'), "客户端应该有 _client 属性"
        assert isinstance(client._client, httpx.AsyncClient), "应该是 httpx.AsyncClient"
        
        # 验证 transport 是 RecordingTransport
        transport = client._client._transport
        assert isinstance(transport, RecordingTransport), f"应该是 RecordingTransport，实际是 {type(transport)}"
        print("✓ RecordingTransport 被正确注入")


async def test_disabled_recording():
    """Test that recording is disabled when config is false."""
    print("\n测试禁用录制...")
    
    config = AppConfig()
    config.unified_base_url = "http://test.com/v1"
    config.unified_api_key = "test-key"
    config.unified_provider = "openai"
    config.apirec = False
    
    client, settings = create_llm_client(config, source="test_source")
    
    # 验证没有注入 recording transport
    transport = client._client._transport
    assert not isinstance(transport, RecordingTransport), "禁用时不应该使用 RecordingTransport"
    print("✓ 禁用时使用默认 transport")


async def test_raw_http_recording():
    """Test that raw HTTP request and response bodies are recorded."""
    print("\n测试原始 HTTP 录制...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test.db")
        
        # 创建 recorder
        recorder = APIRecorder(db_path)
        await recorder.init_db()
        
        # 创建带 recording transport 的 httpx client
        transport = RecordingTransport(recorder=recorder, source="test_http")
        async with httpx.AsyncClient(transport=transport, base_url="http://test.com") as client:
            # 模拟一个 API 请求
            request_body = {
                "model": "test-model",
                "messages": [{"role": "user", "content": "Hello"}],
                "temperature": 0.7,
                "stream": False,
            }
            
            # 由于是测试，我们直接发送请求（会失败，但会被记录）
            try:
                await client.post("/v1/chat/completions", json=request_body)
            except Exception:
                pass  # 预期会失败，因为我们没有真实的服务器
            
            # 等待异步记录完成
            await asyncio.sleep(0.1)
            
            # 验证记录被写入
            records = await recorder.get_records(source="test_http")
            assert len(records) == 1, f"应该有1条记录，实际有{len(records)}条"
            
            record = records[0]
            
            # 验证请求体是原始 JSON
            request_params = json.loads(record["request_params"])
            assert request_params["model"] == "test-model"
            assert request_params["messages"][0]["content"] == "Hello"
            assert request_params["temperature"] == 0.7
            print("✓ 原始请求体被正确记录")
            
            # 验证响应体（由于请求失败，应该是空或错误信息）
            response_data = json.loads(record["response_data"])
            assert "error" in record or response_data == {} or "_raw" in response_data
            print("✓ 原始响应体被正确记录")


async def test_sync_transport():
    """Test sync version of recording transport."""
    print("\n测试同步 transport...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test.db")
        
        # 创建 recorder
        recorder = APIRecorder(db_path)
        recorder.init_db_sync()
        
        # 创建带 recording transport 的同步 httpx client
        transport = RecordingSyncTransport(recorder=recorder, source="test_sync")
        with httpx.Client(transport=transport, base_url="http://test.com") as client:
            # 模拟一个 API 请求
            request_body = {
                "model": "sync-model",
                "messages": [{"role": "user", "content": "Sync test"}],
            }
            
            # 发送请求（会失败，但会被记录）
            try:
                client.post("/v1/chat/completions", json=request_body)
            except Exception:
                pass  # 预期会失败
            
            # 验证记录被写入
            records = recorder.get_records_sync(source="test_sync")
            assert len(records) == 1, f"应该有1条记录，实际有{len(records)}条"
            
            record = records[0]
            assert record["model"] == "sync-model"
            print("✓ 同步 transport 正确记录")


async def main():
    """Run all tests."""
    print("=" * 60)
    print("API 录制功能综合测试 (HTTP Transport)")
    print("=" * 60)
    
    await test_transport_injection()
    await test_disabled_recording()
    await test_raw_http_recording()
    await test_sync_transport()
    
    print("\n" + "=" * 60)
    print("✅ 所有测试通过！")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
