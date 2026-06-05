#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
记忆总结功能测试
"""

import sys
sys.path.insert(0, '..')
from memory_manager import memory_manager
from datetime import datetime
import os

def test_generate_daily_summary():
    """测试生成每日总结"""
    print("测试生成每日总结...")
    
    # 生成今天的总结
    today = datetime.now().strftime("%Y-%m-%d")
    summary = memory_manager.generate_daily_summary()
    
    if summary:
        print("✓ 成功生成每日总结")
        print(f"总结长度: {len(summary)} 字符")
        # 打印总结预览
        preview = summary[:300] + "..." if len(summary) > 300 else summary
        print(f"总结预览: {preview}")
        
        # 验证总结文件是否生成
        summary_file = os.path.join("summary", f"{today}_summary.md")
        if os.path.exists(summary_file):
            print(f"✓ 总结文件已生成: {summary_file}")
        else:
            print(f"✗ 总结文件未生成: {summary_file}")
    else:
        print("✗ 生成每日总结失败")

def test_memory_stats():
    """测试记忆统计"""
    print("\n测试记忆统计...")
    
    stats = memory_manager.get_memory_stats()
    print(f"每日记忆文件数: {stats['daily_files']}")
    print(f"知识文件数: {stats['knowledge_files']}")
    print(f"总结文件数: {stats['summary_files']}")
    print(f"总大小: {stats['total_size']} bytes")

if __name__ == "__main__":
    print("开始测试记忆总结功能...\n")
    test_generate_daily_summary()
    test_memory_stats()
    print("\n测试完成！")
