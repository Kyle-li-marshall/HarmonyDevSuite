#!/usr/bin/env python3
"""
ArkTS Code Review - 文档索引生成器

功能：
1. 扫描 arkts_code_check_references/ 目录的 Markdown 文件
2. 生成以下索引到 arkts_code_check_indexes/：
   - language-rules-index.md：ArkTS 语法规则速查
   - compilation-errors-guide.md：编译错误诊断手册
"""

import re
from pathlib import Path
from typing import List, Dict
from collections import defaultdict

# 技能根目录（tools/ 的上级目录）
SKILL_ROOT = Path(__file__).parent.parent
REF_SOURCE = SKILL_ROOT / "arkts_code_check_references"
INDEX_OUTPUT = SKILL_ROOT / "arkts_code_check_indexes"


class DocumentScanner:
    """文档扫描器"""

    def __init__(self, source_dir: Path):
        self.source_dir = source_dir
        self.all_files: List[Path] = []
        self.scan_files()

    def scan_files(self):
        """扫描所有 Markdown 文件"""
        self.all_files = list(self.source_dir.rglob("*.md"))
        print(f"✓ 扫描到 {len(self.all_files)} 个 Markdown 文件")

    def get_files_by_category(self, category: str) -> List[Path]:
        """按类别获取文件"""
        return [f for f in self.all_files if category in str(f.parent)]

    def read_file(self, file_path: Path) -> str:
        """读取文件内容"""
        try:
            return file_path.read_text(encoding='utf-8')
        except Exception as e:
            print(f"⚠ 读取文件失败 {file_path}: {e}")
            return ""


class LanguageRulesIndexer:
    """语言规则索引器"""

    def __init__(self, scanner: DocumentScanner):
        self.scanner = scanner
        self.forbidden_features: Dict[str, List[str]] = defaultdict(list)
        self.type_rules: Dict[str, List[str]] = defaultdict(list)
        self.import_export_rules: List[str] = []

    def generate(self) -> str:
        """生成语言规则索引"""
        print("生成语言规则索引...")

        # 扫描 learning-arkts 目录（含 ArkTS语言介绍 和 ArkTS编程规范）
        lang_files = self.scanner.get_files_by_category("learning-arkts")

        for file in lang_files:
            self._extract_rules(file)

        return self._format_index()

    def _extract_rules(self, file_path: Path):
        """提取规则"""
        content = self.scanner.read_file(file_path)
        rel_path = file_path.relative_to(self.scanner.source_dir)

        # 提取禁用特性
        if "禁止" in content or "不支持" in content or "不允许" in content:
            lines = content.split('\n')
            for i, line in enumerate(lines):
                if any(keyword in line for keyword in ["禁止", "不支持", "不允许", "禁用"]):
                    # 查找相关代码块或说明
                    context = self._get_context(lines, i, 3)
                    if "any" in line.lower():
                        self.forbidden_features["any 类型"].append(f"{rel_path}: {context}")
                    elif "var" in line.lower():
                        self.forbidden_features["var 声明"].append(f"{rel_path}: {context}")
                    elif "动态" in line or "dynamic" in line.lower():
                        self.forbidden_features["动态属性访问"].append(f"{rel_path}: {context}")
                    elif any(keyword in line.lower() for keyword in ["eval", "with", "proxy", "reflect"]):
                        self.forbidden_features["禁止的全局对象"].append(f"{rel_path}: {context}")

        # 提取类型规则
        if "类型" in content:
            if "注解" in content or "声明" in content:
                self.type_rules["类型注解"].append(str(rel_path))
            if "泛型" in content:
                self.type_rules["泛型使用"].append(str(rel_path))
            if "断言" in content:
                self.type_rules["类型断言"].append(str(rel_path))

        # 提取导入导出规则
        if "导入" in content or "导出" in content or "import" in content.lower() or "export" in content.lower():
            self.import_export_rules.append(str(rel_path))

    def _get_context(self, lines: List[str], index: int, window: int = 3) -> str:
        """获取上下文"""
        start = max(0, index - window)
        end = min(len(lines), index + window + 1)
        context_lines = lines[start:end]
        # 清理和截断
        context = " ".join([l.strip() for l in context_lines if l.strip()])
        return context[:200] + "..." if len(context) > 200 else context

    def _format_index(self) -> str:
        """格式化索引"""
        content = "# ArkTS 语法规则速查表\n\n"
        content += "本索引用于快速定位 ArkTS 语言规范和禁用特性相关文档。\n\n"
        content += "**用途**: 检测编译阻断问题（Critical 级别）\n\n"
        content += "---\n\n"

        # 禁用特性清单
        content += "## 禁用特性清单\n\n"
        for feature, refs in sorted(self.forbidden_features.items()):
            content += f"### {feature}\n\n"
            unique_refs = list(set(refs))[:5]  # 限制前5个
            for ref in unique_refs:
                content += f"- {ref}\n"
            content += "\n"

        # 类型系统规则
        content += "## 类型系统规则\n\n"
        for rule, refs in sorted(self.type_rules.items()):
            content += f"### {rule}\n\n"
            unique_refs = list(set(refs))[:5]
            for ref in unique_refs:
                content += f"- `{ref}`\n"
            content += "\n"

        # 导入导出规则
        if self.import_export_rules:
            content += "## 导入导出规则\n\n"
            unique_refs = list(set(self.import_export_rules))[:10]
            for ref in unique_refs:
                content += f"- `{ref}`\n"
            content += "\n"

        # 决策树
        content += "## 检测决策树\n\n"
        content += "```\n"
        content += "代码审查流程：\n"
        content += "├─ 检测 any 类型？\n"
        content += "│  └─ YES → Critical: 禁止使用 any\n"
        content += "├─ 检测 var 声明？\n"
        content += "│  └─ YES → Critical: 使用 let/const\n"
        content += "├─ 检测动态属性访问 obj[key]？\n"
        content += "│  ├─ key 是字面量/常量 → OK\n"
        content += "│  └─ key 是变量 → Critical: 禁止动态访问\n"
        content += "├─ 检测缺失类型注解？\n"
        content += "│  └─ YES → Critical: 添加类型注解\n"
        content += "└─ 检测禁用全局对象（eval/with/Proxy）？\n"
        content += "   └─ YES → Critical: 移除禁用特性\n"
        content += "```\n"

        return content


