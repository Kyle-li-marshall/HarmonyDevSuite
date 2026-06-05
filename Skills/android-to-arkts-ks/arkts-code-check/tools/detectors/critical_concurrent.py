#!/usr/bin/env python3
import re
from typing import List
from .base import ArkTSParser, CodeIssue, Severity
from .critical.rule_id import RuleID


class CriticalConcurrentDetector:
    """Critical 级别检测器 - Sendable/TaskPool/Worker 并发限制"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有 CriticalConcurrentDetector 检测"""
        self.detect_sendable_inheritance()
        self.detect_concurrent_closure_access()
        self.detect_sendable_field_initialization()
        self.detect_sendable_non_null_assertion()
        self.detect_worker_export()
        self.detect_commonjs_usage()
        self.detect_sendable_interface_implementation()
        self.detect_sendable_literal_init()
        self.detect_taskpool_decorator_conflict()
        self.detect_sendable_layout_mutation()
        return self.issues

    def detect_sendable_inheritance(self):
        """检测 Sendable 继承限制"""
        # 第一步：提取所有类定义及其 @Sendable 状态
        class_pattern = r'(@Sendable\s+)?class\s+(\w+)(?:\s+extends\s+(\w+))?'
        classes = {}

        for i, line in enumerate(self.parser.code_lines):
            match = re.search(class_pattern, line)
            if match:
                is_sendable = match.group(1) is not None

                # 修复：检查前一行是否有 @Sendable（处理跨行情况）
                if not is_sendable and i > 0:
                    prev_line = self.parser.code_lines[i - 1].strip()
                    if prev_line == '@Sendable':
                        is_sendable = True

                class_name = match.group(2)
                parent_name = match.group(3)

                classes[class_name] = {
                    'sendable': is_sendable,
                    'parent': parent_name,
                    'line': i,
                    'match_start': match.start()
                }

        # 第二步：检查继承关系
        for class_name, info in classes.items():
            if not info['parent']:
                continue

            parent_info = classes.get(info['parent'])
            if not parent_info:
                # 架构限制：单文件分析无法解析 import，跨文件继承的 Sendable 检查
                # 依赖 ArkTS 编译器完成。此处仅检测同文件内的继承关系。
                continue

            # 规则1：Sendable 类不能继承非 Sendable 类
            if info['sendable'] and not parent_info['sendable']:
                self.issues.append(CodeIssue(
                    id=RuleID.SENDABLE_INHERITANCE,
                    severity=Severity.CRITICAL.value,
                    category="Sendable 并发限制",
                    title="Sendable 类不能继承非 Sendable 类",
                    file_path=str(self.parser.file_path),
                    line_number=info['line'],
                    column_number=info['match_start'],
                    code_snippet=self.parser.get_snippet(info['line']),
                    description=f"@Sendable 类 `{class_name}` 不能继承非 Sendable 类 `{info['parent']}`。",
                    fix_suggestion=f"请在父类 `{info['parent']}` 上添加 @Sendable 装饰器，\n"
                                  f"或移除子类 `{class_name}` 的 @Sendable 装饰器。",
                    reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                ))

            # 规则2：非 Sendable 类不能继承 Sendable 类
            if not info['sendable'] and parent_info['sendable']:
                self.issues.append(CodeIssue(
                    id=RuleID.SENDABLE_INHERITANCE,
                    severity=Severity.CRITICAL.value,
                    category="Sendable 并发限制",
                    title="非 Sendable 类不能继承 Sendable 类",
                    file_path=str(self.parser.file_path),
                    line_number=info['line'],
                    column_number=info['match_start'],
                    code_snippet=self.parser.get_snippet(info['line']),
                    description=f"非 Sendable 类 `{class_name}` 不能继承 @Sendable 类 `{info['parent']}`。",
                    fix_suggestion=f"请在类 `{class_name}` 上添加 @Sendable 装饰器。",
                    reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                ))

    def detect_concurrent_closure_access(self):
        """检测 @Concurrent 访问闭包变量"""
        # 第一步：查找所有 @Concurrent 函数
        concurrent_pattern = r'(?:@Concurrent\s+)?(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)'

        for i, line in enumerate(self.parser.code_lines):
            # 修复：检查当前行或前一行是否有 @Concurrent
            has_concurrent = '@Concurrent' in line
            if not has_concurrent and i > 0:
                prev_line = self.parser.code_lines[i - 1].strip()
                has_concurrent = prev_line == '@Concurrent'

            if not has_concurrent:
                continue

            match = re.search(r'function\s+(\w+)\s*\(([^)]*)\)', line)
            if match:
                func_name = match.group(1)
                func_params = match.group(2)
                func_start = i

                # 提取函数参数名
                param_names = set()
                if func_params.strip():
                    for param in func_params.split(','):
                        param_name = param.strip().split(':')[0].strip()
                        if param_name:
                            param_names.add(param_name)

                # 查找函数体
                func_body_lines = []
                brace_count = 0
                for j in range(i, min(i + 50, len(self.parser.code_lines))):
                    func_body_lines.append(self.parser.code_lines[j])
                    brace_count += self.parser.code_lines[j].count('{')
                    brace_count -= self.parser.code_lines[j].count('}')
                    if brace_count == 0 and j > i:
                        break

                func_body = '\n'.join(func_body_lines)

                # 查找函数体中使用的变量
                var_usage_pattern = r'\b([a-z]\w*)\b'
                used_vars = set(re.findall(var_usage_pattern, func_body))

                # 过滤掉关键字、内置对象、函数参数
                keywords = {
                    'let', 'const', 'var', 'if', 'else', 'for', 'while', 'return',
                    'function', 'async', 'await', 'true', 'false', 'null', 'undefined',
                    'console', 'this', 'new', 'typeof', 'instanceof', 'in', 'of', 'break', 'continue'
                }
                # 提取函数体内部声明的局部变量，避免同名外部变量误报
                local_vars = set()
                local_decl_pattern = r'\b(?:let|const|var)\s+(\w+)\b'
                for local_match in re.finditer(local_decl_pattern, func_body):
                    local_vars.add(local_match.group(1))

                # 提取 import 导入的名称（模块级导入不属于闭包变量，可安全使用）
                import_names = set()
                for imp_line in self.parser.code_lines:
                    # import { A, B } from 'xxx'
                    imp_match = re.search(r'\bimport\s+\{([^}]+)\}\s+from\b', imp_line)
                    if imp_match:
                        for name in imp_match.group(1).split(','):
                            name = name.strip()
                            # 处理 as 重命名：import { A as B } → B
                            if ' as ' in name:
                                name = name.split(' as ')[-1].strip()
                            if name:
                                import_names.add(name)
                    # import A from 'xxx'
                    imp_match = re.search(r'\bimport\s+(\w+)\s+from\b', imp_line)
                    if imp_match:
                        import_names.add(imp_match.group(1))

                used_vars = used_vars - keywords - param_names - local_vars - import_names

                # 排除仅作为对象属性键出现的标识符（如 { headers: xxx }）
                # 属性键后紧跟 ':'，不是对外部变量的引用
                value_ref_vars = set()
                for var_name in used_vars:
                    is_value_ref = False
                    for m in re.finditer(rf'\b{re.escape(var_name)}\b', func_body):
                        after = func_body[m.end():]
                        # 后跟 : 说明是属性键或类型注解，不是变量引用
                        if re.match(r'\s*:', after):
                            continue
                        # 前面紧跟 . 说明是属性访问（obj.xxx），不是独立变量
                        if m.start() > 0 and func_body[m.start() - 1] == '.':
                            continue
                        is_value_ref = True
                        break
                    if is_value_ref:
                        value_ref_vars.add(var_name)
                used_vars = value_ref_vars

                # 查找函数外部定义的变量
                for var_name in used_vars:
                    # 检查变量是否在函数外部定义
                    var_def_pattern = rf'\b(?:let|const|var)\s+{var_name}\s*[=:]'

                    # 在函数定义之前搜索
                    before_func = '\n'.join(self.parser.code_lines[:func_start])
                    var_def_match = re.search(var_def_pattern, before_func)

                    if var_def_match:
                        var_line = before_func[:var_def_match.start()].count('\n')

                        self.issues.append(CodeIssue(
                            id=RuleID.CONCURRENT_CLOSURE_ACCESS,
                            severity=Severity.CRITICAL.value,
                            category="并发限制",
                            title="@Concurrent 函数不能访问闭包变量",
                            file_path=str(self.parser.file_path),
                            line_number=func_start,
                            column_number=match.start(),
                            code_snippet=self.parser.get_snippet(func_start),
                            description=f"@Concurrent 函数 `{func_name}` 不能访问闭包变量 `{var_name}`（定义于第 {var_line + 1} 行）。",
                            fix_suggestion=f"将变量 `{var_name}` 作为函数参数传递：\n"
                                          f"  @Concurrent\n"
                                          f"  function {func_name}({var_name}: typeof {var_name}, ...) {{\n"
                                          f"    // 使用参数 {var_name}\n"
                                          f"  }}",
                            reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/TaskPool并发限制.md"
                        ))
                        break  # 每个函数只报告一个闭包变量问题

    def detect_sendable_field_initialization(self):
        """检测 Sendable 类成员未初始化"""
        # 查找所有 @Sendable 类
        sendable_class_pattern = r'@Sendable\s+class\s+(\w+)'

        for i, line in enumerate(self.parser.code_lines):
            match = re.search(sendable_class_pattern, line)
            if match:
                class_name = match.group(1)
                class_start = i

                # 扫描类体
                brace_count = 0
                for j in range(i, min(i + 200, len(self.parser.code_lines))):
                    class_line = self.parser.code_lines[j]
                    brace_count += class_line.count('{')
                    brace_count -= class_line.count('}')

                    # 查找未初始化的成员变量（排除方法、构造函数）
                    field_pattern = r'^\s*(?:public|private|protected)?\s*(\w+)\s*:\s*([\w<>[\],\s]+)\s*;'
                    field_match = re.match(field_pattern, class_line)

                    if field_match and j > class_start:
                        field_name = field_match.group(1)
                        field_type = field_match.group(2).strip()

                        # 跳过可选字段（?: 标记）和已初始化字段
                        if '?' not in field_type and '=' not in class_line:
                            self.issues.append(CodeIssue(
                                id=RuleID.SENDABLE_FIELD_INIT,
                                severity=Severity.CRITICAL.value,
                                category="Sendable 并发限制",
                                title="Sendable 类成员必须显式初始化",
                                file_path=str(self.parser.file_path),
                                line_number=j,
                                column_number=field_match.start(),
                                code_snippet=self.parser.get_snippet(j),
                                description=f"@Sendable 类 `{class_name}` 的成员 `{field_name}` 必须显式初始化。",
                                fix_suggestion=f"为成员 `{field_name}` 提供初始值：\n"
                                              f"  {field_name}: {field_type} = /* 初始值 */;\n"
                                              f"或在构造函数中初始化，或标记为可选：{field_name}?: {field_type};",
                                reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                            ))

                    # 类结束
                    if brace_count == 0 and j > class_start:
                        break

    def detect_sendable_non_null_assertion(self):
        """检测 @Sendable 类中使用 ! 断言修饰成员（编译报错）"""
        # ArkTS: Sendable 对象成员必须赋初值，! 断言绕过初始化检查，不支持
        prop_pattern = re.compile(
            r'^\s*(?:(?:public|private|protected|readonly)\s+)*(\w+)\s*!\s*:'
        )

        for i, line in enumerate(self.parser.code_lines):
            # 检测 @Sendable class（同行或 @Sendable 在上一行）
            if re.search(r'@Sendable\s+class\b', line):
                is_sendable_class = True
            elif re.search(r'\bclass\b', line) and i > 0 and \
                    self.parser.code_lines[i - 1].strip() == '@Sendable':
                is_sendable_class = True
            else:
                continue

            class_name_match = re.search(r'class\s+(\w+)', line)
            class_name = class_name_match.group(1) if class_name_match else '?'

            # 扫描类体
            brace_count = 0
            for j in range(i, min(i + 200, len(self.parser.code_lines))):
                cl = self.parser.code_lines[j]
                brace_count += cl.count('{') - cl.count('}')
                if brace_count == 0 and j > i:
                    break
                if j == i:
                    continue  # 跳过 class 声明行自身

                m = prop_pattern.match(cl)
                if not m:
                    continue
                # 排除方法声明（! 前出现括号）
                if '(' in cl[:cl.index('!')]:
                    continue

                field_name = m.group(1)
                self.issues.append(CodeIssue(
                    id=RuleID.SENDABLE_NON_NULL_ASSERTION,
                    severity=Severity.CRITICAL.value,
                    category="Sendable 并发限制",
                    title="Sendable 类不支持 ! 断言修饰成员",
                    file_path=str(self.parser.file_path),
                    line_number=j,
                    column_number=m.start(),
                    code_snippet=self.parser.get_snippet(j),
                    description=(
                        f"@Sendable 类 `{class_name}` 的成员 `{field_name}` "
                        "使用了 `!` 断言。\n"
                        "Sendable 对象成员必须显式赋初值，`!` 断言绕过了初始化检查，"
                        "编译报错。"
                    ),
                    fix_suggestion=(
                        f"为成员提供显式初始值：\n"
                        f"  {field_name}: Type = /* 初始值 */;\n"
                        "或在构造函数中赋值：\n"
                        f"  constructor() {{ this.{field_name} = /* 值 */; }}"
                    ),
                    reference_doc=(
                        "arkts_code_check_references/应用框架/ArkTS（方舟编程语言）"
                        "/ArkTS并发/Sendable并发限制.md"
                    )
                ))

    def detect_worker_export(self):
        """检测 Worker 文件中的 export 语句"""
        # 仅检查文件名包含 'worker' 的文件
        if 'worker' not in str(self.parser.file_path).lower():
            return

        # 排除 UI 组件文件：Worker 文件不含 @Component/@Entry 装饰器
        # 例如 SetPageNetworkErrorView.ets 路径含 'networkerror'，'networkerror' 中恰好包含 'worker' 子串，但它是 UI 组件文件
        if '@Component' in self.parser.content or '@Entry' in self.parser.content:
            return

        # 排除纯数据/类型定义文件（非真正的 Worker 脚本文件）
        # 真正的 Worker 脚本文件应使用 workerPort API（onmessage/postMessage 等）
        content = self.parser.content
        is_worker_script = bool(re.search(r'\bworkerPort\b', content))
        if not is_worker_script:
            # 文件不包含 workerPort API 调用，很可能是共享的类型/接口文件
            # 或路径恰好包含 "worker" 子串的普通文件
            return

        # 匹配所有 export 形式（含具名声明、re-export、default 等）
        broad_pattern = re.compile(r'^\s*export\b')
        # 可选：提取具名声明信息，用于更具体的描述
        named_pattern = re.compile(
            r'\bexport\s+(default\s+)?(class|function|const|let|var|interface|type|enum)\s+(\w+)'
        )

        for i, line in enumerate(self.parser.code_lines):
            if not broad_pattern.search(line):
                continue

            named_match = named_pattern.search(line)
            if named_match:
                export_type = named_match.group(2)
                export_name = named_match.group(3)
                description = f"Worker 文件中禁止使用 export（导出: {export_type} {export_name}）。"
            else:
                description = "在 Worker 文件中使用 export 语法导出内容会导致 jscrash 问题。"

            self.issues.append(CodeIssue(
                id=RuleID.WORKER_EXPORT,
                severity=Severity.CRITICAL.value,
                category="Worker 限制",
                title="Worker 文件中禁止使用 export",
                file_path=str(self.parser.file_path),
                line_number=i,
                column_number=line.index('export'),
                code_snippet=self.parser.get_snippet(i),
                description=description,
                fix_suggestion="Worker 文件应该通过消息传递与主线程通信，不应导出模块：\n"
                              "  // 使用 workerPort.postMessage() 发送数据\n"
                              "  // 使用 workerPort.onmessage 接收数据",
                reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Worker限制.md"
            ))

    def detect_commonjs_usage(self):
        """检测 CommonJS 模块语法使用"""
        # 检测 require() 调用
        require_pattern = r'\brequire\s*\([\'"]([^\'"]+)[\'"]\)'
        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(require_pattern, line)
            for match in matches:
                module_name = match.group(1)

                self.issues.append(CodeIssue(
                    id=RuleID.COMMONJS_USAGE,
                    severity=Severity.CRITICAL.value,
                    category="模块化限制",
                    title="禁止使用 CommonJS require",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"禁止使用 CommonJS require（模块: {module_name}）。",
                    fix_suggestion=f"使用 ES6 模块导入代替：\n"
                                  f"  import xxx from '{module_name}';",
                    reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                ))

        # 检测 module.exports
        module_exports_pattern = r'\bmodule\.exports\s*='
        for i, line in enumerate(self.parser.code_lines):
            if re.search(module_exports_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.COMMONJS_USAGE,
                    severity=Severity.CRITICAL.value,
                    category="模块化限制",
                    title="禁止使用 CommonJS module.exports",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=line.find('module.exports'),
                    code_snippet=self.parser.get_snippet(i),
                    description="禁止使用 CommonJS module.exports。",
                    fix_suggestion="使用 ES6 模块导出代替：\n"
                                  "  export default xxx;\n"
                                  "  export { foo, bar };",
                    reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                ))

        # 检测 exports.xxx
        exports_pattern = r'\bexports\.(\w+)\s*='
        for i, line in enumerate(self.parser.code_lines):
            matches = re.finditer(exports_pattern, line)
            for match in matches:
                export_name = match.group(1)

                self.issues.append(CodeIssue(
                    id=RuleID.COMMONJS_USAGE,
                    severity=Severity.CRITICAL.value,
                    category="模块化限制",
                    title="禁止使用 CommonJS exports",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"禁止使用 CommonJS exports（导出: {export_name}）。",
                    fix_suggestion=f"使用 ES6 模块导出代替：\n"
                                  f"  export const {export_name} = ...;",
                    reference_doc="arkts_code_check_references/learning-arkts/ArkTS语言介绍.md"
                ))

    def detect_sendable_interface_implementation(self):
        """检测非 Sendable 类实现 Sendable 接口"""
        # 第一步：提取所有接口定义及其 @Sendable 状态
        interfaces = {}
        for i, line in enumerate(self.parser.code_lines):
            # 检查接口是否有 @Sendable
            is_sendable_interface = False
            if i > 0 and '@Sendable' in self.parser.code_lines[i - 1]:
                is_sendable_interface = True

            interface_match = re.search(r'interface\s+(\w+)', line)
            if interface_match:
                interface_name = interface_match.group(1)
                interfaces[interface_name] = {
                    'sendable': is_sendable_interface,
                    'line': i
                }

        # 第二步：检查类实现接口
        for i, line in enumerate(self.parser.code_lines):
            class_match = re.search(r'class\s+(\w+)\s+implements\s+([\w,\s]+)', line)
            if class_match:
                class_name = class_match.group(1)
                implemented_interfaces = [iface.strip() for iface in class_match.group(2).split(',')]

                # 检查类是否有 @Sendable
                is_sendable_class = '@Sendable' in line
                if not is_sendable_class and i > 0:
                    is_sendable_class = '@Sendable' in self.parser.code_lines[i - 1]

                # 检查是否实现了 Sendable 接口
                for iface_name in implemented_interfaces:
                    iface_info = interfaces.get(iface_name)
                    if iface_info and iface_info['sendable'] and not is_sendable_class:
                        self.issues.append(CodeIssue(
                            id=RuleID.SENDABLE_INTERFACE_IMPL,
                            severity=Severity.CRITICAL.value,
                            category="Sendable 并发限制",
                            title="非 Sendable 类禁止实现 Sendable 接口",
                            file_path=str(self.parser.file_path),
                            line_number=i,
                            column_number=class_match.start(),
                            code_snippet=self.parser.get_snippet(i),
                            description=f"非 Sendable 类 `{class_name}` 不能实现 @Sendable 接口 `{iface_name}`。",
                            fix_suggestion=f"在类 `{class_name}` 上添加 @Sendable 装饰器。",
                            reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                        ))

    def detect_sendable_literal_init(self):
        """检测 Sendable 对象字面量初始化"""
        # 查找所有 @Sendable 类
        sendable_classes = set()
        for i, line in enumerate(self.parser.code_lines):
            is_sendable = '@Sendable' in line
            if not is_sendable and i > 0:
                is_sendable = '@Sendable' in self.parser.code_lines[i - 1]

            if is_sendable:
                class_match = re.search(r'class\s+(\w+)', line)
                if class_match:
                    sendable_classes.add(class_match.group(1))

        # 检测对象字面量初始化
        for i, line in enumerate(self.parser.code_lines):
            # 匹配 let/const variable: SendableClass = { ... }
            for class_name in sendable_classes:
                literal_pattern = rf':\s*{class_name}\s*=\s*\{{'
                if re.search(literal_pattern, line):
                    self.issues.append(CodeIssue(
                        id=RuleID.SENDABLE_LITERAL_INIT,
                        severity=Severity.CRITICAL.value,
                        category="Sendable 并发限制",
                        title="禁止使用对象字面量初始化 Sendable 类",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=line.find('='),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"@Sendable 类 `{class_name}` 不能使用对象字面量 `{{ ... }}` 初始化。",
                        fix_suggestion=f"使用 new 关键字创建实例：\n"
                                      f"  const obj: {class_name} = new {class_name}();",
                        reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                    ))

    def detect_taskpool_decorator_conflict(self):
        """检测 TaskPool 不支持的装饰器类型"""
        # 状态装饰器列表
        state_decorators = ['State', 'Prop', 'Link', 'Provide', 'Consume', 'ObjectLink', 'Watch']

        # 第一步：收集所有带装饰器的变量
        decorated_vars = {}
        for i, line in enumerate(self.parser.code_lines):
            for decorator in state_decorators:
                # 匹配 @Decorator variableName: Type
                decorator_pattern = rf'@{decorator}\s+(\w+)\s*:'
                match = re.search(decorator_pattern, line)
                if match:
                    var_name = match.group(1)
                    decorated_vars[var_name] = {
                        'decorator': decorator,
                        'line': i
                    }

        # 第二步：查找 taskpool.execute 调用并检查参数
        for i, line in enumerate(self.parser.code_lines):
            if 'taskpool.execute' in line.lower() or 'taskPool.execute' in line.lower():
                # 匹配多种调用形式
                # taskpool.execute(func, arg1, arg2, ...)
                # await taskpool.execute(func, arg)
                execute_patterns = [
                    r'taskpool\.execute\s*\([^,]+,\s*([^,)]+)',  # 单参数
                    r'taskpool\.execute\s*\([^,]+,\s*([^,]+)\s*,',  # 多参数第一个
                ]

                for pattern in execute_patterns:
                    execute_match = re.search(pattern, line, re.IGNORECASE)
                    if execute_match:
                        param = execute_match.group(1).strip()

                        # 清理参数（移除 this.、await 等）
                        param_clean = param.replace('this.', '').replace('await', '').strip()

                        # 检查是否是装饰器变量
                        if param_clean in decorated_vars:
                            var_info = decorated_vars[param_clean]
                            self.issues.append(CodeIssue(
                                id=RuleID.TASKPOOL_DECORATOR_CONFLICT,
                                severity=Severity.CRITICAL.value,
                                category="并发限制",
                                title=f"TaskPool 不支持 @{var_info['decorator']} 装饰的变量",
                                file_path=str(self.parser.file_path),
                                line_number=i,
                                column_number=line.lower().find('taskpool'),
                                code_snippet=self.parser.get_snippet(i),
                                description=f"taskpool.execute() 不支持传递 @{var_info['decorator']} 装饰的变量 `{param_clean}`（定义于第 {var_info['line'] + 1} 行）。",
                                fix_suggestion=f"将数据转换为普通对象后再传递：\n"
                                              f"  // 方案1：提取普通数据\n"
                                              f"  const plainData = JSON.parse(JSON.stringify(this.{param_clean}));\n"
                                              f"  taskpool.execute(task, plainData);\n\n"
                                              f"  // 方案2：传递基本类型\n"
                                              f"  taskpool.execute(task, this.{param_clean}.toString());",
                                reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/TaskPool并发限制.md"
                            ))
                            break  # 找到一个就停止

    def detect_sendable_layout_mutation(self):
        """检测 Sendable 对象布局变更"""
        # 查找所有 @Sendable 类
        sendable_classes = set()
        for i, line in enumerate(self.parser.code_lines):
            is_sendable = '@Sendable' in line
            if not is_sendable and i > 0:
                is_sendable = '@Sendable' in self.parser.code_lines[i - 1]

            if is_sendable:
                class_match = re.search(r'class\s+(\w+)', line)
                if class_match:
                    sendable_classes.add(class_match.group(1))

        # 检测动态属性操作
        for i, line in enumerate(self.parser.code_lines):
            # 检测 delete 操作
            delete_match = re.search(r'delete\s+(\w+)\.(\w+)', line)
            if delete_match:
                obj_name = delete_match.group(1)
                # 简化：假设以 Sendable 开头或包含 sendable 的变量
                if 'sendable' in obj_name.lower() or any(cls.lower() in obj_name.lower() for cls in sendable_classes):
                    self.issues.append(CodeIssue(
                        id=RuleID.SENDABLE_LAYOUT_MUTATION,
                        severity=Severity.CRITICAL.value,
                        category="Sendable 并发限制",
                        title="禁止删除 Sendable 对象的属性",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=delete_match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"不能使用 delete 删除 @Sendable 对象的属性（对象: {obj_name}）。",
                        fix_suggestion="@Sendable 对象的布局是固定的，不能动态增删属性。\n"
                                      "  使用可选属性 (?) 或将属性设为 null/undefined 代替。",
                        reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                    ))

            # 检测动态添加属性（简化检测）
            dynamic_add_pattern = r'(\w+)\[[\'\"](\w+)[\'\"]\]\s*='
            dynamic_match = re.search(dynamic_add_pattern, line)
            if dynamic_match:
                obj_name = dynamic_match.group(1)
                if 'sendable' in obj_name.lower():
                    self.issues.append(CodeIssue(
                        id=RuleID.SENDABLE_LAYOUT_MUTATION,
                        severity=Severity.CRITICAL.value,
                        category="Sendable 并发限制",
                        title="禁止动态添加 Sendable 对象的属性",
                        file_path=str(self.parser.file_path),
                        line_number=i,
                        column_number=dynamic_match.start(),
                        code_snippet=self.parser.get_snippet(i),
                        description=f"不能动态添加 @Sendable 对象的新属性（对象: {obj_name}）。",
                        fix_suggestion="@Sendable 对象的布局必须在类定义时确定。\n"
                                      "  在类中预先定义所有需要的属性。",
                        reference_doc="arkts_code_check_references/应用框架/ArkTS（方舟编程语言）/ArkTS并发/Sendable并发限制.md"
                    ))

    # ==================== Phase 4: 阶段四新增检测器 ====================
