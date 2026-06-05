#!/usr/bin/env python3
import re
from typing import List
from .base import ArkTSParser, CodeIssue, Severity
from .critical.rule_id import RuleID


class CriticalArkUIDetector:
    """Critical 级别检测器 - ArkUI/build()/@Builder/装饰器限制"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有 CriticalArkUIDetector 检测"""
        self.detect_foreach_as_root()
        self.detect_build_local_variables()
        self.detect_build_console_usage()
        self.detect_build_local_scope()
        self.detect_non_builder_method_call()
        self.detect_build_switch_statement()
        self.detect_build_ternary_expression()
        self.detect_state_mutation_in_build()
        self.detect_decorator_function_type()
        self.detect_builder_state_definition()
        self.detect_builder_local_variable()
        self.detect_builder_console_usage()
        self.detect_builder_switch_usage()
        self.detect_builder_ternary_expression()
        self.detect_builder_local_scope()
        self.detect_builder_state_mutation()
        self.detect_link_initialization()
        self.detect_local_builder_scope()
        self.detect_v1_decorator_in_v2_component()
        self.detect_once_without_param()
        self.detect_objectlink_reassignment()
        self.detect_wrapbuilder_local_builder()
        self.detect_storage_decorator_misuse()
        return self.issues

    def detect_foreach_as_root(self):
        """检测 ForEach 作为根节点"""
        pattern = r'@(Entry|Component)[^{]*build\s*\(\s*\)\s*\{[^{]*ForEach'
        for i, line in enumerate(self.parser.code_lines):
            # 多行匹配：检测 @Entry/@Component 后的 build() 方法
            if '@Entry' in line or '@Component' in line:
                # 向后查找 build() 方法
                for j in range(i, min(i + 20, len(self.parser.code_lines))):
                    if 'build()' in self.parser.code_lines[j]:
                        # 检查后续几行是否直接使用 ForEach
                        for k in range(j, min(j + 5, len(self.parser.code_lines))):
                            if 'ForEach' in self.parser.code_lines[k]:
                                # 确保 ForEach 是在 build() 的顶层
                                context = '\n'.join(self.parser.code_lines[j:k+1])
                                if context.count('{') - context.count('}') <= 1:  # 只在 build() 层级
                                    self.issues.append(CodeIssue(
                                        id=RuleID.FOREACH_AS_ROOT,
                                        severity=Severity.CRITICAL.value,
                                        category="ArkUI 组件限制",
                                        title="禁止 ForEach 作为 @Entry/@Component 根节点",
                                        file_path=str(self.parser.file_path),
                                        line_number=k,
                                        column_number=self.parser.code_lines[k].find('ForEach'),
                                        code_snippet=self.parser.get_snippet(k),
                                        description="ForEach 不能作为 @Entry 或 @Component 装饰的自定义组件的根节点。",
                                        fix_suggestion="使用容器组件（如 Column、Row）包裹 ForEach。",
                                        reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI组件开发文档.md"
                                    ))
                                break

    def detect_build_local_variables(self):
        """检测 build() 中声明本地变量（跳过回调函数内部）"""
        # 匹配箭头函数或匿名函数开启新作用域
        callback_open_pattern = re.compile(r'=>\s*\{|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            # 排除：this.rebuild()、.build() 链式调用、public build(): ReturnType 等
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                brace_count = 0
                # 栈：记录各回调作用域进入时的 brace_count
                callback_stack = []

                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')

                    if brace_count == 0 and j > i:
                        break

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    # 处理 }).onClick(() => { 这类 net=0 但开启新回调的模式
                    line_ends_open = build_line.rstrip().endswith('{')
                    if callback_open_pattern.search(build_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 处于任意回调作用域内，跳过（合法）
                    if callback_stack:
                        continue

                    # 单行完整回调（=> { ... }，net = 0 且行不以 { 结尾），整行跳过
                    if callback_open_pattern.search(build_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    if re.search(r'\b(let|const|var)\s+\w+', build_line) and 'build()' not in build_line:
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILD_LOCAL_VARIABLE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中声明本地变量",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=0,
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许声明本地变量（let/const/var）。",
                            fix_suggestion="将变量声明移到类成员，或使用 @State/@Prop 装饰器。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI声明式开发范式文档.md"
                        ))

    def detect_build_console_usage(self):
        """检测 build() 中使用 console（跳过回调函数内部）"""
        callback_open_pattern = re.compile(r'=>\s*\{|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                brace_count = 0
                callback_stack = []

                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')

                    if brace_count == 0 and j > i:
                        break

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    # 处理 }).onClick(() => { 这类 net=0 但开启新回调的模式
                    line_ends_open = build_line.rstrip().endswith('{')
                    if callback_open_pattern.search(build_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内 console 合法（事件处理、forEach 等），跳过
                    if callback_stack:
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(build_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    if re.search(r'console\.(log|info|warn|error|debug)', build_line):
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILD_CONSOLE_USAGE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中使用 console",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=build_line.find('console'),
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许直接使用 console 语句（事件回调内除外）。",
                            fix_suggestion="将日志语句移到生命周期方法或事件处理函数中。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI性能规范.md"
                        ))

    def detect_build_local_scope(self):
        """检测 build() 中创建本地作用域"""
        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                # 检查后续行是否有独立的 {}
                brace_count = line.count('{') - line.count('}')
                for j in range(i + 1, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j].strip()
                    brace_count += self.parser.code_lines[j].count('{')
                    brace_count -= self.parser.code_lines[j].count('}')

                    # 仅检测行内容为单独 '{' 的独立块语句
                    # 排除：对象字面量参数 { key: val }、if/for/while/else 代码块
                    if build_line == '{':
                        prev_line = self.parser.code_lines[j - 1].rstrip() if j > 0 else ''
                        # 如果前一行以 ) ( [ , { 结尾，或包含控制流/组件关键字，则跳过
                        if prev_line and (
                            prev_line[-1] in ')([,{' or
                            re.search(r'\b(if|else|for|while|ForEach|LazyForEach|switch|try|catch|function|=>)\b', prev_line)
                        ):
                            continue
                        # 也跳过多行组件调用的最后参数行：前一行只有标识符/字符串/数字
                        if prev_line and re.search(r'[\w\'\"]\s*$', prev_line) and re.search(r'[A-Z]\w+\s*\(', prev_line):
                            continue
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILD_LOCAL_SCOPE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中创建本地作用域",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=0,
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许创建独立的本地作用域 {...}。",
                            fix_suggestion="移除不必要的作用域，或将逻辑提取到独立的方法中。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI声明式开发范式文档.md"
                        ))
                    if brace_count <= 0:
                        break

    def detect_non_builder_method_call(self):
        """检测 build() 中调用非 @Builder 方法

        注意：只有返回 UI 组件的方法才需要 @Builder 装饰器。
        以下情况不需要 @Builder：
        1. getter 方法（如 this.getValue()）用于属性绑定
        2. 回调函数中的方法调用（如 .onClick(() => this.handleClick())）
        3. 方法作为参数传递（如 .xxx(this.method)）
        4. 已有 @Builder 装饰器的方法
        5. 框架内建方法（rebuild/rerender 等 NodeController 内建方法）
        """
        # 框架内建方法白名单：这些方法不需要 @Builder 装饰器
        BUILTIN_METHODS = {
            'rebuild', 'rerender', 'forceRenderNode', 'attachNodeAdapter', 'detachNodeAdapter',
            'setController', 'getUIContext', 'queryLocalName', 'updateNode',
        }

        # 1. 首先收集所有带有 @Builder 装饰器的方法名
        builder_methods = set(BUILTIN_METHODS)  # 内建方法也加入，不会被误报
        # 收集 @BuilderParam 属性名（调用 @BuilderParam 是合法的）
        builder_param_names = set()
        # 收集 private 方法名（private 方法在 build() 内调用无需 @Builder）
        private_methods = set()
        for i, line in enumerate(self.parser.code_lines):
            # 收集 @BuilderParam 属性
            if '@BuilderParam' in line:
                # @BuilderParam 通常在同一行或下一行声明属性名
                bp_match = re.search(r'@BuilderParam\s+(\w+)', line)
                if bp_match:
                    builder_param_names.add(bp_match.group(1))
                elif i + 1 < len(self.parser.code_lines):
                    next_line = self.parser.code_lines[i + 1]
                    bp_match = re.search(r'(\w+)\s*[:(]', next_line)
                    if bp_match:
                        builder_param_names.add(bp_match.group(1))
            # 检查当前行是否有 @Builder，向下扫描找到方法名（跳过空行和注释行）
            if '@Builder' in line:
                # 先检查当前行是否同时包含方法名
                method_match = re.search(r'@Builder\s*(?:private\s+|public\s+)?(\w+)\s*\(', line)
                if method_match:
                    builder_methods.add(method_match.group(1))
                else:
                    # 向下最多扫描 5 行，跳过空行和注释行
                    for k in range(i + 1, min(i + 6, len(self.parser.code_lines))):
                        next_line = self.parser.code_lines[k]
                        stripped = next_line.strip()
                        if not stripped or stripped.startswith('//') or stripped.startswith('*'):
                            continue  # 跳过空行和注释
                        method_match = re.search(r'(?:private\s+|public\s+)?(\w+)\s*\(', next_line)
                        if method_match:
                            builder_methods.add(method_match.group(1))
                        break  # 找到非空非注释行，无论是否匹配都停止
            # 收集 private 方法名（不含 @Builder 的 private 方法）
            private_match = re.search(r'\bprivate\s+(?!readonly\s)(\w+)\s*\(', line)
            if private_match:
                m_name = private_match.group(1)
                if m_name not in builder_methods:
                    private_methods.add(m_name)

        # 回调函数开启模式：箭头函数、匿名函数、async 函数
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                # 检查后续行
                brace_count = 0
                # 栈式跟踪所有回调作用域：记录进入回调时的 brace_count
                callback_stack = []
                # 括号深度：跟踪 () 的嵌套，paren_depth > 0 时说明在属性参数内
                paren_depth = 0

                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')
                    # 更新括号深度（在行处理前记录，用于判断当前行是否在多行括号内）
                    pre_paren = paren_depth
                    paren_depth += build_line.count('(')
                    paren_depth -= build_line.count(')')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 检测回调函数开始
                    # 处理 net=0 callback 模式（如 }).onClick(() => {）：行尾为 { 且有箭头函数
                    line_ends_open = build_line.rstrip().endswith('{')
                    if callback_open_pattern.search(build_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 单行完整回调（=> { ... }，net = 0 且不以 { 结尾），跳过该行的检测
                    if callback_open_pattern.search(build_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    # 处于任意回调作用域内，跳过检测（回调内方法调用合法）
                    if callback_stack:
                        continue

                    # 检测 this.methodName() 模式（排除组件名）
                    method_calls = re.finditer(r'this\.(\w+)\s*\(', build_line)
                    for match in method_calls:
                        method_name = match.group(1)
                        # 简单判断：如果方法名不是以大写开头（组件通常大写开头）
                        if method_name[0].islower():
                            # 排除已有 @Builder 装饰器的方法
                            if method_name in builder_methods:
                                continue

                            # 排除 @BuilderParam 属性调用
                            if method_name in builder_param_names:
                                continue

                            # 排除 private 方法调用（private 方法无需 @Builder）
                            if method_name in private_methods:
                                continue

                            # 排除 if/else if 条件中的方法调用
                            # 检查 this.method() 是否在 if(...) 条件内
                            if re.search(r'\bif\s*\(', build_line):
                                continue

                            # 排除在多行括号内的方法调用（如 .visibility(\n  this.getVisible()\n)）
                            # pre_paren > 0 说明前面的行有未闭合的 (，当前行在属性参数内
                            if pre_paren > 0:
                                continue

                            # 排除误报模式
                            start_pos = match.start()

                            # 1. 检查是否在属性链中：.xxx(this.method())
                            # 如果 this. 前面是 . 或 ( ，则是属性赋值/参数传递
                            if start_pos > 0:
                                prefix = build_line[:start_pos]
                                # 去除空白后检查最后一个非空白字符
                                prefix_stripped = prefix.rstrip()
                                if prefix_stripped:
                                    last_char = prefix_stripped[-1]
                                    # 以下情况说明是值表达式，不是独立 UI 组件调用：
                                    # .xxx(this.method()) 或 func(this.method()) 或 ,this.method()
                                    if last_char in '!.(,:':
                                        continue
                                    # 运算符后的方法调用：+ - * / | & ? 等（用于计算值，不是 UI 构建）
                                    # 例如：Text(" · " + this.getTime())，condition ? this.a() : this.b()
                                    if last_char in '+-*/%|&^~?=<>':
                                        continue
                                    # 箭头函数回调: => this.method()
                                    if prefix_stripped.endswith('=>'):
                                        continue
                                    # 对象属性值: : this.method()（在对象字面量中）
                                    if last_char == ':':
                                        continue
                                    # return 语句后：return this.method()
                                    if re.search(r'\breturn\s*$', prefix_stripped):
                                        continue

                            # 2. 检查是否在对象字面量属性值中
                            # 查找 this.method() 之前的未闭合的 {
                            open_braces_before = build_line[:start_pos].count('{')
                            close_braces_before = build_line[:start_pos].count('}')
                            # 如果在 this.method() 之前有未闭合的 {，可能是在对象字面量中
                            if open_braces_before > close_braces_before:
                                continue

                            self.issues.append(CodeIssue(
                                id=RuleID.NON_BUILDER_METHOD_CALL,
                                severity=Severity.CRITICAL.value,
                                category="ArkUI 组件限制",
                                title="build() 中调用的方法可能缺少 @Builder 装饰器",
                                file_path=str(self.parser.file_path),
                                line_number=j,
                                column_number=match.start(),
                                code_snippet=self.parser.get_snippet(j),
                                description=f"build() 方法内调用的自定义方法 `{method_name}` 应使用 @Builder 装饰。",
                                fix_suggestion=f"为方法添加 @Builder 装饰器：@Builder {method_name}() {{...}}",
                                reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI声明式开发范式文档.md"
                            ))
                    if brace_count == 0 and j > i:
                        break

    def detect_build_switch_statement(self):
        """检测 build() 中使用 switch 语句（跳过回调函数内部）"""
        callback_open_pattern = re.compile(r'=>\s*\{|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                # 检查后续行
                brace_count = 0
                callback_stack = []

                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')

                    if brace_count == 0 and j > i:
                        break

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    line_ends_open = build_line.rstrip().endswith('{')
                    if callback_open_pattern.search(build_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内 switch 合法，跳过
                    if callback_stack:
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(build_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    if re.search(r'\bswitch\s*\(', build_line):
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILD_SWITCH_STATEMENT,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中使用 switch 语句",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=build_line.find('switch'),
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许使用 switch 语句进行条件渲染。",
                            fix_suggestion="使用 if-else 语句替代 switch。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI声明式开发范式文档.md"
                        ))

    def detect_build_ternary_expression(self):
        """检测 build() 中使用三元表达式"""
        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                # 检查后续行
                brace_count = 0
                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')
                    # 仅检测两侧均为 PascalCase 组件调用的三元（选择组件，非属性绑定）
                    # 禁止：(cond) ? Text('...') : Image('...')
                    # 允许：.color(cond ? Color.Red : Color.Blue)
                    ternary_pattern = r'\?\s*[A-Z]\w+\s*\(.*?\)\s*:\s*[A-Z]\w+\s*\('
                    if re.search(ternary_pattern, build_line):
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILD_TERNARY_EXPRESSION,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中用三元表达式选择组件",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=build_line.find('?'),
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许用三元表达式选择渲染不同组件，属性绑定中的三元合法。",
                            fix_suggestion="将三元改为 if-else 组件：\n  if (condition) { Text('...') } else { Image('...') }",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式基本语法/自定义组件/创建自定义组件.md"
                        ))
                    if brace_count == 0 and j > i:
                        break

    def detect_state_mutation_in_build(self):
        """检测 build() 中直接改变状态变量（跳过回调函数内部）"""
        callback_open_pattern = re.compile(r'=>\s*\{|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 仅匹配行首的 ArkUI @Component build() 方法定义
            if not re.search(r'^\s*build\s*\(\s*\)', line):
                continue
            if 'build()' in line:
                # 检查后续行
                brace_count = 0
                callback_stack = []

                for j in range(i, len(self.parser.code_lines)):
                    build_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += build_line.count('{')
                    brace_count -= build_line.count('}')

                    if brace_count == 0 and j > i:
                        break

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    line_ends_open = build_line.rstrip().endswith('{')
                    if callback_open_pattern.search(build_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内状态变更合法，跳过
                    if callback_stack:
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(build_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    # 检测状态变量的递增/递减操作
                    if re.search(r'this\.\w+\s*(\+\+|--|[\+\-\*\/]=)', build_line):
                        self.issues.append(CodeIssue(
                            id=RuleID.STATE_MUTATION_IN_BUILD,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 组件限制",
                            title="禁止在 build() 中直接改变状态变量",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=build_line.find('this.'),
                            code_snippet=self.parser.get_snippet(j),
                            description="build() 方法内不允许直接修改状态变量（如 ++、--、+= 等）。",
                            fix_suggestion="将状态变更逻辑移到事件处理函数中。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI状态管理文档.md"
                        ))

    # ==================== Phase 2: Top 10 扩展检测器 ====================

    def detect_decorator_function_type(self):
        """检测装饰器使用 Function 类型（V1 + V2）
        注意：@Event 装饰器的设计用途就是声明函数类型事件回调，不应被检测。
        ArkUI V2 中 @Event 用于子组件向父组件通知事件，使用函数类型是正确的。
        """
        # 匹配 V1 @State/@Prop/@Link/@Provide/@Consume 及 V2 @Local/@Param/@Provider/@Consumer 后跟 Function 类型
        # 注意：@Event 故意从列表中移除，因为它本身就是为 Function 类型回调设计的
        # 只匹配泛型 Function 类型，不匹配具体箭头函数签名（如 () => void）：
        # - Function 关键字：类型不明确，ArkTS 不允许
        # - () => void 等具体签名：是 Callback 变量，允许使用 @Param 接收
        pattern = r'@(State|Prop|Link|Provide|Consume|Local|Param|Provider|Consumer)\s+(\w+)\s*:\s*(Function)\b'

        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(pattern, line)
            for match in matches:
                decorator = match.group(1)
                var_name = match.group(2)
                type_expr = match.group(3)

                self.issues.append(CodeIssue(
                    id=RuleID.DECORATOR_FUNCTION_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title=f"@{decorator} 装饰器不支持 Function 类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"@{decorator} 装饰器不支持 Function 类型（变量: {var_name}，类型: {type_expr}）。",
                    fix_suggestion=f"使用回调接口代替 Function 类型：\n"
                                  f"  interface Callback {{\n"
                                  f"    invoke(): void;\n"
                                  f"  }}\n"
                                  f"  @{decorator} {var_name}: Callback;",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI装饰器文档.md"
                ))

    def detect_builder_state_definition(self):
        """检测 @Builder 中定义状态变量"""
        # 查找所有 @Builder 函数
        builder_pattern = r'@Builder\s+function\s+(\w+)'

        for i, line in enumerate(self.parser.code_lines):
            match = re.search(builder_pattern, line)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体
                brace_count = line.count('{') - line.count('}')
                for j in range(i + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 检测状态装饰器
                    state_pattern = r'@(State|Prop|Link|Provide|Consume|ObjectLink|Watch)\s+\w+'
                    state_match = re.search(state_pattern, func_line)

                    if state_match:
                        decorator = state_match.group(1)

                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_STATE_DEFINITION,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不能定义状态变量",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=state_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不能定义状态变量（@{decorator}）。",
                            fix_suggestion="@Builder 函数应该是无状态的，请将状态变量移到组件类中定义。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI装饰器文档.md"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_local_variable(self):
        """检测 @Builder 函数中声明本地变量（跳过回调函数内部）

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）

        注意：嵌套函数/回调内的变量声明是合法的，不应检测。
        例如：forEach((item) => { const x = ... }) 是合法的
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        # 格式1: @Builder function xxx()
        # 格式2: @Builder xxx() （组件内方法）
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        # 检测回调函数/嵌套函数开始的模式
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder（处理 @Builder 单独一行的情况）
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                # 回调栈：记录嵌套的回调函数深度
                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 检测回调函数开始并压栈
                    line_ends_open = func_line.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 在回调函数内部，跳过检测（回调内的变量声明是合法的）
                    if callback_stack:
                        if brace_count <= 0:
                            break
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(func_line) and brace_count == pre_brace and not line_ends_open:
                        if brace_count <= 0:
                            break
                        continue

                    # 检测本地变量声明（const/let/var）
                    var_pattern = r'\b(const|let|var)\s+(\w+)\s*[:=]'
                    var_match = re.search(var_pattern, func_line)

                    if var_match and 'function' not in func_line:
                        var_keyword = var_match.group(1)
                        var_name = var_match.group(2)

                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_LOCAL_VARIABLE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不允许声明本地变量",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=var_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不允许声明本地变量（{var_keyword} {var_name}）。",
                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许声明本地变量。请使用函数参数或访问组件成员变量。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_console_usage(self):
        """检测 @Builder 函数中使用 console（跳过回调函数内部）

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    line_ends_open = func_line.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内 console 合法（事件处理等），跳过
                    if callback_stack:
                        if brace_count <= 0:
                            break
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(func_line) and brace_count == pre_brace and not line_ends_open:
                        if brace_count <= 0:
                            break
                        continue

                    # 检测 console 使用
                    console_pattern = r'console\.(log|info|warn|error|debug)'
                    console_match = re.search(console_pattern, func_line)

                    if console_match:
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_CONSOLE_USAGE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不允许直接使用 console",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=console_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不允许直接使用 console.{console_match.group(1)}。",
                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许直接使用 console。将日志语句移到方法或函数中调用。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_switch_usage(self):
        """检测 @Builder 函数中使用 switch 语句（跳过回调函数内部）

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        # 回调函数开启模式：箭头函数、匿名函数、async 函数
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                # 栈式跟踪所有回调作用域
                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 检测回调函数开始并压栈
                    line_ends_open = func_line.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内 switch 合法（事件处理等），跳过
                    if callback_stack:
                        if brace_count <= 0:
                            break
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(func_line) and brace_count == pre_brace and not line_ends_open:
                        if brace_count <= 0:
                            break
                        continue

                    # 检测 switch 语句
                    switch_pattern = r'\bswitch\s*\('
                    switch_match = re.search(switch_pattern, func_line)

                    if switch_match:
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_SWITCH_USAGE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不允许使用 switch 语句",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=switch_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不允许使用 switch 语句。",
                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许使用 switch。请使用 if-else 条件判断代替。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_ternary_expression(self):
        """检测 @Builder 函数中使用三元表达式作为 UI 元素（跳过回调函数内部）

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        # 回调函数开启模式：箭头函数、匿名函数、async 函数
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                # 栈式跟踪所有回调作用域
                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 检测回调函数开始并压栈
                    line_ends_open = func_line.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内三元表达式合法，跳过
                    if callback_stack:
                        if brace_count <= 0:
                            break
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(func_line) and brace_count == pre_brace and not line_ends_open:
                        if brace_count <= 0:
                            break
                        continue

                    # 检测三元表达式（在 UI 描述中）
                    # 匹配: condition ? Component1(...) : Component2(...)
                    ternary_pattern = r'\?\s*[A-Z]\w+\s*\(.*?\)\s*:\s*[A-Z]\w+\s*\('
                    ternary_match = re.search(ternary_pattern, func_line)

                    if ternary_match:
                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_TERNARY_EXPRESSION,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不允许使用三元表达式",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=ternary_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不允许使用三元表达式。",
                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许使用三元表达式。请使用 if-else 组件代替。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_local_scope(self):
        """检测 @Builder 函数中创建本地作用域（跳过回调函数内部）

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        # 回调函数开启模式：箭头函数、匿名函数、async 函数
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                # 栈式跟踪所有回调作用域
                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line_raw = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line_raw.count('{')
                    brace_count -= func_line_raw.count('}')
                    func_line = func_line_raw.strip()

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 检测回调函数开始并压栈
                    line_ends_open = func_line_raw.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line_raw) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 回调内本地作用域合法，跳过
                    if callback_stack:
                        if brace_count <= 0:
                            break
                        continue

                    # 单行完整回调（net = 0 且不以 { 结尾），整行跳过
                    if callback_open_pattern.search(func_line_raw) and brace_count == pre_brace and not line_ends_open:
                        if brace_count <= 0:
                            break
                        continue

                    # 检测独立的 { 开始作用域（不是组件调用或条件语句）
                    # 需要排除：组件调用、if/for 语句、函数定义本身的 {
                    if func_line == '{' and j > start_j + 1:  # 排除函数定义本身的第一个 {
                        # 检查前一行，确保不是组件或控制结构
                        prev_line = self.parser.code_lines[j - 1].strip() if j > 0 else ''

                        # 如果前一行以 ) 结尾（如 Column()），那当前行的 { 是组件体开始，跳过
                        if prev_line.endswith(')'):
                            continue
                        # 如果前一行是控制语句，跳过
                        if any(prev_line.startswith(kw) for kw in ['if', 'else', 'for', 'while', 'switch', 'try', 'catch']):
                            continue
                        # 如果前一行以 { 结尾，说明当前行的 { 是嵌套的独立作用域，应该报告
                        # 如果前一行包含组件名但不以 { 结尾，说明是组件参数，跳过
                        if not prev_line.endswith('{'):
                            # 检查是否是组件调用（如 Column()）
                            if re.search(r'[A-Z]\w+\s*\(\s*$', prev_line):
                                continue

                        self.issues.append(CodeIssue(
                            id=RuleID.BUILDER_LOCAL_SCOPE,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@Builder 函数中不允许创建本地作用域",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=0,
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@Builder 函数 `{func_name}` 中不允许创建独立的本地作用域 {{...}}。",
                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许创建本地作用域。移除不必要的作用域。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                        ))

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_builder_state_mutation(self):
        """检测 @Builder 函数中直接改变状态变量

        支持两种格式：
        1. 全局 @Builder function xxx() {}
        2. 组件内 @Builder methodName() {} （无 function 关键字）
        """
        # 匹配 @Builder 后跟可选的换行、可选的 private/public、可选的 function、方法名、参数列表
        builder_pattern = re.compile(
            r'@Builder\s*(?:\n\s*)?(?:(?:private|public)\s+)?(?:(?:function)\s+)?(\w+)\s*\('
        )
        # 回调函数开启模式：箭头函数、匿名函数、async 函数
        callback_open_pattern = re.compile(r'=>\s*(\{|async|\s*$)|\bfunction\b[^{]*\{')

        for i, line in enumerate(self.parser.code_lines):
            # 检查当前行和下一行是否包含 @Builder
            combined_lines = line
            if i + 1 < len(self.parser.code_lines):
                combined_lines += '\n' + self.parser.code_lines[i + 1]

            match = builder_pattern.search(combined_lines)
            if match:
                func_name = match.group(1)
                func_start = i

                # 查找函数体开始位置（找到第一个 {）
                brace_count = 0
                start_j = i
                for j in range(i, min(i + 3, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        start_j = j
                        brace_count = self.parser.code_lines[j].count('{') - self.parser.code_lines[j].count('}')
                        break

                # 栈式跟踪所有回调作用域
                callback_stack = []

                for j in range(start_j + 1, len(self.parser.code_lines)):
                    func_line = self.parser.code_lines[j]
                    pre_brace = brace_count
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')

                    # 弹出已退出的回调作用域
                    while callback_stack and brace_count < callback_stack[-1]:
                        callback_stack.pop()

                    # 跨行回调：net 增加或行尾为 { 时，压栈
                    # 处理 }).onClick(() => { 这类 net=0 但开启新回调的模式
                    line_ends_open = func_line.rstrip().endswith('{')
                    if callback_open_pattern.search(func_line) and (brace_count > pre_brace or line_ends_open):
                        callback_stack.append(brace_count)

                    # 单行完整回调（=> { ... }，net = 0 且不以 { 结尾），跳过该行的检测
                    if callback_open_pattern.search(func_line) and brace_count == pre_brace and not line_ends_open:
                        continue

                    # 检测状态变量修改（不在任何回调中）
                    if not callback_stack:
                        # 匹配 this.stateVar++ 或 this.stateVar = ...（在 UI 描述中）
                        state_mutation_patterns = [
                            r'this\.(\w+)\+\+',           # this.count++
                            r'this\.(\w+)--',             # this.count--
                            r'\+\+this\.(\w+)',           # ++this.count
                            r'--this\.(\w+)',             # --this.count
                            r'this\.(\w+)\s*=\s*[^=]',   # this.count = (排除 ==)
                        ]

                        mutation_found = False
                        for pattern in state_mutation_patterns:
                            mutation_match = re.search(pattern, func_line)
                            if mutation_match:
                                var_name = mutation_match.group(1)
                                self.issues.append(CodeIssue(
                                    id=RuleID.BUILDER_STATE_MUTATION,
                                    severity=Severity.CRITICAL.value,
                                    category="ArkUI 装饰器限制",
                                    title=f"@Builder 函数中不允许直接改变状态变量",
                                    file_path=str(self.parser.file_path),
                                    line_number=j,
                                    column_number=mutation_match.start(),
                                    code_snippet=self.parser.get_snippet(j),
                                    description=f"@Builder 函数 `{func_name}` 的 UI 描述中不允许直接改变状态变量 `{var_name}`。",
                                    fix_suggestion="@Builder 遵循 UI 语法规则，不允许在 UI 描述中直接改变状态。请在事件回调（如 .onClick）中修改状态。",
                                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                                ))
                                mutation_found = True
                                break  # 每行只报告一次

                        # 补充检查：模板字符串插值内容（code_lines 已剥除插值，对原始行补充检测）
                        # 使用 [^{}]* 仅匹配无嵌套大括号的插值，避免嵌套截断误报
                        if not mutation_found and j < len(self.parser.lines):
                            raw_line = self.parser.lines[j]
                            for interp in re.findall(r'\$\{([^{}]*)\}', raw_line):
                                for pattern in state_mutation_patterns:
                                    mutation_match = re.search(pattern, interp)
                                    if mutation_match:
                                        var_name = mutation_match.group(1)
                                        self.issues.append(CodeIssue(
                                            id=RuleID.BUILDER_STATE_MUTATION,
                                            severity=Severity.CRITICAL.value,
                                            category="ArkUI 装饰器限制",
                                            title=f"@Builder 函数中不允许直接改变状态变量",
                                            file_path=str(self.parser.file_path),
                                            line_number=j,
                                            column_number=raw_line.find(interp),
                                            code_snippet=self.parser.get_snippet(j),
                                            description=f"@Builder 函数 `{func_name}` 的 UI 描述中不允许直接改变状态变量 `{var_name}`（模板字符串插值中）。",
                                            fix_suggestion="@Builder 遵循 UI 语法规则，不允许在 UI 描述中直接改变状态。请在事件回调（如 .onClick）中修改状态。",
                                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/创建自定义组件.md (build函数规则)"
                                        ))
                                        break  # 每个插值只报告一次
                                else:
                                    continue
                                break  # 每行只报告一次

                    # 遇到函数结束
                    if brace_count <= 0:
                        break

    def detect_link_initialization(self):
        """检测 @Link/@ObjectLink 不正确的初始化"""
        # 匹配 @Link/@ObjectLink 后跟初始化表达式
        pattern = r'@(Link|ObjectLink)\s+(\w+)\s*:\s*[\w<>]+\s*=\s*([^;\n]+)'

        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(pattern, line)
            for match in matches:
                decorator = match.group(1)
                var_name = match.group(2)
                init_value = match.group(3).strip()

                self.issues.append(CodeIssue(
                    id=RuleID.LINK_INITIALIZATION,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title=f"@{decorator} 变量不能在声明时初始化",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"@{decorator} 变量 `{var_name}` 不能在声明时初始化（值: {init_value}）。",
                    fix_suggestion=f"移除初始化表达式，@{decorator} 必须由父组件传入：\n"
                                  f"  @{decorator} {var_name}: Type; // 不要赋初值",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI装饰器文档.md"
                ))

    def detect_local_builder_scope(self):
        """检测 @LocalBuilder 作用域限制"""
        # 查找所有 @LocalBuilder 函数
        local_builder_pattern = r'@LocalBuilder\s+function\s+(\w+)'

        # 首先检查是否在组件类内部
        in_component = False
        component_depth = 0

        for i, line in enumerate(self.parser.code_lines):
            # 检测组件类
            if re.search(r'@Component\s*$', line) or re.search(r'@ComponentV2\s*$', line):
                # 下一行应该是 struct
                if i + 1 < len(self.parser.code_lines) and 'struct' in self.parser.code_lines[i + 1]:
                    in_component = True
                    component_depth = 0

            # 跟踪大括号深度
            if in_component:
                component_depth += line.count('{')
                component_depth -= line.count('}')
                if component_depth == 0 and i > 0:
                    in_component = False

            # 检测 @LocalBuilder
            match = re.search(local_builder_pattern, line)
            if match:
                func_name = match.group(1)

                # 检查是否在组件外部（全局作用域）
                if not in_component:
                    self.issues.append(CodeIssue(
                        id=RuleID.LOCAL_BUILDER_SCOPE,
                        severity=Severity.CRITICAL.value,
                        category="ArkUI 装饰器限制",
                        title="@LocalBuilder 只能在组件内声明",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"@LocalBuilder 函数 `{func_name}` 必须在 @Component 组件内声明，不能在全局作用域。",
                        fix_suggestion=f"将 @LocalBuilder 函数移到组件内部：\n"
                                      f"  @Component\n"
                                      f"  struct MyComponent {{\n"
                                      f"    @LocalBuilder function {func_name}() {{\n"
                                      f"      // ...\n"
                                      f"    }}\n"
                                      f"  }}\n"
                                      f"或改用全局 @Builder（去掉 Local 前缀）",
                        reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/ArkUI装饰器文档.md"
                    ))

    # ==================== V2 状态管理装饰器检测 ====================

    def detect_v1_decorator_in_v2_component(self):
        """检测 @ComponentV2 中混用 V1 状态装饰器"""
        v1_pattern = re.compile(r'@(State|Prop|Link|Provide|Consume|ObjectLink|Watch)\b')

        for i, line in enumerate(self.parser.code_lines):
            if not re.search(r'@ComponentV2\s*$', line):
                continue
            # 向后找 struct 开始行
            struct_start = -1
            for j in range(i + 1, min(i + 5, len(self.parser.code_lines))):
                if 'struct' in self.parser.code_lines[j]:
                    struct_start = j
                    break
            if struct_start < 0:
                continue
            # 扫描 struct 体（大括号追踪）
            brace_count = 0
            for j in range(struct_start, len(self.parser.code_lines)):
                struct_line = self.parser.code_lines[j]
                brace_count += struct_line.count('{')
                brace_count -= struct_line.count('}')
                if brace_count == 0 and j > struct_start:
                    break
                match = v1_pattern.search(struct_line)
                if match:
                    decorator = match.group(1)
                    v2_map = {
                        'State': '@Local', 'Prop': '@Param',
                        'Link': '@Param + @Event', 'Provide': '@Provider',
                        'Consume': '@Consumer', 'ObjectLink': '@Param（配合 @ObservedV2 + @Trace）',
                        'Watch': '@Monitor',
                    }
                    v2_equiv = v2_map.get(decorator, f'V2 对应装饰器')
                    self.issues.append(CodeIssue(
                        id=RuleID.V1_DECORATOR_IN_V2,
                        severity=Severity.CRITICAL.value,
                        category="ArkUI 装饰器限制",
                        title=f"@ComponentV2 中禁止使用 V1 装饰器 @{decorator}",
                        file_path=str(self.parser.file_path),
                        line_number=j,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(j),
                        description=f"@ComponentV2 组件中不能使用 V1 状态装饰器 `@{decorator}`，V1/V2 装饰器体系不兼容。",
                        fix_suggestion=f"将 `@{decorator}` 替换为 V2 等价装饰器 `{v2_equiv}`。\n"
                                      f"  V1 → V2 对照：\n"
                                      f"  @State → @Local\n"
                                      f"  @Prop  → @Param\n"
                                      f"  @Link  → @Param + @Event\n"
                                      f"  @Provide/@Consume → @Provider/@Consumer\n"
                                      f"  @Watch → @Monitor",
                        reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V2）/管理组件拥有的状态/@Local装饰器：组件内部状态.md"
                    ))

    def detect_once_without_param(self):
        """检测 @Once 未与 @Param 搭配使用"""
        for i, line in enumerate(self.parser.code_lines):
            if '@Once' not in line:
                continue
            # 收集当前行及上方最多 5 行（装饰器可能分行堆叠，中间可能有注释）
            context_start = max(0, i - 5)
            context = '\n'.join(self.parser.code_lines[context_start:i + 1])

            has_param = '@Param' in context
            has_local = '@Local' in context

            if not has_param:
                self.issues.append(CodeIssue(
                    id=RuleID.ONCE_WITHOUT_PARAM,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title="@Once 必须与 @Param 搭配使用",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=line.find('@Once'),
                    code_snippet=self.parser.get_snippet(i),
                    description="@Once 必须与 @Param 一起使用，单独使用 @Once 无效。",
                    fix_suggestion="搭配 @Param 使用：\n"
                                  "  // 正确\n"
                                  "  @Param @Once count: number = 0;\n"
                                  "  // 错误\n"
                                  "  @Once count: number = 0;",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V2）/管理组件拥有的状态/@Once：初始化同步一次.md"
                ))
            elif has_local:
                self.issues.append(CodeIssue(
                    id=RuleID.ONCE_WITHOUT_PARAM,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title="@Once 不能与 @Local 组合使用",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=line.find('@Once'),
                    code_snippet=self.parser.get_snippet(i),
                    description="@Once 只能与 @Param 搭配，不能与 @Local 组合，因为 @Local 是组件内部状态，无需外部同步控制。",
                    fix_suggestion="移除 @Once，直接使用 @Local：\n"
                                  "  // 正确\n"
                                  "  @Local count: number = 0;\n"
                                  "  // 或改为\n"
                                  "  @Param @Once count: number = 0;",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V2）/管理组件拥有的状态/@Once：初始化同步一次.md"
                ))

    def detect_objectlink_reassignment(self):
        """检测 @ObjectLink 变量被整体赋值（只读，运行时报错）"""
        # 逐个组件扫描：收集 @ObjectLink 变量名，检测 this.<var> = ... 整体赋值
        component_pattern = re.compile(r'@Component\s*$')
        objectlink_pattern = re.compile(r'@ObjectLink\s+(\w+)')

        for i, line in enumerate(self.parser.code_lines):
            if not component_pattern.search(line):
                continue
            # 向后找 struct
            struct_start = -1
            for j in range(i + 1, min(i + 5, len(self.parser.code_lines))):
                if 'struct' in self.parser.code_lines[j]:
                    struct_start = j
                    break
            if struct_start < 0:
                continue

            # 收集 @ObjectLink 变量名 & 扫描组件体
            objectlink_vars = set()
            brace_count = 0
            for j in range(struct_start, len(self.parser.code_lines)):
                struct_line = self.parser.code_lines[j]
                brace_count += struct_line.count('{')
                brace_count -= struct_line.count('}')
                if brace_count == 0 and j > struct_start:
                    break

                # 收集 @ObjectLink 声明
                ol_match = objectlink_pattern.search(struct_line)
                if ol_match:
                    objectlink_vars.add(ol_match.group(1))
                    continue

                # 检测整体赋值：this.<var> = ...（排除属性赋值 this.<var>.<prop> = ...）
                for var_name in objectlink_vars:
                    reassign = re.search(rf'this\.{var_name}\s*=[^=]', struct_line)
                    prop_assign = re.search(rf'this\.{var_name}\.\w+', struct_line)
                    if reassign and not prop_assign:
                        self.issues.append(CodeIssue(
                            id=RuleID.OBJECTLINK_REASSIGNMENT,
                            severity=Severity.CRITICAL.value,
                            category="ArkUI 装饰器限制",
                            title=f"@ObjectLink 变量 {var_name} 禁止整体赋值",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=reassign.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"@ObjectLink 装饰的变量 `{var_name}` 是只读的，不能被整体赋值，"
                                        f"否则运行时报错 Cannot set property when setter is undefined。",
                            fix_suggestion=f"只能修改属性，不能整体替换：\n"
                                          f"  // 错误：this.{var_name} = new Xxx()\n"
                                          f"  // 正确：this.{var_name}.prop = value\n"
                                          f"  // 如需整体替换，在父组件中操作数据源。",
                            reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V1）/管理组件拥有的状态/@Observed装饰器和@ObjectLink装饰器：嵌套类对象属性变化.md"
                        ))

    def detect_wrapbuilder_local_builder(self):
        """检测 wrapBuilder/mutableBuilder 传入局部 @Builder（this.xxx），只能传入全局 @Builder"""
        pattern = re.compile(r'(wrapBuilder|mutableBuilder)\s*\(\s*this\.(\w+)')
        for i, line in enumerate(self.parser.code_lines):
            match = pattern.search(line)
            if match:
                func_name = match.group(1)
                builder_name = match.group(2)
                self.issues.append(CodeIssue(
                    id=RuleID.WRAPBUILDER_LOCAL_BUILDER,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 组件扩展限制",
                    title=f"{func_name} 只能传入全局 @Builder 函数",
                    file_path=str(self.parser.file_path),
                    line_number=i + 1,
                    column_number=match.start() + 1,
                    code_snippet=self.parser.get_snippet(i),
                    description=f"`{func_name}(this.{builder_name})` 传入了组件内局部 @Builder 方法，"
                                f"但 {func_name} 只能接受全局 @Builder 函数作为参数。"
                                f"传入局部 @Builder 会导致编译报错或运行时异常。",
                    fix_suggestion=f"将局部 @Builder 改为全局 @Builder：\n"
                                  f"  // 错误：{func_name}(this.{builder_name})\n"
                                  f"  // 正确：先在组件外定义全局 @Builder\n"
                                  f"  @Builder\n"
                                  f"  function {builder_name}(...) {{ ... }}\n"
                                  f"  // 然后使用\n"
                                  f"  {func_name}({builder_name})",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式基本语法/组件扩展/wrapBuilder：封装全局@Builder.md"
                ))

    def detect_storage_decorator_misuse(self):
        """检测持久化存储装饰器使用规范：
        R-A/R-B: 不能与 public/protected 同时使用（编译告警）
        R-C: 不支持装饰 Function 类型变量（运行时错误）
        R-D: 必须本地初始化（缺少默认值）
        """
        STORAGE_DECORATORS = frozenset({
            'StorageProp', 'StorageLink', 'LocalStorageProp', 'LocalStorageLink'
        })
        # 匹配完整装饰器（含 key 参数），确保 m.end() 在闭括号之后
        decorator_re = re.compile(
            r'@(StorageProp|StorageLink|LocalStorageProp|LocalStorageLink)\s*\([^)]*\)'
        )
        # 关键字黑名单，避免误匹配控制流关键字
        keyword_blacklist = frozenset({
            'if', 'for', 'while', 'switch', 'else', 'return',
            'class', 'interface', 'function', 'constructor', 'catch', 'try'
        })
        lines = self.parser.code_lines
        n = len(lines)

        for i, line in enumerate(lines):
            m = decorator_re.search(line)
            if not m:
                continue
            decorator_name = m.group(1)

            # 找到字段声明行：去掉本行装饰器后若仍有内容则在同一行，否则在下一行
            after_decorator = line[m.end():]
            # 去除行内其余 @Xxx(...) 装饰器后检查是否还有字段声明
            remaining_no_dec = re.sub(r'@\w+(?:\([^)]*\))?\s*', '', after_decorator).strip()
            if not remaining_no_dec:
                # 装饰器单独一行，字段在后续行（跳过其他装饰器行）
                field_line_idx = i + 1
                while field_line_idx < n and re.match(r'\s*@', lines[field_line_idx]):
                    field_line_idx += 1
                if field_line_idx >= n:
                    continue
                field_line = lines[field_line_idx]
            else:
                field_line = line
                field_line_idx = i

            # R-A/R-B: 检测 public/protected（在装饰器行或字段行上）
            context = line + (' ' + lines[i + 1] if i + 1 < n else '')
            acc_m = re.search(r'\b(public|protected)\b', context)
            if acc_m:
                access_mod = acc_m.group(1)
                self.issues.append(CodeIssue(
                    id=RuleID.STORAGE_DECORATOR_MISUSE,
                    severity=Severity.WARNING.value,
                    category="ArkUI 装饰器限制",
                    title=f"@{decorator_name} 不能与 {access_mod} 同时使用",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=m.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"@{decorator_name} 的初始化规则为不可被外部初始化，"
                                f"与 `{access_mod}` 修饰符语义冲突，会产生编译告警。",
                    fix_suggestion=f"移除 `{access_mod}` 修饰符，存储装饰器变量由框架管理，不应被外部初始化：\n"
                                  f"  // 错误：{access_mod} @{decorator_name}('key') field: Type = value\n"
                                  f"  // 正确：@{decorator_name}('key') field: Type = value",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式基本语法/自定义组件/自定义组件成员属性访问限定符使用限制.md"
                ))

            # 提取字段声明（去除行内其他 @Xxx(...) 装饰器以免干扰字段名提取）
            field_decl_cleaned = re.sub(r'@\w+(?:\([^)]*\))?\s*', '', field_line)
            field_m = re.search(r'(\w+)\s*:\s*([^=;\n{]+)', field_decl_cleaned)
            if not field_m:
                continue
            field_name = field_m.group(1)
            if field_name in keyword_blacklist:
                continue
            field_type = field_m.group(2).strip()

            # R-C: Function 类型（Function 关键字或函数签名 (...) => ...）
            if re.search(r'\bFunction\b', field_type) or '=>' in field_type:
                self.issues.append(CodeIssue(
                    id=RuleID.STORAGE_DECORATOR_MISUSE,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title=f"@{decorator_name} 不支持装饰 Function 类型变量",
                    file_path=str(self.parser.file_path),
                    line_number=field_line_idx,
                    column_number=field_m.start(),
                    code_snippet=self.parser.get_snippet(field_line_idx),
                    description=f"@{decorator_name} 不支持装饰 Function 类型的变量 `{field_name}`，"
                                f"框架会抛出运行时错误。",
                    fix_suggestion=f"不要使用 @{decorator_name} 装饰 Function 类型变量。\n"
                                  f"如需回调，可将函数存在普通状态变量或通过参数传递。",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V1）/管理应用拥有的状态/AppStorage：应用全局的UI状态存储.md"
                ))

            # R-D: 缺少本地初始化（字段声明后无 = value）
            after_type = field_decl_cleaned[field_m.end():]
            has_init = bool(re.search(r'=\s*\S', after_type))
            # 检查下一行是否有初始化赋值（多行声明情况）
            if not has_init and field_line_idx + 1 < n:
                next_line = lines[field_line_idx + 1].strip()
                if next_line.startswith('='):
                    has_init = True
            # 检查字段行本身是否包含 = value（包括 field_decl_cleaned 以外的部分）
            if not has_init and '=' in field_line:
                has_init = True
            if not has_init:
                self.issues.append(CodeIssue(
                    id=RuleID.STORAGE_DECORATOR_MISUSE,
                    severity=Severity.CRITICAL.value,
                    category="ArkUI 装饰器限制",
                    title=f"@{decorator_name} 变量必须提供本地初始值",
                    file_path=str(self.parser.file_path),
                    line_number=field_line_idx,
                    column_number=field_m.start(),
                    code_snippet=self.parser.get_snippet(field_line_idx),
                    description=f"@{decorator_name} 装饰的变量 `{field_name}` 必须本地初始化。"
                                f"若 AppStorage/LocalStorage 中不存在对应 key，则用该初始值初始化并存入。",
                    fix_suggestion=f"为变量提供初始值：\n"
                                  f"  // 错误：@{decorator_name}('key') {field_name}: {field_type}\n"
                                  f"  // 正确：@{decorator_name}('key') {field_name}: {field_type} = <初始值>",
                    reference_doc="arkts_code_check_references/应用框架/ArkUI（方舟UI框架）/UI开发 (ArkTS声明式开发范式)/学习UI范式状态管理/状态管理（V1）/管理应用拥有的状态/AppStorage：应用全局的UI状态存储.md"
                ))
