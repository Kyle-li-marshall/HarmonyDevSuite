// 实验测试用例：验证 @Styles/@Extend/@AnimatableExtend 是否遵循 UI 语法规则
// 目的：通过编译测试确定是否需要添加类似 @Builder 的 UI 语法规则检测器
// 预期：如果这些装饰器遵循 UI 语法规则，以下标记为 ❌ 的代码应该编译失败

// ==================== @Styles 装饰器测试 ====================

// ❓ Test 1: @Styles 中声明本地变量
@Styles
function testStylesLocalVar() {
  const width = 100;  // ❓ 是否允许声明本地变量？
  .width(width)
  .height(200)
}

// ❓ Test 2: @Styles 中使用 console
@Styles
function testStylesConsole() {
  console.log('Styles test');  // ❓ 是否允许使用 console？
  .width(100)
  .backgroundColor(Color.Red)
}

// ❓ Test 3: @Styles 中创建本地作用域
@Styles
function testStylesScope() {
  {  // ❓ 是否允许本地作用域？
    .width(100)
    .height(200)
  }
}

// ❓ Test 4: @Styles 中使用 switch（但文档明确说不支持逻辑组件）
// 注意：文档已明确 @Styles 不支持 if/else 逻辑组件，switch 可能也不支持
@Styles
function testStylesSwitch(type: number) {
  switch(type) {  // ❓ 是否允许 switch？
    case 1:
      .width(100)
      break
    case 2:
      .width(200)
      break
  }
}

// ✅ 已知合法：@Styles 允许事件回调中修改状态
@Component
struct TestStylesEvent {
  @State heightValue: number = 100;

  @Styles
  fancy() {
    .width(200)
    .onClick(() => {
      this.heightValue = 200;  // ✅ 文档明确允许
    })
  }

  build() {
    Column() {
      Text('Test')
        .fancy()
    }
  }
}

// ==================== @Extend 装饰器测试 ====================

// ❓ Test 5: @Extend 中声明本地变量
@Extend(Text)
function testExtendLocalVar(size: number) {
  const calculatedSize = size * 2;  // ❓ 是否允许声明本地变量？
  .fontSize(calculatedSize)
}

// ❓ Test 6: @Extend 中使用 console
@Extend(Text)
function testExtendConsole() {
  console.log('Extend test');  // ❓ 是否允许使用 console？
  .fontSize(20)
  .fontColor(Color.Blue)
}

// ❓ Test 7: @Extend 中创建本地作用域
@Extend(Text)
function testExtendScope() {
  {  // ❓ 是否允许本地作用域？
    .fontSize(20)
    .fontColor(Color.Red)
  }
}

// ❓ Test 8: @Extend 中使用 switch
@Extend(Text)
function testExtendSwitch(type: number) {
  switch(type) {  // ❓ 是否允许 switch？
    case 1:
      .fontSize(20)
      break
    case 2:
      .fontSize(30)
      break
  }
}

// ❓ Test 9: @Extend 中使用三元表达式
@Extend(Text)
function testExtendTernary(condition: boolean) {
  condition ? .fontColor(Color.Red) : .fontColor(Color.Blue)  // ❓ 是否允许三元表达式？
}

// ✅ 已知合法：@Extend 支持参数和事件回调
@Extend(Text)
function validExtend(onClick: () => void) {
  .fontSize(20)
  .backgroundColor(Color.Blue)
  .onClick(onClick)  // ✅ 文档明确支持
}

// ==================== @AnimatableExtend 装饰器测试 ====================

// ❓ Test 10: @AnimatableExtend 中声明本地变量
@AnimatableExtend(Text)
function testAnimatableLocalVar(width: number) {
  const adjustedWidth = width + 10;  // ❓ 是否允许声明本地变量？
  .width(adjustedWidth)
}

// ❓ Test 11: @AnimatableExtend 中使用 console
@AnimatableExtend(Text)
function testAnimatableConsole(size: number) {
  console.log('Animatable test:', size);  // ❓ 是否允许使用 console？
  .fontSize(size)
}

// ❓ Test 12: @AnimatableExtend 中创建本地作用域
@AnimatableExtend(Text)
function testAnimatableScope(width: number) {
  {  // ❓ 是否允许本地作用域？
    .width(width)
  }
}

// ❓ Test 13: @AnimatableExtend 中使用 switch
@AnimatableExtend(Text)
function testAnimatableSwitch(type: number) {
  switch(type) {  // ❓ 是否允许 switch？
    case 1:
      .width(100)
      break
    case 2:
      .width(200)
      break
  }
}

// ❓ Test 14: @AnimatableExtend 中使用三元表达式
@AnimatableExtend(Text)
function testAnimatableTernary(condition: boolean, width: number) {
  condition ? .width(width) : .width(width * 2)  // ❓ 是否允许三元表达式？
}

// ✅ 已知合法：@AnimatableExtend 基本用法
@AnimatableExtend(Text)
function validAnimatable(width: number) {
  .width(width)  // ✅ 文档示例
}

// ==================== 测试说明 ====================

/*
编译指令：
使用 HarmonyOS DevEco Studio 或 hvigorw 编译此文件

预期结果分析：
1. 如果 Test 1-14 中的任何一个编译失败，说明该装饰器遵循对应的 UI 语法规则
2. 如果所有测试都编译通过，说明这些装饰器不遵循 UI 语法规则，不需要添加检测器

具体场景：
- 本地变量 (Test 1, 5, 10): 如果失败 → 需要 detect_<decorator>_local_variable
- console (Test 2, 6, 11): 如果失败 → 需要 detect_<decorator>_console_usage
- 本地作用域 (Test 3, 7, 12): 如果失败 → 需要 detect_<decorator>_local_scope
- switch (Test 4, 8, 13): 如果失败 → 需要 detect_<decorator>_switch_usage
- 三元表达式 (Test 9, 14): 如果失败 → 需要 detect_<decorator>_ternary_expression

决策矩阵：
装饰器 | 如果全部通过 | 如果部分失败 | 如果全部失败
-------|------------|------------|------------
@Styles | 不需检测器 | 仅添加失败规则检测器 | 添加全部检测器 (5个)
@Extend | 不需检测器 | 仅添加失败规则检测器 | 添加全部检测器 (5个)
@AnimatableExtend | 不需检测器 | 仅添加失败规则检测器 | 添加全部检测器 (5个)

记录结果到：PHASE6_EXPERIMENTAL_RESULTS.md
*/
