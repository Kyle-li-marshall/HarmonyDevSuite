---
title: leak-taskpool-backlog-oom
summary: 以「taskpool 入队速度远大于消费速度，队列积压导致 Task 及参数长期存活、内存膨胀乃至 OOM」为抽象问题；文内 SequenceRunner、单次爆发上万 Task 等为**当前收录样例**（持续扩充）。当用户提到 taskpool、SequenceRunner、并发任务排队、点击后 OOM、worker 串行执行慢时使用；应举一反三检索**任意**短时大量 `execute` 与低并发消费者的组合。INDEX 根因名：`TaskPool 积压 OOM`。
---

## Fix Generator 怎么用本文件

- 归因根因类型命中上表时，读本文件并对照下方「修复示例（合并入队 / 节流）」改代码。
- 单次循环大量 `taskpool.execute`、消费串行慢 → 合并任务、限流、降并发入队，避免队列无限堆积。
- 单次超大分配（retainedSizePercent 极高）在 INDEX 无专文，按 `model_text` 定位分配点；定时器/监听见对应 fault 文件。

## 已收录参考示例

### 现象/场景

- 示例中在**单次** `onClick` 里用 `for` 循环连续调用 `info`，每次创建 `Task` 并 `execute` 入队；`SequenceRunner` 按序**串行**执行 `printLog`，消费速度远低于这一瞬间的入队速度，大量任务在 taskpool 内部队列中排队，相关对象（任务描述、参数绑定等）在执行完成前都会占用内存，堆积到一定程度即可能 OOM。

### 代码示例

```ts
import { taskpool } from '@kit.ArkTS';

@Concurrent
function printLog(id: number, message: string) {
    console.log(`xxx`)
}

class TestLogger {
    private loggerSeq?: taskpool.SequenceRunner = new taskpool.SequenceRunner('MoltenLogger');

    info(id: number, message: string): void {
        let task: taskpool.Task = new taskpool.Task(printLog, id, message)
        this.loggerSeq?.execute(task)
    }
    // 手动释放 SequenceRunner
    destroy(): void {
        if (this.loggerSeq) {
            this.loggerSeq.terminate();
            this.loggerSeq = undefined;
        }
    }
}

let count = 0;

@Entry
@Component
struct Index {
    @State message: string = 'Hello World';
    logger: TestLogger = new TestLogger();

    // 页面卸载时自动释放
    aboutToDisappear(): void {
        this.logger.destroy();
    }

    build() {
    RelativeContainer() {
            Button(this.message)
            .id('HelloWorld')
            .onClick(() => {
            for (let i = 0; i < 10000; i++) {
                count++;
                this.logger.info(count, "xxxx")
            }
        })
    }
    .height('100%')
    .width('100%')
    }
}
```

### 原因（为何像「泄露」、本质是什么）

- **生产远大于消费**：`SequenceRunner` 保证同一序列上的任务按顺序执行，同一时刻有效并发约为 1；而循环在**主线程上极短时间**内提交了上万次 `execute`，队列深度可达万级。
- **每个 `Task` 在执行前都是存活对象**：任务会持有待传给 `@Concurrent` 函数的参数（如 `id`、`message`）及调度所需元数据；在 worker 逐个执行完之前，这些都不会释放，因此**积压的任务数 ≈ 额外常驻内存规模**。
- **与典型泄漏的区别**：典型泄漏是错误生命周期导致对象永久可达；此处多为**可预期的队列膨胀**——若停止入队并让队列跑完，内存通常可下降；修复方向是**限流、合并、丢弃低优先级任务或换并行策略**。

### 修复示例（合并入队 / 节流）

```ts
// 差：onClick 内 for 循环 new Task 并 execute 上万次（见上文问题示例）
// 好：合并为少量 Task，或限制入队速率（计数器/节流函数按业务自选）

@Concurrent
function printLogBatch(start: number, count: number, message: string) {
  for (let i = 0; i < count; i++) {
    console.log(xxx);
  }
}

// 单次点击只入队一个 Task，由 worker 内循环消化（参数顺序与 @Concurrent 函数一致）
let task: taskpool.Task = new taskpool.Task(printLogBatch, startId, 10000, 'xxxx');
this.loggerSeq?.execute(task);
```

（也可保留「多 Task」但加**队列深度上限**、采样丢弃、防抖等；关键是生产速率与 `SequenceRunner` 消费速率匹配。）
