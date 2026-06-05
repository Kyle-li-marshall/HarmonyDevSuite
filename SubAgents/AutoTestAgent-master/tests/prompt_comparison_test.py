#!/usr/bin/env python3
"""
提示词对比测试类
用于对比不同提示词版本在相同测试用例下的执行效果

使用方法：
    python tests/prompt_comparison_test.py --cases testcases.json --prompts v2.0,v1.0 --limit 5

功能：
    1. 自动切换提示词版本（Markdown格式）
    2. 执行同一批测试用例
    3. 收集并对比结果
    4. 生成对比报告（Markdown + HTML）

提示词版本格式：
    - v2.0, v1.0, v1.1-dy 等（对应 prompts/planner_v*.md 文件）
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from AutoTest.utils.path_utils import get_report_base_dir

UTF_8 = "utf-8"
CASE_TIMEOUT = 60 * 15

PROMPT_DIR = Path(__file__).parent.parent / "AutoTest" / "layered_agent_cli" / "prompts"
PROMPT_LOADER_FILE = Path(__file__).parent.parent / "AutoTest" / "layered_agent_cli" / "prompt_loader.py"
CONFIG_FILE = PROMPT_DIR / "prompt_config.yaml"


class PromptSwitcher:
    """提示词版本切换器（基于 Markdown 文件）"""

    def __init__(self):
        self.original_version = None
        self._read_current_version()

    def _read_current_version(self):
        """读取当前配置的版本"""
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, 'r', encoding=UTF_8) as f:
                content = f.read()
            match = re.search(r"current_version:\s*([v]?[\d.]+(?:-[a-zA-Z]+)?)", content)
            if match:
                self.original_version = match.group(1)
                if not self.original_version.startswith("v"):
                    self.original_version = "v" + self.original_version
        else:
            self.original_version = "v2.0"

    def get_available_versions(self) -> List[str]:
        """获取可用版本列表"""
        versions = []
        if PROMPT_DIR.exists():
            for file in PROMPT_DIR.glob("planner_*.md"):
                match = re.match(r"planner_([v]?[\d.]+(?:-[a-zA-Z]+)?)\.md", file.name)
                if match:
                    version = match.group(1)
                    if not version.startswith("v"):
                        version = "v" + version
                    versions.append(version)
        return sorted(versions, reverse=True)

    def switch(self, version: str) -> bool:
        """切换到指定版本"""
        if not version.startswith("v"):
            version = "v" + version

        available = self.get_available_versions()
        if version not in available:
            print(f"错误: 未知的版本 '{version}'，可用版本: {available}")
            return False

        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, 'r', encoding=UTF_8) as f:
                content = f.read()
            new_content = re.sub(
                r"current_version:\s*[v]?[\d.]+(?:-[a-zA-Z]+)?",
                f"current_version: {version}",
                content
            )
            with open(CONFIG_FILE, 'w', encoding=UTF_8) as f:
                f.write(new_content)
        else:
            with open(CONFIG_FILE, 'w', encoding=UTF_8) as f:
                f.write(f"# 提示词版本配置\ncurrent_version: {version}\n")

        print(f"已切换提示词版本: {version}")
        return True

    def restore(self):
        """恢复原始版本"""
        if self.original_version:
            self.switch(self.original_version)
            print(f"已恢复原始提示词版本: {self.original_version}")


class ResultAnalyzer:
    """结果分析器"""

    def analyze_task_dir(self, task_dir: Path) -> Dict:
        """分析单个task目录的结果"""
        results_file = task_dir / "task_results.jsonl"
        if not results_file.exists():
            return {"error": f"找不到结果文件: {results_file}"}

        with open(results_file, 'r', encoding=UTF_8) as f:
            results = [json.loads(line) for line in f if line.strip()]

        total = len(results)
        success = len([r for r in results if r['status'] == 'success'])
        failed = len([r for r in results if r['status'] == 'failed'])
        exception = len([r for r in results if r['status'] == 'exception'])
        pass_rate = (success / total * 100) if total > 0 else 0

        durations = [r['duration_seconds'] for r in results]
        avg_duration = sum(durations) / total if total > 0 else 0
        max_duration = max(durations) if durations else 0
        min_duration = min(durations) if durations else 0

        case_details = []
        for case in results:
            case_dir = Path(case['report_dir'])
            agent_log = case_dir / "agent.log"
            case_info = {
                'case_index': case['case_index'],
                'case_name': case['case_name'],
                'status': case['status'],
                'duration': case['duration_seconds'],
                'has_reason': False,
                'start_app_count': 0,
            }

            if agent_log.exists():
                case_info = self._analyze_agent_log(agent_log, case_info)

            case_details.append(case_info)

        return {
            'total': total,
            'success': success,
            'failed': failed,
            'exception': exception,
            'pass_rate': round(pass_rate, 2),
            'avg_duration': round(avg_duration, 2),
            'max_duration': round(max_duration, 2),
            'min_duration': round(min_duration, 2),
            'case_details': case_details,
        }

    def _analyze_agent_log(self, agent_log: Path, case_info: Dict) -> Dict:
        """分析agent.log文件"""
        with open(agent_log, 'r', encoding=UTF_8) as f:
            content = f.read()

        result_match = re.search(r'任务结果\s*[:：]\s*(不?通过)', content)
        if result_match:
            case_info['result_judgment'] = result_match.group(1)

        case_info['has_reason'] = any(kw in content for kw in ['原因', '因为', '由于', '说明'])

        case_info['start_app_count'] = len(re.findall(r"Tool Call -> start_app", content))

        return case_info


class PromptComparisonTest:
    """提示词对比测试类"""

    def __init__(self, cases_file: str, prompt_versions: List[str], limit: Optional[int] = None):
        self.cases_file = Path(cases_file)
        self.prompt_versions = prompt_versions
        self.limit = limit
        self.switcher = PromptSwitcher()
        self.analyzer = ResultAnalyzer()
        self.comparison_dir = self._create_comparison_dir()
        self.results = {}

    def _create_comparison_dir(self) -> Path:
        """创建对比结果目录"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_base = get_report_base_dir()
        comparison_dir = report_base / "comparison" / f"comparison_{timestamp}"
        comparison_dir.mkdir(parents=True, exist_ok=True)
        print(f"对比结果目录: {comparison_dir}")
        return comparison_dir

    def _load_cases(self) -> List[Dict]:
        """加载测试用例"""
        with open(self.cases_file, 'r', encoding=UTF_8) as f:
            cases = json.load(f)

        if self.limit:
            cases = cases[:self.limit]
            print(f"限制执行前 {self.limit} 个用例")

        return cases

    def _execute_cases_for_prompt(self, prompt_name: str, cases: List[Dict]) -> Path:
        """为指定提示词版本执行测试用例"""
        task_dir = self.comparison_dir / f"task_{prompt_name}"
        task_dir.mkdir(parents=True, exist_ok=True)

        jsonl_file = task_dir / "task_results.jsonl"

        success_count = 0
        fail_count = 0

        for idx, case in enumerate(cases, 1):
            case_name = case.get('case_name', 'unknown')
            case_dir_name = f"{idx:03d}_{self._sanitize_name(case_name)}"
            report_dir = task_dir / case_dir_name
            report_dir.mkdir(parents=True, exist_ok=True)

            start_time = datetime.now()
            start_time_str = start_time.strftime('%Y-%m-%d %H:%M:%S')

            print(f'[{prompt_name}] [{idx}/{len(cases)}] 执行: {case_name}')

            try:
                cmd = [
                    sys.executable,
                    str(Path(__file__).parent.parent / "AutoTest" / "main.py"),
                    '--task', case['test_steps'],
                    '--report-dir', str(report_dir)
                ]

                log_file = report_dir / 'execution.log'
                with open(log_file, 'wb') as f:
                    result = subprocess.run(
                        cmd,
                        stdout=f,
                        stderr=subprocess.STDOUT,
                        timeout=CASE_TIMEOUT,
                    )

                status = self._check_result(report_dir)
                if status == 'success':
                    success_count += 1
                else:
                    fail_count += 1

                return_code = result.returncode

            except Exception as e:
                fail_count += 1
                status = 'exception'
                return_code = -1
                print(f'    异常: {e}')

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            result_data = {
                'case_index': idx,
                'case_name': case_name,
                'case_name_en': case_dir_name,
                'bundle_name': case.get('bundle_name'),
                'app_name': case.get('app_name'),
                'test_steps': case['test_steps'],
                'report_dir': str(report_dir),
                'start_time': start_time_str,
                'end_time': end_time.strftime('%Y-%m-%d %H:%M:%S'),
                'duration_seconds': round(duration, 2),
                'status': status,
                'return_code': return_code,
            }

            with open(jsonl_file, 'a', encoding=UTF_8) as f:
                json.dump(result_data, f, ensure_ascii=False)
                f.write('\n')

            bundle_name = case.get('bundle_name', '')
            if bundle_name:
                subprocess.run(f"hdc shell aa force-stop {bundle_name}", shell=True)

        self._generate_summary(task_dir, len(cases), success_count, fail_count)

        return task_dir

    def _check_result(self, report_dir: Path) -> str:
        """检查执行结果"""
        agent_log = report_dir / "agent.log"
        if not agent_log.exists():
            return 'failed'

        with open(agent_log, 'r', encoding=UTF_8) as f:
            content = f.read()

        match = re.search(r"任务结果\s*[:：]\s*(不?通过)", content)
        if match:
            return 'success' if match.group(1) == "通过" else 'failed'

        return 'failed'

    def _sanitize_name(self, name: str) -> str:
        """清理目录名称"""
        name = re.sub(r'[<>:"/\\|?*]', '_', name)
        name = name.strip('. ')
        return name[:50] if name else 'unknown'

    def _generate_summary(self, task_dir: Path, total: int, success: int, fail: int):
        """生成汇总文件"""
        summary = {
            'total_cases': total,
            'success_count': success,
            'fail_count': fail,
            'pass_rate': round((success / total * 100) if total > 0 else 0, 2),
        }
        with open(task_dir / "summary.json", 'w', encoding=UTF_8) as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

    def run(self):
        """执行对比测试"""
        cases = self._load_cases()
        print(f"加载 {len(cases)} 个测试用例")

        print(f"当前提示词版本: {self.switcher.original_version}")

        for prompt_version in self.prompt_versions:
            if not prompt_version.startswith("v"):
                prompt_version = "v" + prompt_version

            print(f"\n{'=' * 60}")
            print(f"切换到提示词版本: {prompt_version}")
            print(f"{'=' * 60}")

            if not self.switcher.switch(prompt_version):
                continue

            task_dir = self._execute_cases_for_prompt(prompt_version, cases)
            self.results[prompt_version] = self.analyzer.analyze_task_dir(task_dir)

        self.switcher.restore()

    def _generate_comparison_report(self):
        """生成对比报告"""
        md_report = self.comparison_dir / "comparison_report.md"
        html_report = self.comparison_dir / "comparison_report.html"

        md_content = self._build_markdown_report()
        with open(md_report, 'w', encoding=UTF_8) as f:
            f.write(md_content)

        html_content = self._build_html_report()
        with open(html_report, 'w', encoding=UTF_8) as f:
            f.write(html_content)

        print(f"\n对比报告已生成:")
        print(f"  Markdown: {md_report}")
        print(f"  HTML: {html_report}")

    def _build_markdown_report(self) -> str:
        """构建Markdown格式对比报告"""
        lines = [
            "# 提示词对比测试报告",
            f"\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"\n对比目录: {self.comparison_dir}",
            f"\n测试用例数: {self.limit or '全部'}",
            "\n## 总体对比",
            "\n| 提示词版本 | 总用例 | 成功 | 失败 | 异常 | 通过率 | 平均耗时 |",
            "|------------|--------|------|------|------|--------|----------|",
        ]

        for prompt_name, data in self.results.items():
            lines.append(
                f"| {prompt_name} | {data['total']} | {data['success']} | {data['failed']} | "
                f"{data['exception']} | {data['pass_rate']}% | {data['avg_duration']}s |"
            )

        lines.append("\n## 详细对比")

        for prompt_name, data in self.results.items():
            lines.append(f"\n### {prompt_name}")
            lines.append(f"- 通过率: {data['pass_rate']}%")
            lines.append(f"- 平均耗时: {data['avg_duration']}s")
            lines.append(f"- 最大耗时: {data['max_duration']}s")
            lines.append(f"- 最小耗时: {data['min_duration']}s")

            if 'case_details' in data:
                lines.append("\n| 用例编号 | 用例名称 | 状态 | 耗时 | 原因说明 | start_app次数 |")
                lines.append("|----------|----------|------|------|----------|---------------|")
                for case in data['case_details']:
                    has_reason = '✓' if case['has_reason'] else '✗'
                    lines.append(
                        f"| {case['case_index']} | {case['case_name'][:30]}... | "
                        f"{case['status']} | {case['duration']}s | {has_reason} | {case['start_app_count']} |"
                    )

        lines.append("\n## 结论分析")
        lines.append("\n请根据以上数据分析各提示词版本的表现差异。")

        return '\n'.join(lines)

    def _build_html_report(self) -> str:
        """构建HTML格式对比报告"""
        html = [
            "<!DOCTYPE html>",
            "<html lang='zh-CN'>",
            "<head>",
            "<meta charset='UTF-8'>",
            "<title>提示词对比测试报告</title>",
            "<style>",
            "body { font-family: Arial, sans-serif; margin: 20px; }",
            "table { border-collapse: collapse; width: 100%; margin: 20px 0; }",
            "th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }",
            "th { background-color: #4CAF50; color: white; }",
            "tr:nth-child(even) { background-color: #f2f2f2; }",
            ".success { color: green; }",
            ".failed { color: red; }",
            ".exception { color: orange; }",
            "h1 { color: #333; }",
            "h2 { color: #666; margin-top: 30px; }",
            "</style>",
            "</head>",
            "<body>",
            f"<h1>提示词对比测试报告</h1>",
            f"<p>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>",
            f"<p>对比目录: {self.comparison_dir}</p>",
            f"<p>测试用例数: {self.limit or '全部'}</p>",
            "<h2>总体对比</h2>",
            "<table>",
            "<tr><th>提示词版本</th><th>总用例</th><th>成功</th><th>失败</th><th>异常</th><th>通过率</th><th>平均耗时</th></tr>",
        ]

        for prompt_name, data in self.results.items():
            html.append(
                f"<tr><td>{prompt_name}</td><td>{data['total']}</td>"
                f"<td class='success'>{data['success']}</td>"
                f"<td class='failed'>{data['failed']}</td>"
                f"<td class='exception'>{data['exception']}</td>"
                f"<td>{data['pass_rate']}%</td><td>{data['avg_duration']}s</td></tr>"
            )

        html.append("</table>")

        for prompt_name, data in self.results.items():
            html.append(f"<h2>{prompt_name} 详细结果</h2>")
            html.append("<table>")
            html.append(
                "<tr><th>用例编号</th><th>用例名称</th><th>状态</th><th>耗时</th><th>原因说明</th><th>start_app次数</th></tr>")

            if 'case_details' in data:
                for case in data['case_details']:
                    status_class = case['status']
                    has_reason = '✓' if case['has_reason'] else '✗'
                    html.append(
                        f"<tr><td>{case['case_index']}</td>"
                        f"<td>{case['case_name'][:40]}</td>"
                        f"<td class='{status_class}'>{case['status']}</td>"
                        f"<td>{case['duration']}s</td>"
                        f"<td>{has_reason}</td>"
                        f"<td>{case['start_app_count']}</td></tr>"
                    )

            html.append("</table>")

        html.append("</body></html>")

        return '\n'.join(html)


def main():
    parser = argparse.ArgumentParser(description='提示词对比测试')
    parser.add_argument('--cases', type=str, default='testcases.json', help='测试用例文件')
    parser.add_argument('--prompts', type=str, default='v2.0,v0.0', help='提示词版本列表（逗号分隔），默认: v2.0,v0.0')
    parser.add_argument('--limit', type=int, default=None, help='限制执行用例数量（用于快速测试）')
    parser.add_argument('--list', action='store_true', help='列出所有可用的提示词版本')

    args = parser.parse_args()

    if args.list:
        switcher = PromptSwitcher()
        versions = switcher.get_available_versions()
        print("可用的提示词版本:")
        for v in versions:
            print(f"  - {v}")
        return 0

    prompt_versions = args.prompts.split(',')
    prompt_versions = [p.strip() for p in prompt_versions]

    test = PromptComparisonTest(args.cases, prompt_versions, args.limit)
    test.run()

    return 0


if __name__ == '__main__':
    sys.exit(main())
