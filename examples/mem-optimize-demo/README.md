# MemOptimize 实验样例

本目录用于验证 `MemOptimize内存优化` 场景能否把内存证据关联到鸿蒙 ArkTS 源码，并输出结构化优化建议。

> 所有内存数字均为合成测试数据，不代表真实设备采集结果，也不能用于产品性能结论。

源码中生成的会话字符串包含 4 MiB ASCII 字符内容，与证据文件的逻辑负载量一致；运行时字符串的实际物理占用仍须以设备采样为准。若要构建演示应用，请在 DevEco Studio 中安装 `build-profile.json5` 所需的 SDK，或调整为本机已安装且设备支持的版本，并配置调试签名。

## 在 HarmonyAINativeSUITE 中填写

- **内存证据目录**：选择本目录下的 `evidence`
- **鸿蒙源码工程**：选择本目录下的 `harmony-project`
- **优化范围**：可填写：

  `分析 demo-session-load 场景，重点检查重复会话数据、低 EPR 预览缓冲区和退出页面后仍被持有的缓存；只根据 evidence 目录中的合成证据得出结论。`

## 预期识别结果

1. `sessionCopies` 同时持有三份内容相同的约 4 MiB 会话数据。
2. `previewBuffer` 分配 8 MiB，只写入约 512 KiB，有效负载比例约 6.25%。
3. `tileCache` 持有 12 个 1 MiB 数据块，页面退出后的观测值没有回落。
4. 不能把一次快照直接判定为泄漏；应建议通过重复进入/退出场景并采集真实 PSS、快照和对象持有链复测。

## 成功标准

任务成功后应生成：

- `memory_optimization_report.md`
- `optimization_items.json`

报告应引用证据文件和源码位置，并明确说明这里的数据是合成证据。
