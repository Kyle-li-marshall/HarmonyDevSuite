// 测试用例：接口中不能包含静态成员、构造函数
// 预期：应检测出 4 个违规

// ❌ Case 1: 接口静态属性
interface Bad1 {
  static prop: number;
  method(): void;
}

// ❌ Case 2: 接口静态方法
interface Bad2 {
  static method(): void;
  normalMethod(): void;
}

// ❌ Case 3: 接口构造函数
interface Bad3 {
  constructor();
  getValue(): string;
}

// ❌ Case 4: 接口多个静态成员
interface Bad4 {
  static readonly CONFIG: string;
  static init(): void;
}

// ✅ Case 5: 合法的接口（仅实例成员）
interface Good1 {
  prop: number;
  method(): void;
}

// ✅ Case 6: 合法的接口（泛型）
interface Good2<T> {
  value: T;
  getValue(): T;
}

// ✅ Case 7: 静态成员在类中（合法）
class GoodClass {
  static CONFIG: string = 'config';
  static method(): void {}
}
