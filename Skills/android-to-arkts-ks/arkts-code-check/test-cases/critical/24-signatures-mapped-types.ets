// ArkTS Code Review - 测试用例：中优先级检测器
// 预期：7 个检测器的错误代码示例

// ======== 8. arkts-no-call-signature ========

// ❌ Case 1: interface 中的调用签名
interface ICallable1 {
  (value: string): void;
}

// ❌ Case 2: interface 中的无参数调用签名
interface ICallable2 {
  (): void;
}

// ❌ Case 3: interface 中混合属性和调用签名
interface ICallable3 {
  name: string;
  (value: number): boolean;
}

// ❌ Case 4: type 对象字面量中的调用签名
type CallableType = {
  (a: number, b: string): boolean;
}

// ✅ Case 5: 使用 type 定义函数类型（箭头函数形式）— 不报告
type CorrectCallable = (value: string) => void

// ✅ Case 6: interface 中的普通方法（有方法名）— 不报告
interface IWithMethod {
  foo(value: string): void;
}


// ======== 9. arkts-no-ctor-signatures-type ========

// ❌ Case 7: type 中的构造签名
type ControllerConstructor1 = {
  new (value: string): Controller;
}

// ❌ Case 8: interface 中的构造签名
interface ControllerConstructor2 {
  new (value: string): Controller;
}

// ❌ Case 9: 无参数构造签名
type DefaultCtor = {
  new (): Object;
}

// ❌ Case 10: 混合属性和构造签名
type MixedFactory = {
  create(): void;
  new (x: number): Result;
}

// ✅ Case 11: 使用工厂函数 — 不报告
type CorrectFactory = () => Controller


// ======== 10. arkts-no-indexed-signatures ========

// ❌ Case 12: 基本索引签名
interface StringArray {
  [index: number]: string
}

// ❌ Case 13: 不同索引名
type StringMap = {
  [k: string]: Object
}

// ❌ Case 14: class 中的索引签名
class Person {
  [name: string]: string | number
}

// ❌ Case 15: 函数参数中的索引签名
function processIndexed(data: { [propName: string]: string }) { }

// ❌ Case 16: symbol 索引类型
type SymbolMap = {
  [key: symbol]: Object
}

// ✅ Case 17: 使用 Record 类型 — 不报告
type CorrectMap = Record<string, string>


// ======== 11. arkts-no-ctor-prop-decls ========

// ❌ Case 18: readonly 参数
class Person1 {
  constructor(readonly name: string) {}
}

// ❌ Case 19: private 参数
class Person2 {
  constructor(private value: number) {}
}

// ❌ Case 20: public 参数
class Person3 {
  constructor(public id: string) {}
}

// ❌ Case 21: protected 参数
class Person4 {
  constructor(protected data: Object) {}
}

// ❌ Case 22: 多修饰符组合
class Person5 {
  constructor(public readonly name: string) {}
}

// ❌ Case 23: 多参数混合
class Person6 {
  constructor(
    public name: string,
    private age: number,
    readonly id: string
  ) {}
}

// ✅ Case 24: 显式声明属性 — 不报告
class CorrectPerson {
  name: string
  constructor(name: string) {
    this.name = name;
  }
}


// ======== 12. arkts-no-type-query ========

// ❌ Case 25: 变量类型注解中的 typeof
let obj1 = { value: 123 };
let t1: typeof obj1 = { value: 456 };

// ❌ Case 26: type 定义中的 typeof
let config = { name: 'test' };
type ConfigType = typeof config;

// ❌ Case 27: 函数参数类型中的 typeof
function processConfig(data: typeof config) { }

// ❌ Case 28: 函数返回类型中的 typeof
let instance = { id: 1 };
function getInstance(): typeof instance {
  return instance;
}

// ✅ Case 29: typeof 用于运行时检查 — 不报告
if (typeof obj1 === 'object') {
  console.log('is object');
}

// ✅ Case 30: 直接使用类型 — 不报告
interface IConfig {
  name: string;
}
let correctConfig: IConfig = { name: 'test' };


// ======== 13. arkts-no-mapped-types ========

// ❌ Case 31: 基本映射类型
class C {
  a: number = 0
  b: number = 0
}
type OptionsFlags = {
  [Property in keyof C]: boolean
}

// ❌ Case 32: readonly 修饰符
type ReadonlyType = {
  readonly [P in keyof C]: C[P]
}

// ❌ Case 33: 可选属性映射
type PartialType = {
  [P in keyof C]?: C[P]
}

// ❌ Case 34: 联合类型键映射
type Config = {
  [K in 'a' | 'b' | 'c']: number
}

// ❌ Case 35: -readonly 修饰符
type MutableType = {
  -readonly [P in keyof C]: C[P]
}

// ✅ Case 36: 使用 Record 类型 — 不报告
type CorrectFlags = Record<keyof C, boolean>


// ======== 14. arkts-no-types-in-catch ========

// ❌ Case 37: 自定义类型注解
try {
  throw new Error('test');
} catch (e: Error) {
  console.log(e.message);
}

// ❌ Case 38: unknown 类型注解
try {
  throw new Error('test');
} catch (e: unknown) {
  console.log(e);
}

// ❌ Case 39: any 类型注解
try {
  throw new Error('test');
} catch (e: any) {
  console.log(e);
}

// ❌ Case 40: 联合类型注解
try {
  throw new Error('test');
} catch (e: Error | TypeError) {
  console.log(e);
}

// ✅ Case 41: 无类型 catch — 不报告
try {
  throw new Error('test');
} catch (error) {
  let e = error as Error;
  console.log(e.message);
}


// ======== 辅助类型定义 ========
class Controller {
  value: string = ''
  constructor(value: string) {
    this.value = value;
  }
}

class Result {
  data: Object = {}
}


// ======== 优化测试用例 ========

// ❌ Case 42: 多行参数的调用签名
interface IMultilineCallable {
  (
    value: string,
    count: number
  ): void;
}

// ❌ Case 43: 泛型约束中使用 typeof
let globalObj = { id: 1 };
function processGeneric<T extends typeof globalObj>(): T {
  return globalObj as T;
}

// ❌ Case 44: 类泛型约束中使用 typeof
class GenericClass<T extends typeof globalObj> {
  data: T
}

// ✅ Case 45: readonly 在类型位置 — 不报告
class TypePositionReadonly {
  constructor(arr: readonly string[], map: ReadonlyMap<string, number>) {
    // 这些 readonly 是类型的一部分，不是参数属性修饰符
  }
}

// ✅ Case 46: 泛型中的 readonly — 不报告
class GenericReadonly<T extends readonly string[]> {
  items: T
}
