# 并发编程模式

> **领域**：并发 | **何时加载**：需要选择 TaskPool vs Worker 或实现多线程任务时

## 并发策略选择

| 策略 | 适用场景 | 方案 |
|------|---------|------|
| 异步并发 | 单次I/O、轻量任务 | Promise / async/await |
| 多线程并发 | CPU密集、耗时任务 | TaskPool / Worker |

## TaskPool vs Worker 选择

| 场景 | 推荐 |
|------|------|
| 大多数耗时任务 | TaskPool |
| >3分钟CPU密集（不含异步等待） | Worker |
| 需线程持久化 | Worker |
| 需优先级/取消/延迟/序列 | TaskPool |
| 大量分散任务 | TaskPool |

| 特性 | TaskPool | Worker |
|------|---------|--------|
| 生命周期 | 自动 | 手动管理（最多64线程） |
| 任务取消 | 支持 | 不支持 |
| 线程复用 | 支持 | 不支持 |
| 优先级 | 支持 | API18+ |
| LongTask(>3min) | 支持 `taskpool.LongTask` | Worker 本身支持 |

## TaskPool 关键规则

```ts
import { taskpool } from '@kit.ArkTS';

@Concurrent
function add(num1: number, num2: number): number {
  return num1 + num2;
}

const task = new taskpool.Task(add, 1, 2);
const result = await taskpool.execute(task);
```

**@Concurrent 约束**：
- 禁止使用闭包变量（只能用import变量、参数、局部变量）
- 自定义类/函数必须在独立文件中定义再import
- 返回值类型必须支持序列化
- 禁止使用@State/@Prop/@Link等UI装饰器类型
- async @Concurrent 函数不能返回 pending Promise，必须用await等待resolve

**API速查**：
- `taskpool.execute(task, priority?)` — 执行任务
- `taskpool.cancel(task)` — 取消任务
- `taskpool.execute(task, delayMs)` — 延迟执行
- `taskpool.TaskGroup` + `addTask()` — 任务组
- `taskpool.SerialQueue` + `enqueue()` — 序列队列
- `taskpool.LongTask` — 超过3分钟的连续任务

## Worker 关键规则

```ts
const workerInstance = new worker.ThreadWorker('entry/ets/workers/worker.ets');
workerInstance.onmessage = (e) => { /* 收到消息 */ };
workerInstance.postMessage('hello');
workerInstance.terminate(); // 手动销毁
```

- Worker文件不能使用export语法
- Worker线程不能使用AppStorage
- 多级Worker：子Worker生命周期必须在父Worker之内
- 错误处理用 `onAllErrors`（全局异常，线程存活），不用 `onerror`（仅同步异常，线程销毁）

## @Sendable（跨线程引用传递）

大数据（>100KB）或类实例携带方法时用@Sendable替代序列化：

```ts
@Sendable
class SharedData {
  name: string = '';
  constructor(name: string) { this.name = name; }
}
```

**约束**：@Sendable类不支持与@Observed/@ObservedV2混用。Worker/TaskPool线程不支持V2状态管理装饰器。

## 通用注意事项

- Worker/TaskPool线程禁止使用UI模块和非线程安全模块
- 序列化上限16MB
- 不用async/await在aboutToDisappear中
- ArrayBuffer默认转移（原线程不可用），用 `setCloneList` 改为克隆