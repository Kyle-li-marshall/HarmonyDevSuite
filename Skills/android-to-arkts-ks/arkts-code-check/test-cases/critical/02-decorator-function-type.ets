// 测试用例：@State/@Prop/@Link 不支持 Function 类型
// 预期：应检测出 4 个违规

@Component
struct MyComponent {
  // ❌ Case 1: @State + 箭头函数类型
  @State callback: () => void = () => {};

  // ❌ Case 2: @Prop + Function 类型
  @Prop handler: Function;

  // ❌ Case 3: @Link + 函数类型
  @Link onClick: (event: Event) => void;

  // ❌ Case 4: @Provide + Function 类型
  @Provide globalHandler: Function;

  // ✅ Case 5: 使用接口类型（推荐方式）
  @State callbackInterface: ICallback = new CallbackImpl();

  // ✅ Case 6: 普通函数（无装饰器，合法）
  private normalCallback: () => void = () => {};

  build() {
    Column() {
      Text('Test')
    }
  }
}

// 推荐的回调接口定义
interface ICallback {
  invoke(): void;
}

class CallbackImpl implements ICallback {
  invoke(): void {
    console.log('Callback invoked');
  }
}
