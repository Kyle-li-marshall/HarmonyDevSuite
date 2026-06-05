"""API 录制功能真实 API 测试"""

import asyncio
import json
import sys
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from AutoTest.config import ConfigManager
from AutoTest.apirec.client_factory import create_llm_client
from AutoTest.apirec.recorder import APIRecorder


async def test_real_api_recording():
    """使用真实 API 测试录制功能"""
    print("=" * 70)
    print("  API 录制功能测试 - 真实 API 调用")
    print("=" * 70)
    
    # 加载真实配置
    config_manager = ConfigManager()
    config_manager.load_file_config()
    config = config_manager.get_effective_config()
    
    # 创建临时目录
    tmpdir = tempfile.mkdtemp(prefix="apirec_test_")
    print(f"\n📁 临时目录: {tmpdir}")
    
    try:
        # 设置环境变量，让 client_factory 使用临时目录
        import os
        os.environ["REPORT_DIR"] = tmpdir
        
        # 启用录制
        config.apirec = True
        
        # 创建客户端
        client, settings = create_llm_client(config, source="test_real_api")
        
        print(f"\n✓ 客户端已创建")
        print(f"  模型: {config.unified_model_name}")
        print(f"  Provider: {config.unified_provider}")
        print(f"  Transport: {type(client._client._transport).__name__}")
        
        # 场景 1: 非流式请求
        print("\n🔹 场景 1: 非流式请求")
        try:
            response = await client.chat.completions.create(
                model=config.unified_model_name,
                messages=[
                    {"role": "user", "content": "说'你好'，只回复这两个字"}
                ],
                temperature=0.1,
                max_tokens=10,
            )
            print(f"   ✓ 响应: {response.choices[0].message.content}")
        except Exception as e:
            print(f"   ✗ 失败: {type(e).__name__}: {e}")
        
        # 场景 2: 流式请求
        print("\n🔹 场景 2: 流式请求")
        try:
            stream = await client.chat.completions.create(
                model=config.unified_model_name,
                messages=[
                    {"role": "user", "content": "数数：1, 2, 3"}
                ],
                temperature=0.1,
                max_tokens=20,
                stream=True,
            )
            content = []
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    content.append(chunk.choices[0].delta.content)
            print(f"   ✓ 响应: {''.join(content)}")
        except Exception as e:
            print(f"   ✗ 失败: {type(e).__name__}: {e}")
        
        # 等待异步记录完成
        await asyncio.sleep(0.5)
        
        # 查询记录
        db_path = str(Path(tmpdir) / "api_records.db")
        recorder = APIRecorder(db_path)
        await recorder.init_db()
        records = await recorder.get_records(source="test_real_api")
        
        print(f"\n📊 录制结果")
        print(f"   共 {len(records)} 条记录")
        
        for i, record in enumerate(records, 1):
            print(f"\n{'─' * 70}")
            print(f"  记录 {i}:")
            print(f"    ID: {record['id']}")
            print(f"    模型: {record['model']}")
            print(f"    流式: {'是' if record['is_stream'] else '否'}")
            print(f"    耗时: {record['duration_ms']}ms")
            print(f"    Token: prompt={record['prompt_tokens']}, completion={record['completion_tokens']}, total={record['total_tokens']}")
            print(f"    错误: {record['error'] or '无'}")
            
            # 解析并显示请求/响应
            req = json.loads(record['request_params'])
            resp = json.loads(record['response_data'])
            
            print(f"\n    📤 请求体 (前 300 字符):")
            req_str = json.dumps(req, ensure_ascii=False, indent=2)
            print(f"      {req_str[:300]}")
            
            print(f"\n    📥 响应体 (前 300 字符):")
            resp_str = json.dumps(resp, ensure_ascii=False, indent=2)
            print(f"      {resp_str[:300]}")
            
            print(f"{'─' * 70}")
        
        # 验证
        print("\n✅ 验证结果:")
        if len(records) >= 2:
            print(f"   ✓ 录制了 {len(records)} 条记录")
            
            # 检查非流式记录
            non_stream = [r for r in records if not r['is_stream']]
            if non_stream:
                print(f"   ✓ 非流式记录: {len(non_stream)} 条")
                r = non_stream[0]
                if r['prompt_tokens'] and r['completion_tokens']:
                    print(f"   ✓ Token 统计正确")
                else:
                    print(f"   ✗ Token 统计缺失")
            
            # 检查流式记录
            stream = [r for r in records if r['is_stream']]
            if stream:
                print(f"   ✓ 流式记录: {len(stream)} 条")
        else:
            print(f"   ✗ 记录数量不足: {len(records)}")
        
    finally:
        # 清理临时目录
        print(f"\n🧹 清理临时目录: {tmpdir}")
        shutil.rmtree(tmpdir, ignore_errors=True)
    
    print("\n" + "=" * 70)
    print("✅ 测试完成")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(test_real_api_recording())
