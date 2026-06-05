// 测试用例：Sendable 继承限制
// 预期：应检测出 2 个违规

// 基础类定义
class NonSendable {
  data: string = 'test';
}

@Sendable
class SendableBase {
  value: number = 0;
}

// ❌ Case 1: Sendable 类继承非 Sendable 类
@Sendable
class Bad1 extends NonSendable {
  extra: number = 1;
}

// ❌ Case 2: 非 Sendable 类继承 Sendable 类
class Bad2 extends SendableBase {
  name: string = 'bad';
}

// ✅ Case 3: Sendable 类继承 Sendable 类（合法）
@Sendable
class SendableParent {
  id: number = 0;
}

@Sendable
class Good1 extends SendableParent {
  name: string = 'good';
}

// ✅ Case 4: 非 Sendable 类继承非 Sendable 类（合法）
class Parent {
  value: string = 'parent';
}

class Good2 extends Parent {
  child: string = 'child';
}
