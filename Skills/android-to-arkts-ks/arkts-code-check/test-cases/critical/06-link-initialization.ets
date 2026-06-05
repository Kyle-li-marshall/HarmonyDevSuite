// 测试用例：@Link/@ObjectLink 不能在声明时初始化
// 预期：应检测出 3 个违规

@Observed
class MyClass {
  value: string = 'test';
}

@Component
struct ChildComponent {
  // ❌ Case 1: @Link 初始化字符串
  @Link data: string = 'initial';

  // ❌ Case 2: @Link 初始化数字
  @Link count: number = 0;

  // ❌ Case 3: @ObjectLink 初始化对象
  @ObjectLink obj: MyClass = new MyClass();

  // ✅ Case 4: 合法的 @Link（无初始化）
  @Link validData: string;

  // ✅ Case 5: 合法的 @ObjectLink（无初始化）
  @ObjectLink validObj: MyClass;

  // ✅ Case 6: 普通属性初始化（合法）
  private normalProp: string = 'normal';

  build() {
    Column() {
      Text(this.validData)
      Text(this.validObj.value)
    }
  }
}

@Component
struct ParentComponent {
  @State parentData: string = 'parent';
  @State parentObj: MyClass = new MyClass();

  build() {
    Column() {
      ChildComponent({ validData: $parentData, validObj: $parentObj })
    }
  }
}
