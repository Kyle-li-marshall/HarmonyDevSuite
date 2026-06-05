// ArkTS Code Review - 测试用例：detect_missing_type_annotations（回调参数误报修复）
// 预期：应检测出 2 个违规
// （❌ 独立箭头函数参数×2，✅ 回调参数×4 合法不报告）

// ==================== 违规：独立箭头函数参数无类型 ====================

// ❌ Case 1: 独立变量赋值的箭头函数，参数缺少类型注解
const add = (x, y) => x + y;

// ❌ Case 2: 多参数箭头函数，所有参数均无类型
const greet = (name, age) => `Hello ${name}, age ${age}`;

// ==================== 合法：回调参数类型由调用上下文推断 ====================

// ✅ Case 3: forEach 回调 - item 类型由 string[] 推断
const names: string[] = ['Alice', 'Bob'];
names.forEach((item) => {
  console.log(item);
});

// ✅ Case 4: map 回调 - item 类型由数组元素类型推断
const numbers: number[] = [1, 2, 3];
const doubled = numbers.map((n) => n * 2);

// ✅ Case 5: filter 回调 - 类型由上下文推断
const evens = numbers.filter((n) => n % 2 === 0);

// ✅ Case 6: 多参数回调 - 类型由函数签名推断
const sorted = numbers.sort((a, b) => a - b);

// ==================== 合法：参数已有类型注解 ====================

// ✅ Case 7: 参数已有类型注解，不报告
const multiply = (x: number, y: number) => x * y;