class CompilationErrorsGuide:
    """编译错误指南生成器"""

    def __init__(self, scanner: DocumentScanner):
        self.scanner = scanner
        self.error_patterns: Dict[str, Dict] = {}

    def generate(self) -> str:
        """生成编译错误指南"""
        print("生成编译错误诊断手册...")

        all_files = self.scanner.all_files

        for file in all_files:
            self._extract_error_patterns(file)

        return self._format_guide()

    def _extract_error_patterns(self, file_path: Path):
        """提取错误模式"""
        content = self.scanner.read_file(file_path)
        rel_path = file_path.relative_to(self.scanner.source_dir)

        # 查找错误描述模式
        error_keywords = ["错误", "报错", "编译失败", "error", "ERROR"]

        if any(keyword in content for keyword in error_keywords):
            # 提取错误代码模式
            code_blocks = re.findall(r'```(?:typescript|ets|ts)?\n(.*?)```', content, re.DOTALL)

            if code_blocks:
                for block in code_blocks:
                    # 检测常见错误模式
                    if "any" in block:
                        self.error_patterns["使用 any 类型"] = {
                            "cause": "ArkTS 禁止 any 类型以保证类型安全",
                            "fix": "使用具体类型或接口",
                            "ref": str(rel_path)
                        }
                    if "var " in block:
                        self.error_patterns["使用 var 声明"] = {
                            "cause": "ArkTS 仅支持 let 和 const",
                            "fix": "将 var 替换为 let 或 const",
                            "ref": str(rel_path)
                        }

    def _format_guide(self) -> str:
        """格式化指南"""
        content = "# ArkTS 编译错误诊断手册\n\n"
        content += "**用途**: 快速诊断编译失败原因并提供修复方案\n\n"
        content += "---\n\n"

        content += "## 常见编译错误映射表\n\n"
        content += "| 错误模式 | 根本原因 | 修复方案 | 参考文档 |\n"
        content += "|---------|---------|---------|----------|\n"

        for pattern, details in sorted(self.error_patterns.items()):
            content += f"| {pattern} | {details['cause']} | {details['fix']} | `{details['ref']}` |\n"

        content += "\n## 通用诊断流程\n\n"
        content += "1. **识别错误类型**: 类型错误、语法错误、导入错误\n"
        content += "2. **定位问题代码**: 查看错误信息中的文件路径和行号\n"
        content += "3. **查找根本原因**: 使用本手册映射表查找对应规则\n"
        content += "4. **应用修复方案**: 按照建议修改代码\n"
        content += "5. **验证修复**: 重新编译确认问题解决\n"

        return content


def main():
    """主函数"""
    print("=" * 60)
    print("ArkTS Code Review - 文档索引生成器")
    print("=" * 60)
    print()

    # 确保输出目录存在
    INDEX_OUTPUT.mkdir(parents=True, exist_ok=True)

    # 初始化扫描器
    scanner = DocumentScanner(REF_SOURCE)

    # 生成索引文件（仅 Critical 相关）
    indexes = [
        ("language-rules-index.md", LanguageRulesIndexer(scanner)),
        ("compilation-errors-guide.md", CompilationErrorsGuide(scanner)),
    ]

    for filename, indexer in indexes:
        output_path = INDEX_OUTPUT / filename
        content = indexer.generate()
        output_path.write_text(content, encoding='utf-8')
        print(f"✓ 生成: {output_path}")

    print()
    print("=" * 60)
    print("✓ 所有索引文件生成完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
