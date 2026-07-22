---
title: leak-sharedarraybuffer-worker-retain
summary: 以「跨线程传递的共享缓冲在任一侧仍被长期引用导致无法回收」为抽象问题；文内 SharedArrayBuffer + Worker 为**当前收录样例**（持续扩充）。当用户提到 Worker、postMessage、跨线程大缓冲、Transferable 时使用；应举一反三检索**任意**跨线程所有权/引用未双向清理的路径。INDEX 根因名：`SharedArrayBuffer / Worker 持有`。
---

## Fix Generator 怎么用本文件

- 归因命中跨线程共享缓冲、Worker 仍持有引用时，读本文件并对照下方示例改代码。
- **主线程/Worker**：消息传递或 transfer 后，双方在适当时机置空本地缓冲引用，避免双持（见下方示例）。
- 单线程闭包隐式持有 SAB → [leak-closure-hold-large-object.md](leak-closure-hold-large-object.md) 中 SharedArrayBuffer 小节。

## 已收录参考示例

### 现象/场景
- 共享内存传递给 Worker 后，主线程/worker 线程任一侧仍保留引用，会导致这块内存持续被持有。

### 代码示例

主线程：
```ts
const worker = new Worker('worker.ts');
let sharedBuffer = new SharedArrayBuffer(102400);

// 若使用 transfer 列表：主线程侧通常不应再读写已转移的 buffer（语义以当前引擎文档为准）
worker.postMessage({ buffer: sharedBuffer }, [sharedBuffer]);

// 主线程侧：用完即断开本地引用，避免与 Worker 侧「双持」
sharedBuffer = null;
```

worker 线程：
```ts
let retainedBuffer: SharedArrayBuffer | null = null;
onmessage = (e) => {
  retainedBuffer = e.data.buffer;
  // Worker 侧：处理完毕后同样置空，完成「双向」可达性清理（示意）
  retainedBuffer = null;
};
```
