// ArkTS Code Review - 测试用例：Sendable 类不支持 ! 断言
// 预期：detect_sendable_non_null_assertion 报告 3 个

// ❌ Case 1: @Sendable 同行，成员使用 ! 断言
@Sendable class BadSendable1 {
  name!: string;          // ❌ 编译报错
  count!: number;         // ❌
  private data!: Object;  // ❌
}

// ✅ Case 2: @Sendable 类，显式初始值 — 不报告
@Sendable class GoodSendable1 {
  name: string = '';
  count: number = 0;
  private data: string = '';
}

// ✅ Case 3: @Sendable 类，构造函数赋值 — 不报告
@Sendable
class GoodSendable2 {
  name: string;
  constructor(n: string) {
    this.name = n;
  }
}

// ✅ Case 4: 非 Sendable 类使用 ! 断言 — ArkTS 合法，不报告
class NormalClass {
  driver!: ISomeInterface;
  viewModel!: SomeViewModel;
}

// ✅ Case 5: @Sendable 类的方法 — 不报告
@Sendable class SendableWithMethod {
  value: number = 0;
  getValue(): number {
    return this.value;
  }
}
