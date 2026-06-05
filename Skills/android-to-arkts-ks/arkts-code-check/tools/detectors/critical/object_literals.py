#!/usr/bin/env python3
"""对象字面量类型检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class ObjectLiteralsDetector:
    """对象字面量类型检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有对象字面量类型检测"""
        self.detect_obj_literals_as_types()
        self.detect_noninferrable_arr_literals()
        self.detect_untyped_obj_literals()
        return self.issues

    def detect_obj_literals_as_types(self):
        """检测对象字面量作为类型 (arkts-no-obj-literals-as-types)

        问题：ArkTS 不支持使用对象字面量作为类型注解

        检测模式：
        1. let o: { x: number } = ...  （内联对象字面量类型注解）
        2. Set<{ x: number }>           （泛型参数使用对象字面量）
        3. function fn(param: { ... })  （参数类型为对象字面量）

        注意：type X = { ... } 是合法的类型别名定义，不应报告！

        文档参考：ArkTS不支持使用对象字面量声明类型
        - 错误：let o: {x: number, y: number} = { x: 2, y: 3 }
        - 正确：class O { x: number = 0; y: number = 0 }  let o: O = {x: 2, y: 3}
        """
        if str(self.parser.file_path).endswith('.ts'):
            return

        for i, line in enumerate(self.parser.code_lines):
            # 模式1：变量类型注解是内联对象字面量
            # 只检测明确的变量声明：let/const/var x: { ... }
            if '=>' not in line:
                # 匹配变量声明模式：let/const/var variableName: { ... }
                var_decl_pattern = r'\b(let|const|var)\s+(\w+)\s*:\s*\{[^}]*:\s*\w+[^}]*\}'
                for match in re.finditer(var_decl_pattern, line):
                    var_name = match.group(2)
                    # 排除 type X = { ... } 形式（已经在正则中排除了）
                    self.issues.append(CodeIssue(
                        id=RuleID.INLINE_OBJ_TYPE,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="禁止使用内联对象字面量作为类型注解",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"变量 `{var_name}` 的类型注解使用内联对象字面量，应使用 interface 定义。\n"
                                  "注意：`type X = { ... }` 是合法的类型别名定义。",
                        fix_suggestion="使用 interface 或 class 定义类型：\n"
                                      "  // 错误：let obj: { name: string } = { ... }\n"
                                      "  // 正确：interface MyType { name: string }\n"
                                      "  //       let obj: MyType = { ... }",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

            # 模式2：泛型参数中使用对象字面量类型
            # 如 Set<{ x: number }>、Array<{ name: string }>
            generic_obj_type = r'<\s*\{[^}]*:\s*\w+[^}]*\}\s*>'
            for match in re.finditer(generic_obj_type, line):
                # 排除函数调用中的类型断言
                after_match = line[match.end():].lstrip()
                if after_match.startswith('(') or after_match.startswith('['):
                    continue  # 可能是类型断言或数组索引，跳过

                self.issues.append(CodeIssue(
                    id=RuleID.GENERIC_OBJ_LITERAL,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止在泛型参数中使用对象字面量类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="泛型参数不应使用对象字面量类型，应使用 interface 定义。",
                    fix_suggestion="使用 interface 定义类型：\n"
                                  "  // 错误：type S = Set<{ x: number }>\n"
                                  "  // 正确：interface Point { x: number }\n"
                                  "  //       type S = Set<Point>",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 模式3：函数参数类型为内联对象字面量
            # function fn(param: { x: number })
            func_param_obj_type = r'\((\w+)\s*:\s*\{[^}]*:\s*\w+[^}]*\}\s*[,\)]'
            for match in re.finditer(func_param_obj_type, line):
                param_name = match.group(1)
                # 排解构参数模式 function fn({ a, b }: { a: string, b: number })
                # 这种情况下 { a, b } 是解构，{ a: string, b: number } 是类型
                if re.search(r'\(\s*\{[^}]+\}', line):
                    continue  # 可能是解构参数，跳过

                # 检查是否是函数定义（而非函数调用）
                # 函数定义特征：前面有 function 或 => 或行首有修饰符
                before_match = line[:match.start()]
                is_func_def = (
                    'function ' in before_match or
                    '=>' in before_match or
                    re.search(r'^\s*(?:public|private|protected|static|async)?\s*\w+\s*\(', line)
                )
                if not is_func_def:
                    continue  # 不是函数定义，跳过

                self.issues.append(CodeIssue(
                    id=RuleID.OBJ_LITERAL_PARAM_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用内联对象字面量作为函数参数类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"参数 `{param_name}` 使用内联对象字面量类型，应使用 interface 定义。",
                    fix_suggestion="使用 interface 定义参数类型：\n"
                                  "  // 错误：function fn(param: { x: number })\n"
                                  "  // 正确：interface Param { x: number }\n"
                                  "  //       function fn(param: Param)",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_noninferrable_arr_literals(self):
        """检测无法推断类型的数组字面量 (arkts-no-noninferrable-arr-literals)

        问题：数组字面量缺少类型注解且元素是对象字面量时，必须显式声明类型

        检测模式：
        1. let arr = [{ ... }] 无类型注解
        2. let arr = [{ ... }, { ... }] 多个对象字面量元素

        文档参考（第1490-1524行）：
        - ArkTS 将数组字面量的类型推断为所有元素的联合类型
        - 如果元素类型无法推导，则编译时错误

        注意：如果元素有类型断言（as Type），则可以推断类型
        """
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        for i, line in enumerate(self.parser.code_lines):
            # 检测 let/const 声明数组，且没有类型注解
            decl_pattern = r'\b(let|const)\s+(\w+)\s*=\s*\['
            match = re.search(decl_pattern, line)

            if match:
                var_name = match.group(2)
                # 检查是否有类型注解
                decl_part = line[:match.end()]
                colon_pos = decl_part.rfind(':')
                var_pos = decl_part.rfind(var_name)
                if colon_pos != -1 and colon_pos > var_pos:
                    continue  # 有类型注解，跳过

                # 收集数组内容（可能跨多行）
                bracket_start = match.end() - 1  # [ 的位置
                array_content = []
                bracket_count = 1
                found_closing = False

                # 从当前行的 [ 之后开始
                rest_of_line = line[match.end():]
                for ch in rest_of_line:
                    if ch == '[':
                        bracket_count += 1
                    elif ch == ']':
                        bracket_count -= 1
                        if bracket_count == 0:
                            found_closing = True
                            break
                    array_content.append(ch)

                # 如果当前行没有闭合，继续查找后续行
                if not found_closing:
                    for j in range(i + 1, min(i + 20, len(self.parser.code_lines))):
                        next_line = self.parser.code_lines[j]
                        for ch in next_line:
                            if ch == '[':
                                bracket_count += 1
                            elif ch == ']':
                                bracket_count -= 1
                                if bracket_count == 0:
                                    found_closing = True
                                    break
                            array_content.append(ch)
                        if found_closing:
                            break

                array_str = ''.join(array_content)

                # 检查数组内是否包含对象字面量
                # 对象字面量特征：{ ... } 但排除 as Type 形式的类型断言
                has_obj_literal = False

                # 查找对象字面量 { ... }
                # 使用简化检测：检查是否有 { 后跟属性定义
                obj_pattern = r'\{\s*\w+\s*:'
                if re.search(obj_pattern, array_str):
                    has_obj_literal = True

                # 如果包含对象字面量，检查是否有类型断言
                if has_obj_literal:
                    # 检查是否有 as Type 形式的类型断言
                    # 如果所有对象都有类型断言，则可以推断类型
                    # 简化处理：只要有对象字面量就报告，让用户添加类型
                    self.issues.append(CodeIssue(
                        id=RuleID.ARRAY_LITERAL_NO_TYPE,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="数组字面量缺少类型注解",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"数组变量 `{var_name}` 包含对象字面量元素，必须显式声明类型。\n"
                                  "ArkTS 无法推断对象字面量元素的类型。",
                        fix_suggestion="为数组声明显式类型：\n"
                                      "  // 错误：let arr = [{ name: 'test' }]\n"
                                      "  // 正确方案1：let arr: Item[] = [{ name: 'test' }]\n"
                                      "  // 正确方案2：let arr = [{ name: 'test' } as Item]",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

    def detect_untyped_obj_literals(self):
        """检测无类型的对象字面量 (arkts-no-untyped-obj-literals)

        问题：对象字面量必须显式标注类型

        检测模式：
        1. let obj = { ... } 无类型注解
        2. let o: Object/object = { ... }
        3. return { } 无函数返回类型注解时
        4. export default { ... }

        文档参考（第1397-1444行）：
        - 如果函数有返回类型注解，return { ... } 是允许的（编译器可推断）
        - getPoint({x: 5, y: 10}) 参数类型由函数签名推断，是允许的
        """
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        # 追踪函数上下文：记录有返回类型注解的函数
        functions_with_return_type = set()  # (start_line, end_line) 区间

        # 第一遍：收集有返回类型注解的函数
        for i, line in enumerate(self.parser.code_lines):
            # 检测函数定义是否有返回类型注解
            # function fn(): ReturnType { 或 const fn = (): ReturnType => {
            func_with_return = re.search(
                r'\bfunction\s+\w+\s*\([^)]*\)\s*:\s*\w+',
                line
            )
            arrow_with_return = re.search(
                r'=\s*\([^)]*\)\s*:\s*\w+\s*=>',
                line
            )
            method_with_return = re.search(
                r'^\s*(?:public|private|protected|static|async)?\s*\w+\s*\([^)]*\)\s*:\s*\w+\s*\{',
                line
            )

            if func_with_return or arrow_with_return or method_with_return:
                # 找到函数结束位置（简化：搜索下一个 } 或最多50行）
                for j in range(i, min(i + 100, len(self.parser.code_lines))):
                    if j > i and '}' in self.parser.code_lines[j]:
                        functions_with_return_type.add((i, j))
                        break

        def is_in_function_with_return_type(line_num: int) -> bool:
            """检查某行是否在有返回类型注解的函数内"""
            for start, end in functions_with_return_type:
                if start <= line_num <= end:
                    return True
            return False

        for i, line in enumerate(self.parser.code_lines):
            # 模式1：变量声明无类型
            var_decl_pattern = r'\b(let|const)\s+(\w+)\s*=\s*\{'
            match = re.search(var_decl_pattern, line)
            if match:
                var_name = match.group(2)
                # 检查冒号位置，确认无类型注解
                decl_part = line[:match.end()]
                colon_pos = decl_part.rfind(':')
                eq_pos = decl_part.rfind('=')
                if colon_pos == -1 or colon_pos < decl_part.rfind(var_name):
                    # 检查是否有类型断言 (as Type)
                    # 类型断言可能在当前行或后续行，需要追踪括号平衡找到对象结束位置
                    has_type_assertion = False
                    brace_depth = 1  # 已经进入了 {，所以初始值为 1
                    bracket_depth = 0  # 追踪方括号
                    found_closing = False
                    closing_line = -1

                    for j in range(i, min(i + 50, len(self.parser.code_lines))):
                        check_line = self.parser.code_lines[j]
                        # 从匹配位置之后开始（match.end() 在 { 之后）
                        line_start = match.end() if j == i else 0

                        for k in range(line_start, len(check_line)):
                            ch = check_line[k]
                            if ch == '{':
                                brace_depth += 1
                            elif ch == '}':
                                brace_depth -= 1
                                if brace_depth == 0 and bracket_depth == 0:
                                    # 找到对象结束的 }
                                    found_closing = True
                                    closing_line = j
                                    # 检查当前行后面是否有 as Type
                                    rest_of_line = check_line[k + 1:].strip()
                                    if rest_of_line.startswith('as '):
                                        has_type_assertion = True
                                    break
                            elif ch == '[':
                                bracket_depth += 1
                            elif ch == ']':
                                bracket_depth -= 1
                        if found_closing:
                            break

                    # 如果找到对象结束但没有在同一行找到类型断言，
                    # 检查后续几行是否有类型断言
                    if found_closing and not has_type_assertion:
                        for j in range(closing_line + 1, min(closing_line + 3, len(self.parser.code_lines))):
                            check_line = self.parser.code_lines[j].strip()
                            if check_line.startswith('as '):
                                has_type_assertion = True
                                break
                            # 如果遇到其他语句，停止检查
                            if check_line and not check_line.startswith('}'):
                                break

                    if not has_type_assertion:
                        self.issues.append(CodeIssue(
                            id=RuleID.OBJ_LITERAL_NO_TYPE,
                            severity=Severity.CRITICAL.value,
                            category="类型系统违规",
                            title="对象字面量缺少类型注解",
                            file_path=str(self.parser.file_path),
                            line_number=i,
                            column_number=match.start(),
                            code_snippet=self.parser.get_snippet(i),
                            description=f"变量 `{var_name}` 是对象字面量，必须显式标注类型。",
                            fix_suggestion="为对象字面量添加类型注解：\n"
                                          "  // 错误：let obj = { name: 'test' }\n"
                                          "  // 正确：interface Config { name: string }\n"
                                          "  //       let obj: Config = { name: 'test' }",
                            reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                        ))

            # 模式2：赋值给 Object/object 类型
            object_type_pattern = r':\s*(Object|object)\s*=\s*\{'
            for match in re.finditer(object_type_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.OBJ_TYPE_ANNOTATION,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 Object/object 类型标注对象字面量",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="Object 和 object 类型不具体，应使用 interface 定义具体类型。",
                    fix_suggestion="使用具体的 interface 类型：\n"
                                  "  // 错误：let obj: Object = { ... }\n"
                                  "  // 正确：interface Config { ... }\n"
                                  "  //       let obj: Config = { ... }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 模式3：return 返回对象字面量
            # 改进：检查函数是否有返回类型注解
            # 如果函数有返回类型注解，编译器可以推断类型，允许
            return_obj_pattern = r'\breturn\s+\{'
            for match in re.finditer(return_obj_pattern, line):
                # 检查是否在有返回类型注解的函数内
                if is_in_function_with_return_type(i):
                    continue  # 函数有返回类型注解，允许

                # 检查是否返回空对象
                rest = line[match.end():].lstrip()
                is_empty = rest.startswith('}')

                if is_empty:
                    self.issues.append(CodeIssue(
                        id=RuleID.EMPTY_OBJ_RETURN,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="禁止返回无类型的空对象字面量",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description="return 语句返回空对象字面量，必须使用具体类型。\n"
                                  "如果函数有返回类型注解，编译器可以推断类型。",
                        fix_suggestion="返回具体类型的对象或添加函数返回类型注解：\n"
                                      "  // 错误：function fn() { return {}; }\n"
                                      "  // 正确：function fn(): Config { return { key: 'value' }; }",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

            # 模式4：export default 对象字面量
            export_default_pattern = r'\bexport\s+default\s*\{'
            for match in re.finditer(export_default_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.EXPORT_DEFAULT_OBJ,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止 export default 无类型对象字面量",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="export default 导出的对象字面量必须有具体类型。",
                    fix_suggestion="定义具体类型后导出：\n"
                                  "  // 错误：export default { method() {} }\n"
                                  "  // 正确：const config: Config = { ... }\n"
                                  "  //       export default config",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))
