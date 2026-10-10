#!/usr/bin/env python3
"""
批量执行测试用例脚本
用于执行testcases.jsonl中的测试用例并生成结果报告
支持AutoTest执行后端

改进版本：
- 支持断点续执行（自动跳过已完成的用例）
- 支持指定起始索引
- 定期进度报告
- 更好的错误处理和日志记录
- 支持配置文件目录指定
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

UTF_8 = "utf-8"
CASE_TIMEOUT = 60 * 60  # 单个case最长执行时间60分钟（多设备用例含前置数据准备与多段执行，30分钟偏紧）
PROGRESS_REPORT_INTERVAL = 10  # 每10个用例打印进度汇总
INVALID_FILENAME_CHARS = '/\\:*?"<>|'

# 允许从任意 cwd 运行 batch.py：保证 AutoTest 包可导入（多设备编排依赖）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from AutoTest.multi_device.orchestrator import execute_multi_device_case  # noqa: E402
from AutoTest.multi_device.report import write_case_index  # noqa: E402
from AutoTest.report.summary import generate_summary_report  # noqa: E402


def sanitize_filename(name: str) -> str:
    """将文件名中的非法字符替换为下划线，保留空格和中文"""
    for ch in INVALID_FILENAME_CHARS:
        name = name.replace(ch, '_')
    return name


class AutoTestBackend:
    """AutoTest执行后端"""

    def __init__(self, base_dir: str, config: str = '', device: str = '', ip: str = '127.0.0.1', port: int = 8710,
                 playback: bool = False, memory_dir: str = ''):
        self.base_dir = base_dir
        self.config = config
        self.device = device
        self.ip = ip
        self.port = port
        self.playback = playback
        self.memory_dir = memory_dir
        os.environ['PYTHONPATH'] = base_dir

    def execute_case(self, test_steps: str, report_dir: str, app_package: str = ''):
        """执行单个用例

        Args:
            test_steps: 测试步骤描述
            report_dir: 报告目录
            app_package: 目标应用 bundle name，用于执行前预启动应用
        """
        cmd = [
            sys.executable,
            os.path.join(self.base_dir, 'main.py'),
            '--task', test_steps,
            '--report-dir', report_dir,
            '--ip', self.ip,
            '--port', str(self.port),
        ]
        if self.device:
            cmd.extend(['--device', self.device])

        # 记忆目录：录制与回放共用；不依赖 playback 开关，录制侧也需定向到同一目录
        if self.memory_dir:
            cmd.extend(['--memory-dir', self.memory_dir])

        # 记忆回放：命中录制文件时零模型回放，未命中自动回退正常执行
        if self.playback:
            cmd.append('--playback')

        # 添加配置文件参数
        if self.config:
            cmd.extend(['--config', self.config])

        # 添加目标应用包名参数，用于执行前预启动应用
        if app_package:
            cmd.extend(['--app-package', app_package])

        result = subprocess.run(
            cmd,
            env=os.environ,
            timeout=CASE_TIMEOUT,
            cwd=self.base_dir
        )
        return result

    def execute_segment(self, test_steps: str, report_dir: str, app_package: str,
                        device: str, timeout: int, task_name: str = '',
                        task_timeout: int = None):
        """多设备段执行：在指定设备上以现有 plan+Executor 模式执行一段步骤。

        多设备用例禁用记忆回放：不传 --playback/--memory-dir。
        task_timeout 透传给 main.py 作为内部优雅超时（先于外层 subprocess 硬杀，
        保证产出规范的 FAIL 报告）；不传时 main.py 使用其配置默认值。
        """
        cmd = [
            sys.executable,
            os.path.join(self.base_dir, 'main.py'),
            '--task', test_steps,
            '--report-dir', report_dir,
            '--ip', self.ip,
            '--port', str(self.port),
            '--device', device,
        ]
        if task_name:
            cmd.extend(['--task-name', task_name])
        if task_timeout:
            cmd.extend(['--task-timeout', str(int(task_timeout))])
        if self.config:
            cmd.extend(['--config', self.config])
        if app_package:
            cmd.extend(['--app-package', app_package])

        result = subprocess.run(
            cmd,
            env=os.environ,
            timeout=timeout,
            cwd=self.base_dir
        )
        return result

    def check_result(self, report_dir: str) -> tuple[str, str]:
        """检查执行结果状态，返回(status, reason)"""
        reason = ""

        # 方法1：递归检查HTML文件中的执行结果关键字PASS/FAIL
        html_files = []
        for root, dirs, files in os.walk(report_dir):
            for f in files:
                if f.endswith('.html'):
                    html_files.append(os.path.join(root, f))

        if html_files:
            html_file = html_files[0]
            with open(html_file, 'r', encoding=UTF_8) as f:
                content = f.read()
                # 检查 status-badge 中的状态
                if 'status-pass">PASS' in content or '>PASS<' in content:
                    return 'PASS', 'HTML报告显示通过'
                elif 'status-fail">FAIL' in content or '>FAIL<' in content:
                    # 提取失败原因
                    match = re.search(r'<div class="failure-reason[^"]*">.*?</div>', content, re.DOTALL)
                    if match:
                        reason = match.group(0)
                    return 'FAIL', reason or 'HTML报告显示失败'

        # 方法2：检查日志文件中的任务结果。AutoTest 会在报告子目录中再创建一层 agent.log。
        log_files = []
        for root, dirs, files in os.walk(report_dir):
            for f in files:
                if f == 'agent.log':
                    log_files.append(os.path.join(root, f))

        for log_file in sorted(log_files, key=lambda p: os.path.getsize(p) if os.path.exists(p) else 0, reverse=True):
            with open(log_file, 'r', encoding=UTF_8) as f:
                content = f.read()
                match = re.search(r"任务结果\s*[:：]\s*(不?通过)", content)
                if match:
                    status = 'PASS' if match.group(1) == "通过" else 'FAIL'
                    # 提取失败原因
                    if status == 'FAIL':
                        reason_match = re.search(r"原因[：:].{0,200}", content)
                        if reason_match:
                            reason = reason_match.group(0)
                    return status, reason
                error_match = re.search(r"Error:\s*(.{1,500})", content, re.DOTALL)
                if error_match:
                    return 'FAIL', error_match.group(1).strip()

        # 方法3：检查 JSON 报告中的 task_end 事件。
        for root, dirs, files in os.walk(report_dir):
            for f in files:
                if not f.endswith('.json') or f.startswith('step_') or f.startswith('layout'):
                    continue
                filepath = os.path.join(root, f)
                try:
                    with open(filepath, 'r', encoding=UTF_8) as file:
                        data = json.load(file)
                    events = data.get('events', [])
                    for event in events:
                        if event.get('event_type') != 'task_end':
                            continue
                        content = str(event.get('content', ''))
                        match = re.search(r"任务结果\s*[:：]\s*(不?通过)", content)
                        if match:
                            status = 'PASS' if match.group(1) == "通过" else 'FAIL'
                            return status, content[:500]
                        if 'Error:' in content:
                            return 'FAIL', content.split('Error:', 1)[1].strip()[:500]
                except Exception:
                    continue

        return 'UNKNOWN', '无法确定执行状态'


def write_result(jsonl_file: str, csv_file: str, result_data: dict):
    """将结果写入 JSONL 和 CSV 文件"""
    # 写入JSONL
    with open(jsonl_file, 'a', encoding=UTF_8) as f:
        json.dump(result_data, f, ensure_ascii=False)
        f.write('\n')

    # 写入CSV
    csv_headers = ['exec_index', 'uuid', 'spec', 'case_name', 'category', 'test_steps',
                   'app_package', 'report_dir', 'start_time', 'end_time', 'duration_seconds',
                   'status', 'return_code', 'reason']

    csv_exists = os.path.exists(csv_file)
    with open(csv_file, 'a', encoding=UTF_8, newline='') as f:
        writer = csv.DictWriter(f, fieldnames=csv_headers)
        if not csv_exists:
            writer.writeheader()
        row = {k: result_data.get(k, '') for k in csv_headers}
        writer.writerow(row)


def read_report_metadata(report_dir: str) -> dict:
    """从报告目录中读取 metadata（total_tokens, start_time, end_time）"""
    result = {'total_tokens': 0, 'start_time': '', 'end_time': ''}
    if not os.path.exists(report_dir):
        return result

    # 递归查找报告 JSON 文件（非 step_*.json，非 layout）
    for root, dirs, files in os.walk(report_dir):
        for f in files:
            if f.endswith('.json') and not f.startswith('step_') and not f.startswith('layout'):
                filepath = os.path.join(root, f)
                try:
                    with open(filepath, 'r', encoding=UTF_8) as file:
                        data = json.load(file)
                        # 读取 total_tokens
                        total_tokens = data.get('total_tokens', {})
                        if isinstance(total_tokens, dict):
                            result['total_tokens'] = total_tokens.get('total', 0)
                        elif isinstance(total_tokens, (int, float)):
                            result['total_tokens'] = int(total_tokens)
                        # 读取时间
                        start_time = data.get('start_time', '')
                        end_time = data.get('end_time', '')
                        if start_time:
                            # ISO 格式转换为普通格式: 2026-04-29T21:44:39.659965 -> 2026-04-29 21:44:39
                            result['start_time'] = start_time.split('T')[0] + ' ' + start_time.split('T')[1].split('.')[0]
                        if end_time:
                            result['end_time'] = end_time.split('T')[0] + ' ' + end_time.split('T')[1].split('.')[0]
                        return result
                except:
                    continue
    return result


def update_original_testcase(testset_root: str, category: str, uuid: str, status: str):
    """更新原始测试用例文件中的 auto_result 字段"""
    json_file = os.path.join(testset_root, f"{category}.json")
    if not os.path.exists(json_file):
        print(f"未找到原始用例文件: {json_file}")
        return False

    # 读取所有用例（JSON数组格式）
    try:
        with open(json_file, 'r', encoding=UTF_8) as f:
            content = f.read()
            if content.startswith('\ufeff'):
                content = content[1:]
            testcases = json.loads(content)
    except Exception as e:
        print(f"[ERROR] 读取用例文件失败: {e}")
        return False

    if not isinstance(testcases, list):
        print(f"[ERROR] 用例文件格式异常，不是JSON数组")
        return False

    # 更新用例
    updated = False
    for tc in testcases:
        if tc.get('uuid') == uuid:
            tc['auto_result'] = status
            # 移除不应存在于 json 的字段
            for field in ['report_dir', 'start_time', 'end_time', 'duration_seconds', 'total_tokens']:
                if field in tc:
                    del tc[field]
            updated = True
            break

    if updated:
        with open(json_file, 'w', encoding=UTF_8) as f:
            json.dump(testcases, f, ensure_ascii=False, indent=2)
        print(f"已更新用例: {uuid} -> {status}")
        return True

    return False


def update_reports_file(testset_root: str, category: str, uuid: str, report_dir: str, status: str,
                        start_time: str = '', end_time: str = '', duration_seconds: float = 0, total_tokens: int = 0):
    """更新分类的 reports.json 文件（JSON数组格式）"""
    reports_file = os.path.join(testset_root, f"{category}_reports.json")
    old_reports_file_jsonl = os.path.join(testset_root, f"{category}_reports.jsonl")
    old_reports_file_legacy = os.path.join(testset_root, 'result', f"{category}_reports.json")

    print(f"[INFO] 开始更新 reports 文件: {reports_file}, uuid={uuid}, status={status}")

    reports_dict = {}

    # 优先读取 .json 文件
    if os.path.exists(reports_file):
        try:
            with open(reports_file, 'r', encoding=UTF_8) as f:
                content = f.read()
                if content.startswith('\ufeff'):
                    content = content[1:]
                data = json.loads(content)
                if isinstance(data, list):
                    for item in data:
                        if 'uuid' in item:
                            reports_dict[item['uuid']] = item
                elif isinstance(data, dict):
                    reports_dict = data
            print(f"[INFO] 从 .json 读取到 {len(reports_dict)} 条记录")
        except Exception as e:
            print(f"[WARN] 读取 reports.json 失败: {e}")

    # 兼容旧 .jsonl 文件（首次使用时自动迁移）
    elif os.path.exists(old_reports_file_jsonl):
        try:
            with open(old_reports_file_jsonl, 'r', encoding=UTF_8) as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            item = json.loads(line)
                            if 'uuid' in item:
                                reports_dict[item['uuid']] = item
                        except:
                            pass
            print(f"[INFO] 从 .jsonl 读取到 {len(reports_dict)} 条记录，将迁移到 .json")
        except Exception as e:
            print(f"[WARN] 读取 reports.jsonl 失败: {e}")

    # 兼容旧路径 result/{category}_reports.json
    elif os.path.exists(old_reports_file_legacy):
        try:
            with open(old_reports_file_legacy, 'r', encoding=UTF_8) as f:
                content = f.read()
                if content.startswith('\ufeff'):
                    content = content[1:]
                data = json.loads(content)
                if isinstance(data, list):
                    for item in data:
                        if 'uuid' in item:
                            reports_dict[item['uuid']] = item
                elif isinstance(data, dict):
                    reports_dict = data
            print(f"[INFO] 从旧路径读取到 {len(reports_dict)} 条记录，将迁移到新路径")
        except Exception as e:
            print(f"[WARN] 读取旧路径 reports 失败: {e}")

    # 更新或添加该 uuid 的记录
    reports_dict[uuid] = {
        'uuid': uuid,
        'report_dir': report_dir,
        'status': status,
        'start_time': start_time,
        'end_time': end_time,
        'duration_seconds': duration_seconds,
        'total_tokens': total_tokens,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    print(f"[INFO] 更新记录: uuid={uuid}")

    # 写入 .json 文件（JSON数组格式）
    try:
        with open(reports_file, 'w', encoding=UTF_8) as f:
            json.dump(list(reports_dict.values()), f, ensure_ascii=False, indent=2)
        print(f"[SUCCESS] 已更新 reports 文件: {reports_file}")
        return True
    except Exception as e:
        print(f"[ERROR] 写入 reports 文件失败: {e}")
        return False


def find_case_html(report_dir: str, base_dir: str) -> str:
    """递归查找用例报告目录下第一个 HTML，返回相对 base_dir 的 ./ 链接。

    main.py 会在 --report-dir 下再建时间戳子目录，HTML 位于其中；
    多设备用例根目录的 index.html 由 write_case_index 生成，不走本函数。
    """
    if not report_dir or not os.path.isdir(report_dir):
        return ""
    for root, _dirs, files in os.walk(report_dir):
        for f in sorted(files):
            if f.endswith('.html'):
                rel = os.path.relpath(os.path.join(root, f), base_dir).replace('\\', '/')
                return './' + rel
    return ""


def read_multi_device_tokens(plan_path: str) -> int:
    """汇总多设备用例各段报告的 token 消耗（段报告 JSON 内 total_tokens.total）。"""
    if not plan_path or not os.path.isfile(plan_path):
        return 0
    from AutoTest.multi_device.plan import load_plan

    try:
        plan = load_plan(plan_path)
    except Exception:
        return 0
    total = 0
    for seg in plan.executed:
        for attempt in seg.attempts:
            total += read_report_metadata(attempt.attempt_dir)['total_tokens']
    return total


def generate_summary(task_dir: str, category: str, testset_root: str = ''):
    """生成汇总报告"""
    jsonl_file = os.path.join(task_dir, 'task_results.jsonl')
    if not os.path.exists(jsonl_file):
        print(f'未找到JSONL文件: {jsonl_file}')
        return {}

    # 读取结果
    results = []
    with open(jsonl_file, 'r', encoding=UTF_8) as f:
        for line in f:
            line = line.strip()
            if line:
                results.append(json.loads(line))

    if not results:
        return {}

    # 计算统计信息
    total_cases = len(results)
    pass_count = sum(1 for r in results if r['status'] == 'PASS')
    fail_count = sum(1 for r in results if r['status'] == 'FAIL')
    unknown_count = total_cases - pass_count - fail_count

    durations = [r['duration_seconds'] for r in results]
    avg_duration = sum(durations) / total_cases if total_cases > 0 else 0
    max_duration = max(durations) if durations else 0
    min_duration = min(durations) if durations else 0

    # 保存汇总报告
    summary_data = {
        'total_cases': total_cases,
        'pass_count': pass_count,
        'fail_count': fail_count,
        'unknown_count': unknown_count,
        'pass_rate': f"{pass_count/total_cases*100:.2f}%",
        'avg_duration': round(avg_duration, 2),
        'max_duration': round(max_duration, 2),
        'min_duration': round(min_duration, 2),
        'category': category,
        'start_time': results[0]['start_time'] if results else '',
        'end_time': results[-1]['end_time'] if results else '',
        'task_dir': task_dir
    }

    summary_file = os.path.join(task_dir, 'summary.json').replace('\\', '/')
    with open(summary_file, 'w', encoding=UTF_8) as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=4)

    print(f'已生成汇总报告: {summary_file}')

    # 生成批量执行汇总 HTML（index.html），链接到各用例报告
    html_results = []
    total_tokens_all = 0
    for r in results:
        report_dir = r.get('report_dir', '')
        if r.get('devices'):
            # 多设备用例：链接到用例级 index.html（write_case_index 生成）
            case_index = os.path.join(report_dir, 'index.html')
            report_path = ''
            if os.path.isfile(case_index):
                report_path = './' + os.path.relpath(case_index, task_dir).replace('\\', '/')
            tokens = read_multi_device_tokens(r.get('plan_path', ''))
        else:
            report_path = find_case_html(report_dir, task_dir)
            tokens = read_report_metadata(report_dir)['total_tokens']
        total_tokens_all += tokens
        case_status = r['status'] if r['status'] in ('PASS', 'FAIL') else 'UNKNOWN'
        html_results.append({
            'name': str(r.get('case_name', '')).replace('<', '&lt;').replace('>', '&gt;'),
            'status': 'success' if case_status in ('PASS', 'FAIL') else 'fail',
            'case_result': case_status,
            'duration': r.get('duration_seconds', 0),
            'report_path': report_path,
            'total_tokens': tokens,
        })
    total_duration = 0.0
    try:
        first_start = datetime.strptime(results[0]['start_time'], '%Y-%m-%d %H:%M:%S')
        last_end = datetime.strptime(results[-1]['end_time'], '%Y-%m-%d %H:%M:%S')
        total_duration = (last_end - first_start).total_seconds()
    except Exception:
        total_duration = sum(durations)
    generate_summary_report(html_results, total_duration, task_dir, total_tokens=total_tokens_all)
    print(f"汇总HTML已生成: {os.path.join(task_dir, 'index.html')}")

    return summary_data


def print_progress_report(pass_count: int, fail_count: int, unknown_count: int,
                          executed_count: int, total_cases: int, start_time: datetime):
    """打印阶段性进度报告"""
    elapsed = datetime.now() - start_time
    elapsed_seconds = elapsed.total_seconds()

    if executed_count > 0:
        avg_time_per_case = elapsed_seconds / executed_count
        remaining_cases = total_cases - executed_count
        estimated_remaining_time = remaining_cases * avg_time_per_case

        print("\n" + "=" * 60)
        print(f"阶段性进度报告 [已执行 {executed_count}/{total_cases}]")
        print(f"  通过: {pass_count}, 失败: {fail_count}, 未知: {unknown_count}")
        print(f"  已耗时: {elapsed_seconds:.0f}秒 ({elapsed_seconds/60:.1f}分钟)")
        if estimated_remaining_time > 0:
            print(f"  预计剩余: {estimated_remaining_time:.0f}秒 ({estimated_remaining_time/60:.1f}分钟)")
        print("=" * 60 + "\n")


def execute_batch(task_dir: str, testcases: str, category: str,
                  work_dir: str = '',
                  testset_root: str = '',
                  config: str = '',
                  device: str = '',
                  ip: str = '127.0.0.1',
                  port: int = 8710,
                  playback: bool = False,
                  memory_dir: str = '',
                  devices: list = None,
                  enable_result_review: bool = True):
    """
    批量执行测试用例

    Args:
        task_dir: 任务目录路径
        testcases: testcases.jsonl文件路径
        category: 测试分类名称
        work_dir: AutoTest工作目录路径
        testset_root: 测试集根目录，用于更新原始用例文件
        config: 配置文件路径
        playback: 优先从记忆录制回放，未命中自动回退正常执行
        memory_dir: 记忆录制目录
        devices: 多设备序列号列表（多于1台时启用多设备协同执行）
        enable_result_review: 测试完成后是否审查全部 PASS、FAIL、UNKNOWN 用例，默认开启
    """
    # 使用传入的 work_dir
    base_dir = work_dir

    devices = [d.strip() for d in (devices or []) if d.strip()]
    multi_device_mode = len(devices) > 1
    if multi_device_mode and device:
        print("[WARN] 同时传入 --device 与多台 --devices，以 --devices 为准", flush=True)
    if multi_device_mode and playback:
        print("[WARN] 多设备用例不支持记忆回放，已自动关闭 playback", flush=True)
        playback = False

    # 创建执行后端（多设备模式下 device 置空，段执行时按段显式指定设备）
    backend = AutoTestBackend(base_dir, config, device=('' if multi_device_mode else device),
                              ip=ip, port=port, playback=playback, memory_dir=memory_dir)

    # 统一路径格式
    task_dir = task_dir.replace('\\', '/')

    # 结果文件路径
    csv_file = os.path.join(task_dir, 'task_results.csv').replace('\\', '/')
    jsonl_file = os.path.join(task_dir, 'task_results.jsonl').replace('\\', '/')

    # 创建任务目录（如果不存在）
    os.makedirs(task_dir, exist_ok=True)

    # 读取测试用例
    with open(testcases, 'r', encoding=UTF_8) as f:
        content = f.read()
        # 处理 BOM
        if content.startswith('\ufeff'):
            content = content[1:]
        test_cases = [json.loads(line) for line in content.split('\n') if line.strip()]

    total_cases = len(test_cases)
    if total_cases == 0:
        print("测试集无用例，退出执行")
        return {}

    index_width = len(str(total_cases))  # 计算序号位数，用于补0排序

    print(f"总共需要执行 {total_cases} 个测试用例", flush=True)
    print(f"测试分类: {category}", flush=True)
    print(f"任务目录: {task_dir}", flush=True)
    print("=" * 60, flush=True)

    pass_count = 0
    fail_count = 0
    unknown_count = 0

    batch_start_time = datetime.now()

    for idx in range(1, total_cases + 1):
        test_case = test_cases[idx - 1]  # test_cases是0索引，idx是1索引
        exec_index = idx
        uuid = test_case.get('uuid', '')
        spec = test_case.get('spec', '')
        case_name = test_case.get('case_name', '')
        test_steps = test_case.get('test_steps', '')
        app_package = test_case.get('app_package', '')

        # 创建 UUID 目录（清理旧的）
        dirname = sanitize_filename(f"{uuid}_{case_name}") if uuid else sanitize_filename(f"{str(exec_index).zfill(index_width)}_{case_name}")
        report_dir = os.path.join(task_dir, dirname).replace('\\', '/')
        if os.path.exists(report_dir):
            import shutil
            shutil.rmtree(report_dir)
        os.makedirs(report_dir, exist_ok=True)

        print("\n" + "-" * 60, flush=True)
        print(f"[{category}][{str(idx).zfill(index_width)}/{total_cases}] 执行: {case_name}", flush=True)
        if app_package:
            print(f"目标应用: {app_package}", flush=True)
        if multi_device_mode:
            print(f"多设备协同: {', '.join(devices)}", flush=True)
        print("-" * 60, flush=True)

        start_time = datetime.now()
        start_time_str = start_time.strftime("%Y-%m-%d %H:%M:%S")

        # 执行测试用例
        plan_path = ''
        if multi_device_mode:
            # 多设备闭环：总体 Planner 拆分 → 段执行 → 截图回传 → 计划调整
            try:
                md_result = execute_multi_device_case(
                    backend, case_name, test_steps, app_package,
                    report_dir, devices, CASE_TIMEOUT)
                status = md_result.status
                reason = md_result.reason
                plan_path = md_result.plan_path
                return_code = 0 if status == 'PASS' else -1
            except Exception as e:
                return_code = -1
                status = 'FAIL'
                reason = f'多设备编排异常：{str(e)}'
                plan_path = os.path.join(report_dir, 'plan.json')
            # 用例级 HTML 报告（尽力而为，异常终止也生成）
            write_case_index(plan_path)
        else:
            try:
                result = backend.execute_case(test_steps, report_dir, app_package)
                return_code = result.returncode

                # 检查执行状态
                status, reason = backend.check_result(report_dir)
                if status == 'UNKNOWN':
                    if return_code != 0:
                        status = 'FAIL'
                        reason = f'AutoTest进程异常退出（return_code={return_code}），请查看agent.log'
                    else:
                        log_file = os.path.join(report_dir, 'agent.log')
                        if os.path.exists(log_file) and os.path.getsize(log_file) == 0:
                            reason = 'AutoTest未生成任何执行日志或报告，可能在入口阶段提前退出'

            except subprocess.TimeoutExpired:
                return_code = -1
                status = 'FAIL'
                reason = f'执行超时（超过{CASE_TIMEOUT}秒）'

            except Exception as e:
                return_code = -1
                status = 'FAIL'
                reason = f'执行异常：{str(e)}'

        if status == 'PASS':
            pass_count += 1
        elif status == 'FAIL':
            fail_count += 1
        else:
            unknown_count += 1

        end_time = datetime.now()
        end_time_str = end_time.strftime("%Y-%m-%d %H:%M:%S")
        duration = (end_time - start_time).total_seconds()

        # 准备结果数据
        result_data = {
            'exec_index': exec_index,
            'uuid': uuid,
            'spec': spec,
            'case_name': case_name,
            'category': category,
            'test_steps': test_steps,
            'app_package': app_package,
            'report_dir': report_dir,
            'start_time': start_time_str,
            'end_time': end_time_str,
            'duration_seconds': round(duration, 2),
            'status': status,
            'return_code': return_code,
            'reason': reason
        }
        if multi_device_mode:
            result_data['devices'] = ','.join(devices)
            result_data['plan_path'] = plan_path

        # 写入结果文件
        write_result(jsonl_file, csv_file, result_data)

        # 更新原始用例文件和 reports 文件
        print(f"[INFO] testset_root={testset_root}, uuid={uuid}, category={category}")
        if testset_root and uuid:
            # 计算相对路径：相对于项目根目录（work_dir 的父目录）
            project_root = os.path.dirname(os.path.normpath(work_dir))
            relative_report_dir = os.path.relpath(report_dir, project_root).replace('\\', '/')
            print(f"[INFO] project_root={project_root}, relative_report_dir={relative_report_dir}")
            # 从报告目录读取 metadata（token, start_time, end_time）
            metadata = read_report_metadata(report_dir)
            print(f"[INFO] metadata: tokens={metadata['total_tokens']}, start={metadata['start_time']}, end={metadata['end_time']}")
            # 从报告读取的时间计算耗时
            report_duration = 0
            if metadata['start_time'] and metadata['end_time']:
                try:
                    st = datetime.strptime(metadata['start_time'], '%Y-%m-%d %H:%M:%S')
                    et = datetime.strptime(metadata['end_time'], '%Y-%m-%d %H:%M:%S')
                    report_duration = round((et - st).total_seconds(), 2)
                except:
                    report_duration = round(duration, 2)
            else:
                report_duration = round(duration, 2)
            # 更新原始用例文件（先更新）
            jsonl_success = update_original_testcase(testset_root, category, uuid, status)
            # 更新 reports 文件（后更新）
            # 当 metadata 时间为空时（如超时情况），使用 batch_execute 自己计算的时间作为后备
            final_start_time = metadata['start_time'] if metadata['start_time'] else start_time_str
            final_end_time = metadata['end_time'] if metadata['end_time'] else end_time_str
            reports_success = update_reports_file(testset_root, category, uuid, relative_report_dir, status,
                                final_start_time, final_end_time, report_duration, metadata['total_tokens'])
            if not jsonl_success:
                print(f"[ERROR] jsonl 更新失败！请检查用例文件是否存在")
            if not reports_success:
                print(f"[ERROR] reports 更新失败！")
        else:
            if not testset_root:
                print(f"[WARN] testset_root 为空，跳过更新原始用例文件")
            if not uuid:
                print(f"[WARN] uuid 为空，跳过更新")

        # 打印结果
        status_icon = '✓' if status == 'PASS' else '✗' if status == 'FAIL' else '?'
        print(f"结果: {status_icon} {status} | 耗时: {duration:.2f}秒")
        if reason and status != 'PASS':
            print(f"原因: {reason[:100]}")
        print(f"报告: {report_dir}")
        print("-" * 60)

        # 定期进度报告
        executed_count = idx
        if executed_count % PROGRESS_REPORT_INTERVAL == 0:
            print_progress_report(pass_count, fail_count, unknown_count,
                                  executed_count, total_cases, batch_start_time)

    # 生成汇总报告
    summary_data = generate_summary(task_dir, category, testset_root)

    if enable_result_review:
        try:
            from AutoTest.result_reviewer.review_batch import review_results
            review_summary = review_results(task_dir, config=config)
            summary_data['review_status'] = review_summary.get('review_status', 'failed')
            summary_data['review_summary_path'] = 'review/review-summary.json'
            print(f"结果审查状态: {summary_data['review_status']}", flush=True)
        except Exception as exc:
            summary_data['review_status'] = 'failed'
            summary_data['review_error'] = str(exc) or type(exc).__name__
            print(f"[WARN] 结果审查失败，保留原始执行结果: {summary_data['review_error']}", flush=True)
    else:
        summary_data['review_status'] = 'disabled'

    summary_file = os.path.join(task_dir, 'summary.json').replace('\\', '/')
    with open(summary_file, 'w', encoding=UTF_8) as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=4)

    # 打印最终汇总
    print("\n" + "=" * 60)
    print("执行完成！")
    print(f"总用例数: {total_cases}")
    print(f"通过数: {pass_count}")
    print(f"失败数: {fail_count}")
    print(f"未知数: {unknown_count}")
    print(f"通过率: {pass_count/total_cases*100:.2f}%")

    total_elapsed = (datetime.now() - batch_start_time).total_seconds()
    print(f"本次耗时: {total_elapsed:.0f}秒 ({total_elapsed/60:.1f}分钟)")
    print(f"结果文件: {jsonl_file}")
    print(f"结果文件: {csv_file}")
    print("=" * 60)

    return summary_data


def main():
    # Windows GBK 控制台直跑时，✓/✗ 等字符会触发 UnicodeEncodeError 中断批量执行；
    # 平台链路已设置 PYTHONIOENCODING=utf-8，这里兜底 reconfigure 双保险。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

    parser = argparse.ArgumentParser(description='批量执行测试用例')
    parser.add_argument('--task-dir', required=True, help='任务目录路径')
    parser.add_argument('--testcases', required=True, help='testcases.jsonl文件路径')
    parser.add_argument('--category', required=True, help='测试分类名称')
    parser.add_argument('--work-dir', required=True, help='AutoTest工作目录路径')
    parser.add_argument('--testset-root', required=False, default='', help='测试集根目录，用于更新原始用例文件')
    parser.add_argument('--config', required=False, default='', help='配置文件路径')
    parser.add_argument('--device', required=False, default='', help='Device serial number')
    parser.add_argument('--devices', required=False, default='',
                        help='多设备序列号（逗号分隔，如 sn1,sn2）。多于1台时启用多设备协同执行，同一条用例按段在设备间串行执行')
    parser.add_argument('--ip', required=False, default='127.0.0.1', help='Device ip')
    parser.add_argument('--port', required=False, default=8710, type=int, help='Device port')
    parser.add_argument('--playback', required=False, action='store_true', default=False,
                        help='优先从记忆录制回放，未命中自动回退正常执行（默认关闭）')
    parser.add_argument('--memory-dir', required=False, default='',
                        help='记忆录制目录（默认 main.py 的 memory）')
    review_group = parser.add_mutually_exclusive_group()
    review_group.add_argument('--enable-result-review', dest='enable_result_review',
                              action='store_true', help='启用全部测试结果审查（默认）')
    review_group.add_argument('--disable-result-review', dest='enable_result_review',
                              action='store_false', help='关闭测试结果审查')
    parser.set_defaults(enable_result_review=True)

    args = parser.parse_args()

    summary_data = execute_batch(
        task_dir=args.task_dir,
        testcases=args.testcases,
        category=args.category,
        work_dir=args.work_dir,
        testset_root=args.testset_root,
        config=args.config,
        device=args.device,
        ip=args.ip,
        port=args.port,
        playback=args.playback,
        memory_dir=args.memory_dir,
        devices=[d for d in args.devices.split(',') if d.strip()] if args.devices else [],
        enable_result_review=args.enable_result_review,
    )

    # 删除临时用例文件
    if args.testcases and '.temp_' in args.testcases and os.path.exists(args.testcases):
        try:
            os.remove(args.testcases)
            print(f"已删除临时文件: {args.testcases}")
        except Exception as e:
            print(f"删除临时文件失败: {e}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
