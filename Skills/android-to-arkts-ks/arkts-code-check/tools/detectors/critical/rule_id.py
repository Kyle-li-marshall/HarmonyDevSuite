#!/usr/bin/env python3
"""Critical 规则ID常量定义

规则ID格式: C-{分类}-{序号}
- TYPE: 类型系统违规
- ARKUI: ArkUI 组件/装饰器限制
- CONC: 并发限制

注意: 规则ID必须与 rules_registry.yaml 保持一致
"""


class RuleID:
    """Critical 规则ID常量"""

    # ============================================================
    # Part 1: 类型系统违规 (C-TYPE-xxx)
    # ============================================================

    # ---- 基础类型规则 ----
    ANY_TYPE = "C-TYPE-001"                     # 禁止使用 any 类型
    VAR_DECLARATION = "C-TYPE-002"              # 禁止使用 var 声明
    FORBIDDEN_GLOBALS = "C-TYPE-003"            # 禁止使用禁用的全局对象（eval/with/Proxy/Reflect非白名单方法）
    MISSING_PARAM_TYPE = "C-TYPE-004"           # 函数/箭头函数/类方法参数缺失类型注解
    MISSING_ARROW_PARAM_TYPE = "C-TYPE-004"     # 同上（合并规则）
    MISSING_METHOD_PARAM_TYPE = "C-TYPE-004"    # 同上（合并规则）
    CONST_REASSIGNMENT = "C-TYPE-005"           # 禁止 const 常量重新赋值
    UNINITIALIZED_FIELD = "C-TYPE-006"          # 类字段未初始化
    NULLABLE_RETURN_MISMATCH = "C-TYPE-007"     # 返回类型与 null/undefined 冲突
    MISSING_GENERIC_PARAM = "C-TYPE-008"        # 泛型容器类型缺失类型参数（Array/Map/Set）
    THIS_TYPE = "C-TYPE-009"                    # 禁止使用 this 类型注解
    INTERFACE_STATIC = "C-TYPE-010"             # 接口中不能包含静态成员或构造函数
    INTERFACE_CONSTRUCTOR = "C-TYPE-010"        # 同上（合并规则）
    SYMBOL_TYPE = "C-TYPE-011"                  # 禁止使用 Symbol 类型
    COMPUTED_PROPERTY = "C-TYPE-012"            # 禁止使用计算属性名
    OVERLOAD_CONFLICT = "C-TYPE-013"            # 函数/方法重载不能有相同的参数列表和返回类型
    ABSTRACT_INSTANTIATION = "C-TYPE-014"       # 抽象类不能被实例化
    PRIVATE_ACCESS = "C-TYPE-015"               # 在类外访问 private 成员
    UNDEFINED_TYPE = "C-TYPE-016"               # 禁止使用 undefined 独立类型注解
    ARGUMENTS_USAGE = "C-TYPE-017"              # 禁止使用 arguments 对象
    NULLABLE_RETURN_NO_ANNOTATION = "C-TYPE-018"  # 可空返回值缺少明确类型注解

    # ---- 解构赋值 ----
    ARRAY_DESTRUCTURING = "C-TYPE-019"          # 禁止使用数组解构赋值
    OBJECT_DESTRUCTURING = "C-TYPE-020"         # 禁止使用对象解构赋值
    FOR_OF_DESTRUCTURING = "C-TYPE-021"         # 禁止在 for...of 中使用解构赋值
    FUNC_PARAM_DESTRUCTURING = "C-TYPE-022"     # 禁止函数参数解构
    FUNC_ARRAY_PARAM_DESTRUCTURING = "C-TYPE-023"  # 禁止函数数组参数解构
    ARROW_PARAM_DESTRUCTURING = "C-TYPE-024"    # 禁止箭头函数参数解构
    ARROW_ARRAY_PARAM_DESTRUCTURING = "C-TYPE-025"  # 禁止箭头函数数组参数解构
    NESTED_DESTRUCTURING = "C-TYPE-026"         # 禁止使用嵌套对象解构赋值

    # ---- 其他语言特性 ----
    FOR_IN_LOOP = "C-TYPE-027"                  # 禁止使用 for...in 循环
    GLOBAL_THIS = "C-TYPE-028"                  # 禁止使用 globalThis
    IMPORT_TYPE = "C-TYPE-029"                  # 禁止使用 import type 语法
    IMPORT_TYPE_NAMESPACE = "C-TYPE-030"        # 禁止使用 import type * 命名空间导入语法
    INLINE_TYPE_IMPORT = "C-TYPE-031"           # 禁止使用内联类型导入语法

    # ---- 类型系统高级特性 ----
    CALL_SIGNATURE = "C-TYPE-032"               # 禁止使用调用签名
    CONSTRUCTOR_SIGNATURE = "C-TYPE-033"        # 禁止使用构造函数签名
    INDEX_SIGNATURE = "C-TYPE-034"              # 禁止使用索引签名
    CTOR_PROP_DECL = "C-TYPE-035"               # 禁止在构造函数参数中使用属性修饰符
    TYPE_QUERY = "C-TYPE-036"                   # 禁止使用 typeof 类型查询
    GENERIC_TYPE_QUERY = "C-TYPE-037"           # 禁止在泛型约束中使用 typeof 类型查询
    MAPPED_TYPE = "C-TYPE-038"                  # 禁止使用映射类型
    CATCH_TYPE = "C-TYPE-039"                   # 禁止在 catch 子句中使用类型注解
    UNKNOWN_TYPE = "C-TYPE-040"                 # 禁止使用 unknown 类型

    # ---- 对象字面量类型 ----
    INLINE_OBJ_TYPE = "C-TYPE-041"              # 禁止使用内联对象字面量作为类型注解
    GENERIC_OBJ_LITERAL = "C-TYPE-042"          # 禁止在泛型参数中使用对象字面量类型
    OBJ_LITERAL_PARAM_TYPE = "C-TYPE-043"       # 禁止使用内联对象字面量作为函数参数类型
    ARRAY_LITERAL_NO_TYPE = "C-TYPE-044"        # 数组字面量缺少类型注解
    OBJ_LITERAL_NO_TYPE = "C-TYPE-045"          # 对象字面量缺少类型注解
    OBJ_TYPE_ANNOTATION = "C-TYPE-046"          # 禁止使用 Object/object 类型标注对象字面量
    EMPTY_OBJ_RETURN = "C-TYPE-047"             # 禁止返回无类型的空对象字面量
    EXPORT_DEFAULT_OBJ = "C-TYPE-048"           # 禁止 export default 无类型对象字面量

    # ---- 其他 ----
    POLYMORPHIC_UNOP = "C-TYPE-049"             # 禁止对字符串使用一元操作符隐式转换
    THROW_NON_ERROR = "C-TYPE-050"              # throw 语句必须抛出 Error 类型
    STANDALONE_THIS = "C-TYPE-051"              # 禁止在独立函数中使用 this
    STATIC_THIS = "C-TYPE-052"                  # 静态方法中应使用类名替代 this
    OBJ_SPREAD = "C-TYPE-053"                   # 禁止使用对象展开运算符
    OBJECT_METHOD = "C-TYPE-054"                # 禁止使用 Object.xxx 方法
    CLASS_PROPERTY_SYNTAX_IN_METHOD = "C-TYPE-055"  # 方法/函数体内禁止使用类属性声明语法

    # ============================================================
    # Part 2: ArkUI 组件/装饰器限制 (C-ARKUI-xxx)
    # ============================================================

    # ---- build() 函数限制 ----
    FOREACH_AS_ROOT = "C-ARKUI-001"             # 禁止 ForEach 作为 @Entry/@Component 根节点
    BUILD_LOCAL_VARIABLE = "C-ARKUI-002"        # 禁止在 build() 中声明本地变量
    BUILD_CONSOLE_USAGE = "C-ARKUI-003"         # 禁止在 build() 中使用 console
    BUILD_LOCAL_SCOPE = "C-ARKUI-004"           # 禁止在 build() 中创建本地作用域
    NON_BUILDER_METHOD_CALL = "C-ARKUI-005"     # build() 中调用的方法可能缺少 @Builder 装饰器
    BUILD_SWITCH_STATEMENT = "C-ARKUI-006"      # 禁止在 build() 中使用 switch 语句
    BUILD_TERNARY_EXPRESSION = "C-ARKUI-007"    # 禁止在 build() 中用三元表达式选择组件
    STATE_MUTATION_IN_BUILD = "C-ARKUI-008"     # 禁止在 build() 中直接改变状态变量

    # ---- 装饰器限制 ----
    DECORATOR_FUNCTION_TYPE = "C-ARKUI-009"     # 状态装饰器不支持泛型 Function 类型
    BUILDER_STATE_DEFINITION = "C-ARKUI-010"    # @Builder 函数中不能定义状态变量
    BUILDER_LOCAL_VARIABLE = "C-ARKUI-011"      # @Builder 函数中不允许声明本地变量
    BUILDER_CONSOLE_USAGE = "C-ARKUI-012"       # @Builder 函数中不允许直接使用 console
    BUILDER_SWITCH_USAGE = "C-ARKUI-013"        # @Builder 函数中不允许使用 switch 语句
    BUILDER_TERNARY_EXPRESSION = "C-ARKUI-014"  # @Builder 函数中不允许使用三元表达式选择组件
    BUILDER_LOCAL_SCOPE = "C-ARKUI-015"         # @Builder 函数中不允许创建本地作用域
    BUILDER_STATE_MUTATION = "C-ARKUI-016"      # @Builder 函数中不允许直接改变状态变量
    LINK_INITIALIZATION = "C-ARKUI-017"         # @Link/@ObjectLink 变量不能在声明时初始化
    LOCAL_BUILDER_SCOPE = "C-ARKUI-018"         # @LocalBuilder 只能在组件内声明

    # ---- V2 状态管理 ----
    V1_DECORATOR_IN_V2 = "C-ARKUI-019"          # @ComponentV2 中禁止使用 V1 状态装饰器
    ONCE_WITHOUT_PARAM = "C-ARKUI-020"          # @Once 必须与 @Param 搭配使用
    OBJECTLINK_REASSIGNMENT = "C-ARKUI-021"     # @ObjectLink 变量禁止整体赋值
    WRAPBUILDER_LOCAL_BUILDER = "C-ARKUI-022"   # wrapBuilder/mutableBuilder 只能传入全局 @Builder
    STORAGE_DECORATOR_MISUSE = "C-ARKUI-023"    # 持久化存储装饰器使用规范

    # ============================================================
    # Part 3: 并发限制 (C-CONC-xxx)
    # ============================================================

    SENDABLE_INHERITANCE = "C-CONC-001"         # Sendable 继承限制
    CONCURRENT_CLOSURE_ACCESS = "C-CONC-002"    # @Concurrent 函数不能访问闭包变量
    SENDABLE_FIELD_INIT = "C-CONC-003"          # Sendable 类成员必须显式初始化
    SENDABLE_NON_NULL_ASSERTION = "C-CONC-004"  # Sendable 类不支持 ! 断言修饰成员
    WORKER_EXPORT = "C-CONC-005"                # Worker 文件中禁止使用 export
    COMMONJS_USAGE = "C-CONC-006"               # 禁止使用 CommonJS 模块语法
    SENDABLE_INTERFACE_IMPL = "C-CONC-007"      # 非 Sendable 类禁止实现 Sendable 接口
    SENDABLE_LITERAL_INIT = "C-CONC-008"        # 禁止使用对象字面量初始化 Sendable 类
    TASKPOOL_DECORATOR_CONFLICT = "C-CONC-009"  # TaskPool 不支持传递状态装饰器变量
    SENDABLE_LAYOUT_MUTATION = "C-CONC-010"     # 禁止动态变更 Sendable 对象布局
