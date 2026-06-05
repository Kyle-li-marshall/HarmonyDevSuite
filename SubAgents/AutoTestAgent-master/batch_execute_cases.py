#!/usr/bin/env python3
"""
批量执行用例脚本
从 cases.json 中读取用例，逐个执行并记录结果
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import re

from AutoTest.utils.path_utils import get_report_base_dir

# 检查是否安装了 pandas 和 openpyxl
try:
    import pandas as pd

    has_pandas = True
except ImportError:
    has_pandas = False

UTF_8 = "utf-8"
CASE_TIMEOUT = 60 * 15  # 单个case最长执行时间


def chinese_to_english(text):
    """将中文用例名称转换为英文名称用于目录"""
    mapping = {
        '管理收藏内容': 'manage_favorites',
        '查看历史下载列表': 'view_download_history',
        '历史记录编辑': 'history_editor',
        '查看小说插屏广告': 'view_novel_ads',
        '长内容全屏观看': 'fullscreen_long_content',
        '公交地铁场景步行导航': 'metro_walking_navigation',
        '选择上车点': 'select_pickup_point',
        '编辑新能源车辆车牌号码': 'edit_ev_plate_number',
        '编辑家地址': 'edit_home_address',
        '导航中设置播报模式': 'set_announcement_mode',
        '社区广场评论': 'community_comment',
        '搜索资料并进行时间筛选': 'search_with_time_filter',
        '使用AI写文档输入文字并发送': 'ai_write_document',
        '进入文档转PPT并查看最近浏览': 'doc_to_ppt_recent',
        '首页搜索热词': 'homepage_hot_words',
        '查看离线下载列表': 'view_offline_downloads',
        '查看群或好友文件库': 'view_shared_files',
        '查看已收集个人信息清单': 'view_personal_info_list',
        '从回收站还原文件': 'restore_from_recycle',
        '媒体文件备份': 'media_backup',
        '查看个人主页帖子用户头像': 'view_user_avatar_posts',
        '查看被访人关注的贴吧关注数': 'view_followed_tieba_count',
        '查看关注的吧和吧广场': 'view_followed_tieba',
        '发布内容时输入标题': 'post_with_title',
        '查看登录帮助': 'view_login_help',
        '添加常用语': 'add_common_phrase',
        '使用虚拟键盘时通过表情模块进行emoji联想': 'emoji_association',
        '切换到百度经典布局': 'switch_classic_layout',
        '调整语音设置': 'voice_settings',
        '进入招新广场查看活动': 'view_recruitment_activity',
        '单词联想学习': 'word_association',
        '浏览英文原著': 'browse_english_books',
        '隐藏收藏单词的英文': 'hide_favorite_words',
        '查看帮助和进行举报与反馈': 'help_and_feedback',
        '修改个人头像': 'change_avatar',
        '定制化设备设置': 'device_customization',
        '管理房间': 'manage_rooms',
        '修改当前位置': 'change_current_location',
        '配置智能场景': 'configure_smart_scene',
        '查看历史客票信息': 'view_ticket_history',
        '查看中免会员信息': 'view_duty_free_member',
        '查看当地火车站出发大屏': 'view_station_departure',
        '机场页面查看航班雷达': 'view_flight_radar',
        '选择出发地和目的地购票': 'select_origin_destination',
        '查看推荐内容': 'view_recommendations',
        '设置消息通知': 'set_notification',
        '寄包裹并选择增值服务': 'send_parcel_with_service',
        '首页搜索': 'homepage_search',
        '消息中心一键已读': 'mark_all_read',
        '查看新书速递推荐列表': 'view_new_books',
        '查看热门图书推荐': 'view_popular_books',
        '发布小组帖': 'post_in_group',
        '查看隐私政策摘要': 'view_privacy_policy',
        '动态回复互动': 'reply_to_post',
    }

    if text in mapping:
        return mapping[text]

    from pypinyin import lazy_pinyin, Style
    pinyin = lazy_pinyin(text, style=Style.NORMAL)
    return '_'.join(pinyin) if pinyin else text


def sanitize_directory_name(name):
    """清理目录名称，确保文件系统安全"""
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = name.strip('. ')
    return name.lower() if name else 'unknown'


def load_cases(cases_file):
    """加载测试用例文件"""
    with open(cases_file, 'r', encoding=UTF_8) as f:
        return json.load(f)


def create_task_dir(timestamp):
    """创建任务目录 task_时间戳"""
    report_base = get_report_base_dir()
    task_dir = report_base / "batch_task" / f'task_{timestamp}'
    task_dir.mkdir(parents=True, exist_ok=True)
    return str(task_dir.absolute())


def create_report_dir(base_task_dir, dir_name):
    """在任务目录下创建报告目录"""
    dir_name = dir_name.replace(":", "_")
    dir_path = Path(base_task_dir) / dir_name
    dir_path.mkdir(parents=True, exist_ok=True)
    return str(dir_path.absolute())


class MidSceneBackend:

    def __init__(self):
        pass

    def execute_case(self, case, report_dir):
        """
        配置
        MIDSCENE_RUN_DIR
        """
        env_vars = {
            'MIDSCENE_MODEL_API_KEY': "Empty",
            'MIDSCENE_MODEL_BASE_URL': "http://10.85.177.3:6008/v1",
            'MIDSCENE_MODEL_NAME': "mai-ui-8b",
            'MIDSCENE_MODEL_FAMILY': "qwen3-vl",
            "MIDSCENE_RUN_DIR": report_dir,
            # 同时保留其他现有环境变量
            **os.environ
        }
        case['test_steps'] = case['test_steps'].replace("->", ", ")
        cmd = [
            "npx.cmd",
            "@midscene/harmony",
            "act",
            "--prompt",
            case['test_steps']
        ]
        print("run command: ", cmd)
        log_file = os.path.join(report_dir, 'execution.log')

        with open(log_file, 'wb') as f:
            result = subprocess.run(
                cmd,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=CASE_TIMEOUT,
                env=env_vars
            )
        return result

    def check_log_result(self, report_dir):
        """检查日志文件中是否包含 'Final Result: 任务结果: 通过'"""

        try:
            log_file = os.path.join(report_dir, 'log', 'cli-runner.log')
            with open(log_file, 'r', encoding=UTF_8) as f:
                content = f.read()
                match = re.search(r"act completed, isError: false", content)
                if not match:
                    return False
                return True
        except FileNotFoundError:
            return False


class AutoTestBackend:

    def execute_case(self, case, report_dir):
        """执行单个用例"""
        cmd = [
            sys.executable,
            Path(__file__).parent.joinpath("AutoTest", "main.py").__str__(),
            '--task', case['test_steps'],
            '--report-dir', report_dir
        ]
        print("run command: ", cmd)
        log_file = os.path.join(report_dir, 'execution.log')

        with open(log_file, 'wb') as f:
            result = subprocess.run(
                cmd,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=CASE_TIMEOUT,
                env=os.environ,
            )
        return result

    def check_log_result(self, report_dir):
        """检查日志文件中是否包含 'Final Result: 任务结果: 通过'"""
        try:
            log_file = os.path.join(report_dir, 'agent.log')
            with open(log_file, 'r', encoding=UTF_8) as f:
                content = f.read()
                match = re.search(r"任务结果\s*[:：]\s*(不?通过)", content)
                if not match:
                    return False
                return match.group(1) == "通过"
        except FileNotFoundError:
            return False


def write_result_to_jsonl(jsonl_file, result_data):
    """将结果写入 JSONL 文件"""
    with open(jsonl_file, 'a', encoding=UTF_8) as f:
        json.dump(result_data, f, ensure_ascii=False)
        f.write('\n')


def convert_jsonl_to_excel(jsonl_file):
    """将 JSONL 文件转换为 Excel 文件"""
    if has_pandas:
        try:
            df = pd.read_json(jsonl_file, lines=True)
            excel_file = os.path.splitext(jsonl_file)[0] + '.xlsx'
            df.to_excel(excel_file, index=False)
            print(f'已生成 Excel 文件: {excel_file}')
        except Exception as e:
            print(f'转换为 Excel 失败: {e}')
    else:
        print('未安装 pandas 或 openpyxl，无法生成 Excel 文件。请安装 pandas 和 openpyxl 依赖。')


def generate_summary(task_dir):
    """从 JSONL 文件生成汇总报告"""
    # 查找任务目录下的 JSONL 文件
    jsonl_file = os.path.join(task_dir, 'task_results.jsonl')
    if not os.path.exists(jsonl_file):
        print(f'未找到 JSONL 文件: {jsonl_file}')
        return

    # 读取 JSONL 文件
    results = []
    with open(jsonl_file, 'r', encoding=UTF_8) as f:
        for line in f:
            results.append(json.loads(line))

    # 计算统计信息
    total_cases = len(results)
    success_count = sum(1 for r in results if r['status'] == 'success')
    fail_count = total_cases - success_count
    pass_rate = (success_count / total_cases) * 100 if total_cases > 0 else 0

    durations = [r['duration_seconds'] for r in results]
    avg_duration = sum(durations) / total_cases if total_cases > 0 else 0
    max_duration = max(durations) if durations else 0
    min_duration = min(durations) if durations else 0

    # 保存统计信息到 summary.json
    summary_data = {
        'total_cases': total_cases,
        'success_count': success_count,
        'fail_count': fail_count,
        'pass_rate': pass_rate,
        'avg_duration': avg_duration,
        'max_duration': max_duration,
        'min_duration': min_duration,
        'start_time': results[0]['start_time'] if results else '',
        'end_time': results[-1]['end_time'] if results else ''
    }

    summary_file = os.path.join(task_dir, 'summary.json')
    with open(summary_file, 'w', encoding=UTF_8) as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=4)

    print(f'已生成汇总报告: {summary_file}')


def main():
    # 设置命令行参数解析
    parser = argparse.ArgumentParser(description='批量执行测试用例')
    parser.add_argument('--cases', type=str, default='testcases.json', help='指定测试用例 JSON 文件')
    parser.add_argument('--gen-excel', type=str, help='指定执行结果的 JSONL 文件, 生成excel文件')
    parser.add_argument('--gen-summary', type=str, help='指定任务目录生成汇总报告')
    parser.add_argument('--backend', choices=['default', 'midscene'], default='default',
                        help='选择 backend 执行模式：default 或 midscene（默认：default）')
    parser.add_argument("--single-case", help="指定单个用例步, 用于调试使用", default="")
    parser.add_argument("--start", type=int, default=1, help="从第几个用例开始执行（默认从第1个开始）")
    args = parser.parse_args()

    # 确定执行方式
    if args.backend == 'midscene':
        backend = MidSceneBackend()
    else:
        backend = AutoTestBackend()

    # 如果指定了 JSONL 文件，直接转换为 Excel 并退出
    if args.gen_excel:
        convert_jsonl_to_excel(args.gen_excel)
        return 0

    # 如果指定了 --gen_summary，生成汇总报告并退出
    if args.gen_summary:
        generate_summary(args.gen_summary)
        return 0

    # 生成任务时间戳
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    # 创建任务目录 task_时间戳
    task_dir = create_task_dir(timestamp)

    # JSONL 文件位于任务目录下
    jsonl_file = os.path.join(task_dir, f'task_results.jsonl')

    if args.single_case:
        cases = [
            {
                "case_name": "debug_case",
                "bundle_name": "com.huawei.hmos.settings",
                "app_name": "default",
                "test_steps": args.single_case
            }
        ]
    else:
        # 加载用例
        cases = load_cases(args.cases)
        # 从指定位置开始执行
        if args.start > 1:
            if args.start <= len(cases):
                cases = cases[args.start - 1:]
                print(f'从第 {args.start} 个用例开始执行')
            else:
                print(f'错误: 起始索引 {args.start} 超出用例总数 {len(cases)}')
                return 1

    print(f'任务目录: {task_dir}')
    print(f'开始执行 {len(cases)} 个用例...')
    print(f'结果将写入: {jsonl_file}\n')

    success_count = 0
    fail_count = 0

    for idx, case in enumerate(cases, 1):
        case_name = case.get('case_name', 'unknown')
        english_name = "%03d" % idx + "_" + chinese_to_english(case_name)

        # 在任务目录下创建英文命名的报告目录
        report_dir = create_report_dir(task_dir, english_name)

        # 记录开始时间
        start_time = datetime.now()
        start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')

        print(f'[{idx}/{len(cases)}] 执行用例: {case_name}')
        app_name = case.get("app_name", "N/A")
        bundle_name = case.get("bundle_name", "N/A")
        print(f'    应用: {case.get("app_name", "N/A")} ({bundle_name})')
        print(f'    步骤: {case.get("test_steps", "...")[:80]}...')

        try:
            # 根据配置执行用例
            result = backend.execute_case(case, report_dir)
            # 根据日志文件判断执行状态
            if backend.check_log_result(report_dir):
                success_count += 1
                status = 'success'
                print(f'    状态: 成功')
            else:
                fail_count += 1
                status = 'failed'
                print(f'    状态: 失败')

            return_code = result.returncode

        except Exception as e:
            # 捕获异常，继续执行后续用例
            fail_count += 1
            status = 'exception'
            return_code = -1
            print(f'    状态: 异常 - {e}')

        end_time = datetime.now()
        end_time_str = end_time.strftime('%Y-%m-%d %H:%M:%S')
        duration = (end_time - start_time).total_seconds()

        # 准备结果数据
        result_data = {
            'case_index': idx,
            'case_name': case_name,
            'case_name_en': english_name,
            'bundle_name': case.get('bundle_name'),
            'app_name': case.get('app_name'),
            'test_steps': case.get('test_steps'),
            'report_dir': report_dir,
            'start_time': start_time_str,
            'end_time': end_time_str,
            'duration_seconds': duration,
            'status': status,
            'return_code': return_code
        }

        # 写入 JSONL 文件
        write_result_to_jsonl(jsonl_file, result_data)

        print(f'    耗时: {(end_time - start_time).total_seconds():.2f}秒')
        print(f'    报告目录: {report_dir}\n')

        # 清理应用 - 只在 backend 方式下执行
        result = subprocess.run(f"hdc shell aa force-stop {bundle_name}", text=True, encoding=UTF_8)
        print(f"清理应用 {app_name}: {result}")

    # 打印汇总
    print('=' * 60)
    print(f'执行完成！总计: {len(cases)} 个用例')
    print(f'成功: {success_count} 个 | 失败: {fail_count} 个')
    print(f'任务目录: {task_dir}')
    print(f'结果文件: {jsonl_file}')
    print('=' * 60)

    # 如果安装了 pandas 和 openpyxl，将 JSONL 文件转换为 Excel
    convert_jsonl_to_excel(jsonl_file)

    # 生成汇总报告
    generate_summary(task_dir)

    return 0 if fail_count == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
