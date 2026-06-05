// ArkTS Code Review - 测试用例：低优先级检测器
// 预期：12 个检测器的错误代码示例

// ======== 15. arkts-identifiers-as-prop-names ========

// ❌ Case 1: 直接字符串属性名（非计算属性语法）
interface Obj1Type { name: string, value: number, _private: boolean, $jquery: string }
let obj1: Obj1Type = {
  'name': 'test',
  'value': 123,
  '_private': true,
  '$jquery': 'lib'
}

// ❌ Case 2: 数字属性名（需要使用计算属性语法或 Map）
interface Obj1bType { }
let obj1b: Obj1bType = {
  2: 'value',
  10: 'another'
}

// ✅ Case 3: 无引号的标识符（且有类型注解）— 不报告
interface Correct1Type { name: string, value: number }
let correct1: Correct1Type = {
  name: 'test',
  value: 123
}

// ✅ Case 4: 计算属性语法中的字符串字面量 — 不报告
interface Correct1aType { name: string, value: number }
let correct1a: Correct1aType = {
  ['name']: 'test',
  ['value']: 123
}

// ✅ Case 5: 计算属性语法中的枚举值 — 不报告
enum Test { A, B }
interface Correct1bType { }
let correct1b: Record<number, number> = {
  [Test.A]: 1,
  [Test.B]: 2
}

// ✅ Case 6: 包含特殊字符（必须用引号，且有类型注解）— 不报告
interface Correct2Type { 'some-key': string, 'data-id': number }
let correct2: Correct2Type = {
  'some-key': 'value',
  'data-id': 123
}


// ======== 16. arkts-no-any-unknown (扩展) ========

// ❌ Case 7: unknown 类型参数
function foo2(data: unknown) {}

// ❌ Case 8: unknown 类型变量
let x2: unknown;

// ❌ Case 9: unknown 数组
let arr2: unknown[];

// ❌ Case 10: 泛型中的 unknown
let map2: Map<string, unknown>;

// ❌ Case 11: 类型断言为 unknown
let val2 = obj as unknown;

// ✅ Case 12: 具体类型 — 不报告
function correctFn2(data: string) {}


// ======== 17. arkts-no-typing-with-this (扩展) ========

// ❌ Case 13: 返回类型为 this
class C1 {
  getInstance(): this {
    return this;
  }
}

// ❌ Case 14: 参数类型为 this
class C2 {
  compare(other: this): boolean {
    return true;
  }
}

// ❌ Case 15: 属性类型为 this
class C3 {
  parent: this | null = null;
}

// ✅ Case 16: 返回具体类名 — 不报告
class CorrectC1 {
  getInstance(): CorrectC1 {
    return this;
  }
}


// ======== 18. arkts-no-obj-literals-as-types ========

// ❌ Case 17: 变量类型注解使用内联对象字面量
let inlineType1: { name: string } = { name: 'test' };

// ❌ Case 18: 函数参数使用内联对象字面量类型
function processConfig(config: { host: string, port: number }) {}

// ❌ Case 19: 泛型参数使用对象字面量类型
type PointSet = Set<{ x: number, y: number }>;

// ❌ Case 20: 返回类型使用内联对象字面量
function createPoint(): { x: number, y: number } {
  return { x: 0, y: 0 };
}

// ✅ Case 21: type 定义对象类型别名 — 不报告
type Person = { name: string, age: number }

// ✅ Case 22: interface 定义 — 不报告
interface IPerson {
  name: string,
  age: number
}

// ✅ Case 23: 使用已定义的类型 — 不报告
let correctPerson: Person = { name: 'test', age: 20 };
let correctIPerson: IPerson = { name: 'test', age: 20 };


// ======== 19. arkts-no-noninferrable-arr-literals ========

// ❌ Case 24: 对象数组无类型注解
let list1 = [
  { name: 'item1', value: 1 },
  { name: 'item2', value: 2 }
]

// ❌ Case 25: 嵌套对象数组
let list2 = [
  { id: 1, meta: { created: '2024-01-01' } }
]

// ❌ Case 26: const 数组无类型
const items = [
  { label: 'A', count: 10 }
]

// ❌ Case 27: 多行数组无类型
let multilineList = [
  {
    name: 'first',
    value: 1
  },
  {
    name: 'second',
    value: 2
  }
]

// ✅ Case 28: 显式类型注解 — 不报告
interface Item {
  name: string,
  value: number
}
let correctList: Item[] = [
  { name: 'item1', value: 1 }
]

// ✅ Case 29: 元素有类型断言 — 不报告
interface Item2 { label: string, count: number }
let correctList2: Item2[] = [
  { name: 'item1', value: 1 } as Item2
]


// ======== 20. arkts-no-untyped-obj-literals ========

// ❌ Case 30: 变量声明无类型
let obj3 = {
  host: 'localhost',
  port: 8080
}

// ❌ Case 31: 赋值给 Object 类型
let obj4: Object = { key: 'value' }

// ❌ Case 32: 赋值给 object 类型
let obj5: object = { data: 123 }

// ❌ Case 33: return 空对象字面量（无返回类型注解）
function createEmptyConfig() {
  return {}
}

// ❌ Case 34: export default 对象字面量
export default {
  onCreate() {},
  onDestroy() {}
}

// ✅ Case 35: 函数有返回类型注解，return 对象字面量 — 不报告
interface IConfig {
  host: string,
  port: number
}
function createConfig(): IConfig {
  return { host: 'localhost', port: 8080 }
}

// ✅ Case 36: 显式类型注解 — 不报告
let correctObj: IConfig = {
  host: 'localhost',
  port: 8080
}


