#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
记忆系统更新测试
"""

import sys
sys.path.insert(0, '..')
from memory_manager import memory_manager
from datetime import datetime
import os

def test_add_app_memory():
    """测试添加应用记忆"""
    print("测试添加应用记忆...")
    
    # 添加测试应用记忆
    app_name = "抖音"
    current_page = "首页"
    instruction = "点击登录按钮"
    decision = "执行点击操作"
    execution_result = "登录成功"
    metadata = {
        "source": "test",
        "importance": "high",
        "tags": ["test", "app"]
    }
    
    success = memory_manager.add_memory(
        app_name=app_name,
        current_page=current_page,
        instruction=instruction,
        decision=decision,
        execution_result=execution_result,
        metadata=metadata
    )
    if success:
        print("✓ 应用记忆添加成功")
    else:
        print("✗ 应用记忆添加失败")
    
    # 验证记忆是否被正确写入
    app_memory = memory_manager.get_app_memory(app_name)
    if app_memory and instruction in app_memory:
        print("✓ 应用记忆内容正确写入")
    else:
        print("✗ 应用记忆内容未正确写入")

def test_search_app_memory():
    """测试搜索应用记忆"""
    print("\n测试搜索应用记忆...")
    
    # 测试基于关键词的搜索
    print("\n测试基于关键词的搜索:")
    keyword = "登录"
    results = memory_manager.search_memory(keyword)
    print(f"搜索关键词 '{keyword}' 的结果数: {len(results)}")
    
    for i, result in enumerate(results):
        print(f"\n结果 {i+1}:")
        print(f"类型: {result['type']}")
        if result['type'] == 'app':
            print(f"应用名称: {result['app_name']}")
        else:
            print(f"标题: {result['title']}")
        print(f"路径: {result['path']}")
        # 打印内容预览
        preview = result['content'][:100] + "..." if len(result['content']) > 100 else result['content']
        print(f"内容预览: {preview}")
    
    # 测试基于应用名称的搜索
    print("\n测试基于应用名称的搜索:")
    app_name = "测试应用"
    results = memory_manager.search_memory(keyword, app_name=app_name)
    print(f"搜索应用 '{app_name}' 中关键词 '{keyword}' 的结果数: {len(results)}")

def test_hybrid_search():
    """测试混合搜索"""
    print("\n测试混合搜索...")
    
    query = "登录"
    results = memory_manager.search_memory_hybrid(query, top_k=3)
    print(f"混合搜索结果数: {len(results)}")
    
    for i, result in enumerate(results):
        print(f"\n结果 {i+1}:")
        print(f"类型: {result['type']}")
        if result['type'] == 'app':
            print(f"应用名称: {result['app_name']}")
        else:
            print(f"标题: {result['title']}")
        print(f"路径: {result['path']}")

def test_generate_app_summary():
    """测试生成应用总结"""
    print("\n测试生成应用总结...")
    
    app_name = "测试应用"
    summary = memory_manager.generate_app_summary(app_name)
    
    if summary:
        print("✓ 成功生成应用总结")
        print(f"总结长度: {len(summary)} 字符")
        # 打印总结预览
        preview = summary[:300] + "..." if len(summary) > 300 else summary
        print(f"总结预览: {preview}")
        
        # 验证总结文件是否生成
        safe_app_name = "".join(c for c in app_name if c.isalnum() or c in "-_").strip()
        # 使用正确的路径，基于memory目录
        summary_file = os.path.join("..", "summary", f"{safe_app_name}_summary.md")
        if os.path.exists(summary_file):
            print(f"✓ 总结文件已生成: {summary_file}")
        else:
            print(f"✗ 总结文件未生成: {summary_file}")
    else:
        print("✗ 生成应用总结失败")

def test_get_app_summary():
    """测试获取应用总结"""
    print("\n测试获取应用总结...")
    
    app_name = "测试应用"
    summary = memory_manager.get_app_summary(app_name)
    
    if summary:
        print("✓ 成功获取应用总结")
        print(f"总结长度: {len(summary)} 字符")
        # 打印总结预览
        preview = summary[:300] + "..." if len(summary) > 300 else summary
        print(f"总结预览: {preview}")
    else:
        print("✗ 获取应用总结失败")

def test_memory_stats():
    """测试记忆统计"""
    print("\n测试记忆统计...")
    
    stats = memory_manager.get_memory_stats()
    print(f"应用记忆文件数: {stats['app_files']}")
    print(f"总结文件数: {stats['summary_files']}")
    print(f"总大小: {stats['total_size']} bytes")

if __name__ == "__main__":
    print("开始测试更新后的记忆系统...\n")
    test_add_app_memory()
    test_search_app_memory()
    test_hybrid_search()
    test_generate_app_summary()
    test_get_app_summary()
    test_memory_stats()
    print("\n测试完成！")
