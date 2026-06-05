#!/usr/bin/env python3
"""其他规则检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class OtherRulesDetector:
    """其他规则检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有其他规则检测"""
        self.detect_polymorphic_unops()
        self.detect_limited_throw()
        self.detect_standalone_this()
        self.detect_obj_spread()
        self.detect_limited_stdlib()
        return self.issues

    def detect_polymorphic_unops(self):
        """检测字符串上的一元操作符 (arkts-no-polymorphic-unops)

        问题：ArkTS 不支持对字符串使用一元操作符进行隐式转换

        检测模式：
        1. +'string' -'string' ~'string'

        注意：需要区分一元操作符和二元操作符
        - 一元操作符：+'5'（前面没有操作数）
        - 二元操作符：'a' + 'b'（前面有操作数）
        """
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        # 使用原始行内容（code_lines 会将字符串内容替换为空）
        for i, line in enumerate(self.parser.lines):
            # 排除注释
            stripped = line.lstrip()
            if stripped.startswith('//') or stripped.startswith('*'):
                continue

            # 检测字符串字面量上的一元操作符
            unop_pattern = r'[+\-~]\s*[\'"`][^\'"`]*[\'"`]'
            for match in re.finditer(unop_pattern, line):
                # 检查是否是一元操作符
                # 如果前面有操作数（标识符、字面量、右括号等），则是二元操作符
                before_match = line[:match.start()]
                before_stripped = before_match.rstrip()

                # 检查前面是否有操作数（表示这是二元操作符）
                # 操作数结尾特征：标识符、数字、)、]、`、'、"、this、true、false、null、undefined
                binary_operand_pattern = r'[\w\)\]\'"`]$'
                if re.search(binary_operand_pattern, before_stripped):
                    # 前面有操作数，这是二元操作符，跳过
                    continue

                # 检查前面是否是操作符（表示连续操作符，可能是一元）
                # 如 `++` 或 `--` 是自增/自减，不是一元转换
                if before_stripped.endswith('+') or before_stripped.endswith('-'):
                    # 可能是 ++ 或 -- 自增/自减操作符，跳过
                    continue

                # 检查是否是跨行字符串拼接
                # 如果行以 + 开头（续行），则是二元操作符
                if stripped.startswith('+') or stripped.startswith('-'):
                    continue

                # 检查上一行是否以 + 结尾（字符串拼接续行）
                if i > 0:
                    prev_line = self.parser.lines[i - 1].rstrip()
                    if prev_line.endswith('+') or prev_line.endswith('-'):
                        continue

                self.issues.append(CodeIssue(
                    id=RuleID.POLYMORPHIC_UNOP,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止对字符串使用一元操作符隐式转换",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持对字符串使用一元操作符（+/-/~）进行隐式类型转换。",
                    fix_suggestion="使用显式转换函数：\n"
                                  "  // 错误：let n = +'5';\n"
                                  "  // 正确：let n = Number.parseInt('5');",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_limited_throw(self):
        """检测 throw 非 Error 类型 (arkts-limited-throw)

        问题：throw 语句中的值必须为 Error 或其子类

        检测模式：
        1. throw 'string'
        2. throw number
        3. throw { ... }
        4. throw null
        """
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        patterns = [
            (r'\bthrow\s+["\'`]', '字符串'),
            (r'\bthrow\s+\d', '数字'),
            (r'\bthrow\s+\{', '对象字面量'),
            (r'\bthrow\s+\[', '数组'),
            (r'\bthrow\s+null\b', 'null'),
            (r'\bthrow\s+undefined\b', 'undefined'),
            (r'\bthrow\s+(true|false)\b', '布尔值'),
        ]

        for i, line in enumerate(self.parser.code_lines):
            for pattern, type_name in patterns:
                for match in re.finditer(pattern, line):
                    self.issues.append(CodeIssue(
                        id=RuleID.THROW_NON_ERROR,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="throw 语句必须抛出 Error 类型",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"throw 语句不能抛出{type_name}，必须是 Error 或其子类。",
                        fix_suggestion="抛出 Error 实例：\n"
                                      "  // 错误：throw 'error';\n"
                                      "  // 正确：throw new Error('error');",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

    def detect_standalone_this(self):
        """检测独立函数中使用 this (arkts-no-standalone-this)

        问题：ArkTS 不支持在独立函数（非类方法）中使用 this

        检测模式：
        1. 独立函数内的 this
        2. 静态方法内的 this（建议用类名）
        """
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 追踪作用域
        in_class = False
        in_static_method = False
        class_name = ''
        class_brace_count = 0
        static_method_brace = 0  # 单独追踪静态方法的括号

        for i, line in enumerate(self.parser.code_lines):
            stripped = line.strip()

            # 检测类定义
            class_match = re.search(r'\bclass\s+(\w+)', line)
            if class_match:
                in_class = True
                class_name = class_match.group(1)
                class_brace_count = 0
                in_static_method = False
                static_method_brace = 0

            if in_class:
                # 检测静态方法开始（在括号计数之前检测）
                if re.search(r'\bstatic\s+\w+\s*\(', line):
                    in_static_method = True
                    static_method_brace = 0

                # 更新括号计数
                class_brace_count += line.count('{')
                class_brace_count -= line.count('}')

                if in_static_method:
                    static_method_brace += line.count('{')
                    static_method_brace -= line.count('}')
                    # 静态方法结束时重置
                    if static_method_brace <= 0:
                        in_static_method = False
                        static_method_brace = 0

                if class_brace_count <= 0:
                    in_class = False
                    class_name = ''
                    in_static_method = False
                    static_method_brace = 0

            # 检测独立函数
            func_match = re.search(r'\bfunction\s+(\w+)\s*\(', line)
            if func_match and not in_class:
                # 在函数内检测 this，但需要排除嵌套类
                func_brace = 0
                nested_class_brace = 0  # 追踪嵌套类的括号深度
                in_nested_class = False

                for j in range(i, min(i + 100, len(self.parser.code_lines))):
                    func_line = self.parser.code_lines[j]

                    # 检测嵌套类开始
                    if re.search(r'\bclass\s+\w+', func_line):
                        in_nested_class = True
                        nested_class_brace = 0

                    # 更新括号计数
                    pre_brace = func_brace
                    func_brace += func_line.count('{')
                    func_brace -= func_line.count('}')

                    # 追踪嵌套类括号
                    if in_nested_class:
                        # 计算从 class 开始后的括号变化
                        for ch in func_line:
                            if ch == '{':
                                nested_class_brace += 1
                            elif ch == '}':
                                nested_class_brace -= 1
                        # 嵌套类结束时重置
                        if nested_class_brace <= 0:
                            in_nested_class = False
                            nested_class_brace = 0

                    # 在嵌套类内部时跳过 this 检测（类内 this 是合法的）
                    if in_nested_class:
                        if func_brace <= 0 and j > i:
                            break
                        continue

                    if 'this' in func_line and not re.search(r'\bthis\s*:', func_line):
                        # 排除 this 作为类型注解的情况
                        self.issues.append(CodeIssue(
                            id=RuleID.STANDALONE_THIS,
                            severity=Severity.CRITICAL.value,
                            category="语法规范违规",
                            title="禁止在独立函数中使用 this",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=0,
                            code_snippet=self.parser.get_snippet(j),
                            description="ArkTS 不支持在独立函数中使用 this。",
                            fix_suggestion="将函数移到类内，或将 this 作为参数传递：\n"
                                          "  // 错误：function foo() { console.log(this.value); }\n"
                                          "  // 正确：class C { value = ''; foo() { console.log(this.value); } }",
                            reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                        ))
                        break

                    if func_brace <= 0 and j > i:
                        break

            # 检测静态方法中的 this
            if in_static_method and 'this.' in line:
                self.issues.append(CodeIssue(
                    id=RuleID.STATIC_THIS,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="静态方法中应使用类名替代 this",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=0,
                    code_snippet=self.parser.get_snippet(i),
                    description=f"静态方法中应使用 `{class_name}` 替代 `this`。",
                    fix_suggestion=f"  // 错误：static method() {{ return this.value; }}\n"
                                  f"  // 正确：static method() {{ return {class_name}.value; }}",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_obj_spread(self):
        """检测对象展开运算符 (arkts-no-spread)

        问题：ArkTS 禁止对象展开（但支持数组展开）

        检测模式：
        1. { ...obj } 对象展开（同一行或多行）
        """
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        # 追踪是否在对象字面量内
        in_obj_literal = False
        obj_start_line = -1

        for i, line in enumerate(self.parser.code_lines):
            stripped = line.strip()

            # 检测对象字面量开始
            if re.search(r'(let|const|var)?\s*\w*\s*=\s*\{', line):
                in_obj_literal = True
                obj_start_line = i

            # 检测对象字面量结束
            if in_obj_literal and stripped == '}':
                in_obj_literal = False
                obj_start_line = -1

            # 在对象字面量内检测 ...xxx 展开模式
            if in_obj_literal:
                spread_pattern = r'^\s*\.\.\.\s*\w+'
                for match in re.finditer(spread_pattern, line):
                    # 排除数组展开 [...arr] 的情况
                    # 数组展开不会出现在对象字面量内
                    self.issues.append(CodeIssue(
                        id=RuleID.OBJ_SPREAD,
                        severity=Severity.CRITICAL.value,
                        category="语法规范违规",
                        title="禁止使用对象展开运算符",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description="ArkTS 禁止对象展开运算符（注意：数组展开 [...arr] 是允许的）。",
                        fix_suggestion="使用手动属性赋值或 Object.assign：\n"
                                      "  // 错误：let obj = { ...base, extra: 'value' }\n"
                                      "  // 正确：let obj = {};\n"
                                      "  //       Object.assign(obj, base);\n"
                                      "  //       obj.extra = 'value';",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

    def detect_limited_stdlib(self):
        """检测受限的标准库 API (arkts-limited-stdlib)

        问题：ArkTS 限制部分 JavaScript 标准库 API

        检测模式：
        1. Object.fromEntries, Object.assign 等禁用方法
        2. 注意：Reflect 方法已在 detect_forbidden_globals 中检测，此处不重复

        文档参考（第3750-3817行）：禁用的标准库 API
        """
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 禁用的 Object 方法
        forbidden_object_methods = [
            'fromEntries', 'assign', 'create',
            'defineProperties', 'defineProperty',
            'freeze', 'seal', 'preventExtensions',
            'getOwnPropertyDescriptor', 'getOwnPropertyDescriptors',
            'getOwnPropertySymbols', 'getPrototypeOf', 'setPrototypeOf',
            'hasOwnProperty', 'propertyIsEnumerable',
            'is', 'isExtensible', 'isFrozen', 'isSealed',
            '__proto__', '__defineGetter__', '__defineSetter__',
            '__lookupGetter__', '__lookupSetter__',
        ]

        for i, line in enumerate(self.parser.code_lines):
            # 检测 Object.xxx(
            for method in forbidden_object_methods:
                pattern = rf'\bObject\.{re.escape(method)}\s*\('
                for match in re.finditer(pattern, line):
                    self.issues.append(CodeIssue(
                        id=RuleID.OBJECT_METHOD,
                        severity=Severity.CRITICAL.value,
                        category="标准库限制",
                        title=f"禁止使用 Object.{method}",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"ArkTS 不支持 Object.{method}() 方法。",
                        fix_suggestion="使用替代方案：\n"
                                      "  // Object.fromEntries：手动构建对象\n"
                                      "  // Object.assign：逐个属性赋值\n"
                                      "  // Object.freeze：无需冻结，ArkTS 类型安全",
                        reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                    ))

            # 注意：Reflect 方法已在 detect_forbidden_globals 中检测
            # 该方法区分了允许的方法（get/set/has/ownKeys）和禁止的方法
