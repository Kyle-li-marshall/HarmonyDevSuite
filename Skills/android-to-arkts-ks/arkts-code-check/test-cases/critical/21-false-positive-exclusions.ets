// ArkTS Code Review - 测试用例：Round 3 误报排除验证
// 预期：多个检测器的误报修复验证

// ✅ Case 1: 返回类型已包含 null — 不报告
function findItem(id: number): Item | null {
  if (id < 0) return null;
  return new Item();
}

// ✅ Case 2: 返回类型已包含 undefined — 不报告
function getOptional(key: string): string | undefined {
  if (!key) return undefined;
  return key;
}

// ❌ Case 3: 返回类型不含 null，但函数体 return null
function getValue(key: string): string {
  if (!key) return null;
  return key;
}

// ======== build() 中调用方法 - @BuilderParam 白名单 ========

@Component
struct TestBuilderParam {
  @BuilderParam
  customBuilder: () => void;

  @BuilderParam headerBuilder: () => void;

  // ✅ Case 4: 调用 @BuilderParam 属性 — 不报告
  build() {
    Column() {
      this.customBuilder()
      this.headerBuilder()
      // ✅ Case 5: if 条件中的方法调用 — 不报告
      if (this.isVisible()) {
        Text('visible')
      }
    }
  }

  isVisible(): boolean {
    return true;
  }
}

// ======== undefined 独立类型注解 ========

// ✅ Case 6: 联合类型中的 undefined — 不报告
let maybeStr: string | undefined = undefined;

// ✅ Case 7: 对象字面量值为 undefined — 不报告
const config = {
  timeout: undefined,
  name: undefined,
};

// ✅ Case 8: 赋值 = undefined — 不报告
let x = undefined;

// ❌ Case 9: 独立 undefined 类型注解
let badVar: undefined;

// ======== const 常量重新赋值 ========

// ✅ Case 10: 多行模板字符串中的续行 — 不报告
const template = `Hello
  name = World
  end`;

// ✅ Case 11: 多行函数调用续行 — 不报告
const result = someFunction(
  name = 'value',
  other = 123
);

// ❌ Case 12: 真正的 const 重赋值
const count = 0;
count = 10;

// ======== Worker 文件 export ========

// ✅ Case 13: 此文件不包含 workerPort，不是真 Worker 脚本 — 不报告
export interface SharedWorkerData {
  id: number;
  name: string;
}

// ======== 类方法参数缺失类型注解 ========

// ✅ Case 14: 对象字面量方法（类型由接口推断） — 不报告
const handlers = {
  onClick(e) {
    console.log(e);
  },
};

// ✅ Case 15: 参数含注释 — 不报告
class MyClass {
  process(/* options */ value: string) {
    return value;
  }
}

// ❌ Case 16: 类方法参数无类型
class BadClass {
  handle(data) {
    return data;
  }
}

// ======== @StorageProp/Link 必须初始化 ========

@Component
struct StorageTest {
  // ✅ Case 17: 下一行有 = 初始化 — 不报告
  @StorageProp('theme')
  themeMode: number
    = 0;

  // ✅ Case 18: 同行有 = 初始化 — 不报告
  @StorageProp('lang') language: string = 'zh';

  build() {
    Text(this.language)
  }
}

// ======== 类字段未初始化 ========

class FieldTest {
  // ✅ Case 19: 有装饰器 — 不报告
  @State
  count: number;

  // ✅ Case 20: 下一行有 = 初始化 — 不报告
  data: string
    = 'default';

  // ❌ Case 21: 无初始化、无装饰器、无构造函数赋值
  missing: number;
}

// ======== this 类型 ========

class ChainClass {
  // ✅ Case 22: this?.xxx 可选链 — 不报告
  getValue(): string {
    return this?.name || '';
  }

  // ❌ Case 23: 返回 this 类型
  clone(): this {
    return this;
  }
}

// ======== @Builder console 回调 ========

@Builder
function myBuilder() {
  Column() {
    Button('click')
      .onClick(() => {
        // ✅ Case 24: 回调内的 console — 不报告
        console.log('clicked');
      })
  }
}

// ======== @Concurrent 闭包变量 ========

import { taskpool } from '@ohos.taskpool';

// ✅ Case 25: 使用的是 import 导入的模块 — 不报告
@Concurrent
function concurrentTask(data: string): string {
  const result = taskpool.execute(data);
  return result;
}
