// 测试用例：阶段一剩余10个检测器
// 预期：应检测出约 20+ 个违规

// ==================== 1. Symbol 类型（预期 3 个违规） ====================
// ❌ Case 1: Symbol 类型注解
let key: Symbol = Symbol('key');

// ❌ Case 2: Symbol() 调用
const sym = Symbol('unique');

// ❌ Case 3: Symbol.for 使用
const globalSym = Symbol.for('app.id');

// ✅ Case 4: 合法的字符串常量（推荐方式）
const KEY = 'unique_key';

// ==================== 2. 计算属性名（预期 2 个违规） ====================
// ❌ Case 5: 对象字面量计算属性名
const propName = 'dynamic';
const obj1 = { [propName]: 'value' };

// ❌ Case 6: 复杂表达式计算属性名
const obj2 = { [`key_${Date.now()}`]: 'value' };

// ✅ Case 7: 合法的字面量属性（推荐方式）
const obj3 = { key: 'value' };
obj3[propName] = 'dynamicValue';

// ==================== 3. @LocalBuilder 作用域（预期 1 个违规） ====================
// ❌ Case 8: 全局 @LocalBuilder（应该在组件内）
@LocalBuilder function globalBuilder() {
  Text('Global')
}

// ✅ Case 9: 组件内 @LocalBuilder（推荐方式）
@Component
struct MyComponent {
  @LocalBuilder function localBuilder() {
    Text('Local')
  }

  build() {
    Column() {
      this.localBuilder()
    }
  }
}

// ==================== 4. Sendable 接口实现（预期 1 个违规） ====================
// ❌ Case 10: 非 Sendable 类实现 Sendable 接口
@Sendable
interface ISendableData {
  value: number;
}

class NonSendableImpl implements ISendableData {
  value: number = 0;
}

// ✅ Case 11: Sendable 类实现 Sendable 接口（推荐方式）
@Sendable
class SendableImpl implements ISendableData {
  value: number = 0;
}

// ==================== 5. Sendable 字面量初始化（预期 1 个违规） ====================
@Sendable
class SendableData {
  name: string = '';
}

// ❌ Case 12: 使用字面量初始化
const data1: SendableData = { name: 'test' };

// ✅ Case 13: 使用 new 创建（推荐方式）
const data2: SendableData = new SendableData();

// ==================== 6. TaskPool 装饰器冲突（预期 1 个违规） ====================
import taskpool from '@ohos.taskpool';

@Component
struct TaskComponent {
  @State stateData: string = 'data';

  // ❌ Case 14: 传递 @State 变量到 TaskPool
  async executeTask() {
    await taskpool.execute(myTask, this.stateData);
  }
}

// ✅ Case 15: 传递普通数据（推荐方式）
async function safeExecute() {
  const plainData = 'data';
  await taskpool.execute(myTask, plainData);
}

// ==================== 7. 函数重载冲突（预期 1 个违规） ====================
// ❌ Case 16: 相同参数列表的重载
function processData(value: string): void;
function processData(value: string): string;  // 冲突
function processData(value: string): any {
  return value;
}

// ✅ Case 17: 不同参数列表的重载（推荐方式）
function convertValue(value: string): string;
function convertValue(value: number): string;
function convertValue(value: any): string {
  return String(value);
}

// ==================== 8. 抽象类实例化（预期 1 个违规） ====================
abstract class AbstractBase {
  abstract method(): void;
}

// ❌ Case 18: 实例化抽象类
const instance1 = new AbstractBase();

// ✅ Case 19: 实例化具体类（推荐方式）
class ConcreteBase extends AbstractBase {
  method(): void {}
}
const instance2 = new ConcreteBase();

// ==================== 9. Private 成员访问（预期 1-2 个违规） ====================
class MyClass {
  private secretData: string = 'secret';

  public getSecret(): string {
    return this.secretData;  // ✅ 类内部访问
  }
}

// ❌ Case 20: 类外部访问 private 成员
const myObj = new MyClass();
const leaked = myObj.secretData;  // 可能违规

// ==================== 10. Sendable 布局变更（预期 2 个违规） ====================
@Sendable
class SendableObject {
  name: string = '';
  value: number = 0;
}

const sendableObj = new SendableObject();

// ❌ Case 21: 删除 Sendable 属性
delete sendableObj.name;

// ❌ Case 22: 动态添加 Sendable 属性
sendableObj['newProp'] = 'value';

// ✅ Case 23: 修改现有属性（推荐方式）
sendableObj.name = 'updated';
sendableObj.value = 100;

// ==================== 总结 ====================
// 预期检测违规数: 约 17-18 个
// 覆盖检测器: 10 个
