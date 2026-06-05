#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
记忆写入功能测试
"""

import sys
sys.path.insert(0, '..')
from memory_manager import memory_manager
from datetime import datetime

def test_add_memory():
    """测试添加记忆"""
    print("测试添加记忆...")
    
    # 添加测试记忆
    content = "这是一个测试记忆，用于验证记忆写入功能是否正常工作。"
    metadata = {
        "source": "test",
        "importance": "high",
        "tags": ["test", "memory"]
    }
    
    success = memory_manager.add_memory(content, category="test", metadata=metadata)
    if success:
        print("✓ 记忆添加成功")
    else:
        print("✗ 记忆添加失败")
    
    # 验证记忆是否被正确写入
    today_memory = memory_manager.get_today_memory()
    if today_memory and content in today_memory:
        print("✓ 记忆内容正确写入")
    else:
        print("✗ 记忆内容未正确写入")

def test_add_knowledge():
    """测试添加知识"""
    print("\n测试添加知识...")
    
    # 添加测试知识
    title = "测试知识"
    content = "这是一个测试知识，用于验证知识写入功能是否正常工作。\n\n**要点**：\n- 知识写入测试\n- Markdown格式支持\n- 标签功能测试"
    tags = ["test", "knowledge"]
    
    success = memory_manager.add_knowledge(title, content, tags)
    if success:
        print("✓ 知识添加成功")
    else:
        print("✗ 知识添加失败")

def test_memory_stats():
    """测试记忆统计"""
    print("\n测试记忆统计...")
    
    stats = memory_manager.get_memory_stats()
    print(f"每日记忆文件数: {stats['daily_files']}")
    print(f"知识文件数: {stats['knowledge_files']}")
    print(f"总结文件数: {stats['summary_files']}")
    print(f"总大小: {stats['total_size']} bytes")

if __name__ == "__main__":
    print("开始测试记忆写入功能...\n")
    test_add_memory()
    test_add_knowledge()
    test_memory_stats()
    print("\n测试完成！")
