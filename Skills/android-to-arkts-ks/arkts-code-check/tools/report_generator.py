#!/usr/bin/env python3
"""
ArkTS Code Review - Markdown 报告生成器

功能：
1. 读取 review_engine.py 输出的 JSON 结果
2. 格式化为结构化 Markdown 报告
3. 添加带行号的代码片段
4. 插入参考文档链接
5. 生成摘要统计和优先级建议
"""

import json
import re
import sys
from pathlib import Path
from collections import Counter
from datetime import datetime
from typing import List, Dict


class ReportGenerator:
    """报告生成器"""

    def __init__(self, results_path: Path):
        self.results_path = results_path
        self.data = json.loads(results_path.read_text(encoding='utf-8'))
        self.issues = self.data['issues']
        self.by_severity = self.data['by_severity']

    def generate(self, output_path: Path):
        """生成完整报告"""
        report = self._build_header()
        report += self._build_top20_rules()
        report += self._build_summary()
        report += self._build_critical_issues()
        report += self._build_priority_recommendations()

        output_path.write_text(report, encoding='utf-8')
        print(f"✓ 报告已生成: {output_path}")

    def _build_header(self) -> str:
        """构建报告头部"""
        content = "# ArkTS Code Review Report\n\n"
        content += f"**审查时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        content += f"**技能版本**: arkts-code-check v1.5.0\n\n"
        content += "---\n\n"
        return content

    def _build_top20_rules(self) -> str:
        """构建 TOP20 命中规则统计"""
        if not self.issues:
            return ""

        # 统计每个规则的命中次数
        rule_counter = Counter()
        rule_titles = {}

        for issue in self.issues:
            rule_id = issue['id']
            rule_counter[rule_id] += 1
            # 记录规则标题（只记录第一次出现的标题）
            if rule_id not in rule_titles:
                rule_titles[rule_id] = issue['title']

        content = "## 📈 TOP20 命中规则\n\n"
        content += "| 排名 | 规则ID | 规则名称 | 命中次数 |\n"
        content += "|-----|--------|---------|----------|\n"

        for rank, (rule_id, count) in enumerate(rule_counter.most_common(20), 1):
            title = rule_titles.get(rule_id, 'N/A')
            content += f"| {rank} | `{rule_id}` | {title} | {count} |\n"

        content += "\n---\n\n"
        return content

    def _build_summary(self) -> str:
        """构建摘要"""
        content = "## 📊 审查摘要\n\n"
        content += "| 严重级别 | 数量 | 状态 |\n"
        content += "|---------|------|------|\n"

        critical_count = self.by_severity.get('Critical', 0)

        content += f"| 🔴 Critical | {critical_count} | {'❌ 必须修复' if critical_count > 0 else '✅ 通过'} |\n\n"

        # 总体评估
        if critical_count > 0:
            status = "❌ 存在编译阻断问题"
        else:
            status = "✅ 代码质量良好"

        content += f"**总体评估**: {status}\n\n"
        content += "---\n\n"
        return content

    def _build_critical_issues(self) -> str:
        """构建 Critical 问题列表"""
        critical_issues = [i for i in self.issues if i['severity'] == 'Critical']
        if not critical_issues:
            return ""

        content = "## 🔴 Critical Issues\n\n"
        content += "**这些问题会导致编译失败，必须立即修复！**\n\n"

        for issue in critical_issues:
            content += self._format_issue(issue)

        return content

    def _format_issue(self, issue: Dict) -> str:
        """格式化单个问题"""
        # 将 @Decorator 包裹在反引号中，防止 @ 被 AI 工具误解析为文件引用
        def escape_at(text: str) -> str:
            return re.sub(r'@(\w+)', r'`@\1`', text)

        content = f"### [{issue['id']}] {escape_at(issue['title'])}\n\n"
        content += f"**位置**: `{issue['file_path']}:{issue['line_number'] + 1}:{issue['column_number']}`\n\n"
        content += f"**分类**: {issue['category']}\n\n"

        # 问题代码
        content += "**问题代码**:\n\n"
        content += "```typescript\n"
        content += issue['code_snippet']
        content += "\n```\n\n"

        # 问题说明
        content += f"**问题说明**: {escape_at(issue['description'])}\n\n"

        # 修复建议
        content += f"**修复建议**: {escape_at(issue['fix_suggestion'])}\n\n"

        # 参考文档
        content += f"**参考文档**: [`{issue['reference_doc']}`](../../../{issue['reference_doc']})\n\n"
        content += "---\n\n"

        return content

    def _build_priority_recommendations(self) -> str:
        """构建优先级建议"""
        content = "## ✅ 修复优先级建议\n\n"

        critical_issues = [i for i in self.issues if i['severity'] == 'Critical']

        if critical_issues:
            content += "### 1. **立即修复**（阻止编译）\n\n"
            for issue in critical_issues[:5]:  # 只显示前 5 个
                content += f"- [{issue['id']}] {issue['title']} (`{Path(issue['file_path']).name}:{issue['line_number'] + 1}`)\n"
            if len(critical_issues) > 5:
                content += f"- ... 还有 {len(critical_issues) - 5} 个 Critical 问题\n"
            content += "\n"

        content += "---\n\n"
        content += "**报告生成器版本**: report_generator.py v1.5.0\n"

        return content


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python report_generator.py <review_results.json>")
        sys.exit(1)

    results_path = Path(sys.argv[1])

    if not results_path.exists():
        print(f"错误: 文件不存在: {results_path}")
        sys.exit(1)

    generator = ReportGenerator(results_path)

    # 生成报告
    output_path = results_path.parent / "review_report.md"
    generator.generate(output_path)

    print("\n" + "=" * 60)
    print("报告生成完成！")
    print(f"输出文件: {output_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
