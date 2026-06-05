// 测试用例：Sendable 类成员必须显式初始化
// 预期：应检测出 3 个违规

// ❌ Case 1: Sendable 成员未初始化
@Sendable
class Bad1 {
  data: Map<string, string>;
}

// ❌ Case 2: Sendable 多个成员未初始化
@Sendable
class Bad2 {
  name: string;
  age: number;
  active: boolean;
}

// ❌ Case 3: Sendable 部分成员未初始化
@Sendable
class Bad3 {
  initialized: string = 'test';
  uninitialized: number;
}

// ✅ Case 4: Sendable 成员已初始化（合法）
@Sendable
class Good1 {
  data: Map<string, string> = new Map();
}

// ✅ Case 5: Sendable 可选成员（合法）
@Sendable
class Good2 {
  data?: Map<string, string>;
  count?: number;
}

// ✅ Case 6: Sendable 在构造函数中初始化（合法 - 但此检测器不完全检测）
@Sendable
class Good3 {
  data: string;

  constructor() {
    this.data = 'initialized in constructor';
  }
}

// ✅ Case 7: 非 Sendable 类未初始化（合法）
class NonSendable {
  data: string;
}
