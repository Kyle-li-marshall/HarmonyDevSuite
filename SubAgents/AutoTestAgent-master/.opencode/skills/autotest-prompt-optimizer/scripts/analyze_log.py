#!/usr/bin/env python3
"""
分析 agent.log 提取客观数据，供模型参考分析
注意：此脚本仅提供数据，不做判断

使用方法：
  PYTHONIOENCODING=utf-8 $PYTHON scripts/analyze_log.py <agent.log路径>
"""
import re
import sys
import io
from pathlib import Path
from datetime import datetime

# 设置stdout为UTF-8编码
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def read_file_safe(file_path):
    """安全读取文件"""
    encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb2312', 'latin-1']
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding, errors='replace') as f:
                return f.read()
        except Exception:
            continue
    return ""

def analyze_log(log_file):
    """提取 agent.log 的客观数据"""
    content = read_file_safe(log_file)
    
    if not content:
        print(f"无法读取文件: {log_file}")
        return None
    
    # 执行时长
    start_match = re.search(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', content)
    end_matches = re.findall(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', content)
    
    if start_match and end_matches:
        try:
            start_time = datetime.strptime(start_match.group(1), '%Y-%m-%d %H:%M:%S')
            end_time = datetime.strptime(end_matches[-1], '%Y-%m-%d %H:%M:%S')
            duration_seconds = (end_time - start_time).total_seconds()
        except Exception:
            duration_seconds = 0
    else:
        duration_seconds = 0
    
    # start_app次数和应用分布
    start_app_calls = re.findall(r"Tool Call -> start_app args: \{'app_name': '([^']+)'\}", content)
    
    # chat次数
    chat_calls = re.findall(r'Tool Call -> chat args:', content)
    
    # 最终结果
    result_match = re.search(r'任务结果\s*[:：]\s*(不?通过)', content)
    final_result = result_match.group(1) if result_match else "未找到"
    
    # 应用启动分布
    from collections import Counter
    app_name_counts = Counter(start_app_calls)
    
    # 输出数据
    print("=" * 60)
    print("agent.log 数据提取")
    print("=" * 60)
    print(f"文件: {log_file}")
    
    print(f"\n【执行时长】: {duration_seconds:.1f}秒")
    
    print(f"\n【start_app次数】: {len(start_app_calls)}次")
    if app_name_counts:
        for app_name, count in app_name_counts.most_common():
            print(f"  - {app_name}: {count}次")
    
    print(f"\n【chat次数】: {len(chat_calls)}次")
    print(f"  说明: chat是正常交互操作，次数多不一定有问题")
    
    print(f"\n【最终结果】: {final_result}")
    
    print("=" * 60)
    print("以上数据仅供参考，需结合agent.log内容分析具体问题")
    print("=" * 60)
    
    return {
        'duration_seconds': duration_seconds,
        'start_app_count': len(start_app_calls),
        'chat_count': len(chat_calls),
        'final_result': final_result,
        'app_start_counts': dict(app_name_counts)
    }

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使用方法: python analyze_log.py <agent.log路径>")
        sys.exit(1)
    
    log_file = sys.argv[1]
    analyze_log(log_file)