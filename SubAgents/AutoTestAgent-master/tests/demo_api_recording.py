"""演示 API 录制拦截效果 - 原始 HTTP 请求和响应"""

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
from AutoTest.apirec.transport import RecordingTransport


def print_record(record: dict):
    """格式化打印一条记录 — 展示原始 HTTP JSON"""
    print(f"\n{'─' * 70}")
    print(f"  ID:              {record['id']}")
    print(f"  来源:            {record['source']}")
    print(f"  模型:            {record['model']}")
    print(f"  流式:            {'是' if record['is_stream'] else '否'}")
    print(f"  耗时:            {record['duration_ms']}ms")
    print(f"  Token 用量:      prompt={record['prompt_tokens']}, completion={record['completion_tokens']}, total={record['total_tokens']}")
    print(f"  错误:            {record['error'] or '无'}")
    
    req = json.loads(record['request_params'])
    print(f"\n  📤 原始 HTTP 请求体:")
    print(f"    {json.dumps(req, ensure_ascii=False, indent=4)[:600]}")
    if len(json.dumps(req, ensure_ascii=False)) > 600:
        print(f"    ... (共 {len(json.dumps(req, ensure_ascii=False))} 字符)")
    
    resp = json.loads(record['response_data'])
    print(f"\n  📥 原始 HTTP 响应体:")
    resp_str = json.dumps(resp, ensure_ascii=False, indent=4)
    print(f"    {resp_str[:600]}")
    if len(resp_str) > 600:
        print(f"    ... (共 {len(resp_str)} 字符)")
    print(f"{'─' * 70}")


async def demo_raw_http_recording():
    """演示原始 HTTP 请求/响应录制"""
    print("=" * 70)
    print("  API 录制演示 - 原始 HTTP 请求和响应")
    print("=" * 70)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "demo.db")
        
        # 创建 recorder
        recorder = APIRecorder(db_path)
        await recorder.init_db()
        
        # 创建带 recording transport 的 httpx client
        transport = RecordingTransport(recorder=recorder, source="demo")
        async with httpx.AsyncClient(transport=transport, base_url="http://mock-api.com") as client:
            
            # 场景 1: 非流式请求
            print("\n🔹 场景 1: 非流式请求")
            request_body = {
                "model": "qwen3.5-plus",
                "messages": [
                    {"role": "system", "content": "你是自动化测试分析专家。"},
                    {"role": "user", "content": "分析以下执行日志：\n1. 打开设置 ✅\n2. 点击Wi-Fi ✅"}
                ],
                "temperature": 0.1,
                "top_p": 0.9,
                "stream": False,
            }
            
            try:
                await client.post("/v1/chat/completions", json=request_body)
            except Exception as e:
                print(f"   请求失败（预期）: {type(e).__name__}")
            
            # 场景 2: 流式请求
            print("\n🔹 场景 2: 流式请求")
            request_body_stream = {
                "model": "qwen3.5-plus",
                "messages": [
                    {"role": "system", "content": "你是自动化测试分析专家。"},
                    {"role": "user", "content": "生成任务汇总报告"}
                ],
                "temperature": 0.1,
                "stream": True,
            }
            
            try:
                await client.post("/v1/chat/completions", json=request_body_stream)
            except Exception as e:
                print(f"   请求失败（预期）: {type(e).__name__}")
            
            # 等待异步记录完成
            await asyncio.sleep(0.2)
            
            # 查询并打印记录
            print("\n" + "=" * 70)
            print("  📊 数据库中的录制记录")
            print("=" * 70)
            
            records = await recorder.get_records(source="demo")
            print(f"\n共 {len(records)} 条记录：")
            
            for record in records:
                print_record(record)


async def demo_with_real_client():
    """演示使用真实的 OpenAI 客户端"""
    print("\n\n" + "=" * 70)
    print("  演示：使用 OpenAI 客户端（带 recording transport）")
    print("=" * 70)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "demo_real.db")
        
        # 创建配置
        config = AppConfig()
        config.unified_base_url = "http://mock-api.com/v1"
        config.unified_api_key = "test-key"
        config.unified_provider = "openai"
        config.apirec = True
        
        # 设置 db_path 环境变量，让 client_factory 使用临时目录
        import os
        os.environ["REPORT_DIR"] = tmpdir
        
        # 创建客户端（会自动注入 recording transport）
        client, settings = create_llm_client(config, source="single_agent")
        
        print(f"\n✓ 客户端已创建，recording transport 已注入")
        print(f"  Transport 类型: {type(client._client._transport).__name__}")
        
        # 尝试调用（会失败，但会被记录）
        print("\n🔹 尝试调用 chat.completions.create()...")
        try:
            await client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[
                    {"role": "user", "content": "Hello"}
                ],
                temperature=0.7,
            )
        except Exception as e:
            print(f"   调用失败（预期）: {type(e).__name__}")
        
        # 等待异步记录
        await asyncio.sleep(0.2)
        
        # 查询记录（使用 client_factory 创建的 db 路径）
        recorder = APIRecorder(str(Path(tmpdir) / "api_records.db"))
        await recorder.init_db()
        records = await recorder.get_records(source="single_agent")
        
        print(f"\n✓ 已录制 {len(records)} 条记录")
        
        if records:
            record = records[0]
            print(f"\n  📤 原始请求体:")
            req = json.loads(record['request_params'])
            print(f"    {json.dumps(req, ensure_ascii=False, indent=4)[:400]}")


async def main():
    await demo_raw_http_recording()
    await demo_with_real_client()
    
    print("\n\n" + "=" * 70)
    print("✅ 演示完成！")
    print("=" * 70)
    print("\n关键点：")
    print("  • 使用 httpx transport 层拦截，捕获原始 HTTP 请求/响应")
    print("  • 无需修改业务代码，透明录制")
    print("  • 请求体和响应体都是完整的 JSON")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
