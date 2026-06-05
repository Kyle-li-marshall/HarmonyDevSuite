// Test 1: Critical 级别问题 - 编译阻断
// 本文件包含多种会导致编译失败的语法错误

// C-001: any 类型
let x: any = 123;
let userData: any = { name: 'Alice', age: 30 };

// C-002: var 声明
var userName: string = 'Bob';
var userId: number = 42;

// C-003: 动态属性访问
let obj: Object = { name: 'Charlie', email: 'charlie@example.com' };
let key = 'name';
let value = obj[key];  // 动态键访问

// C-004: 缺失类型注解
function processData(data) {
  return data;
}

function calculateSum(a, b) {
  return a + b;
}

// C-005: 禁用的全局对象
function dangerousCode() {
  let result = eval('2 + 2');
  return result;
}

// C-006: Proxy 使用
let handler = {};
let proxyObj = new Proxy({}, handler);

// C-007: 函数参数缺失类型
function greetUser(name) {
  console.log(`Hello, ${name}`);
}

// C-008: 返回值类型未声明
function getData() {
  return { id: 1, name: 'Test' };
}

// C-009: 数组元素类型为 any
let mixedArray: any[] = [1, 'two', true];

// C-010: 多个 any 类型
function transform(input: any): any {
  return input;
}
