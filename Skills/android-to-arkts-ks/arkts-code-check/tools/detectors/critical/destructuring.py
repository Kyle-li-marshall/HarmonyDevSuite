#!/usr/bin/env python3
"""解构赋值检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class DestructuringDetector:
    """解构赋值检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有解构赋值检测"""
        self.detect_destructuring_assignment()
        return self.issues

    def detect_destructuring_assignment(self):
        """检测解构赋值 (arkts-no-destruct-assignment)

        问题：ArkTS 不支持解构赋值

        豁免情况：
        1. import 语句
        2. export 语句
        3. .ts 文件（TypeScript 文件允许解构）
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        for i, line in enumerate(self.parser.code_lines):
            stripped = line.strip()

            # 豁免 import/export 语句
            if stripped.startswith('import ') or stripped.startswith('export '):
                continue

            # 1. 数组解构：let/const/var [...] =
            array_pattern = r'\b(const|let|var)\s*\[([^\]]+)\]\s*='
            for match in re.finditer(array_pattern, line):
                vars_str = match.group(2)
                # 统计变量数量
                var_count = len([v.strip() for v in vars_str.split(',') if v.strip() and v.strip() != '...'])

                # 提取变量名用于修复建议
                var_names = [v.strip().split('=')[0].strip() for v in vars_str.split(',') if v.strip() and not v.strip().startswith('...')]

                self.issues.append(CodeIssue(
                    id=RuleID.ARRAY_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用数组解构赋值",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持数组解构赋值 `[{vars_str}]`。\n"
                               f"解构赋值破坏静态类型推断。",
                    fix_suggestion="逐个声明变量：\n"
                                  f"  let arr = [...];\n"
                                  f"  let first = arr[0];  // 数组索引访问\n"
                                  f"  let second = arr[1];",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 2. 对象解构：let/const {...} =
            # 排除类型定义（type X = { ... }）和对象字面量赋值
            obj_pattern = r'\b(const|let|var)\s*\{([^}]+)\}\s*=(?!=)'
            for match in re.finditer(obj_pattern, line):
                # 检查是否是类型定义上下文
                before = line[:match.start()].rstrip()
                if before.endswith(':') or 'type ' in before:
                    continue

                props_str = match.group(2)

                self.issues.append(CodeIssue(
                    id=RuleID.OBJECT_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用对象解构赋值",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持对象解构赋值 `{{{props_str}}}`。\n"
                               f"解构赋值破坏静态类型推断。",
                    fix_suggestion="使用属性访问替代：\n"
                                  f"  let obj = {{ ... }};\n"
                                  f"  let a = obj.a;\n"
                                  f"  let b = obj.b;",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 3. for...of 中的解构：for (let [...] of ...)
            for_of_destruct_pattern = r'\bfor\s*\(\s*(let|const|var)\s*\[([^\]]+)\]\s+of\b'
            for match in re.finditer(for_of_destruct_pattern, line):
                vars_str = match.group(2)

                self.issues.append(CodeIssue(
                    id=RuleID.FOR_OF_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止在 for...of 中使用解构赋值",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持在 for...of 中使用解构赋值 `[{vars_str}]`。",
                    fix_suggestion="使用数组变量后逐个访问元素（Map 迭代返回 [key, value] 数组）：\n"
                                  "  for (let entry of map) {\n"
                                  "    let key = entry[0];\n"
                                  "    let value = entry[1];\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 4. 函数参数解构：function foo({ a, b }) 或 ({ a, b }): Type
            # 改进：支持类型注解的情况，使用非贪婪匹配
            # 匹配 function foo({ a, b }) 或 function foo({ a, b }: Type)
            # 注意：类型注解中可能包含嵌套的 {}，需要特殊处理
            param_destruct_pattern = r'function\s+(\w+)\s*\(\s*\{([^{}]+)\}'
            for match in re.finditer(param_destruct_pattern, line):
                func_name = match.group(1)
                props_str = match.group(2)

                self.issues.append(CodeIssue(
                    id=RuleID.FUNC_PARAM_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止函数参数解构",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"函数 `{func_name}` 使用了参数解构 `{{{props_str}}}`。\n"
                               f"ArkTS 不支持函数参数解构。",
                    fix_suggestion="使用接口定义参数类型：\n"
                                  "  interface Params {\n"
                                  "    a: string;\n"
                                  "    b: number;\n"
                                  "  }\n"
                                  "  function foo(params: Params) {\n"
                                  "    let a = params.a;\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 4.5 普通函数数组参数解构：function foo([x, y])
            func_arr_destruct_pattern = r'function\s+(\w+)\s*\(\s*\[([^\]]+)\]'
            for match in re.finditer(func_arr_destruct_pattern, line):
                func_name = match.group(1)
                vars_str = match.group(2)

                self.issues.append(CodeIssue(
                    id=RuleID.FUNC_ARRAY_PARAM_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止函数数组参数解构",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"函数 `{func_name}` 使用了数组参数解构 `[{vars_str}]`。\n"
                               f"ArkTS 不支持函数参数解构。",
                    fix_suggestion="使用数组类型参数：\n"
                                  "  function foo(arr: Type[]) {\n"
                                  "    let first = arr[0];\n"
                                  "    let second = arr[1];\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 5. 箭头函数参数解构：({ a, b }) => 或 ([a, b]) =>
            # 对象参数解构 - 改进：支持类型注解，使用非贪婪匹配
            arrow_obj_destruct = r'\(\s*\{([^{}]+)\}(?:\s*:[^)]+)?\s*\)\s*=>'
            for match in re.finditer(arrow_obj_destruct, line):
                props_str = match.group(1)

                self.issues.append(CodeIssue(
                    id=RuleID.ARROW_PARAM_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止箭头函数参数解构",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"箭头函数使用了对象参数解构 `{{{props_str}}}`。\n"
                               f"ArkTS 不支持函数参数解构。",
                    fix_suggestion="使用接口定义参数类型：\n"
                                  "  interface Params {\n"
                                  "    a: string;\n"
                                  "    b: number;\n"
                                  "  }\n"
                                  "  let fn = (params: Params) => {\n"
                                  "    let a = params.a;\n"
                                  "  };",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 数组参数解构 - 改进：支持类型注解
            arrow_arr_destruct = r'\(\s*\[([^\]]+)\](?:\s*:[^)]+)?\s*\)\s*=>'
            for match in re.finditer(arrow_arr_destruct, line):
                vars_str = match.group(1)

                self.issues.append(CodeIssue(
                    id=RuleID.ARROW_ARRAY_PARAM_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止箭头函数数组参数解构",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"箭头函数使用了数组参数解构 `[{vars_str}]`。\n"
                               f"ArkTS 不支持函数参数解构。",
                    fix_suggestion="使用数组类型参数：\n"
                                  "  let fn = (arr: Type[]) => {\n"
                                  "    let first = arr[0];\n"
                                  "    let second = arr[1];\n"
                                  "  };",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 6. 嵌套对象解构：let { outer: { inner } } = obj
            nested_obj_pattern = r'\b(const|let|var)\s*\{[^}]*\{[^}]*\}'
            for match in re.finditer(nested_obj_pattern, line):
                # 检查是否是类型定义上下文
                before = line[:match.start()].rstrip()
                if before.endswith(':') or 'type ' in before:
                    continue

                self.issues.append(CodeIssue(
                    id=RuleID.NESTED_DESTRUCTURING,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用嵌套对象解构赋值",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持嵌套对象解构赋值。\n"
                               "解构赋值破坏静态类型推断。",
                    fix_suggestion="使用属性访问替代，逐层获取属性。",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))
