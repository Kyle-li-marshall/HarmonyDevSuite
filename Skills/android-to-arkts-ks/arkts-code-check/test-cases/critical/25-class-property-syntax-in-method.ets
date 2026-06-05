/**
 * 测试用例：方法/函数体内禁止使用类属性声明语法
 * 规则ID: C-TYPE-055
 *
 * 错误场景：在方法/函数体内使用 `name: Type = value` 语法（缺少 let/const）
 * 正确场景：使用 `let name: Type = value` 或 `const name: Type = value`
 */

// ==================== 反例：应被检测 ====================

class BadExample1 {
  // 类体内属性声明，合法
  count: number = 0;
  name: string = "test";

  myMethod() {
    // ❌ C-TYPE-055: 方法体内使用类属性语法
    count: number = 0;
    name: string = "test";
  }
}

class BadExample2 {
  calculate() {
    // ❌ C-TYPE-055: 缺少 let/const
    sum: number = 0;
    items: Array<string> = [];
  }
}

// 普通函数中的错误
function badFunction() {
  // ❌ C-TYPE-055: 函数体内使用类属性语法
  value: number = 10;
  message: string = "hello";
}

// 箭头函数中的错误
const badArrow = () => {
  // ❌ C-TYPE-055: 箭头函数体内使用类属性语法
  x: number = 1;
};

// ==================== 正例：不应被检测 ====================

class GoodExample1 {
  // 类体内属性声明，合法
  count: number = 0;
  name: string = "test";

  myMethod() {
    // ✅ 正确：使用 let 声明局部变量
    let count: number = 0;
    // ✅ 正确：使用 const 声明常量
    const name: string = "test";
  }
}

class GoodExample2 {
  calculate() {
    // ✅ 正确：使用 let/const
    let sum: number = 0;
    const items: Array<string> = [];
  }
}

// 对象字面量，不应被检测
const obj = {
  key: "value",
  nested: {
    count: 10
  }
};

// 组件调用中的对象字面量
@Component
struct GoodComponent {
  build() {
    Column() {
      // ✅ 组件调用中的对象字面量，合法
      Text("hello")
        .fontColor(Color.Red)
    }
  }
}

// 标签语句，不应被检测
function withLabel() {
  // ✅ 标签语句，合法
  outerLoop: for (let i = 0; i < 10; i++) {
    for (let j = 0; j < 10; j++) {
      if (i === j) {
        break outerLoop;
      }
    }
  }
}

// switch case，不应被检测
function withSwitch(x: number) {
  switch (x) {
    case 1:
      console.log("one");
      break;
    case 2:
      console.log("two");
      break;
    default:
      console.log("other");
  }
}

// 三元表达式，不应被检测
function withTernary(condition: boolean) {
  // ✅ 三元表达式，合法
  const value = condition ? 1 : 2;
}

// 类型推断，不需要显式类型
function withInference() {
  // ✅ 类型推断，合法
  let count = 0;
  const name = "test";
}

// 函数参数类型注解，不应被检测
function withParamType(param: string) {
  // ✅ 参数类型注解，合法
  return param;
}

// 返回类型注解，不应被检测
function withReturnType(): number {
  // ✅ 返回类型注解，合法
  return 42;
}
