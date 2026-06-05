// ArkTS Code Review - 测试用例：Phase 2 新增检测器
// 预期：destructuring_assignment 报告 7 个，for_in_loop 报告 2 个
//       globalthis_usage 报告 3 个，type_import 报告 4 个

// ======== 1. 解构赋值 (destructuring_assignment) ========

// ❌ Case 1: 数组解构
let [a, b] = [1, 2];

// ❌ Case 2: 对象解构
let { x: px, y: py } = obj;

// ❌ Case 3: for...of 中的解构
let myMap = new Map<string, number>();
for (let [k, v] of myMap) {
  console.log(k, v);
}

// ❌ Case 4: 函数参数对象解构
function processObj({ a, b }: { a: number, b: number }) {
  return a + b;
}

// ❌ Case 5: 函数参数数组解构
function processArr([first, second]: number[]) {
  return first + second;
}

// ❌ Case 6: 箭头函数参数对象解构
const arrowObj = ({ name, age }: Person) => `${name} is ${age}`;

// ❌ Case 7: 箭头函数参数数组解构
const arrowArr = ([x, y]: number[]) => x + y;

// ✅ Case 8: import 语句 — 不报告
import { Component, State } from '@ohos.arkui';

// ✅ Case 9: export 语句 — 不报告
export { processObj, processArr };

// ======== 2. for...in 循环 (for_in_loop) ========

// ❌ Case 10: for...in 循环
let iterObj = { a: 1, b: 2 };
for (let key in iterObj) {
  console.log(key);
}

// ❌ Case 11: const for...in
for (const item in [1, 2, 3]) {
  console.log(item);
}

// ✅ Case 12: for...of 循环 — 不报告
for (let item of [1, 2, 3]) {
  console.log(item);
}

// ✅ Case 13: for 循环 — 不报告
for (let i = 0; i < 10; i++) {
  console.log(i);
}

// ======== 3. globalThis 使用 (globalthis_usage) ========

// ❌ Case 14: globalThis 属性写入
globalThis.value = 1;

// ❌ Case 15: globalThis 属性读取
let globalVal = globalThis.key;

// ❌ Case 16: globalThis 方法调用
globalThis.myFunc();

// ✅ Case 17: 注释中的 globalThis — 不报告
// globalThis is not available in ArkTS

// ✅ Case 18: 字符串中的 globalThis — 不报告
let docStr = 'globalThis is deprecated';

// ======== 4. type import (type_import) ========

// ❌ Case 19: import type 命名导入
import type { MyType } from './types';

// ❌ Case 20: import type 默认导入
import type MyDefaultType from './types';

// ❌ Case 21: import type 命名空间导入
import type * as TypeUtils from './type-utils';

// ❌ Case 22: 混合 import（包含 type 修饰符）
import { type ExportedType, normalValue } from './module';

// ✅ Case 23: 普通 import — 不报告
import { NormalClass, normalFunction } from './normal-module';

// ✅ Case 24: 命名空间 import — 不报告
import * as Utils from './utils';

// ======== 综合测试场景 ========

// ❌ Case 25: 混合多种违规（for...in + globalThis）
function badFunction(data: Object): void {
  // ❌ for...in
  for (let k in data) {
    // ❌ globalThis
    globalThis.lastKey = k;
  }
}

// ❌ Case 26: for...of 中的解构
function goodFunction(map: Map<string, number>): number {
  let result = 0;
  // ❌ for...of 中的解构也不支持
  for (let [key, value] of map) {
    result += value;
  }
  return result;
}
