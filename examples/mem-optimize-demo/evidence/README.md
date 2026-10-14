# 合成内存证据说明

## 数据性质

这是为 MemOptimize 集成实验制作的合成证据集。文件格式可读、字段可追溯，但并非由真实设备或 profiler 采集。

## 场景

- 场景 ID：`demo-session-load`
- 应用：`com.example.memoptimizedemo`
- 观测窗口：应用启动后进入演示页面，执行一次“制造内存压力”，随后点击“释放页面资源”
- 目标：检查重复数据、缓冲利用率和退出页面后的持有情况

## 文件

- `capture-metadata.json`：采集范围、口径和限制
- `process-memory-timeline.csv`：进程 PSS/RSS 时间线
- `retained-allocations.csv`：仍被持有对象的容量、物理占用、EPR 和调用路径
- `duplicate-groups.json`：内容重复组
- `retention-paths.json`：对象持有路径
- `source-correlation.json`：证据与源码符号的对应关系

## 分析约束

- `present_bytes` 是合成的对象驻留页估计，不等于进程 PSS。
- `cumulative_allocated_bytes` 是观测窗口内累计分配流量，不等于当前存量。
- 单次 still-held 观测不能证明泄漏。
- `estimated_reclaimable_bytes` 只是需要实测验证的理论上限。