// ======== 21. arkts-no-method-reassignment ========

class Calculator {
  add(a: number, b: number): number {
    return a + b;
  }

  static multiply(a: number, b: number): number {
    return a * b;
  }

  async fetchData(): Promise<string> {
    return 'data';
  }
}

function subtract(a: number, b: number): number {
  return a - b;
}

let calc = new Calculator();

// ❌ Case 37: 重赋值实例方法
calc.add = subtract;

// ❌ Case 38: 重赋值静态方法
Calculator.multiply = subtract;

// ✅ Case 39: 使用函数字段 — 不报告
class CorrectCalc {
  add: (a: number, b: number) => number = (a, b) => a + b
}


// ======== 22. arkts-no-polymorphic-unops ========

// ❌ Case 40: + 对字符串隐式转换
let a = +'5';

// ❌ Case 41: - 对字符串隐式转换
let b = -'5';

// ❌ Case 42: ~ 对字符串隐式转换
let c = ~'5';

// ❌ Case 43: 模板字符串
let tpl = +`123`;

// ❌ Case 44: 带空格
let spaced = +  '456';

// ✅ Case 45: 显式转换 — 不报告
let correctA: number = Number.parseInt('5');
let correctB: number = Number.parseFloat('5.5');


// ======== 23. arkts-limited-throw ========

// ❌ Case 46: 抛出字符串
throw 'Something went wrong';

// ❌ Case 47: 抛出数字
throw 404;

// ❌ Case 48: 抛出普通对象
throw { message: 'error', code: 500 };

// ❌ Case 49: 抛出 null
throw null;

// ❌ Case 50: 抛出 undefined
throw undefined;

// ❌ Case 51: 抛出布尔值
throw false;

// ❌ Case 52: 抛出数组
throw [1, 2, 3];

// ✅ Case 53: 抛出 Error 实例 — 不报告
throw new Error('Something went wrong');

// ✅ Case 54: 抛出自定义 Error 子类 — 不报告
class CustomError extends Error {
  code: number = 0;
}
throw new CustomError('Custom error');


// ======== 24. arkts-no-standalone-this ========

// ❌ Case 55: 独立函数使用 this
function standalone() {
  console.log(this.value);
}

// ❌ Case 56: 模块级箭头函数使用 this
const arrowFn = () => {
  return this.name;
}

class StaticClass {
  static value: number = 123
  static get(): number {
    // ❌ Case 57: 静态方法使用 this 访问静态属性
    return this.value
  }
}

// ✅ Case 58: 类实例方法使用 this — 不报告
class CorrectClass {
  value: string = ''
  method() {
    console.log(this.value);
  }
}

// ✅ Case 59: 静态方法使用类名访问静态属性 — 不报告
class CorrectStaticClass {
  static value: number = 123
  static get(): number {
    return CorrectStaticClass.value
  }
}


// ======== 25. arkts-no-spread ========

// ❌ Case 60: 对象展开
interface MergedType extends IConfig { extra: string }
let merged = {
  ...baseConfig,
  extra: 'value'
}

// ❌ Case 61: 对象展开合并
let combined = {
  ...obj1,
  ...obj2
}

// ❌ Case 62: 多行对象展开
let multilineSpread = {
  ...baseConfig,
  ...{
    extra: 'value'
  }
}

// ✅ Case 63: 数组展开 — 不报告
let arr3: number[] = [...arr1, ...arr2];

// ✅ Case 64: 函数调用展开 — 不报告
fn(...args);

// ✅ Case 65: 构造函数展开 — 不报告
let instance = new Constructor(...args);


// ======== 26. arkts-limited-stdlib ========

// ❌ Case 66: Object.fromEntries
let obj6 = Object.fromEntries(entries);

// ❌ Case 67: Object.assign
Object.assign(target, source);

// ❌ Case 68: Object.create
let obj7 = Object.create(proto);

// ❌ Case 69: Object.freeze
Object.freeze(obj);

// ❌ Case 70: Object.defineProperty
Object.defineProperty(obj, 'key', descriptor);

// ❌ Case 71: Object.defineProperties
Object.defineProperties(obj, { key: { value: 1 } });

// ❌ Case 72: Object.seal
Object.seal(obj);

// ❌ Case 73: Object.getPrototypeOf
Object.getPrototypeOf(obj);

// ❌ Case 74: Object.setPrototypeOf
Object.setPrototypeOf(obj, proto);

// ✅ Case 75: Object.keys — 不报告
let keys: string[] = Object.keys(obj);

// ✅ Case 76: Object.values — 不报告
let values: string[] = Object.values(obj);

// ✅ Case 77: Object.entries — 不报告
let entries2: [string, string][] = Object.entries(obj) as [string, string][];

// ✅ Case 78: Reflect.get — 不报告
let prop: string = Reflect.get(obj, 'key') as string;

// ✅ Case 79: Reflect.set — 不报告
Reflect.set(obj, 'key', 'value');

// ✅ Case 80: Reflect.has — 不报告
let hasKey: boolean = Reflect.has(obj, 'key');


// ======== 辅助类型定义 ========
let baseConfig: IConfig = { host: 'localhost', port: 8080 };
let entries = new Map<string, string>([['key', 'value']]);
let target: Record<string, string> = {};
let source: Record<string, string> = {};
let proto: object = {};
let obj: Record<string, string> = {};
let descriptor: PropertyDescriptor = {};
let arr1: number[] = [1, 2, 3];
let arr2: number[] = [4, 5, 6];
let args: number[] = [];
function fn(...args: number[]): void {}
class Constructor {}
