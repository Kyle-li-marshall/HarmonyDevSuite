#!/usr/bin/env python3
"""
ArkTS Code Review - 核心分析引擎

功能：
1. 解析 ArkTS/TS 文件（使用正则表达式模式匹配）
2. 应用 Critical 级别检测规则（编译阻断问题）
3. 生成结构化发现列表
"""

import json
import sys
from pathlib import Path
from typing import List
from dataclasses import asdict

from detectors import (
    ArkTSParser, CodeIssue,
    CriticalDetector,
)
from report_generator import ReportGenerator


class ReviewEngine:
    """审查引擎主类"""

    def __init__(self):
        self.all_issues: List[CodeIssue] = []
        self.checked_files: List[Path] = []      # 已检查的文件
        self.skipped_files: List[tuple] = []     # 跳过的文件 (路径, 原因)

    def review_file(self, file_path: Path) -> List[CodeIssue]:
        """审查单个文件"""
        print(f"审查文件: {file_path}")
        self.checked_files.append(file_path)

        parser = ArkTSParser(file_path)
        issues = []

        # 执行 Critical 级别检测
        issues.extend(CriticalDetector(parser).detect_all())

        print(f"  发现 {len(issues)} 个问题")
        return issues

    def review_directory(self, dir_path: Path) -> List[CodeIssue]:
        """审查目录"""
        print(f"扫描目录: {dir_path}")

        # 查找所有 .ets 和 .ts 文件
        files = []
        for ext in ['*.ets', '*.ts']:
            files.extend(dir_path.rglob(ext))

        # 排除特定目录
        exclude_dirs = {'node_modules', 'build', 'dist', '.git'}
        files = [f for f in files if not any(ex in f.parts for ex in exclude_dirs)]

        # 排除 .d.ts 类型声明文件（不是运行代码，含高级类型语法）
        files = [f for f in files if not f.name.endswith('.d.ts')]

        # 排除构建配置文件（hvigorfile.ts 是 Hvigor 构建工具的配置文件）
        files = [f for f in files if f.name != 'hvigorfile.ts']

        print(f"找到 {len(files)} 个文件")

        all_issues = []
        for file_path in files:
            all_issues.extend(self.review_file(file_path))

        return all_issues

    def save_results(self, issues: List[CodeIssue], output_path: Path):
        """保存结果为 JSON"""
        data = {
            "total_issues": len(issues),
            "by_severity": {
                "Critical": len([i for i in issues if i.severity == "Critical"]),
            },
            "issues": [asdict(issue) for issue in issues]
        }

        output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"结果已保存到: {output_path}")

    def print_summary(self, issues: List[CodeIssue]):
        """打印摘要报告"""
        critical_count = len([i for i in issues if i.severity == 'Critical'])

        print("\n" + "=" * 60)
        print("审查完成！")
        print("=" * 60)

        # 文件统计
        print(f"\n📁 文件统计:")
        print(f"   已检查: {len(self.checked_files)} 个文件")
        if self.skipped_files:
            print(f"   已跳过: {len(self.skipped_files)} 个文件")
            for path, reason in self.skipped_files:
                print(f"      - {path} ({reason})")

        # 问题统计
        print(f"\n📊 问题统计:")
        print(f"   Critical: {critical_count} 个")

        print(f"\n📝 报告文件: review_report.md")
        print("=" * 60)


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python review_engine.py <文件路径或目录> [文件路径2] [文件路径3] ...")
        print("示例:")
        print("  python review_engine.py src/file.ets")
        print("  python review_engine.py src/")
        print("  python review_engine.py file1.ets file2.ts file3.ets")
        sys.exit(1)

    engine = ReviewEngine()
    all_issues = []

    for arg in sys.argv[1:]:
        target_path = Path(arg)

        if not target_path.exists():
            # 记录跳过的文件
            engine.skipped_files.append((target_path, "文件不存在"))
            print(f"警告: 跳过不存在的路径: {target_path}")
            continue

        if target_path.is_file():
            all_issues.extend(engine.review_file(target_path))
        else:
            all_issues.extend(engine.review_directory(target_path))

    # 保存 JSON 中间结果
    output_path = Path("review_results.json")
    engine.save_results(all_issues, output_path)

    # 生成 Markdown 报告
    report_path = Path("review_report.md")
    ReportGenerator(output_path).generate(report_path)

    # 打印摘要
    engine.print_summary(all_issues)


if __name__ == "__main__":
    main()
