// 测试用例：@Builder UI 语法规则（扩展）
// 预期：应检测出 12 个违规
//   - 全局 @Builder function: 1 个本地变量 + 1 个本地作用域 + 4 个状态修改 = 6 个
//   - 组件内 @Builder 方法: 1 个本地变量 + 1 个 console + 1 个 switch + 1 个本地作用域 + 2 个状态修改 = 6 个
// Case 5/6 通过补充插值检查（原始行）检出，Case 9/10 通过普通行检出
// Case 12-17 验证组件内 @Builder 方法格式（无 function 关键字）的检测能力

// ==================== 本地作用域检测 ====================

// ❌ Case 1: Builder 中创建独立的本地作用域
@Builder
function testLocalScope1() {
  Column() {
    {
      Text('Inside local scope')  // 独立作用域
    }
  }
}

// ❌ Case 2: Builder 中嵌套本地作用域
@Builder
function testLocalScope2() {
  {
    let temp = 1;
    Text(`${temp}`)
  }
}

// ✅ Case 3: 合法的组件作用域
@Builder
function testValidScope() {
  Column() {
    Text('Valid component scope')
  }
}

// ✅ Case 4: 合法的 if 语句
@Builder
function testValidIf(show: boolean) {
  if (show) {
    Text('Shown')
  }
}

// ==================== 状态修改检测 ====================

// ❌ Case 5: Builder 中在模板字符串内修改状态
@Component
struct TestMutation {
  @State count: number = 0;

  @Builder
  myBuilder() {
    Text(`${this.count++}`)  // ❌ 直接修改状态
  }

  build() {
    Column() {
      this.myBuilder()
    }
  }
}

// ❌ Case 6: Builder 中在模板字符串内使用自增
@Component
struct TestIncrement {
  @State value: number = 0;

  @Builder
  customBuilder() {
    Column() {
      Text(`Value: ${++this.value}`)  // ❌ 直接修改状态
    }
  }

  build() {
    this.customBuilder()
  }
}

// ✅ Case 7: 在事件回调中修改状态（合法）
@Component
struct TestValidMutation {
  @State count: number = 0;

  @Builder
  validBuilder() {
    Column() {
      Text(`Count: ${this.count}`)  // ✅ 只读取
      Button('Increment')
        .onClick(() => {
          this.count++;  // ✅ 在事件回调中修改，合法
        })
    }
  }

  build() {
    this.validBuilder()
  }
}

// ✅ Case 8: 只读取状态（合法）
@Component
struct TestReadOnly {
  @State message: string = 'Hello';

  @Builder
  displayBuilder() {
    Text(this.message)  // ✅ 只读取，合法
  }

  build() {
    this.displayBuilder()
  }
}

// ==================== bug fix 验证：修复前漏报，现在正确检测 ====================

// ❌ Case 9: Builder 中直接赋值（bug fix 验证：修复前漏报）
@Component
struct TestDirectAssign {
  @State count: number = 0;

  @Builder
  mutatingBuilder() {
    Column() {
      Text('test')
      this.count = 1  // ❌ 直接赋值修改状态，不在事件回调中
    }
  }

  build() {
    this.mutatingBuilder()
  }
}

// ❌ Case 10: Builder 中使用递减运算符（bug fix 验证：修复前漏报）
@Component
struct TestDecrement {
  @State value: number = 10;

  @Builder
  decrementBuilder() {
    Column() {
      Text('decrement test')
      this.value--  // ❌ 递减修改状态，不在事件回调中
    }
  }

  build() {
    this.decrementBuilder()
  }
}

// ✅ Case 11: 赋值在事件回调中（合法，不报告）
@Component
struct TestAssignInCallback {
  @State total: number = 0;

  @Builder
  validAssignBuilder() {
    Column() {
      Text(`Total: ${this.total}`)  // ✅ 只读取
      Button('Add')
        .onClick(() => {
          this.total = this.total + 1  // ✅ 在事件回调中赋值，合法
        })
    }
  }

  build() {
    this.validAssignBuilder()
  }
}

// ==================== 组件内 @Builder 方法格式测试（无 function 关键字）====================
// 以下用例验证检测器对组件内 @Builder methodName() 格式的支持

// ❌ Case 12: 组件内 @Builder 方法中声明本地变量
@Component
struct TestComponentBuilderLocalVar {
  @State count: number = 0;

  @Builder
  itemBuilder() {
    let temp = this.count;  // ❌ 不允许声明本地变量
    Text(`${temp}`)
  }

  build() {
    Column() {
      this.itemBuilder()
    }
  }
}

// ❌ Case 13: 组件内 @Builder 方法中使用 console
@Component
struct TestComponentBuilderConsole {
  @Builder
  logBuilder() {
    console.log('debug message');  // ❌ 不允许使用 console
    Text('test')
  }

  build() {
    this.logBuilder()
  }
}

// ❌ Case 14: 组件内 @Builder 方法中使用 switch 语句
@Component
struct TestComponentBuilderSwitch {
  @State type: number = 1;

  @Builder
  switchBuilder() {
    switch (this.type) {  // ❌ 不允许使用 switch
      case 1:
        Text('One')
        break
      default:
        Text('Other')
    }
  }

  build() {
    this.switchBuilder()
  }
}

// ❌ Case 15: 组件内 @Builder 方法中创建本地作用域
@Component
struct TestComponentBuilderLocalScope {
  @Builder
  scopeBuilder() {
    Column() {
      {  // ❌ 不允许创建独立作用域
        Text('Inside scope')
      }
    }
  }

  build() {
    this.scopeBuilder()
  }
}

// ❌ Case 16: 组件内 @Builder 方法中直接修改状态（赋值）
@Component
struct TestComponentBuilderMutation {
  @State count: number = 0;

  @Builder
  mutateBuilder() {
    Text('before mutation')
    this.count = 100;  // ❌ 不允许直接修改状态
  }

  build() {
    this.mutateBuilder()
  }
}

// ❌ Case 17: 组件内 @Builder 方法中直接修改状态（自增）
@Component
struct TestComponentBuilderIncrement {
  @State value: number = 0;

  @Builder
  incrementBuilder() {
    Column() {
      Text('test')
      this.value++  // ❌ 不允许直接修改状态
    }
  }

  build() {
    this.incrementBuilder()
  }
}

// ✅ Case 18: 组件内 @Builder 方法在事件回调中修改状态（合法）
@Component
struct TestComponentBuilderValidMutation {
  @State count: number = 0;

  @Builder
  validBuilder() {
    Column() {
      Text(`${this.count}`)
      Button('Add')
        .onClick(() => {
          this.count++  // ✅ 在事件回调中修改，合法
        })
    }
  }

  build() {
    this.validBuilder()
  }
}

// ✅ Case 19: 组件内 @Builder 方法只读取状态（合法）
@Component
struct TestComponentBuilderReadOnly {
  @State message: string = 'Hello';

  @Builder
  readOnlyBuilder() {
    Text(this.message)  // ✅ 只读取，合法
  }

  build() {
    this.readOnlyBuilder()
  }
}
