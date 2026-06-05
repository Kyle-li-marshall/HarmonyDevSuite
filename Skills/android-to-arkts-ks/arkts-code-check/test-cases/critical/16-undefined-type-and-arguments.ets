// ArkTS Code Review - 阶段四测试用例：Critical 级别（3个）
// detect_undefined_type 规则精确化验证见文件末尾 Section 4（期望 0 个新增误报）

// ==================== 1. detect_undefined_type ====================
// ❌ 错误：使用 undefined 类型
let value: undefined = undefined;

function getValue(): undefined {
  return undefined;
}

class User {
  status: undefined;  // ❌ 错误
}

// ✅ 正确：使用 null 或 void
let value2: null = null;

function getValue2(): void {
  return;
}

class User2 {
  status: string | null;
}


// ==================== 2. detect_arguments_usage ====================
// ❌ 错误：使用 arguments 对象
function sum() {
  return Array.from(arguments).reduce((a, b) => a + b, 0);
}

function oldStyleFunction() {
  console.log(arguments.length);
  for (let i = 0; i < arguments.length; i++) {
    console.log(arguments[i]);
  }
}

// ✅ 正确：使用剩余参数
function sum2(...numbers: number[]): number {
  return numbers.reduce((a, b) => a + b, 0);
}

function newStyleFunction(...args: string[]): void {
  console.log(args.length);
  args.forEach(arg => console.log(arg));
}


// ==================== 3. detect_nullable_return_without_annotation ====================
// ❌ 错误：返回 null 但没有类型注解
function findUser(id: number) {
  if (id < 0) {
    return null;  // ❌ 缺少 | null 注解
  }
  return { id, name: 'User' };
}

function getData(key: string) {
  if (!key) {
    return undefined;  // ❌ 缺少类型注解
  }
  return 'data';
}

// ✅ 正确：明确的类型注解
function findUser2(id: number): { id: number, name: string } | null {
  if (id < 0) {
    return null;
  }
  return { id, name: 'User' };
}

function getData2(key: string): string | null {
  if (!key) {
    return null;
  }
  return 'data';
}


// ==================== 4. detect_undefined_type（规则精确化验证）====================
// 修复：描述精确化 + 排除三元表达式的 else 值
// 本节所有 ✅ 用例期望 0 个 detect_undefined_type 报告

// ✅ Case A: string | undefined 联合类型 — ArkTS 合法，不报告
class ApiResult {
  data: string | undefined;
  label: number | undefined;
}

// ✅ Case B: 三元表达式 else 分支值 — 值用法非类型注解，不报告
const bg = hasImage ? imageUrl : undefined;
const icon = showIcon ? iconRes : undefined;

// ✅ Case C: typeof 检查 — 已排除，不报告
if (typeof value === 'undefined') {}
const isUndef = typeof x === 'undefined';

// ✅ Case D: 可选参数 param?: string — 不报告
function greet(name?: string): void {}
function connect(host: string, port?: number): void {}

// ✅ Case E: 函数返回 T | undefined — ArkTS 合法，不报告
function findItem(id: number): string | undefined {
  return items[id];
}

// ❌ 基准：独立 undefined 类型注解 — 应仍报告（3 个）
// （已在 Section 1 中覆盖：let value: undefined、getValue(): undefined、status: undefined）
