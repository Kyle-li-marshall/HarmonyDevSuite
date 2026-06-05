#!/usr/bin/env python3
"""语言特性检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class LanguageFeaturesDetector:
    """语言特性检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有语言特性检测"""
        self.detect_for_in_loop()
        self.detect_globalthis_usage()
        self.detect_type_import()
        return self.issues

    def detect_for_in_loop(self):
        """检测 for...in 循环 (arkts-no-for-in)

        问题：ArkTS 不支持 for...in 循环

        豁免情况：
        1. .d.ts 声明文件
        2. for...of 循环（合法）
        """
        # 排除声明文件
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        # for...in 模式：for (let/var/const x in obj)
        pattern = r'\bfor\s*\(\s*(let|var|const)\s+(\w+)\s+in\s+'

        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(pattern, line):
                var_keyword = match.group(1)
                var_name = match.group(2)

                self.issues.append(CodeIssue(
                    id=RuleID.FOR_IN_LOOP,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用 for...in 循环",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持 `for...in` 循环。\n"
                               f"遍历对象应使用 `Object.entries()` + `for...of` 方法。",
                    fix_suggestion="使用 Object.entries() 替代：\n"
                                  "  // 推荐方案: Object.entries()\n"
                                  "  for (let entry of Object.entries(obj)) {\n"
                                  "    let key = entry[0];      // 数组索引访问\n"
                                  "    let value = entry[1];    // 数组索引访问\n"
                                  "  }\n"
                                  "  // 或使用 Record 类型：\n"
                                  "  let record: Record<string, ValueType> = obj;\n"
                                  "  for (let entry of Object.entries(record)) {\n"
                                  "    let key = entry[0];\n"
                                  "    let value = entry[1];\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_globalthis_usage(self):
        """检测 globalThis 使用 (arkts-no-globalthis)

        问题：ArkTS 不支持 globalThis

        原因：
        - 无法为 globalThis 添加静态类型
        - 只能通过查找方式访问属性，导致性能开销
        - 无法保证操作的安全性和高性能

        豁免情况：
        1. .d.ts 声明文件
        2. 注释内容
        3. 字符串字面量

        严重级别：WARNING（警告）
        """
        # 排除声明文件
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        pattern = r'\bglobalThis\b'

        for i, line in enumerate(self.parser.code_lines):
            # code_lines 已剥除字符串和注释，直接检测
            for match in re.finditer(pattern, line):
                # 获取 globalThis 后面的访问
                after = line[match.end():].lstrip()
                property_name = ''

                if after.startswith('.'):
                    prop_match = re.match(r'\.(\w+)', after)
                    if prop_match:
                        property_name = prop_match.group(1)
                elif after.startswith('['):
                    prop_match = re.match(r"\['([^']+)'\]", after)
                    if prop_match:
                        property_name = prop_match.group(1)

                self.issues.append(CodeIssue(
                    id=f"W-{len(self.issues) + 1:03d}",
                    severity=Severity.WARNING.value,
                    category="禁用特性",
                    title="禁止使用 globalThis",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `globalThis`。\n"
                               "无法为 globalThis 添加静态类型，只能通过查找方式访问其属性，"
                               "导致额外性能开销，且无法保证操作的安全性和高性能。",
                    fix_suggestion="使用以下替代方案：\n"
                                  "1. 使用 import/export 实现数据在不同模块的传递\n"
                                  "2. 使用单例模式管理全局状态：\n"
                                  "   class GlobalContext {\n"
                                  "     private static instance: GlobalContext;\n"
                                  "     private _objects = new Map<string, Object>();\n"
                                  "     public static getContext(): GlobalContext { ... }\n"
                                  "     getObject(key: string): Object | undefined { ... }\n"
                                  "     setObject(key: string, value: Object): void { ... }\n"
                                  "   }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_type_import(self):
        """检测 type import 语法 (arkts-no-special-imports)

        问题：ArkTS 不支持 import type 语法

        检测模式：
        1. import type { X } from 'module'
        2. import type X from 'module' （默认导入）
        3. import type * as X from 'module' （命名空间导入）
        4. import { type X } from 'module' （内联类型导入）

        豁免情况：
        1. .d.ts 声明文件
        """
        # 排除声明文件
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        for i, line in enumerate(self.parser.code_lines):
            stripped = line.strip()

            # 只处理 import 语句
            if not stripped.startswith('import '):
                continue

            # 1. import type { ... } 模式
            import_type_pattern = r'\bimport\s+type\s+\{'
            for match in re.finditer(import_type_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.IMPORT_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用 import type 语法",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `import type` 语法。\n"
                               "TypeScript 中用于仅导入类型的语法，ArkTS 要求使用普通 import。",
                    fix_suggestion="移除 type 关键字，使用普通 import：\n"
                                  "  // 错误：import type { A, B } from 'module'\n"
                                  "  // 正确：import { A, B } from 'module'",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 2. import type X（默认导入）模式
            import_type_default_pattern = r'\bimport\s+type\s+(\w+)\s+from'
            for match in re.finditer(import_type_default_pattern, line):
                # 避免重复报错（如果上面已经报了）
                if 'import type {' in line:
                    continue
                self.issues.append(CodeIssue(
                    id=RuleID.IMPORT_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用 import type 语法",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `import type` 语法。",
                    fix_suggestion="移除 type 关键字，使用普通 import。",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 3. import type * as X（命名空间导入）模式
            import_type_star_pattern = r'\bimport\s+type\s+\*\s+as\s+(\w+)\s+from'
            for match in re.finditer(import_type_star_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.IMPORT_TYPE_NAMESPACE,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用 import type * 命名空间导入语法",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `import type * as X` 命名空间类型导入语法。",
                    fix_suggestion="移除 type 关键字，使用普通 import：\n"
                                  "  // 错误：import type * as Utils from 'module'\n"
                                  "  // 正确：import * as Utils from 'module'",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 4. import { type X } 模式（内联类型导入）
            inline_type_pattern = r'\bimport\s*\{[^}]*(?<!\w)type\s+\w+'
            for match in re.finditer(inline_type_pattern, line):
                # 排除 "import type {" 开头的行（上面已处理）
                if stripped.startswith('import type {'):
                    continue
                self.issues.append(CodeIssue(
                    id=RuleID.INLINE_TYPE_IMPORT,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用内联类型导入语法",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `import { type X }` 内联类型导入语法。",
                    fix_suggestion="移除 type 关键字，使用普通 import：\n"
                                  "  // 错误：import { type A, B } from 'module'\n"
                                  "  // 正确：import { A, B } from 'module'",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))
