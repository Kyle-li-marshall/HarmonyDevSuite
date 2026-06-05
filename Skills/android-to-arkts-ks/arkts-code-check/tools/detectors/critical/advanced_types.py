#!/usr/bin/env python3
"""高级类型特性检测器"""
import re
from typing import List
from ..base import ArkTSParser, CodeIssue, Severity
from .rule_id import RuleID


class AdvancedTypesDetector:
    """高级类型特性检测器"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

    def detect_all(self) -> List[CodeIssue]:
        """执行所有高级类型检测"""
        self.detect_call_signature()
        self.detect_ctor_signatures_type()
        self.detect_indexed_signatures()
        self.detect_ctor_prop_decls()
        self.detect_type_query()
        self.detect_mapped_types()
        self.detect_types_in_catch()
        self.detect_unknown_type()
        return self.issues

    def detect_call_signature(self):
        """检测调用签名 (arkts-no-call-signature)

        问题：ArkTS 不支持在 interface 或 type 中定义调用签名

        检测模式：
        1. interface I { (value: string): void; }
        2. type T = { (arg: number): string; }

        豁免情况：
        1. type 定义中使用箭头函数类型：type I = (value: string) => void
        2. interface/type 中的普通方法定义（有方法名）
        """
        # 排除 .ts 文件（仅检查 .ets 文件，.ts 文件允许使用这些 TypeScript 特性）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 查找 interface 和 type 块
        for i, line in enumerate(self.parser.code_lines):
            # 检测 interface 块
            interface_match = re.search(r'\binterface\s+\w+[^{]*\{', line)
            if interface_match:
                self._check_call_signature_in_block(i, 'interface')

            # 检测 type 对象字面量块：type X = { ... }
            type_match = re.search(r'\btype\s+\w+\s*=\s*\{', line)
            if type_match:
                self._check_call_signature_in_block(i, 'type')

    def _check_call_signature_in_block(self, start_line: int, block_type: str):
        """在 interface/type 块内检测调用签名

        优化：支持多行参数列表检测，追踪括号嵌套
        """
        brace_count = 0
        started = False
        # 用于追踪多行调用签名
        in_call_signature = False
        call_sig_start_line = -1
        paren_depth = 0
        collected_params = []

        for j in range(start_line, min(start_line + 100, len(self.parser.code_lines))):
            current_line = self.parser.code_lines[j]

            # 计算大括号
            if not started and '{' in current_line:
                started = True
            brace_count += current_line.count('{')
            brace_count -= current_line.count('}')

            if started and brace_count == 0:
                break

            # 使用原始行内容检测（code_lines 可能剥除了关键内容）
            raw_line = self.parser.lines[j] if hasattr(self.parser, 'lines') else current_line
            stripped = raw_line.strip()

            # 如果正在追踪多行调用签名
            if in_call_signature:
                # 继续收集参数直到找到 ): ReturnType
                for ch in stripped:
                    if ch == '(':
                        paren_depth += 1
                    elif ch == ')':
                        paren_depth -= 1
                        if paren_depth == 0:
                            # 找到闭合括号，检查后面是否有 : ReturnType
                            idx = stripped.find(')')
                            after_paren = stripped[idx + 1:].strip()
                            if after_paren.startswith(':'):
                                # 确认是调用签名
                                params_str = ''.join(collected_params)
                                self._report_call_signature(call_sig_start_line, params_str, block_type)
                            in_call_signature = False
                            collected_params = []
                            break
                    else:
                        collected_params.append(ch)
                continue

            # 单行调用签名检测：行首空白后直接是 ( ... ): ReturnType
            # 排除方法定义：需要确保 ( 前面没有方法名
            call_sig_pattern = r'^\s*\(([^)]*)\)\s*:\s*\w+'
            match = re.match(call_sig_pattern, raw_line)
            if match:
                params = match.group(1)
                self._report_call_signature(j, params, block_type)
                continue

            # 多行调用签名起始检测：行首空白后直接是 ( 后面没有闭合
            # 如：(
            #       value: string,
            #       count: number
            #     ): void;
            multiline_start_pattern = r'^\s*\([^)]*$'
            if re.match(multiline_start_pattern, raw_line) and '(' in raw_line:
                # 检查是否是未闭合的参数列表（以 ( 开头但没有在同一行闭合）
                open_pos = raw_line.find('(')
                after_open = raw_line[open_pos + 1:]
                # 如果这一行没有闭合括号，或者闭合后没有冒号，可能是多行
                if ')' not in after_open:
                    in_call_signature = True
                    call_sig_start_line = j
                    paren_depth = 1  # 已经有一个 (
                    collected_params = list(after_open)
                    continue

    def _report_call_signature(self, line_num: int, params: str, block_type: str):
        """报告调用签名问题"""
        self.issues.append(CodeIssue(
            id=RuleID.CALL_SIGNATURE,
            severity=Severity.CRITICAL.value,
            category="类型系统违规",
            title="禁止使用调用签名",
            file_path=str(self.parser.file_path),
            line_number=line_num,
            column_number=0,
            code_snippet=self.parser.get_snippet(line_num),
            description=f"ArkTS 不支持在 {block_type} 中定义调用签名 `({params}): ReturnType`。\n"
                       "调用签名是 TypeScript 中定义可调用对象的方式，ArkTS 要求使用函数类型。",
            fix_suggestion="使用函数类型替代：\n"
                          f"  // 错误：\n"
                          f"  {block_type} I {{ (value: string): void; }}\n"
                          f"  // 正确：\n"
                          f"  type I = (value: string) => void",
            reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
        ))

    def detect_ctor_signatures_type(self):
        """检测构造函数签名 (arkts-no-ctor-signatures-type)

        问题：ArkTS 不支持在 type 或 interface 中使用构造函数签名

        检测模式：
        1. type Ctor = { new (value: string): Controller; }
        2. interface I { new (x: number): Result; }

        豁免情况：
        1. 普通的 new 表达式：let x = new ClassName()
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 在 type/interface 块内检测 new ( 的模式
        for i, line in enumerate(self.parser.code_lines):
            # 检测 type 块
            type_match = re.search(r'\btype\s+\w+\s*=\s*\{', line)
            if type_match:
                self._check_ctor_signature_in_block(i, 'type')

            # 检测 interface 块
            interface_match = re.search(r'\binterface\s+\w+[^{]*\{', line)
            if interface_match:
                self._check_ctor_signature_in_block(i, 'interface')

    def _check_ctor_signature_in_block(self, start_line: int, block_type: str):
        """在 type/interface 块内检测构造函数签名"""
        brace_count = 0
        started = False

        for j in range(start_line, min(start_line + 100, len(self.parser.code_lines))):
            current_line = self.parser.code_lines[j]

            if not started and '{' in current_line:
                started = True
            brace_count += current_line.count('{')
            brace_count -= current_line.count('}')

            if started and brace_count == 0:
                break

            # 检测 new ( 模式
            ctor_pattern = r'\bnew\s*\([^)]*\)\s*:'
            for match in re.finditer(ctor_pattern, current_line):
                # 提取参数
                param_match = re.search(r'new\s*\(([^)]*)\)', current_line[match.start():])
                params = param_match.group(1) if param_match else ''

                self.issues.append(CodeIssue(
                    id=RuleID.CONSTRUCTOR_SIGNATURE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用构造函数签名",
                    file_path=str(self.parser.file_path),
                    line_number=j,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(j),
                    description=f"ArkTS 不支持在 {block_type} 中使用构造函数签名 `new ({params}): Type`。\n"
                               "应使用工厂函数类型替代。",
                    fix_suggestion="使用工厂函数类型替代：\n"
                                  "  // 错误：\n"
                                  "  type Ctor = { new (value: string): Controller; }\n"
                                  "  // 正确：\n"
                                  "  type Ctor = () => Controller",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_indexed_signatures(self):
        """检测索引签名 (arkts-no-indexed-signatures)

        问题：ArkTS 不支持索引签名

        检测模式：
        1. [key: string]: Type
        2. [index: number]: Type
        3. [name: symbol]: Type

        豁免情况：
        1. Record<K, V> 类型
        2. 映射类型（使用 in 关键字）
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 索引签名模式：[identifier: string|number|symbol]: ValueType
        # 与映射类型区分：映射类型使用 in 关键字
        pattern = r'\[\s*\w+\s*:\s*(string|number|symbol)\s*\]\s*:'

        for i, line in enumerate(self.parser.code_lines):
            # 排除映射类型（包含 in 关键字）
            if ' in ' in line or ' in\t' in line:
                continue

            for match in re.finditer(pattern, line):
                # 提取索引类型
                index_type_match = re.search(r'\[\s*\w+\s*:\s*(string|number|symbol)\s*\]', line[match.start():])
                index_type = index_type_match.group(1) if index_type_match else 'string'

                self.issues.append(CodeIssue(
                    id=RuleID.INDEX_SIGNATURE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用索引签名",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持索引签名 `[{index_type}]: Type`。\n"
                               "索引签名允许动态添加属性，破坏静态类型检查。",
                    fix_suggestion="使用 Record 类型替代：\n"
                                  "  // 错误：\n"
                                  "  interface I { [key: string]: string; }\n"
                                  "  // 正确：\n"
                                  "  type I = Record<string, string>",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_ctor_prop_decls(self):
        """检测构造函数参数属性声明 (arkts-no-ctor-prop-decls)

        问题：ArkTS 不支持在构造函数参数中使用属性修饰符

        检测模式：
        1. constructor(readonly name: string)
        2. constructor(private value: number)
        3. constructor(public id: string)
        4. constructor(protected data: Object)

        豁免情况：
        1. 普通构造函数参数（无修饰符）
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 查找 class 定义，然后在 class 内检测 constructor
        class_pattern = r'\bclass\s+\w+'

        for i, line in enumerate(self.parser.code_lines):
            if re.search(class_pattern, line):
                self._check_ctor_prop_decls_in_class(i)

    def _check_ctor_prop_decls_in_class(self, start_line: int):
        """在 class 块内检测构造函数参数属性声明"""
        brace_count = 0
        started = False

        for j in range(start_line, min(start_line + 200, len(self.parser.code_lines))):
            current_line = self.parser.code_lines[j]

            if not started and '{' in current_line:
                started = True
            brace_count += current_line.count('{')
            brace_count -= current_line.count('}')

            if started and brace_count == 0:
                break

            # 检测 constructor 定义
            ctor_match = re.search(r'\bconstructor\s*\(', current_line)
            if ctor_match:
                # 收集完整的参数列表（可能跨多行）
                params_str = self._extract_ctor_params(j)
                if params_str:
                    # 在参数中检测修饰符
                    self._check_params_modifiers(j, params_str)

    def _extract_ctor_params(self, start_line: int) -> str:
        """提取 constructor 的参数列表"""
        params = []
        paren_count = 0
        found_open = False

        for j in range(start_line, min(start_line + 20, len(self.parser.code_lines))):
            line = self.parser.code_lines[j]

            for ch in line:
                if ch == '(':
                    paren_count += 1
                    found_open = True
                elif ch == ')':
                    paren_count -= 1
                    if found_open and paren_count == 0:
                        return ''.join(params)
                elif found_open and paren_count > 0:
                    params.append(ch)

            if found_open:
                params.append('\n')

        return ''.join(params)

    def _check_params_modifiers(self, line_number: int, params_str: str):
        """检查参数列表中的属性修饰符

        优化：
        1. 排除类型位置的 readonly（如 arr: readonly string[]）
        2. 支持任意数量的修饰符组合，每个参数只报告一次
        """
        # 修饰符列表（按优先级排序）
        modifiers = ['public', 'private', 'protected', 'readonly']

        # 已报告的参数位置，避免重复报告
        reported_positions = set()

        # 逐个检测修饰符
        for modifier in modifiers:
            # 匹配修饰符后跟参数名和冒号
            # 如 readonly name: 或 public id:
            pattern = rf'\b{modifier}\s+(\w+)\s*:'
            for match in re.finditer(pattern, params_str):
                param_name = match.group(1)
                match_start = match.start()
                match_end = match.end()

                # 排除类型位置的 readonly
                # 如果 readonly 前面是 : 或其他非空白字符，说明它在类型位置
                # 例如：arr: readonly string[] 不应报告
                if modifier == 'readonly':
                    if match_start > 0:
                        # 查找修饰符前面的非空白字符
                        before = params_str[:match_start].rstrip()
                        if before and before[-1] == ':':
                            # readonly 在冒号后面，是类型修饰符，跳过
                            continue

                # 检查这个参数位置是否已经被报告过
                # 使用参数名的起始位置作为唯一标识
                param_start = match_end - len(param_name) - 1  # 减去冒号和空格
                if param_start in reported_positions:
                    continue
                reported_positions.add(param_start)

                self.issues.append(CodeIssue(
                    id=RuleID.CTOR_PROP_DECL,
                    severity=Severity.CRITICAL.value,
                    category="语法规范违规",
                    title="禁止在构造函数参数中使用属性修饰符",
                    file_path=str(self.parser.file_path),
                    line_number=line_number,
                    column_number=0,
                    code_snippet=self.parser.get_snippet(line_number),
                    description=f"ArkTS 不支持在构造函数参数中使用 `{modifier}` 修饰符。\n"
                               f"参数 `{param_name}` 的属性声明不被支持。",
                    fix_suggestion="显式声明类属性并在构造函数中赋值：\n"
                                  "  // 错误：\n"
                                  "  class Person {\n"
                                  "    constructor(readonly name: string) {}\n"
                                  "  }\n"
                                  "  // 正确：\n"
                                  "  class Person {\n"
                                  "    name: string\n"
                                  "    constructor(name: string) {\n"
                                  "      this.name = name;\n"
                                  "    }\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_type_query(self):
        """检测 typeof 类型查询 (arkts-no-type-query)

        问题：ArkTS 不支持 typeof 类型查询

        检测模式：
        1. let t: typeof c
        2. type T = typeof obj
        3. function fn(param: typeof x)
        4. function fn<T extends typeof obj>()  (泛型约束)

        豁免情况：
        1. typeof 用于运行时类型检查：typeof x === 'string'
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        for i, line in enumerate(self.parser.code_lines):
            # 类型注解位置的 typeof
            # 匹配 : 后面的 typeof
            type_query_pattern = r':\s*typeof\s+\w+'
            for match in re.finditer(type_query_pattern, line):
                # 排除运行时检查：typeof x === 'string'
                # 检查后面是否有 === 或 !==
                after_match = line[match.end():].lstrip()
                if after_match.startswith('===') or after_match.startswith('!=='):
                    continue

                # 提取 typeof 后的变量名
                typeof_match = re.search(r'typeof\s+(\w+)', line[match.start():])
                var_name = typeof_match.group(1) if typeof_match else ''

                self.issues.append(CodeIssue(
                    id=RuleID.TYPE_QUERY,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 typeof 类型查询",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持 `typeof {var_name}` 类型查询。\n"
                               "typeof 作为类型查询依赖变量的运行时值，破坏静态类型检查。",
                    fix_suggestion="使用类、接口或类型别名替代：\n"
                                  "  // 错误：\n"
                                  "  let t: typeof c = { value: 123 };\n"
                                  "  // 正确：\n"
                                  "  import { C } from './module'\n"
                                  "  let t: C = { value: 123 };",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # type 定义中的 typeof
            type_def_pattern = r'\btype\s+\w+\s*=\s*typeof\s+\w+'
            for match in re.finditer(type_def_pattern, line):
                # 提取变量名
                typeof_match = re.search(r'typeof\s+(\w+)', line[match.start():])
                var_name = typeof_match.group(1) if typeof_match else ''

                self.issues.append(CodeIssue(
                    id=RuleID.TYPE_QUERY,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 typeof 类型查询",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持 `typeof {var_name}` 类型查询。\n"
                               "typeof 作为类型查询依赖变量的运行时值，破坏静态类型检查。",
                    fix_suggestion="直接导出和使用类型：\n"
                                  "  // 错误：\n"
                                  "  type ObjType = typeof obj;\n"
                                  "  // 正确：\n"
                                  "  interface ObjType { name: string; }\n"
                                  "  // 或导出类型本身",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

            # 泛型约束中的 typeof：extends typeof
            # 如 function fn<T extends typeof obj>() 或 class C<T extends typeof x>
            generic_typeof_pattern = r'\bextends\s+typeof\s+\w+'
            for match in re.finditer(generic_typeof_pattern, line):
                # 提取 typeof 后的变量名
                typeof_match = re.search(r'typeof\s+(\w+)', line[match.start():])
                var_name = typeof_match.group(1) if typeof_match else ''

                self.issues.append(CodeIssue(
                    id=RuleID.GENERIC_TYPE_QUERY,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止在泛型约束中使用 typeof 类型查询",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持在泛型约束中使用 `typeof {var_name}` 类型查询。\n"
                               "泛型约束依赖变量的运行时值，破坏静态类型检查。",
                    fix_suggestion="使用类、接口或类型别名作为泛型约束：\n"
                                  "  // 错误：\n"
                                  "  function fn<T extends typeof obj>() {}\n"
                                  "  // 正确：\n"
                                  "  interface ObjType { name: string; }\n"
                                  "  function fn<T extends ObjType>() {}",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_mapped_types(self):
        """检测映射类型 (arkts-no-mapped-types)

        问题：ArkTS 不支持映射类型

        检测模式：
        1. type T = { [P in keyof Type]: boolean }
        2. type Readonly = { readonly [P in keyof T]: T[P] }
        3. type Partial = { [P in keyof T]?: T[P] }

        豁免情况：
        1. Record<K, V> 类型
        2. 索引签名（使用 : 而非 in）
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # 映射类型特征：[Identifier in ...]
        # 可能带有 readonly 或 -readonly 修饰符
        mapped_pattern = r'(?:readonly\s+|-\s*readonly\s+)?\[\s*\w+\s+in\s+'

        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(mapped_pattern, line):
                # 提取更多信息用于修复建议
                # 查找类型名
                type_match = re.search(r'\btype\s+(\w+)', line[:match.start()] if match.start() > 0 else '')

                self.issues.append(CodeIssue(
                    id=RuleID.MAPPED_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用映射类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 不支持映射类型。\n"
                               "映射类型通过遍历键来动态生成类型，破坏静态类型检查。",
                    fix_suggestion="使用 Record 类型替代：\n"
                                  "  // 错误：\n"
                                  "  type OptionsFlags = { [P in keyof C]: string }\n"
                                  "  // 正确：\n"
                                  "  type OptionsFlags = Record<keyof C, string>",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_types_in_catch(self):
        """检测 catch 子句中的类型注解 (arkts-no-types-in-catch)

        问题：ArkTS 不支持在 catch 子句中使用类型注解

        检测模式：
        1. catch (e: Error)
        2. catch (err: BusinessError)
        3. catch (ex: unknown)

        豁免情况：
        1. 无类型的 catch：catch (e) 或 catch (error)
        """
        # 排除 .ts 文件（仅检查 .ets 文件）
        if str(self.parser.file_path).endswith('.ts'):
            return

        # catch 参数类型注解模式
        pattern = r'\bcatch\s*\(\s*\w+\s*:'

        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(pattern, line):
                # 提取类型名
                type_match = re.search(r'catch\s*\(\s*(\w+)\s*:\s*(\w+)', line[match.start():])
                param_name = type_match.group(1) if type_match else ''
                type_name = type_match.group(2) if type_match else ''

                self.issues.append(CodeIssue(
                    id=RuleID.CATCH_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止在 catch 子句中使用类型注解",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description=f"ArkTS 不支持在 catch 子句中使用类型注解 `catch ({param_name}: {type_name})`。\n"
                               "应使用无类型 catch，然后通过类型断言处理。",
                    fix_suggestion="使用无类型 catch 后进行类型断言：\n"
                                  "  // 错误：\n"
                                  "  try { } catch (e: BusinessError) { }\n"
                                  "  // 正确：\n"
                                  "  try {\n"
                                  "    // ...\n"
                                  "  } catch (error) {\n"
                                  "    let e: BusinessError = error as BusinessError;\n"
                                  "    console.error(e.message, e.code);\n"
                                  "  }",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))

    def detect_unknown_type(self):
        """检测 unknown 类型 (arkts-no-any-unknown 扩展)

        问题：ArkTS 禁止使用 unknown 类型

        检测模式：
        1. : unknown 类型注解
        2. <unknown> 泛型参数
        3. unknown[] 数组类型
        """
        if str(self.parser.file_path).endswith('.ts'):
            return

        patterns = [
            r':\s*unknown\b',
            r'<\s*unknown\s*>',
            r'\bunknown\s*\[\]',
            r'[,=]\s*unknown\b',
            r'\bextends\s+unknown\b',
            r'\bas\s+unknown\b',
        ]

        combined_pattern = '|'.join(f'({p})' for p in patterns)

        for i, line in enumerate(self.parser.code_lines):
            for match in re.finditer(combined_pattern, line):
                self.issues.append(CodeIssue(
                    id=RuleID.UNKNOWN_TYPE,
                    severity=Severity.CRITICAL.value,
                    category="类型系统违规",
                    title="禁止使用 unknown 类型",
                    file_path=str(self.parser.file_path),
                    line_number=i,
                    column_number=match.start(),
                    code_snippet=self.parser.get_snippet(i),
                    description="ArkTS 禁止使用 unknown 类型，应使用具体类型替代。",
                    fix_suggestion="使用具体类型或联合类型替代 unknown：\n"
                                  "  // 错误：let x: unknown;\n"
                                  "  // 正确：let x: string | number | null;",
                    reference_doc="arkts_code_check_references/learning-arkts/从TypeScript到ArkTS的适配指导/适配指导案例.md"
                ))
