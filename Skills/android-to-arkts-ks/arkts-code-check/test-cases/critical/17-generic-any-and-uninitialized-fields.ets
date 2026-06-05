// ArkTS Code Review - 阶段五测试用例：Critical 级别（5 个检测器）
// 预期检测到的 Critical 问题数量：14 个
// （any 扩展×3 + 未初始化字段×1 + 类方法重载冲突×1 + wrapBuilder局部×2 + 存储装饰器×3 + 缺失泛型参数×4）

// ==================== 1. detect_any_type（扩展：泛型默认值/约束/类型断言）====================
// 覆盖本次新增的 [=,]\s*any、extends any、as any 三种模式

// ❌ Case1-A: 泛型默认值 T = any（新增覆盖）
function processData<T = any>(data: T): void {
  console.log(data);
}

// ❌ Case1-B: 泛型约束 T extends any（新增覆盖）
function processValue<T extends any>(value: T): T {
  return value;
}

// ❌ Case1-C: 类型断言 as any（新增覆盖）
function toAny(val: string): string {
  return (val as any).toLowerCase();
}

// ✅ Case1-D: 合法泛型约束（不报告）
function validGeneric<T extends string>(val: T): T {
  return val;
}

// ✅ Case1-E: 合法类型断言（不报告）
function validCast(val: unknown): string {
  return val as string;
}


// ==================== 2. detect_uninitialized_fields（边界回归）====================
// 验证修复后：declare class 和嵌套对象内部属性不再误报

// ✅ Case2-A: declare class 不报告（修复验证 - 曾经误报）
declare class DeclaredConfig {
  name: string;
  timeout: number;
}

// ✅ Case2-B: 嵌套对象类型的内部属性不报告（修复验证 - 曾经误报）
class ComponentWithNestedType {
  config: string = 'default';
  details: {
    name: string;
    age: number;
  };
}

// ✅ Case2-C: 构造函数中初始化的字段不报告
class UserModel {
  name: string;
  constructor(n: string) {
    this.name = n;
  }
}

// ✅ Case2-E: 构造函数中使用无空格赋值（bug fix 验证：修复前误报，现在正确不报告）
class InitNoSpace {
  count: number;
  label: string;
  constructor() {
    this.count=0        // 无空格赋值，合法写法
    this.label='hello'  // 无空格赋值，合法写法
  }
}

// ❌ Case2-D: 正常违规——字段无初始化且无构造函数赋值（仍应检测）
class UninitializedField {
  value: string;
}


// ==================== 3. detect_function_overload_conflict（类方法）====================
// 覆盖本次新增的类方法重载冲突检测

// ❌ Case3-A: 类方法重载，两个声明签名（参数+返回类型）完全相同 → 冲突
class Calculator {
  calculate(a: number, b: number): number;
  calculate(a: number, b: number): number;   // 与上一声明完全相同 → 冲突
  calculate(a: number, b: number): number { return a + b; }
}

// ✅ Case3-B: 合法的类方法重载（参数类型不同）
class Parser {
  parse(input: string): string;
  parse(input: number): string;
  parse(input: string | number): string { return String(input); }
}

// ✅ Case3-C: 合法的类方法重载（参数数量不同）
class Formatter {
  format(value: string): string;
  format(value: string, locale: string): string;
  format(value: string, locale?: string): string {
    return locale ? `${value}(${locale})` : value;
  }
}


// ==================== 4. detect_wrapbuilder_local_builder ====================
// 覆盖本次新增的 wrapBuilder/mutableBuilder 传入局部 @Builder 检测

@Builder
function globalTextBuilder() {
  Text('global text')
}

@Component
struct WrapBuilderLocalTest {
  @Builder
  localTextBuilder() {
    Text('local text')
  }

  // ❌ Case4-A: wrapBuilder 传入局部 @Builder（this.xxx）
  builderRef: WrappedBuilder<[]> = wrapBuilder(this.localTextBuilder);

  // ❌ Case4-B: mutableBuilder 同样只能传入全局 @Builder
  mutableRef: WrappedBuilder<[]> = mutableBuilder(this.localTextBuilder);

  // ✅ Case4-C: wrapBuilder 传入全局 @Builder（合法）
  globalRef: WrappedBuilder<[]> = wrapBuilder(globalTextBuilder);

  build() {
    Column() {
      this.globalRef.builder()
    }
  }
}


// ==================== 5. detect_storage_decorator_misuse（Critical 部分）====================
// R-C: 不支持 Function 类型（运行时错误）
// R-D: 必须本地初始化

@Component
struct StorageCriticalTest {
  // ❌ Case5-A: R-C - @StorageProp 装饰 Function 类型变量（运行时报错）
  @StorageProp('onClickHandler') onClickHandler: Function = () => {};

  // ❌ Case5-B: R-D - @StorageLink 缺少本地初始化
  @StorageLink('counter') counter: number;

  // ❌ Case5-C: R-D - @LocalStorageProp 缺少本地初始化（多行装饰器）
  @LocalStorageProp('theme')
  currentTheme: string;

  // ✅ Case5-D: 合法使用 - 有初始值，非 Function 类型
  @StorageProp('title') title: string = 'default';
  @StorageLink('score') score: number = 0;
  @LocalStorageProp('language') language: string = 'zh';
  @LocalStorageLink('fontSize') fontSize: number = 14;

  build() {
    Text(this.title)
  }
}


// ==================== 6. detect_missing_generic_params（bug fix 验证）====================
// 修复前：ArrayBuffer/MapInfo/SetTimeout 被误报；: Array 行尾被漏报

// ❌ Case6-A: 裸 Array 类型注解（行尾）- 修复前漏报，现在正确检出
let items: Array

// ❌ Case6-B: 裸 Map 类型注解
let store: Map;

// ❌ Case6-C: 裸 Set 类型注解
let unique: Set;

// ❌ Case6-D: 函数参数中裸 Array
function processRaw(data: Array, extra: string): void {}

// ✅ Case6-E: 正确的泛型参数（不报告）
let names: Array<string>;
let scores: Map<string, number>;
let ids: Set<number>;

// ✅ Case6-F: Array 带空格后跟泛型（不报告）
let spaced: Array <string>;

// ✅ Case6-G: ArrayBuffer 不应误报（bug fix 验证：修复前误报）
let buffer: ArrayBuffer;
let view: ArrayBuffer = new ArrayBuffer(8);

// ✅ Case6-H: MapInfo / SetTimeout 自定义类型不应误报（bug fix 验证）
class MapInfo { key: string = ''; }
class SetTimeout { ms: number = 0; }
let info: MapInfo;
let timer: SetTimeout;
