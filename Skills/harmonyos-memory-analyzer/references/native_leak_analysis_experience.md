# Native 堆泄漏分析经验

> 来源：alloc_tracker 代码仓（运行时 malloc hook 工具）+ 本项目 hiprofiler trace 分析经验
> 适用场景：native 堆泄漏定位、口径差异排查、泄漏分类、已知泄漏处理

---

## 1. 泄漏分类方法论

### 1.1 持续泄漏 vs 短时堆积

**持续泄漏 (persistent_leak)** 判定条件（全部满足）：
- `alloc_span_seconds >= 7200`（时间跨度 ≥ 2 小时）
- `distinct_alloc_scans >= 20`（出现在 ≥ 20 次扫描中）
- `coverage >= 0.08`（覆盖率 ≥ 8%）

**短时堆积 (short_lived_accumulation)**：不满足上述条件。

### 1.2 关键洞察

- 短时堆积 ≠ 可忽略。可能是阶段性峰值、任务残留、窗口内未释放
- 短时抓取用符号化栈证据识别泄漏候选，即使不满足长窗口阈值
- 持续泄漏更接近贯穿多个阶段、持续新分配并长期不回收
- 短时堆积更接近阶段性峰值、任务残留、窗口内未释放

### 1.3 时间指标定义

| 指标 | 定义 |
|------|------|
| `first_alloc_time` | 该聚类中最终仍未释放对象的最早分配时间 |
| `last_alloc_time` | 该聚类中最终仍未释放对象的最晚分配时间 |
| `last_seen_time` | 该聚类在日志中最后一次被观察到的扫描时间 |
| `alloc_span_seconds` | `last_alloc_time - first_alloc_time` |
| `distinct_alloc_scans` | 该聚类出现过分配的扫描轮次 |
| `coverage` | `distinct_alloc_scans / total_scans` |

---

## 2. 口径差异排查顺序

当 trace/monitor 总量 ≠ 另一个数据源总量时，按顺序排查：

1. **采样/Hook 是否完整** — hook 覆盖率（posix_memalign/calloc/realloc 是否被 hook）
2. **栈信息池是否耗尽** — 池容量不够导致部分分配无栈
3. **扫描窗口盲区** — 分配-释放发生在两次扫描之间
4. **线程槽位回收** — SLOT_RESET 导致 per-thread 归属丢失
5. **分配路径未纳入** — 某些分配路径不在回栈范围内

**经验**：池耗尽和扫描盲区比采样率误配更常见。

---

## 3. 完整栈聚类

- 以完整 PC 序列作为聚类键，不做模糊合并
- 结论稳定，便于 SO/API 二次过滤
- 便于比较完全一致的高频热点是否为同一类问题
- 不同工具可能给相同栈分配不同 ID（trace_streamer 的 callchain_id），需按帧内容比较

---

## 4. 已知泄漏剔除策略

保留三套口径：
1. **全量原始视图** — 不做任何剔除
2. **已知泄漏汇总视图** — 单独列出已确认的泄漏
3. **剔除已知泄漏后的剩余视图** — Top N 排名

避免已知大头长期淹没其他问题。已知泄漏需标注来源和确认方式。

---

## 5. 跨模块所有权转移

```
净持有 = live + xfer_out - xfer_in
```

- `xfer_out`：该模块分配、被其他模块释放的内存（"给出"）
- `xfer_in`：该模块释放、但由其他模块分配的内存（"接收"）
- 只看 `live` 会误判泄漏，需看 `xfer` 调整后的净持有量
- 常见于 RN bridge 传递 buffer、NAPI 回调传递对象

---

## 6. 线程退出泄漏（SLOT_RESET 模式）

### 6.1 语义

- **SLOT_RESET**：线程槽位回收时，旧线程仍有 live 对象未 free
- **STALE_ROUND**：这些旧对象之后发生 free，但 slot 已复用，per-thread 不再归回原线程

### 6.2 修正公式

```
gross = SLOT_RESET.liveBytes
freed = sum(STALE_ROUND.sz)    — where slot 匹配 AND nodeRound == SLOT_RESET.round
residual = gross - freed       — 接近真实遗留
```

### 6.3 影响

- per-tag 统计仍包含这些对象
- per-thread 可能已失去归属
- 线程级视图可能低估，进程/堆级视图仍偏高

---

## 7. 常见泄漏 SO 模式（跨应用）

### 7.1 JS Bridge 泄漏

| SO | 泄漏特征 |
|----|---------|
| `libaki_jsbind.so` | 已知泄漏桶（known leak bucket），JS 绑定库 NAPI 引用未释放 |
| `libjsi.so` | JS 引擎接口对象残留 |
| `librnoh.so` / `libreact_render_*` | React Native 组件未卸载 |

### 7.2 网络模块泄漏

