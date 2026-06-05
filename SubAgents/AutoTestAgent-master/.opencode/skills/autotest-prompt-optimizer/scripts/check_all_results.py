#!/usr/bin/env python3
"""
检查批量测试结果，提供客观数据供大模型分析
注意：此脚本仅提供数据和参考范围，不做最终判断
说明：success和failed都是正常执行结果，只要给出原因说明即可

使用方法：
  PYTHONIOENCODING=utf-8 $PYTHON scripts/check_all_results.py task/<task_<timestamp>>
"""
import json
import re
import sys
from pathlib import Path

def extract_case_info(agent_log_path, case_status):
    """提取用例的客观数据信息"""
    with open(agent_log_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    info = {}
    
    # 1. 提取任务结果判断
    result_match = re.search(r'任务结果\s*[:：]\s*(不?通过)', content)
    if result_match:
        info['result_judgment'] = result_match.group(1)
        if case_status == 'success':
            info['result_matches_status'] = (info['result_judgment'] == "通过")
        elif case_status == 'failed':
            info['result_matches_status'] = (info['result_judgment'] == "不通过")
    else:
        info['result_judgment'] = "未找到"
        info['result_matches_status'] = False
    
    # 2. 检查是否有原因描述
    has_reason_keywords = any(kw in content for kw in ['原因', '因为', '由于', '说明'])
    reasoning_match = re.search(r'任务结果.*?(?:原因|因为|由于|说明)(.{10,200})', content, re.DOTALL)
    info['has_reason'] = has_reason_keywords or reasoning_match is not None
    
    # 3. 统计start_app次数（chat不计入，因为是正常的交互操作）
    info['start_app_count'] = len(re.findall(r"Tool Call -> start_app", content))
    
    # 4. 统计各应用启动次数
    start_app_sequence = re.findall(r"start_app args: \{'app_name': '([^']+)'\}", content)
    if start_app_sequence:
        from collections import Counter
        info['app_start_counts'] = dict(Counter(start_app_sequence))
    else:
        info['app_start_counts'] = {}
    
    return info

def check_all_results(task_dir):
    """提取批量测试结果的客观数据"""
    task_path = Path(task_dir)
    results_file = task_path / "task_results.jsonl"
    
    if not results_file.exists():
        print(f"错误: 找不到结果文件 {results_file}")
        return None
    
    with open(results_file, 'r', encoding='utf-8') as f:
        results = [json.loads(line) for line in f]
    
    total = len(results)
    success_count = len([r for r in results if r['status'] == 'success'])
    failed_count = len([r for r in results if r['status'] == 'failed'])
    exception_count = len([r for r in results if r['status'] == 'exception'])
    pass_rate = (success_count / total * 100) if total > 0 else 0
    
    print("=" * 70)
    print("批量测试结果数据提取报告")
    print("=" * 70)
    print(f"任务目录: {task_dir}")
    
    print(f"\n【统计数据】")
    print(f"  总用例数: {total}")
    print(f"  执行成功: {success_count}")
    print(f"  执行失败: {failed_count}")
    print(f"  执行异常: {exception_count}")
    print(f"  成功率: {pass_rate:.1f}%")
    
    print(f"\n【说明】")
    print(f"  - '执行成功'和'执行失败'都是正常的执行结果")
    print(f"  - 关键要求：所有用例（无论成功或失败）都应给出原因说明")
    print(f"  - 数据仅供参考，请阅读agent.log分析具体问题")
    
    print(f"\n【全部用例信息】")
    
    cases_with_info = []
    cases_need_attention = []
    
    for case in results:
        case_dir = Path(case['report_dir'])
        agent_log = case_dir / "agent.log"
        case_name = case['case_name']
        case_index = case['case_index']
        case_status = case['status']
        
        issues = []
        
        print(f"\n  用例{case_index} [{case_status}]: {case_name}")
        
        if case_status == 'exception':
            print(f"    ⚠️ 执行异常，需要查看详细信息")
            issues.append("执行异常")
            cases_with_info.append({
                'case_index': case_index,
                'case_name': case_name,
                'status': case_status,
                'info': None,
                'issues': issues
            })
            cases_need_attention.append(case_index)
            continue
        
        if not agent_log.exists():
            print(f"    ⚠️ 找不到agent.log文件")
            issues.append("找不到agent.log")
            cases_with_info.append({
                'case_index': case_index,
                'case_name': case_name,
                'status': case_status,
                'info': None,
                'issues': issues
            })
            cases_need_attention.append(case_index)
            continue
        
        info = extract_case_info(agent_log, case_status)
        
        print(f"    start_app次数: {info['start_app_count']}次")
        if info['app_start_counts']:
            for app, count in info['app_start_counts'].items():
                print(f"      - {app}: {count}次")
        print(f"    有原因说明: {'是' if info['has_reason'] else '否'}")
        print(f"    结果判断: {info['result_judgment']}")
        
        if not info['has_reason']:
            print(f"    ⚠️ 缺少原因说明")
            issues.append("缺少原因说明")
        
        if not info['result_matches_status']:
            expected = "通过" if case_status == 'success' else "不通过"
            print(f"    结果判断应为'{expected}'")
            issues.append(f"结果判断不一致")
        
        print(f"    start_app次数: {info['start_app_count']}次")
        
        for app, count in info['app_start_counts'].items():
            print(f"    应用'{app}'启动: {count}次")
        
        cases_with_info.append({
            'case_index': case_index,
            'case_name': case_name,
            'status': case_status,
            'info': info,
            'issues': issues
        })
        
        if issues:
            cases_need_attention.append(case_index)
    
    print(f"\n【汇总】")
    print(f"  需关注的用例数: {len(cases_need_attention)}")
    if cases_need_attention:
        print(f"  用例编号: {cases_need_attention}")
    
    print("\n" + "=" * 70)
    print("以上数据仅供参考，请根据实际情况分析")
    print("=" * 70)
    
    return {
        'total': total,
        'success': success_count,
        'failed': failed_count,
        'exception': exception_count,
        'pass_rate': pass_rate,
        'cases_with_info': cases_with_info,
        'cases_need_attention': cases_need_attention
    }

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("使用方法: python check_all_results.py task/<task_<timestamp>>")
        print("示例: python check_all_results.py task/task_20260410_182504")
        sys.exit(1)
    
    task_dir = sys.argv[1]
    check_all_results(task_dir)
    sys.exit(0)