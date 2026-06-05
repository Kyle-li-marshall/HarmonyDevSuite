#!/usr/bin/env python3
"""类型系统违规检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class TypeSystemDetector:
    """类型系统违规检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有类型系统检测"""
        self.detect_any_type()
        self.detect_var_declaration()
        self.detect_forbidden_globals()
        self.detect_missing_type_annotations()
        self.detect_const_reassignment()
        self.detect_uninitialized_fields()
        self.detect_nullable_return_mismatch()
        self.detect_missing_generic_params()
        self.detect_this_type_usage()
        self.detect_interface_static_members()
        self.detect_symbol_type()
        self.detect_computed_property_name()
        self.detect_function_overload_conflict()
        self.detect_abstract_class_instantiation()
        self.detect_private_member_access()
        self.detect_undefined_type()
        self.detect_arguments_usage()
        self.detect_nullable_return_without_annotation()
        self.detect_class_property_syntax_in_method()
        return self.issues

    def detect_any_type(self):
        """检测 any 类型（仅限 .ets 文件，.ts 文件允许使用 any）"""
        # .ts 文件允许使用 any，仅对 .ets 文件检测
        if str(self.parser.file_path).endswith('.ts'):
            return
        pattern = r':\s*any\b|<any>|\bany\[\]|[=,]\s*any\b|\bextends\s+any\b|\bas\s+any\b'
        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(pattern, line)
            for match in matches:
                self.issues.append(CodeIssue(
                    id=RuleID.ANY_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 any 类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 禁止 `any` 类型以保证静态类型安全。所有变量、参数和返回值必须有明确的类型声明。",
                    fix_suggestion="使用具体类型或接口替代 any。例如：string、number、自定义接口等。",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

    def detect_var_declaration(self):
        """检测 var 声明（仅限 .ets 文件，.ts 文件允许使用 var）"""
        if str(self.parser.file_path).endswith('.ts'):
            return
        pattern = r'\bvar\s+\w+'
        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(pattern, line)
            for match in matches:
                self.issues.append(CodeIssue(
                    id=RuleID.VAR_DECLARATION,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用 var 声明",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 仅支持 `let` 和 `const` 声明，不支持 `var`。",
                    fix_suggestion="将 var 替换为 let（可变变量）或 const（常量）。",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

    def detect_forbidden_globals(self):
        """检测禁用的全局对象"""
        # eval / with / Proxy 完全禁止
        forbidden = ['eval', 'with', 'Proxy']
        for keyword in forbidden:
            pattern = rf'\b{keyword}\b'
            for i, line in enumerate(self.parser.code_lines):
                if re.search(pattern, line):
                    self.issues.append(CodeIssue(
                        id=RuleID.FORBIDDEN_GLOBALS,
                        severity=Severity.CRITICAL.value,
                        category="禁用特性",
                        title=f"禁止使用 {keyword}",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=line.find(keyword),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"ArkTS 禁止使用 `{keyword}` 全局对象或语句。",
                        fix_suggestion=f"移除 {keyword} 的使用，采用替代方案。",
                        reference_doc="arkts_code_check_indexes/language-rules-index.md"
                    ))

        # Reflect 部分支持：仅允许 Reflect.get / Reflect.set / Reflect.has / Reflect.ownKeys
        # 禁止：Reflect.apply、Reflect.construct 及其他所有动态方法
        REFLECT_ALLOWED = {'get', 'set', 'has', 'ownKeys'}
        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(r'\bReflect\.(\w+)\s*\(', line):
                method = match.group(1)
                if method in REFLECT_ALLOWED:
                    continue  # 允许的基础属性操作
                self.issues.append(CodeIssue(
                    id=RuleID.FORBIDDEN_GLOBALS,
                    severity=Severity.CRITICAL.value,
                    category="禁用特性",
                    title="禁止使用 Reflect",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 禁止使用 `Reflect.{method}()`。\n"
                                "仅允许 Reflect.get / Reflect.set / Reflect.has 基础属性操作。\n"
                                "Reflect.apply / Reflect.construct 等动态方法破坏静态类型检查。",
                    fix_suggestion="使用静态属性访问替代：obj.prop 代替 Reflect.get()，\n"
                                  "工厂方法替代 Reflect.construct()，直接调用替代 Reflect.apply()。",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

    def detect_missing_type_annotations(self):
        """检测缺失类型注解"""
        # 控制结构关键字，避免误报
        control_keywords = {'if', 'for', 'while', 'switch', 'catch', 'else', 'do', 'try'}

        for i, line in enumerate(self.parser.code_lines):
            # 1. 具名函数声明：function foo(x, y)
            func_pattern = r'function\s+\w+\s*\(([^)]*)\)'
            for match in re.finditer(func_pattern, line):
                params = match.group(1)
                if params and ':' not in params:
                    self.issues.append(CodeIssue(
                        id=RuleID.MISSING_PARAM_TYPE,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="函数参数缺失类型注解",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description="函数参数必须声明类型。",
                        fix_suggestion="为所有参数添加类型注解，例如：function foo(x: number, y: string)",
                        reference_doc="arkts_code_check_indexes/language-rules-index.md"
                    ))

            # 2. 箭头函数：const foo = (x, y) => 或 (x, y) =>
            arrow_pattern = r'\(([^)]+)\)\s*=>'
            for match in re.finditer(arrow_pattern, line):
                params = match.group(1)
                # 排除嵌套调用误匹配，如 .onClick(() => {  捕获到的 params 含 (
                if ':' in params or '(' in params:
                    continue
                # 排除回调上下文：(params) => 前一个有效字符为 ( 或 ,
                # ArkTS 允许回调参数类型由泛型推断，如 arr.forEach((item) => {})
                prefix = line[:match.start()].rstrip()
                if prefix and prefix[-1] in ('(', ','):
                    continue  # 回调参数，类型由调用上下文推断，合法省略

                # 排除多行函数调用中的回调参数：(params) => 独立成行时
                # 如 sendRequest(\n  request,\n  (response) => {
                # 上一非空行以 , 或 ( 结尾，说明在多行调用的参数位置，类型可由签名推断
                if not prefix:
                    _in_multiline_call = False
                    for k in range(i - 1, max(-1, i - 5), -1):
                        prev = self.parser.code_lines[k].rstrip()
                        if prev:
                            if prev[-1] in (',', '('):
                                _in_multiline_call = True
                            break
                    if _in_multiline_call:
                        continue

                # 排除类型声明上下文：xxx: SomeType = (params) =>
                # 如果前面有类型声明（: 后面有类型），则参数类型由声明推断
                if re.search(r':\s*[\w<>\[\]|&?.\s]+\s*=\s*$', prefix):
                    continue  # 类型已在声明中定义

                # 排除接口/类型别名赋值：xxx: InterfaceName = (params) =>
                # 检查是否有 = 前的类型声明
                if '=' in prefix:
                    # 查找 = 前面的类型声明
                    eq_pos = prefix.rfind('=')
                    before_eq = prefix[:eq_pos].rstrip()
                    if ':' in before_eq:
                        # 有类型声明
                        continue
                    # 如果 = 前面是属性访问（this.xxx 或 obj.xxx），属性的类型通常已声明
                    # TypeScript/ArkTS 可以从属性声明推断回调参数类型
                    if re.search(r'[\w\])\?]\.\w+\s*$', before_eq):
                        continue  # 属性赋值，参数类型可由属性类型推断

                # 排除对象属性回调：{ onClick: (item) => ... } 或 { handler: (e) => ... }
                # 如果前缀以 : 结尾，说明是对象属性值，类型可能由接口定义
                if prefix.endswith(':'):
                    continue

                # 检查是否在对象字面量属性值位置
                # 向前查找，如果遇到 { 且中间没有遇到 }，说明在对象字面量中
                in_object_literal = False
                brace_balance = 0
                for ch in reversed(prefix):
                    if ch == '}':
                        brace_balance += 1
                    elif ch == '{':
                        if brace_balance == 0:
                            in_object_literal = True
                            break
                        brace_balance -= 1

                if in_object_literal:
                    continue  # 对象属性回调，类型可能由接口定义

                self.issues.append(CodeIssue(
                    id=RuleID.MISSING_PARAM_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="箭头函数参数缺失类型注解",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="箭头函数参数必须声明类型。",
                    fix_suggestion="为所有参数添加类型注解，例如：const foo = (x: number, y: string) => {}",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

            # 3. 类方法定义：methodName(x, y) { 或 methodName(x, y): ReturnType {
            method_pattern = r'^\s*(?:(?:private|protected|public|static|async|override|abstract)\s+)*(\w+)\s*\(([^)]*)\)\s*(?::\s*[\w<>\[\]|?. ]+)?\s*\{'
            method_match = re.match(method_pattern, line)
            if method_match:
                method_name = method_match.group(1)
                params = method_match.group(2)
                # 排除 UI 组件调用（PascalCase 命名）
                # 组件如 Swiper, Scroll, List, Column, Row 等以大写字母开头
                if method_name[0].isupper():
                    continue  # UI 组件调用，不是方法定义
                # 排除参数中包含注释的情况（如 methodName(/* comment */ value)）
                # 去除参数中的行内注释后再检查
                params_clean = re.sub(r'/\*[^*]*\*/', '', params).strip()
                if not params_clean:
                    continue  # 参数被注释覆盖，不是真正的无类型参数
                # 排除对象字面量方法定义（如 { handler(e) { } }）
                # 检查此行前面是否在对象字面量上下文中（前一行以 , 结尾，或以 { 结尾且非 class/interface 声明）
                if i > 0:
                    prev_stripped = self.parser.code_lines[i - 1].rstrip()
                    if prev_stripped and prev_stripped[-1] == ',':
                        # 逗号后是对象字面量的下一个方法
                        continue
                    if prev_stripped and prev_stripped[-1] == '{':
                        # { 结尾可能是对象字面量开始，但也可能是 class/interface 体
                        # 排除 class/interface 声明行
                        if not re.search(r'\b(class|interface|struct)\b', prev_stripped):
                            continue
                if method_name not in control_keywords and params_clean and ':' not in params_clean:
                    self.issues.append(CodeIssue(
                        id=RuleID.MISSING_PARAM_TYPE,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="类方法参数缺失类型注解",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=method_match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"类方法 `{method_name}` 的参数必须声明类型。",
                        fix_suggestion=f"为所有参数添加类型注解，例如：{method_name}(x: number, y: string)",
                        reference_doc="arkts_code_check_indexes/language-rules-index.md"
                    ))

    def detect_const_reassignment(self):
        """检测常量重新赋值（作用域感知）

        注意：需要区分变量重赋值和属性赋值：
        - const x = 1; x = 2;  ← 变量重赋值，应报错
        - const x = 1; obj.x = x;  ← 属性赋值，x 在右侧，不应报错
        - const x = 1; this.x = x;  ← 属性赋值，不应报错
        """
        const_pattern = r'const\s+(\w+)\s*[:=]'
        # 收集所有 const 声明：[(var_name, decl_line), ...]
        const_decls = []
        for i, line in enumerate(self.parser.code_lines):
            # 跳过 for (const item of ...) 循环变量
            if re.search(r'for\s*\(', line):
                continue
            for match in re.finditer(const_pattern, line):
                const_decls.append((match.group(1), i))

        for var_name, decl_line in const_decls:
            # 计算声明行所在的大括号深度
            decl_depth = 0
            for j in range(0, decl_line + 1):
                decl_depth += self.parser.code_lines[j].count('{')
                decl_depth -= self.parser.code_lines[j].count('}')

            # 向后扫描，仅在同一作用域（深度 >= decl_depth）内检测
            current_depth = decl_depth
            reassign_pattern = rf'\b{re.escape(var_name)}\s*=[^=>$]'
            shadow_pattern = rf'(?:const|let|var)\s+{re.escape(var_name)}\b'
            shadow_depth = -1  # 记录遮蔽声明所在深度，-1 表示无遮蔽
            for i in range(decl_line + 1, len(self.parser.code_lines)):
                line = self.parser.code_lines[i]
                current_depth += line.count('{')
                current_depth -= line.count('}')
                # 深度低于声明深度，说明已离开声明所在的块作用域
                if current_depth < decl_depth:
                    break
                # 如果处于被遮蔽的内层作用域中，跳过直到离开该作用域
                if shadow_depth >= 0:
                    if current_depth <= shadow_depth:
                        shadow_depth = -1  # 已离开遮蔽作用域，恢复检测
                    continue
                # 内层作用域出现同名 const/let/var 声明，标记遮蔽
                if re.search(shadow_pattern, line):
                    shadow_depth = current_depth - 1  # 遮蔽在当前深度的块内
                    continue

                # 检查重赋值
                for match in re.finditer(reassign_pattern, line):
                    # 检查是否是属性赋值（xxx.varName = ...）
                    start_pos = match.start()
                    if start_pos > 0:
                        # 检查 varName 前面的字符
                        prefix = line[:start_pos]
                        # 如果前面是 . 或 ? 或 ]，则是属性/索引访问，不是变量重赋值
                        # 例如：this.x = 1, obj?.x = 1, arr[0] = 1
                        prefix_stripped = prefix.rstrip()
                        if prefix_stripped and prefix_stripped[-1] in '.?]\n':
                            continue
                        # 排除类字段声明：行前缀含 private/protected/public/static/readonly/override
                        # 例如：private static readonly TAG = 'value' 不是 const 重赋值
                        if re.search(r'\b(private|protected|public|static|readonly|override)\s*$', prefix_stripped):
                            continue

                    # 排除续行误报：前一行以 ( , + 或模板字符串反引号结尾
                    if i > 0:
                        prev_line = self.parser.code_lines[i - 1].rstrip()
                        if prev_line and prev_line[-1] in '(,+`':
                            continue
                        # 排除模板字符串续行：当前行本身在模板字符串中
                        # 模板字符串续行通常以 ` 开头或包含 ${ 但没有匹配的 `
                        if line.lstrip().startswith('`') or (line.count('`') % 2 == 1):
                            continue

                    # 真正的变量重赋值
                    self.issues.append(CodeIssue(
                        id=RuleID.CONST_REASSIGNMENT,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="禁止 const 常量重新赋值",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"常量 `{var_name}` 在第 {decl_line + 1} 行声明后不允许重新赋值。",
                        fix_suggestion="如果需要修改值，使用 let 声明；如果确实是常量，移除重新赋值操作。",
                        reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                    ))
                    break

    def detect_uninitialized_fields(self):
        """检测未初始化的类字段

        注意：
        1. 仅检测类的直属字段，排除方法参数和嵌套类/对象中的字段
        2. 排除 undefined 类型字段（如 field: undefined 或 field: SomeType | undefined）
        """
        class_pattern = r'\bclass\s+(\w+)'
        # 字段模式：访问修饰符（可选）+ 字段名 + 类型注解 + 可选的分号，且没有初始化
        field_pattern = r'^\s*(private|protected|public)?\s*(\w+):\s*([\w<>\[\]|&\s]+);?\s*$'

        i = 0
        while i < len(self.parser.code_lines):
            line = self.parser.code_lines[i]
            # 跳过 declare class（.d.ets 环境声明，不需要初始化）
            if re.search(r'\bdeclare\s+class\b', line):
                i += 1
                continue
            class_match = re.search(class_pattern, line)

            if class_match:
                class_name = class_match.group(1)
                # 扫描类体
                brace_count = 0
                class_body_start = -1

                for j in range(i, min(i + 500, len(self.parser.code_lines))):
                    if '{' in self.parser.code_lines[j]:
                        if class_body_start == -1:
                            class_body_start = j
                        brace_count += self.parser.code_lines[j].count('{')
                    if '}' in self.parser.code_lines[j]:
                        brace_count -= self.parser.code_lines[j].count('}')
                        if brace_count == 0 and class_body_start != -1:
                            # 找到类结束
                            class_end = j
                            class_body = '\n'.join(self.parser.code_lines[class_body_start:class_end+1])

                            # 提取字段：追踪大括号深度和圆括号深度
                            body_depth = 0
                            paren_depth = 0  # 圆括号深度，用于排除方法参数

                            for k in range(class_body_start, class_end + 1):
                                field_line = self.parser.code_lines[k]
                                pre_depth = body_depth
                                pre_paren_depth = paren_depth

                                # 更新圆括号深度（在更新大括号深度之前）
                                paren_depth += field_line.count('(')
                                paren_depth -= field_line.count(')')
                                # 防止因类声明跨行（如 implements Foo<(params) => void> {）
                                # 导致 paren_depth 出现负值，影响后续方法参数检测
                                if paren_depth < 0:
                                    paren_depth = 0

                                # 更新大括号深度
                                body_depth += field_line.count('{')
                                body_depth -= field_line.count('}')

                                # 仅在行前深度为1（直属 class 体）时检测字段
                                # 且不在圆括号内（排除方法参数）
                                if pre_depth != 1:
                                    continue
                                if pre_paren_depth > 0:
                                    continue

                                # 跳过方法声明行（包含 function 或括号）
                                if re.search(r'\b(function|constructor)\b', field_line):
                                    continue
                                if '(' in field_line and ')' in field_line:
                                    continue

                                field_match = re.match(field_pattern, field_line)
                                if field_match and '=' not in field_line:
                                    field_name = field_match.group(2)
                                    field_type = field_match.group(3).strip()

                                    # 排除 undefined 类型字段
                                    # 1. 类型为 undefined: field: undefined
                                    # 2. 联合类型包含 undefined: field: SomeType | undefined 或 SomeType|undefined
                                    if (field_type == 'undefined' or
                                            '| undefined' in field_type or
                                            'undefined |' in field_type or
                                            '|undefined' in field_type or
                                            'undefined|' in field_type):
                                        continue

                                    # 检查是否在构造函数中初始化
                                    # 同时检查下一行是否有 = 开头（多行初始化）
                                    has_constructor_init = bool(re.search(r'this\.' + re.escape(field_name) + r'\s*=', class_body))
                                    has_next_line_init = False
                                    if k + 1 <= class_end:
                                        next_line = self.parser.code_lines[k + 1].strip()
                                        if next_line.startswith('='):
                                            has_next_line_init = True
                                    # 排除有装饰器的字段（如 @State, @Prop 等已由框架管理初始化）
                                    has_decorator = False
                                    if k > 0:
                                        prev_field_line = self.parser.code_lines[k - 1].strip()
                                        if prev_field_line.startswith('@'):
                                            has_decorator = True
                                    if not has_constructor_init and not has_next_line_init and not has_decorator:
                                        self.issues.append(CodeIssue(
                                            id=RuleID.UNINITIALIZED_FIELD,
                                            severity=Severity.CRITICAL.value,
                                            category="类型系统违规",
                                            title="类字段未初始化",
                                            file_path=str(self.parser.file_path),
                                            line_number=k,
                                            column_number=0,
                                            code_snippet=self.parser.get_snippet(k),
                                            description=f"类 `{class_name}` 的字段 `{field_name}` 必须在声明或构造函数中初始化。",
                                            fix_suggestion=f"在声明时赋值：{field_name}: Type = defaultValue，或在构造函数中初始化：this.{field_name} = value",
                                            reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                                        ))
                            i = class_end
                            break
            i += 1

    def detect_nullable_return_mismatch(self):
        """检测返回类型与 null/undefined 冲突"""
        # 匹配函数定义行，捕获完整返回类型（包含 | null | undefined 等）
        func_pattern = r'function\s+\w+\([^)]*\)\s*:\s*([^{]+)'
        reported_lines = set()  # 去重
        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(func_pattern, line)
            for match in matches:
                return_type = match.group(1).strip().rstrip('{').strip()
                # 如果返回类型已包含 null 或 undefined，跳过
                if 'null' in return_type or 'undefined' in return_type or '?' in return_type:
                    continue
                # 查找函数体中的 return 语句
                brace_count = 0
                for j in range(i, min(i + 100, len(self.parser.code_lines))):
                    func_line = self.parser.code_lines[j]
                    brace_count += func_line.count('{')
                    brace_count -= func_line.count('}')
                    if brace_count == 0 and j > i:
                        break
                    if j in reported_lines:
                        continue
                    # 只检测 return null / return undefined（不检测 return this.xxx）
                    if re.search(r'\breturn\s+(null|undefined)\b', func_line):
                        reported_lines.add(j)
                        self.issues.append(CodeIssue(
                            id=RuleID.NULLABLE_RETURN_MISMATCH,
                            severity=Severity.CRITICAL.value,
                            category="类型系统违规",
                            title="返回类型与 null/undefined 冲突",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=func_line.find('return'),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"函数返回值可能为 null/undefined，但返回类型声明为 `{return_type}`。",
                            fix_suggestion=f"修改返回类型为 `{return_type} | null` 或确保返回值永不为 null。",
                            reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                        ))
                        break

    def detect_missing_generic_params(self):
        """检测缺失泛型参数

        注意：如果变量声明已有泛型类型，则实例化时可以省略泛型参数
        例如：private m: Map<K, V> = new Map()  ← 类型已在声明处指定，不需要检测
        """
        # 检测类型注解中缺失泛型参数（声明时没有泛型）
        type_patterns = [
            (r':\s*Array\b(?!\s*[<.])', 'Array'),   # 排除 Array<T> 和 Array.from()
            (r':\s*Map\b(?!\s*[<.])', 'Map'),        # 排除 Map<K,V> 和 Map.xxx()
            (r':\s*Set\b(?!\s*[<.])', 'Set'),        # 排除 Set<T> 和 Set.xxx()
        ]

        for pattern, type_name in type_patterns:
            for i, line in enumerate(self.parser.code_lines):
                if re.search(pattern, line):
                    self.issues.append(CodeIssue(
                        id=RuleID.MISSING_GENERIC_PARAM,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title=f"{type_name} 缺失泛型类型参数",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=line.find(type_name),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"泛型类型 `{type_name}` 必须提供类型参数。",
                        fix_suggestion=f"使用 `{type_name}<Type>` 指定元素类型，例如：Array<string>、Map<string, number>",
                        reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                    ))

    def detect_this_type_usage(self):
        """检测 this 类型使用

        区分两种 this 使用场景：
        1. this 类型注解（ArkTS 禁止）：clone(): this { ... }
        2. this 值引用（合法）：{ callback: this, }  informationAreaCallback: this,
        """
        pattern = r':\s*this\b'
        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(pattern, line):
                end_pos = match.end()

                # 检查 this 后面的字符
                if end_pos < len(line):
                    next_char = line[end_pos]
                    if next_char in '.[(':  # 属性访问/索引/方法调用 → this 是值
                        continue
                    if next_char == '?':    # this?.xxx 可选链 → this 是值
                        continue
                    # this 后面是 , 或 } 或 ; 或 ) → 很可能是对象字面量的值
                    # 例如：{ callback: this, } 或 callback: this }
                    if next_char in ',};)':
                        continue

                # this 作为类型注解时，通常出现在方法返回类型位置（前面是 )）
                # 或参数类型位置（前面是 identifier 或 ( 或 ,）
                # 关键排除：前面是 identifier + : 且后面是 , 或 } 的是对象字面量值
                colon_pos = match.start()
                before_colon = line[:colon_pos].rstrip()

                # 如果前面是 identifier（对象属性名），判断后面的值是否以 , } ; 结束
                # 这种模式：`propName: this` 往往是对象字面量值
                if re.search(r'\w\s*$', before_colon):
                    # 检查后面是否是值终止符
                    after_this = line[end_pos:].lstrip()
                    if after_this and after_this[0] in ',};)':
                        continue
                    # 如果 this 后面没有任何内容（行尾），也可能是赋值
                    if not after_this or after_this.startswith('//'):
                        continue

                self.issues.append(CodeIssue(
                    id=RuleID.THIS_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 this 类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 this 类型。",
                    fix_suggestion="使用具体的类名或接口名替代 this 类型。",
                    reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                ))

    def detect_interface_static_members(self):
        """检测接口中的静态成员、构造函数等"""
        # 查找所有接口定义
        interface_pattern = r'interface\s+(\w+)(?:\s+extends\s+[\w,\s]+)?\s*\{'

        for i, line in enumerate(self.parser.code_lines):
            match = re.search(interface_pattern, line)
            if match:
                interface_name = match.group(1)
                interface_start = i

                # 扫描接口体
                brace_count = 0
                for j in range(i, min(i + 100, len(self.parser.code_lines))):
                    interface_line = self.parser.code_lines[j]
                    brace_count += interface_line.count('{')
                    brace_count -= interface_line.count('}')

                    # 检测静态成员
                    static_match = re.search(r'\bstatic\s+(\w+)', interface_line)
                    if static_match and j > interface_start:
                        member_name = static_match.group(1)

                        self.issues.append(CodeIssue(
                            id=RuleID.INTERFACE_STATIC,
                            severity=Severity.CRITICAL.value,
                            category="语法规范违规",
                            title="接口中不能包含静态成员",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=static_match.start(),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"接口 `{interface_name}` 中不能包含静态成员 `{member_name}`。",
                            fix_suggestion="将静态成员移到类中定义，或使用命名空间。",
                            reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                        ))

                    # 检测构造函数
                    if re.search(r'\bconstructor\s*\(', interface_line) and j > interface_start:
                        self.issues.append(CodeIssue(
                            id=RuleID.INTERFACE_STATIC,
                            severity=Severity.CRITICAL.value,
                            category="语法规范违规",
                            title="接口中不能包含构造函数",
                            file_path=str(self.parser.file_path),
                            line_number=j,
                            column_number=interface_line.find('constructor'),
                            code_snippet=self.parser.get_snippet(j),
                            description=f"接口 `{interface_name}` 中不能包含构造函数。",
                            fix_suggestion="接口只能声明方法签名，不能包含构造函数。",
                            reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                        ))

                    # 接口结束
                    if brace_count == 0 and j > interface_start:
                        break

    def detect_symbol_type(self):
        """检测 Symbol 类型使用"""
        # 匹配 Symbol 类型声明和使用（需要单词边界，避免匹配含 'Symbol' 子串的标识符）
        # 例如：setHidesAtSymbol() 不应被匹配
        symbol_patterns = [
            r':\s*[Ss]ymbol\b',     # 类型注解: Symbol 或 symbol
            r'\bSymbol\s*\(',       # Symbol() 构造调用（必须有单词边界）
            r'=\s*Symbol\.',        # Symbol.xxx 静态方法
        ]

        for i, line in enumerate(self.parser.code_lines):
            for pattern in symbol_patterns:
                matches = re.finditer(pattern, line)
                for match in matches:
                    self.issues.append(CodeIssue(
                        id=RuleID.SYMBOL_TYPE,
                        severity=Severity.CRITICAL.value,
                        category="类型系统违规",
                        title="禁止使用 Symbol 类型",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description="ArkTS 不支持 Symbol 类型，包括 Symbol()、Symbol.for() 等。",
                        fix_suggestion="使用字符串或数字常量代替 Symbol：\n"
                                      "  // 替换 Symbol\n"
                                      "  const KEY = 'unique_key'; // 使用字符串常量\n"
                                      "  const ID = 1001; // 或使用数字常量",
                        reference_doc="arkts_code_check_indexes/language-rules-index.md"
                    ))

    def detect_computed_property_name(self):
        """检测计算属性名使用"""
        # 排除 .d.ts 声明文件（不是运行代码，允许索引签名等高级类型语法）
        if str(self.parser.file_path).endswith('.d.ts'):
            return

        # 匹配 { [key]: value } 形式的计算属性名
        computed_prop_pattern = r'\{\s*\[([^\]]+)\]\s*:'

        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(computed_prop_pattern, line)
            for match in matches:
                key_expr = match.group(1).strip()

                # 排除 TypeScript 索引签名：{ [key: string]: any } 或 { [key: Type]: Value }
                # 索引签名的括号内含有 ': ' (类型注解)，如 [key: string]
                if ':' in key_expr:
                    continue

                self.issues.append(CodeIssue(
                    id=RuleID.COMPUTED_PROPERTY,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止使用计算属性名",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持计算属性名 `[{key_expr}]`。",
                    fix_suggestion=f"使用字面量属性名或通过索引访问：\n"
                                  f"  // 方案1：使用字面量\n"
                                  f"  const obj = {{ key: value }};\n"
                                  f"  // 方案2：先创建对象再赋值\n"
                                  f"  const obj = {{}};\n"
                                  f"  obj[{key_expr}] = value;",
                    reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                ))

    def detect_function_overload_conflict(self):
        """检测函数/方法重载冲突（相同参数列表）

        优化：
        1. 区分函数声明（重载）和实现
        2. 正确处理可选参数和默认值
        3. 只在声明之间检查冲突，忽略实现
        4. 覆盖顶层函数和类方法重载
        """
        functions = {}

        for i, line in enumerate(self.parser.code_lines):
            func_match = re.search(r'function\s+(\w+)\s*\(([^)]*)\)(?:\s*:\s*(\w+))?\s*([;{])', line)
            if func_match:
                func_name = func_match.group(1)
                func_params = func_match.group(2).strip()
                return_type = func_match.group(3) if func_match.group(3) else 'void'
                ending = func_match.group(4)

                # 跳过函数实现（以 { 结尾），只检查声明（以 ; 结尾）
                is_declaration = ending == ';'

                self._check_overload_conflict(
                    functions, func_name, func_params, return_type,
                    is_declaration, i, func_match.start(),
                    label='函数'
                )

        # 类方法重载扫描
        class_pattern = re.compile(r'\bclass\s+(\w+)')
        method_pattern = re.compile(
            r'^\s*(?:(?:public|private|protected|static|async|override|abstract)\s+)*'
            r'(\w+)\s*\(([^)]*)\)(?:\s*:\s*(\w+(?:\[\])?))?\s*([;{])'
        )
        keyword_blacklist = frozenset({
            'if', 'for', 'while', 'switch', 'else', 'return',
            'class', 'interface', 'function', 'constructor',
            'catch', 'try', 'new', 'throw', 'delete', 'typeof',
        })

        for i, line in enumerate(self.parser.code_lines):
            class_match = class_pattern.search(line)
            if not class_match:
                continue
            class_name = class_match.group(1)
            # 追踪 class body
            brace_count = 0
            body_started = False
            methods = {}

            for j in range(i, min(i + 1000, len(self.parser.code_lines))):
                jline = self.parser.code_lines[j]
                pre_depth = brace_count
                brace_count += jline.count('{')
                brace_count -= jline.count('}')
                if '{' in jline and not body_started:
                    body_started = True
                if brace_count == 0 and body_started:
                    break

                # 仅检测直属 class 层级
                if pre_depth != 1:
                    continue

                m = method_pattern.match(jline)
                if not m:
                    continue
                method_name = m.group(1)
                if method_name in keyword_blacklist:
                    continue

                method_params = m.group(2).strip()
                return_type = m.group(3) if m.group(3) else 'void'
                ending = m.group(4)
                is_declaration = ending == ';'

                self._check_overload_conflict(
                    methods, method_name, method_params, return_type,
                    is_declaration, j, m.start(),
                    label=f'类 `{class_name}` 的方法'
                )

    def _check_overload_conflict(self, registry, name, params_str, return_type,
                                  is_declaration, line_idx, col, label='函数'):
        """通用重载冲突检查（函数和方法共用）"""
        # 提取参数签名（考虑可选参数和默认值）
        param_types = []
        if params_str:
            for param in params_str.split(','):
                param = param.strip()
                if not param:
                    continue
                is_optional = '?' in param or '=' in param
                param_parts = param.replace('?', '').split(':')
                if len(param_parts) >= 2:
                    param_type = param_parts[1].strip().split('=')[0].strip()
                    if is_optional:
                        param_type += '?'
                    param_types.append(param_type)
                else:
                    param_types.append('any')

        param_signature = ','.join(param_types)
        full_signature = f"({param_signature}): {return_type}"

        if name not in registry:
            registry[name] = {
                'declarations': [],
                'implementation': None
            }

        if is_declaration:
            for existing in registry[name]['declarations']:
                if existing['signature'] == full_signature:
                    self.issues.append(CodeIssue(
                        id=RuleID.OVERLOAD_CONFLICT,
                        severity=Severity.CRITICAL.value,
                        category="语法规范违规",
                        title=f"{label}重载不能有相同的参数列表和返回类型",
                        file_path=str(self.parser.file_path),
                        line_number=line_idx,
                        column_number=col,
                        code_snippet=self.parser.get_snippet(line_idx),
                        description=f"{label} `{name}` 的重载签名 `{full_signature}` 与第 {existing['line'] + 1} 行的重载完全相同。\n"
                                   f"重载必须通过参数类型、数量或返回类型来区分。",
                        fix_suggestion=f"修改参数类型、数量或返回类型以区分重载：\n"
                                      f"  {name}(param: string): void;  // 字符串参数\n"
                                      f"  {name}(param: number): string;  // 数字参数，返回字符串\n"
                                      f"  {name}(param1: string, param2?: number): void;  // 可选第二参数",
                        reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                    ))

            registry[name]['declarations'].append({
                'signature': full_signature,
                'line': line_idx
            })
        else:
            registry[name]['implementation'] = {
                'line': line_idx
            }

    def detect_abstract_class_instantiation(self):
        """检测抽象类实例化"""
        # 第一步：收集所有抽象类
        abstract_classes = set()
        for i, line in enumerate(self.parser.code_lines):
            if 'abstract class' in line:
                class_match = re.search(r'abstract\s+class\s+(\w+)', line)
                if class_match:
                    abstract_classes.add(class_match.group(1))

        # 第二步：检查 new 关键字使用
        for i, line in enumerate(self.parser.code_lines):
            new_match = re.search(r'new\s+(\w+)\s*\(', line)
            if new_match:
                class_name = new_match.group(1)
                if class_name in abstract_classes:
                    self.issues.append(CodeIssue(
                        id=RuleID.ABSTRACT_INSTANTIATION,
                        severity=Severity.CRITICAL.value,
                        category="语法规范违规",
                        title="抽象类不能被实例化",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=new_match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"抽象类 `{class_name}` 不能使用 new 关键字实例化。",
                        fix_suggestion=f"创建一个继承自 `{class_name}` 的具体类：\n"
                                      f"  class Concrete{class_name} extends {class_name} {{\n"
                                      f"    // 实现抽象方法\n"
                                      f"  }}\n"
                                      f"  const instance = new Concrete{class_name}();",
                        reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                    ))

    def detect_private_member_access(self):
        """检测 private 成员越界访问（优化版：降低误报）"""
        # 第一步：收集类的 private 成员和类的作用域范围
        class_info = {}
        current_class = None
        class_start = -1
        class_end = -1
        brace_depth = 0

        for i, line in enumerate(self.parser.code_lines):
            # 检测类定义
            class_match = re.search(r'\bclass\s+(\w+)', line)
            if class_match:
                # 保存前一个类的结束位置
                if current_class and class_start >= 0:
                    class_info[current_class]['end'] = i - 1

                current_class = class_match.group(1)
                class_start = i
                brace_depth = 0
                class_info[current_class] = {
                    'start': i,
                    'end': -1,
                    'private_members': []
                }

            # 跟踪大括号（确定类的范围）
            if current_class:
                brace_depth += line.count('{')
                brace_depth -= line.count('}')

                # 类结束
                if brace_depth == 0 and i > class_start:
                    class_info[current_class]['end'] = i
                    current_class = None

                # 检测 private 成员（只在类内部）
                elif brace_depth > 0:
                    private_match = re.search(r'\bprivate\s+(\w+)\s*[:=(]', line)
                    if private_match:
                        member_name = private_match.group(1)
                        class_info[current_class]['private_members'].append(member_name)

        # 第二步：检查成员访问（只在类外部检查）
        for i, line in enumerate(self.parser.code_lines):
            # 检测成员访问 obj.member
            access_matches = re.finditer(r'(\w+)\.(\w+)', line)
            for match in access_matches:
                obj_name = match.group(1)
                member_name = match.group(2)

                # 跳过 this. 访问（类内部访问总是合法的）
                if obj_name == 'this':
                    continue

                # 跳过常见的合法访问（console, Math, JSON 等）
                if obj_name in ['console', 'Math', 'JSON', 'Object', 'Array', 'String', 'Number']:
                    continue

                # 检查是否在任何类的内部
                in_any_class = False
                current_owner_class = None
                for class_name, info in class_info.items():
                    if info['start'] <= i <= info['end']:
                        in_any_class = True
                        current_owner_class = class_name
                        break

                # 检查是否访问了某个类的 private 成员
                for class_name, info in class_info.items():
                    if member_name in info['private_members']:
                        # 如果在当前类内部访问自己的private成员，跳过（合法）
                        if in_any_class and current_owner_class == class_name:
                            continue

                        # 简化判断：只要是类外或其他类内访问private成员都报告
                        # 但要排除一些明显的误报场景
                        # 1. 跳过API调用风格的访问（如 execute, set, get 等）
                        common_method_names = {'execute', 'set', 'get', 'push', 'pop', 'add', 'remove',
                                              'update', 'delete', 'create', 'find', 'filter', 'map',
                                              'stringify', 'parse', 'random', 'substring', 'toUpperCase',
                                              'toLowerCase', 'trim', 'split', 'join'}
                        if member_name in common_method_names:
                            continue

                        # 2. 检查是否有明确的 new ClassName() 模式在附近
                        # 向上查找最近的20行，看是否有这个类的实例化
                        found_instantiation = False
                        start_scan = max(0, i - 20)
                        for j in range(start_scan, i + 1):
                            if f'new {class_name}()' in self.parser.code_lines[j] and obj_name in self.parser.code_lines[j]:
                                found_instantiation = True
                                break

                        # 如果找到实例化，说明很可能是该类的实例
                        # 或者变量名暗示了类型（如 service 可能是 UserService）
                        is_likely_instance = (
                            found_instantiation or
                            class_name.lower() in obj_name.lower() or
                            obj_name.lower() in class_name.lower() or
                            any(word in obj_name.lower() for word in class_name.lower().split('_'))
                        )

                        # 3. 查找 obj_name 的类型注解，排除"对象实际是其他类型"的误报
                        # 如 controller: TestNodeController2 → TestNodeController2 没有该私有成员则跳过
                        if is_likely_instance:
                            type_override_skip = False
                            scan_start3 = max(0, i - 50)
                            for j in range(scan_start3, i + 1):
                                scan_line = self.parser.code_lines[j]
                                type_match = re.search(
                                    rf'\b{re.escape(obj_name)}\s*:\s*(\w+)', scan_line
                                )
                                if type_match:
                                    declared_type = type_match.group(1)
                                    if declared_type == class_name:
                                        break  # 确认是该类，保持 is_likely_instance
                                    elif declared_type in class_info:
                                        if member_name not in class_info[declared_type]['private_members']:
                                            type_override_skip = True  # 实际类型没有该私有成员
                                    else:
                                        type_override_skip = True  # 声明为未知类型，保守跳过
                                    break
                            if type_override_skip:
                                continue

                        if is_likely_instance:
                            self.issues.append(CodeIssue(
                                id=RuleID.PRIVATE_ACCESS,
                                severity=Severity.CRITICAL.value,
                                category="访问控制违规",
                                title=f"在类外访问了 private 成员",
                                file_path=str(self.parser.file_path),
                                line_number=i,
                                column_number=match.start(),
                                code_snippet=self.parser.get_snippet(i),
                                description=f"可能在类外访问了 `{class_name}` 的 private 成员 `{member_name}`（通过 `{obj_name}`）。\n"
                                           f"Private 成员只能在类内部访问。",
                                fix_suggestion=f"private 成员只能在类内部访问。建议：\n"
                                              f"  1. 将 `{member_name}` 改为 public 或 protected\n"
                                              f"  2. 在 `{class_name}` 中提供 getter 方法：\n"
                                              f"     public get{member_name.capitalize()}() {{ return this.{member_name}; }}",
                                reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                            ))
                            break  # 找到一个就停止

    def detect_undefined_type(self):
        """检测 undefined 独立类型注解的使用"""
        # ArkTS 中 undefined 可用于联合类型（string | undefined），
        # 但不建议用作独立类型注解（: undefined）或泛型参数（<undefined>）
        pattern = r':\s*undefined\b|<undefined>'

        for i, line in enumerate(self.parser.code_lines):
            # 排除 typeof 检查（typeof x === 'undefined'）
            if 'typeof' in line and 'undefined' in line:
                continue

            # 排除三元表达式的 else 分支（condition ? value : undefined）
            # `: undefined` 是三元运算符的 false 分支，不是类型注解
            # 修复：三元表达式的 true 分支可能包含 : (如对象字面量 {a: 1})，
            # 因此不能使用 [^:]* 来限制 ? 和 : 之间的内容
            # 简单策略：如果当前行有 ? 在 undefined 之前，认为是三元表达式
            if re.search(r'\?', line[:line.rfind('undefined') if 'undefined' in line else 0]):
                continue

            # 排除多行三元表达式：当前行以 `: undefined` 开头（false 分支独占一行）
            stripped = line.lstrip()
            if stripped.startswith(': undefined') or stripped.startswith(':undefined'):
                # 检查前一行是否有 ? 或者是三元真值分支
                if i > 0:
                    prev_line = self.parser.code_lines[i - 1].rstrip()
                    # 如果前一行以 ? 开头或结尾，是多行三元
                    if prev_line.endswith('?') or prev_line.lstrip().startswith('?'):
                        continue
                    # 如果前一行以 } 结尾（三元 true 分支的对象字面量闭合），也是多行三元
                    if prev_line.endswith('}'):
                        continue

            # 排除行内多行三元：`} : undefined`（三元 true 分支关闭后的 false 分支）
            if re.search(r'[})]\s*:\s*undefined\b', line):
                # 回溯查找是否有 ? 在之前的行
                for k in range(max(0, i - 10), i):
                    if '?' in self.parser.code_lines[k]:
                        break
                else:
                    k = -1
                if k >= 0 and '?' in self.parser.code_lines[k]:
                    continue

            # 排除对象字面量中 undefined 作为值（key: undefined,  key: undefined}）
            if re.search(r'\w+\s*:\s*undefined\s*[,}\n]', line):
                continue
            # 额外排除行尾的 undefined 值（对象字面量最后一个属性）
            if re.search(r'\w+\s*:\s*undefined\s*$', line.rstrip()):
                continue

            matches = re.finditer(pattern, line)
            for match in matches:
                # 排除联合类型：undefined | Type 或 Type | undefined
                start = match.start()
                end = match.end()
                before = line[:start].rstrip()
                after = line[end:].lstrip()

                # undefined | xxx 或 xxx | undefined → 联合类型，合法
                if before.endswith('|') or (after and after[0] == '|'):
                    continue

                # = undefined → 值赋值，不是类型注解
                if before.endswith('='):
                    continue

                # 再次检查：如果行中有 ? 在这个 match 之前，是三元表达式
                if '?' in line[:start]:
                    continue

                # 排除 throw stub 场景：参数类型为 undefined 但方法体只有 throw
                # 如：gson(gson: undefined) { throw new Error("Method not implemented.") }
                # 这是接口存根实现，undefined 参数类型由接口定义决定
                if '(' in line[:start]:  # undefined 在括号内，可能是参数类型
                    is_stub = False
                    for k in range(i + 1, min(i + 6, len(self.parser.code_lines))):
                        next_stripped = self.parser.code_lines[k].strip()
                        if not next_stripped or next_stripped in ('{', '}'):
                            continue  # 跳过空行和单独的括号行
                        if next_stripped.startswith('throw'):
                            is_stub = True
                        break  # 遇到第一个有实质内容的行就停止
                    if is_stub:
                        continue

                self.issues.append(CodeIssue(
                    id=RuleID.UNDEFINED_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 undefined 独立类型注解",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="不建议将 `undefined` 作为独立类型注解（如 `: undefined`）。\n"
                                "注：`string | undefined` 联合类型在 ArkTS 中是合法的。",
                    fix_suggestion="将独立 undefined 类型替换为：\n"
                                  "  - 函数无返回值：void\n"
                                  "  - 可空变量：T | null\n"
                                  "  - 可选参数/属性：param?: T",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

    def detect_arguments_usage(self):
        """检测 arguments 对象的使用"""
        # ArkTS 不支持 arguments 对象，应使用剩余参数
        pattern = r'\barguments\b'

        for i, line in enumerate(self.parser.code_lines):
            # 排除注释行（字符串内容已由 code_lines 剥除，无需额外处理）
            stripped = line.strip()
            if stripped.startswith('//') or stripped.startswith('*'):
                continue

            matches = re.finditer(pattern, line)
            for match in matches:
                self.issues.append(CodeIssue(
                    id=RuleID.ARGUMENTS_USAGE,
                    severity=Severity.CRITICAL.value,
                    category="禁用特性",
                    title="禁止使用 arguments 对象",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持 `arguments` 对象，应使用剩余参数 (...args)。",
                    fix_suggestion="使用剩余参数语法：\n"
                                  "  function sum(...numbers: number[]): number {\n"
                                  "    return numbers.reduce((a, b) => a + b, 0);\n"
                                  "  }",
                    reference_doc="arkts_code_check_indexes/language-rules-index.md"
                ))

    def detect_nullable_return_without_annotation(self):
        """检测可空返回值缺少明确类型注解

        注意：需要排除嵌套类/函数中的 return 语句
        """
        # 查找有 return null/undefined 但函数无明确类型注解的情况

        for i, line in enumerate(self.parser.code_lines):
            # 查找函数定义
            func_match = re.search(r'function\s+(\w+)\s*\(([^)]*)\)(?:\s*:\s*([^{]+))?\s*\{', line)
            if func_match:
                func_name = func_match.group(1)
                return_type = func_match.group(3)

                # 如果没有返回类型注解，查找函数体中的 return 语句
                if not return_type:
                    # 扫描函数体
                    # 计算函数定义行的大括号增量（函数行本身可能有 {）
                    brace_count = line.count('{') - line.count('}')
                    has_null_return = False

                    for j in range(i, min(i + 100, len(self.parser.code_lines))):
                        if j > i:
                            func_line = self.parser.code_lines[j]
                        else:
                            func_line = line

                        # 在检测 return 之前检查当前深度
                        # 只在函数直接作用域内（brace_count == 1）检测 return
                        # 排除嵌套类/函数/方法中的 return（brace_count > 1）
                        if brace_count == 1 and re.search(r'\breturn\s+(null|undefined)\b', func_line):
                            has_null_return = True
                            break

                        if j > i:
                            brace_count += func_line.count('{')
                            brace_count -= func_line.count('}')

                        if brace_count == 0 and j > i:
                            break

                    if has_null_return:
                        self.issues.append(CodeIssue(
                            id=RuleID.NULLABLE_RETURN_NO_ANNOTATION,
                            severity=Severity.CRITICAL.value,
                            category="类型系统违规",
                            title="可空返回值缺少明确类型注解",
                            file_path=str(self.parser.file_path),
                            line_number=i,
                            column_number=0,
                            code_snippet=self.parser.get_snippet(i),
                            description=f"函数 `{func_name}` 返回 null/undefined 但缺少明确的类型注解。",
                            fix_suggestion=f"添加类型注解：\n"
                                          f"  function {func_name}(...): ReturnType | null {{\n"
                                          f"    // ...\n"
                                          f"  }}",
                            reference_doc="arkts_code_check_indexes/language-rules-index.md"
                        ))

    def detect_class_property_syntax_in_method(self):
        """检测方法/函数体内使用类属性声明语法

        错误示例:
          myMethod() {
            count: number = 0;  // 应该用 let count: number = 0;
          }

        排除场景:
          1. 类体内的属性声明（合法）
          2. 对象字面量内部 { key: value }
          3. 三元表达式 condition ? a : b
          4. 标签语句 label: statement
          5. switch case
          6. 函数参数列表中的类型注解
        """
        # 匹配模式: identifier: Type = value
        # Type 必须是类型表达式（首字母大写或基本类型）
        type_pattern = re.compile(
            r'^\s*(\w+)\s*:\s*('
            r'[A-Z]\w*'  # PascalCase 类型
            r'|string|number|boolean|void|any|null|undefined|never|unknown|object|bigint|symbol|Object'
            r')'
            r'(\s*[<|&]|\s*\[\s*\]|'  # 泛型/联合/交叉/数组
            r'\s*=\s*[^=])'  # 或直接赋值（排除 ==）
        )

        # 类/结构体模式
        class_struct_pattern = re.compile(r'\b(class|struct)\s+\w+')

        # interface 模式
        interface_pattern = re.compile(r'\binterface\s+\w+')

        lines = self.parser.code_lines
        n = len(lines)

        # 状态追踪：使用简单的深度计数
        brace_depth = 0  # 大括号深度
        paren_depth = 0  # 圆括号深度
        bracket_depth = 0  # 方括号深度

        in_class = False  # 是否在类体内（brace_depth == 1 且刚进入类）
        class_body_start_depth = -1  # 类体开始时的 brace_depth

        # 函数体追踪：记录进入函数体时的 brace_depth
        function_start_depths = set()  # 存储函数体开始时的 brace_depth

        # interface 追踪：记录进入 interface 定义时的 brace_depth
        interface_depths = set()  # 存储interface开始时的 brace_depth

        for i, line in enumerate(lines):
            stripped = line.strip()

            # 跳过空行和注释
            if not stripped or stripped.startswith('//') or stripped.startswith('/*') or stripped.startswith('*'):
                continue

            # 检测类定义
            if class_struct_pattern.search(line):
                # 标记：下一个 { 是类体开始
                class_body_start_depth = brace_depth + 1

            # 检测 interface 定义
            if interface_pattern.search(line):
                # 标记：下一个 { 是 interface 体开始
                interface_depths.add(brace_depth + 1)

            # 逐字符追踪深度（在检测之前更新）
            pre_brace = brace_depth
            pre_paren = paren_depth

            for ch in line:
                if ch == '{':
                    brace_depth += 1
                elif ch == '}':
                    brace_depth -= 1
                    if brace_depth < class_body_start_depth:
                        class_body_start_depth = -1  # 离开类体
                    # 离开 interface 体
                    if brace_depth + 1 in interface_depths:
                        interface_depths.discard(brace_depth + 1)
                elif ch == '(':
                    paren_depth += 1
                elif ch == ')':
                    paren_depth -= 1
                elif ch == '[':
                    bracket_depth += 1
                elif ch == ']':
                    bracket_depth -= 1

            # 检测函数体开始：) { 或 => { 模式
            # 使用更新后的深度判断
            if brace_depth > pre_brace:
                # 有新的 { 进入
                # 检查是否是函数体
                before_braces = line[:line.find('{')].rstrip() if '{' in line else ''
                is_func_body = re.search(r'\)\s*$', before_braces) or re.search(r'=>\s*$', before_braces)

                if is_func_body:
                    # 排除类属性定义中的箭头函数值
                    # 模式1: propName: Type = ... => (有类型注解)
                    # 模式2: propName = ... => (无类型注解)
                    # 这种情况是在类体层级定义属性，不是在方法体内部
                    # 判断：使用 pre_brace 判断 { 之前是否在类直属层级
                    is_in_class_body = (pre_brace == class_body_start_depth and class_body_start_depth > 0)
                    is_class_prop_arrow_func = re.search(r'\w+\s*:\s*\w.*=\s*[^=]*=>\s*$', before_braces) or \
                                               re.search(r'^\s*\w+\s*=\s*[^=]*=>\s*$', before_braces)
                    if is_in_class_body and is_class_prop_arrow_func:
                        pass  # 这是类属性的箭头函数值，不记录为函数体
                    else:
                        function_start_depths.add(brace_depth)

            # 检测函数体结束
            if brace_depth < pre_brace:
                # 有 } 退出
                if brace_depth + 1 in function_start_depths:
                    function_start_depths.discard(brace_depth + 1)

            # 判断是否在类体内（类直属层级）
            in_class_body = (brace_depth == class_body_start_depth and class_body_start_depth > 0)

            # 判断是否在函数体内
            in_function_body = any(brace_depth >= d for d in function_start_depths)

            # 判断是否在 interface 体内
            in_interface = any(brace_depth >= d for d in interface_depths)

            # 判断是否在参数列表中（使用更新前的括号深度）
            # pre_paren > 0 说明当前行开始时就在参数列表中
            # 或者当前行包含 ( 但不包含闭合的 )
            in_parameter_list = pre_paren > 0 or (paren_depth > 0)

            # 只在函数体内检测，不在类体内，不在 interface 体内，不在参数列表中
            if in_function_body and not in_class_body and not in_interface and not in_parameter_list:
                # 检测模式: name: Type = value
                match = type_pattern.match(line)
                if match:
                    var_name = match.group(1)
                    type_name = match.group(2)

                    # 额外排除：箭头函数参数列表最后一行
                    # 模式: paramName: Type): ReturnType => { 或 paramName: Type) => {
                    # 这种情况 paren_depth == 0 但实际是在参数列表中
                    if re.search(r'\)\s*:\s*\w+\s*=>\s*\{', line) or re.search(r'\)\s*=>\s*\{', line):
                        continue

                    # 检查是否在 let/const/var 声明上下文
                    has_declaration = False
                    for k in range(max(0, i - 2), i + 1):
                        check_line = lines[k]
                        if re.search(r'\b(let|const|var)\s+$', check_line):
                            has_declaration = True
                            break

                    if not has_declaration:
                        # 排除标签语句
                        after_colon = line[match.end():].strip()
                        if after_colon and not after_colon.startswith('='):
                            label_keywords = ['for', 'while', 'if', 'do', 'switch', '{', '}', 'break', 'continue']
                            if any(after_colon.startswith(kw) for kw in label_keywords):
                                continue

                        # 排除三元表达式
                        before_match = line[:match.start()]
                        if '?' in before_match:
                            continue

                        # 排除 switch case
                        if stripped.startswith('case ') or stripped.startswith('default:'):
                            continue

                        # 排除对象字面量属性（检查前面是否有 , 或 { 在同一行）
                        # 如: { key: value } 或 { a: 1, b: 2 }
                        if re.match(r'^\s*\w+\s*:\s*\w', line):
                            # 检查是否在对象字面量上下文
                            # 向前查找最近的非空行
                            for k in range(i - 1, max(-1, i - 5), -1):
                                prev = lines[k].strip()
                                if prev:
                                    # 如果前一行以 , 或 { 结尾，可能是对象字面量
                                    if prev.endswith(',') or prev.endswith('{'):
                                        # 检查是否是函数调用参数中的对象
                                        if not re.search(r'\(\s*$', prev):
                                            continue  # 跳过检测
                                    break

                        self.issues.append(CodeIssue(
                            id=RuleID.CLASS_PROPERTY_SYNTAX_IN_METHOD,
                            severity=Severity.CRITICAL.value,
                            category="语法规范违规",
                            title="方法/函数体内禁止使用类属性声明语法",
                            file_path=str(self.parser.file_path),
                            line_number=i,
                            column_number=match.start(),
                            code_snippet=self.parser.get_snippet(i),
                            description=f"在方法/函数体内使用了类属性声明语法 `{var_name}: {type_name} = ...`。\n"
                                        f"类属性语法 `name: type = value` 只能在类体内使用，"
                                        f"方法体内应使用 `let` 或 `const` 声明局部变量。",
                            fix_suggestion=f"使用 let 或 const 声明局部变量：\n"
                                          f"  // 错误：{var_name}: {type_name} = ...;\n"
                                          f"  // 正确：let {var_name}: {type_name} = ...;\n"
                                          f"  // 或常量：const {var_name}: {type_name} = ...;",
                            reference_doc="arkts_code_check_indexes/language-rules-index.md"
                        ))
