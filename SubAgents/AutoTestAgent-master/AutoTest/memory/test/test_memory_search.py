#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
记忆检索功能测试
"""

import sys
sys.path.insert(0, '..')
from memory_manager import memory_manager
from datetime import datetime

def test_search_memory():
    """测试记忆检索"""
    print("测试记忆检索...")
    
    # 测试基于关键词的搜索
    print("\n测试基于关键词的搜索:")
    keyword = "测试"
    results = memory_manager.search_memory(keyword)
    print(f"搜索关键词 '{keyword}' 的结果数: {len(results)}")
    
    for i, result in enumerate(results):
        print(f"\n结果 {i+1}:")
        print(f"类型: {result['type']}")
        if result['type'] == 'daily':
            print(f"日期: {result['date']}")
        else:
            print(f"标题: {result['title']}")
        print(f"路径: {result['path']}")
        # 打印内容预览
        preview = result['content'][:100] + "..." if len(result['content']) > 100 else result['content']
        print(f"内容预览: {preview}")
    
    # 测试基于时间范围的搜索
    print("\n测试基于时间范围的搜索:")
    today = datetime.now().strftime("%Y-%m-%d")
    results = memory_manager.search_memory("测试", start_date=today, end_date=today)
    print(f"搜索今天的测试记忆结果数: {len(results)}")

def test_get_today_memory():
    """测试获取今天的记忆"""
    print("\n测试获取今天的记忆...")
    today_memory = memory_manager.get_today_memory()
    if today_memory:
        print("✓ 成功获取今天的记忆")
        print(f"记忆长度: {len(today_memory)} 字符")
        # 打印内容预览
        preview = today_memory[:200] + "..." if len(today_memory) > 200 else today_memory
        print(f"内容预览: {preview}")
    else:
        print("✗ 未获取到今天的记忆")

if __name__ == "__main__":
    print("开始测试记忆检索功能...\n")
    test_search_memory()
    test_get_today_memory()
    print("\n测试完成！")
