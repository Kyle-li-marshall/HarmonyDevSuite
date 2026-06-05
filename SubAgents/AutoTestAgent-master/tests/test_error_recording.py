"""测试错误记录"""

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx
from AutoTest.apirec.recorder import APIRecorder
from AutoTest.apirec.transport import RecordingTransport


async def test_error_recording():
    """测试错误是否正确记录"""
    print("测试错误记录...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test.db")
        
        # 创建 recorder
        recorder = APIRecorder(db_path)
        await recorder.init_db()
        
        # 创建带 recording transport 的 httpx client
        transport = RecordingTransport(recorder=recorder, source="test")
        async with httpx.AsyncClient(transport=transport, base_url="http://nonexistent-domain-12345.com") as client:
            
            # 发送请求（会失败）
            request_body = {
                "model": "test-model",
                "messages": [{"role": "user", "content": "test"}],
            }
            
            try:
                await client.post("/v1/chat/completions", json=request_body)
            except Exception as e:
                print(f"请求失败（预期）: {type(e).__name__}: {e}")
            
            # 查询记录
            records = await recorder.get_records(source="test")
            print(f"\n共 {len(records)} 条记录")
            
            if records:
                record = records[0]
                print(f"\n记录详情:")
                print(f"  ID: {record['id']}")
                print(f"  模型: {record['model']}")
                print(f"  错误: {record['error'] or '无'}")
                print(f"  响应体: {record['response_data']}")
                
                if record['error']:
                    print("\n✅ 错误已正确记录")
                else:
                    print("\n❌ 错误未记录")


if __name__ == "__main__":
    asyncio.run(test_error_recording())
