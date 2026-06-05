#!/usr/bin/env python3
"""
检查提示词长度，提供客观数据和优化建议
注意：此脚本仅提供数据和建议，不做最终判断

使用方法：
  PYTHONIOENCODING=utf-8 <python路径> scripts/check_length.py
"""
import sys
from pathlib import Path

def check_prompt_length(prompt_file, prompt_type):
    """检查提示词长度"""
    with open(prompt_file, 'r', encoding='utf-8') as f:
        lines = len(f.readlines())
    
    # 定义参考标准
    limits = {
        'planner': {'max': 400, 'warning': 380, 'name': '规划层提示词'},
        'executor': {'max': 200, 'warning': 180, 'name': '执行层提示词'}
    }
    
    limit = limits[prompt_type]
    
    print("=" * 60)
    print(f"{limit['name']}长度检查")
    print("=" * 60)
    print(f"文件: {prompt_file}")
    print(f"当前长度: {lines}行")
    print(f"参考上限: {limit['max']}行")
    print(f"参考警戒线: {limit['warning']}行")
    
    # 计算剩余空间
    remaining = limit['max'] - lines
    print(f"\n【数据】")
    print(f"  剩余空间: {remaining}行")
    
    # 提供建议（而非判断）
    print(f"\n【建议】")
    if lines > limit['max']:
        print(f"  当前长度>{limit['max']}行")
        print(f"  建议: 删除或合并冗余内容，降至≤{limit['warning']}行后再优化")
        print(f"  可操作方向:")
        print(f"    - 删除重复内容，节省≥10行")
        print(f"    - 合并相似规则，节省≥5行")
        print(f"    - 删除低价值规则，节省≥5行")
    elif lines > limit['warning']:
        print(f"  当前长度>{limit['warning']}行")
        print(f"  建议: 添加新规则前先删除或合并现有内容")
        print(f"  可操作方向:")
        print(f"    - 检查是否有重复内容可删除")
        print(f"    - 如需添加，先删除≥{lines - limit['warning'] + 10}行")
        print(f"    - 添加时控制在+20行以内")
    else:
        print(f"  当前长度≤{limit['warning']}行")
        print(f"  建议: 可添加新规则，建议控制在+20行以内")
    
    print("=" * 60)
    
    return lines

if __name__ == '__main__':
    # 项目根目录：D:\Projects\AutoTestAgent
    # 脚本位置：.opencode/skills/autotest-prompt-optimizer/scripts/
    # 需要向上5级到项目根目录
    base_path = Path(__file__).parent.parent.parent.parent.parent
    
    planner_file = base_path / "AutoTest" / "layered_agent_cli" / "prompts" / "planner_v0.0.md"
    executor_file = base_path / "AutoTest" / "execute_agents" / "mai_ui" / "prompts_zh.py"
    
    print(f"项目根目录: {base_path}")
    print(f"规划层提示词: {planner_file}")
    print(f"执行层提示词: {executor_file}")
    
    print("\n【规划层提示词】")
    if planner_file.exists():
        check_prompt_length(str(planner_file), 'planner')
    else:
        print(f"文件不存在: {planner_file}")
    
    print("\n【执行层提示词】")
    if executor_file.exists():
        check_prompt_length(str(executor_file), 'executor')
    else:
        print(f"文件不存在: {executor_file}")
    
    print("\n检查完成。")