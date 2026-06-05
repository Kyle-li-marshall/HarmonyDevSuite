// 测试用例：检测器优化验证
// 预期：应检测出精确的违规，减少误报

// ==================== 1. TaskPool 装饰器冲突优化（预期 2-3 个违规） ====================
import taskpool from '@ohos.taskpool';

@Component
struct TaskOptimized {
  @State userName: string = 'Alice';
  @Prop userAge: number = 25;
  plainData: string = 'plain';

  // ❌ Case 1: 传递 @State 变量
  async executeTask1() {
    await taskpool.execute(myTask, this.userName);  // 应检测到
  }

  // ❌ Case 2: 传递 @Prop 变量
  async executeTask2() {
    const result = await taskpool.execute(myTask, this.userAge);  // 应检测到
  }

  // ✅ Case 3: 传递普通成员变量（推荐）
  async executeTask3() {
    await taskpool.execute(myTask, this.plainData);  // 不应检测
  }

  // ✅ Case 4: 传递局部变量（推荐）
  async executeTask4() {
    const localData = 'data';
    await taskpool.execute(myTask, localData);  // 不应检测
  }
}

// ❌ Case 5: 更复杂的场景 - 多参数
@Component
struct ComplexTask {
  @State count: number = 0;

  async multiParamTask() {
    const plainValue = 100;
    await taskpool.execute(myTask, this.count, plainValue);  // 应检测到 count
  }
}

// ==================== 2. Private 成员访问优化（预期 1-2 个违规） ====================

class UserService {
  private apiKey: string = 'secret-key';
  private userId: number = 12345;

  public getKey(): string {
    return this.apiKey;  // ✅ 类内部访问，不应检测
  }

  public authenticate() {
    console.log(this.userId);  // ✅ 类内部访问，不应检测
  }
}

class DataManager {
  private cache: Map<string, any> = new Map();

  public set(key: string, value: any) {
    this.cache.set(key, value);  // ✅ 类内部访问，不应检测
  }
}

// ❌ Case 6: 类外部访问 private 成员
const service = new UserService();
const leaked = service.apiKey;  // 应检测到

// ❌ Case 7: 另一个类中访问
class HackerClass {
  tryAccess() {
    const svc = new UserService();
    const stolen = svc.userId;  // 应检测到
  }
}

// ✅ Case 8: 正常使用公共 API（推荐）
const service2 = new UserService();
const validKey = service2.getKey();  // 不应检测

// ✅ Case 9: 内置对象访问（推荐，不应误报）
console.log('Starting...');
Math.random();
JSON.stringify({ data: 'test' });

// ==================== 3. 函数重载冲突优化（预期 1-2 个违规） ====================

// ❌ Case 10: 完全相同的重载（参数和返回类型都相同）
function processData(value: string): void;
function processData(value: string): void;  // 应检测到
function processData(value: any): any {
  console.log(value);
}

// ✅ Case 11: 合法的重载 - 不同参数类型（推荐）
function convertValue(value: string): string;
function convertValue(value: number): string;
function convertValue(value: boolean): string;
function convertValue(value: any): string {
  return String(value);
}

// ✅ Case 12: 合法的重载 - 不同参数数量（推荐）
function formatText(text: string): string;
function formatText(text: string, maxLength: number): string;
function formatText(text: string, maxLength?: number): string {
  if (maxLength) {
    return text.substring(0, maxLength);
  }
  return text;
}

// ✅ Case 13: 合法的重载 - 不同返回类型（推荐）
function getData(id: number): string;
function getData(id: string): number;
function getData(id: any): any {
  return typeof id === 'number' ? 'data' : 123;
}

// ❌ Case 14: 可选参数冲突（更微妙的情况）
function updateUser(name: string, age?: number): void;
function updateUser(name: string, age?: number): void;  // 应检测到
function updateUser(name: string, age?: number): void {
  console.log(name, age);
}

// ✅ Case 15: 可选参数合法重载（推荐）
function createUser(name: string): void;
function createUser(name: string, age: number): void;
function createUser(name: string, age?: number): void {
  console.log(name, age);
}

// ==================== 4. 混合场景（确认无误报） ====================

// ✅ 正常的类层次结构
class BaseService {
  protected config: any = {};

  protected getConfig() {
    return this.config;  // 不应检测
  }
}

class ExtendedService extends BaseService {
  private apiUrl: string = 'https://api.example.com';

  public fetch() {
    console.log(this.config);  // 继承的protected，不应检测
    return this.apiUrl;  // 私有但在类内，不应检测
  }
}

// ✅ 正常的函数使用
function helperFunction(data: string) {
  return data.toUpperCase();
}

const result = helperFunction('test');  // 不应检测

// ==================== 总结 ====================
// 预期检测违规数:
// - TaskPool 装饰器冲突: 3 个
// - Private 成员访问: 2 个
// - 函数重载冲突: 2 个
// 总计: 7 个

// 优化目标:
// - 减少误报: 正常的类内访问、内置对象、继承关系不应误报
// - 提高准确度: 精确识别真正的违规场景
// - 保持检测率: 不应漏报真正的问题
