// 测试用例：@Concurrent 不能访问闭包变量
// 预期：应检测出 2 个违规

// 全局变量
let globalVar = 100;
const CONFIG_VALUE = 200;

// ❌ Case 1: 访问外部定义的 let 变量
@Concurrent
function task1() {
  return globalVar * 2;
}

// ❌ Case 2: 访问外部定义的 const 变量
@Concurrent
async function task2() {
  return CONFIG_VALUE + 10;
}

// ✅ Case 3: 使用参数传递（推荐方式）
@Concurrent
function task3(value: number) {
  return value * 2;
}

// ✅ Case 4: 仅使用内部变量（合法）
@Concurrent
function task4() {
  let localVar = 100;
  return localVar * 2;
}

// ✅ Case 5: 参数与外部变量同名（合法）
@Concurrent
function task5(globalVar: number) {
  return globalVar * 2;
}