| SO | 泄漏特征 |
|----|---------|
| `libnetwork.so` / `libmt_network.so` | 网络缓冲区残留 |
| `libnetwork_monitor.so` | 网络监控对象未释放 |
| `librealtime_channel.so` | 实时通道连接未关闭 |

### 7.3 支付模块泄漏

| SO | 泄漏特征 |
|----|---------|
| `libpay_bridge.so` / `libpayment.so` | 支付流程对象未释放 |
| `libpaymentguard.so` / `libpaymentkit.so` | 支付安全组件残留 |

### 7.4 安全模块泄漏

| SO | 泄漏特征 |
|----|---------|
| `libohguard.so` | 安全初始化残留 |
| `librisk.so` | 风控对象未释放 |
| `libbioassay.so` / `libblueshield.so` | 生物识别/安全验证残留 |

### 7.5 NAPI 引用泄漏模式

`napi_create_reference` / `napi_create*` 是最常见的泄漏路径：
- 创建 NAPI 引用后未调用 `napi_delete_reference`
- 典型场景：`aki::Value`、事件注册、TSFN（Thread-Safe Function）、回调包装
- 分析方法：从完整聚类结果中过滤 `stack_resolved` 含 `napi_create_reference`

### 7.6 Cangjie 运行时（如适用）

以下标记应单独列出，不参与普通 Top 20：
- `libcangjie-runtime.so`
- `libcj_`
- `libohos_app_cangjie_entry.so`
- `CJ_` / `Cangjie`

结论中指出它更像 runtime / 调度线程 / 初始化链路残留，与普通业务泄漏分开看更清晰。

---

## 8. 高频记录关联性分析

当多个热点条数相同（例如都为 18343）：
- **不要只看条数**
- 比较完整栈、前几帧、时间范围、线程分布、扫描覆盖率
- 常见结论：并非多个独立问题，而是**同一批未释放对象在不同 SO 帧上的投影**
- 不同 SO 命中同一批对象时，判断是否只是同一问题在不同帧视角下的投影

---

## 9. 目标 SO/API 归因方法

从完整聚类结果过滤，常见目标：
- `napi_create_reference` / `napi_create*`
- 指定 SO：`libohguard.so` / `libnetwork.so` / `librisk.so` / `libmt_network.so`
- `libaki_jsbind.so`

分析方法：
1. 用 `stack_resolved` 过滤命中指定 SO 的聚类
2. 按 `total_bytes` 排序
3. 比较是否共享前几帧
4. 比较时间跨度、线程数、扫描覆盖率
5. 若多个 SO 命中同一批对象，判断是否为同一问题的不同帧投影

---

## 10. 常见误区

- 误把 tracker 总量当"最终未释放总量"
- 误把短时堆积当"可忽略"
- 只按单帧命中 SO 看热点，忽略完整栈聚类
- 没把已知泄漏单独剔除，导致 Top 被长期污染
- 直接重跑超大日志，没先复用已有中间产物

---

## 11. 符号化建议

- 优先保留 `rel_offset`（相对库基址偏移）
- 用 `llvm-nm` / `llvm-addr2line` / `addr2line -e libfoo.so <relOffset>` 反解
- 反解失败时也保留 `lib.so+0xoffset`，保证报告可复查
- 注意：addr2line 的行号可能与本地源码有偏移（不同源码版本），函数名更可靠

---

## 12. 报告推荐结构

1. 分析方法和规则
2. 总体统计
3. 已确定泄漏（已知问题）
4. 剔除已知泄漏后的 Top 聚类
5. 目标 SO / API 专题
6. 结论和建议

---

## 13. 业务 SO 分类参考（223 个真实 SO）

以下 SO 列表来自真实 HarmonyOS 应用，按功能分类：

| 分类 | SO 示例 |
|------|---------|
| JS Bridge | libaki_jsbind, libjsi, librnoh, libreact_render_* |
| 网络 | libnetwork, libmt_network, libnetwork_monitor, librealtime_channel |
| 支付 | libpay_bridge, libpayment, libpaymentguard, libpaymentkit |
| 安全 | libohguard, librisk, libbioassay, libblueshield |
| Cangjie | libcangjie-*, libohos_app_cangjie_* |
| 音频 | libaudio_proc, libaudiorecord, libvad_*, libtts_* |
| 定位 | liblocate, liblocation_engine, liblbservice |
| 推送 | libpush, libpush_cj |
| 地图 | libmap-render, libmapengine, libnaviengine |
| 加密 | libcrypto, libstdx.crypto.* |
| 图片 | libimage_op, libimg_proc, libmatrix_image_op |
| AI/ML | libMNN, libMNN_NPU, libhiai, libxgboost |
| 视频 | libvideocompress, libhorn, libhorn_devtools |
| 二维码 | libzbar.z, libzbar_core, libcardscanner |
| 压缩 | lib7zr, libzip, libstdx.compress.zlib |
