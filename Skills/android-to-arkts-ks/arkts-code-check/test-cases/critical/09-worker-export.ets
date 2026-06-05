// 测试用例：Worker 文件中禁止使用 export
// 文件名必须包含 'worker' 才会触发检测
// 预期：应检测出 5 个违规

// ❌ Case 1: 导出函数
export function doWork() {
  return 'work done';
}

// ❌ Case 2: 导出类
export class WorkerTask {
  execute() {}
}

// ❌ Case 3: 导出常量
export const WORKER_NAME = 'myWorker';

// ❌ Case 4: 导出 default
export default function() {
  console.log('Default export');
}

// ❌ Case 5: 导出接口
export interface WorkerConfig {
  timeout: number;
}

// ✅ Case 6: 内部定义（合法）
function internalWork() {
  return 'internal';
}

// ✅ Case 7: 内部类（合法）
class InternalTask {
  run() {}
}

// ✅ Case 8: 推荐的 Worker 通信方式
const workerPort = worker.workerPort;

workerPort.onmessage = (e: MessageEvents) => {
  const data = e.data;
  // 处理消息
  const result = internalWork();
  // 发送结果
  workerPort.postMessage(result);
}
