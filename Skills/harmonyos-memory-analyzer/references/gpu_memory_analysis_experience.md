# GPU 内存分析经验文档

> 基于 5 次微信事件模式 trace + gpumem_process_info + hidumper 对比验证
> 以及京东 AllocEvent 归因分析实践
> 更新时间: 2026-06-30

---

## 一、三个数据源及其口径

### 1. trace GPU_VK_Alloc_Event / GPU_VK_Free_Event

- **捕获方式**: `ohos_malloc_hook_restrace` hook 拦截 `vkAllocateMemory` 调用
- **记录内容**: vkAllocateMemory 的请求大小（不是物理页提交量）
- **时间精度**: 纳秒级，逐事件记录
- **包含 external**: ❌ 不包含。external 通过系统 compositor 分配，不走 vkAllocateMemory
- **与物理显存的关系**: trace > 物理显存，因为 vkAllocateMemory 请求量 > 驱动实际提交量（惰性分配）
- **惰性分配机制**: vkAllocateMemory 只分配虚拟地址空间，不立即提交物理页。GPU 驱动采用延时使用策略，直到内存被实际写入时才按需提交物理页。典型案列：26.88 MB render target 是屏幕分辨率的 2 倍大小（MSAA），分配请求在 trace 里记录为 26.88 MB，但物理页可能只提交了一小部分。这是 trace 与 gpumem/used_summary 差距的主要原因之一。

### 2. /proc/gpumem_process_info

- **数据来源**: GPU 驱动内部统计
- **测量内容**: 驱动已提交的物理页（真实物理显存）
- **采样方式**: `cat /proc/gpumem_process_info`，需手动采集
- **关键字段**:
  - `used summary` — 上下文级总量（含 device + host + driver + kmd，不含 external/cq）
  - `Total U(device)` / `Total A(device)` — device 侧已使用/已分配
  - `Total U(host)` / `Total A(host)` — host 侧已使用/已分配
  - `vulkan external memory(not in total memory)` — 共享显存（dma-buf），不在 used summary 里
  - `cq memory(not in total memory)` — 命令队列显存，不在 used summary 里
- **注意**: `used summary` ≠ `Total U(device) + Total U(host)`，驱动内部有去重/特殊计算，差值 0.5-3.4 MB
- **优化关注**: `Total U(device)` 与 `Total A(device)` 的差值是 GPU 内存池的 overhead（已分配但未使用）。如果差值很大（如 A 比 U 大 20%+），说明 GPU 内存池碎片化严重，分配了大量 pool 但利用率低，需要优化内存池策略。同理 `Total U(host)` 与 `Total A(host)` 的差值也需关注。

### 3. hidumper --mem

- **GL**: 进程可见的 GPU 显存
- **Graph**: 显示缓冲（含 external + ION/Surface DMA）
- **采样方式**: `hidumper --mem <pid>`，正常间隔 ~1.9s

### 三者关系（已验证）

```
hidumper GL ≈ gpumem (VK used_summary + GLCL used_summary) + 部分 render_service
             ± 0.3 MB（空闲态）~ ± 12 MB（活跃态，RS 归属部分增大）

hidumper Graph ≈ gpumem external + ION/Surface DMA

trace GPU_VK > gpumem used_summary + external + cq
             差距 20-100 MB（vkAllocateMemory 请求量 > 驱动提交量，惰性分配）
```

**重要**: trace 不是真实物理显存。优化分析应以 GL / used_summary 为基准。

---

## 二、used summary 内部构成

### VK 上下文

```
used_summary（不含 external/cq）
├── Total U(device) — GPU 侧物理显存
│   ├── vulkan image — render target / 纹理
│   ├── vulkan buffer — GPU buffer
│   ├── vulkan default device — 上下文资源
│   ├── vulkan program — shader
│   ├── vulkan crc buffer — CRC buffer
│   ├── vulkan hebc header — HEBC header
│   └── vulkan fcp — FCP
├── Total U(host) — CPU 可访问
│   ├── host default memory
│   ├── host internal memory
│   ├── host vulkan command buffer
│   ├── host vulkan descriptor set
│   ├── host vulkan pipeline
│   ├── host vulkan shadermodule
│   └── 其他 host vulkan *
├── driver — 驱动开销（已包含在 used_summary 里）
└── kmd — 内核模块开销（已包含在 used_summary 里）

不计入 used_summary:
├── vulkan external memory — 共享显存（dma-buf），→ hidumper Graph
└── cq memory — 命令队列
```

### GLCL 上下文（OpenGL）

```
used_summary
├── Total used memory — channel 合计
├── driver
└── kmd
```

---

## 三、GL 与 used_summary 的对齐方法

### 验证方法

同时采集 hidumper 和 gpumem（同一秒内），按 PID 过滤目标应用的上下文。

脚本: `scripts/compare_gpu_mem_device.sh` + `scripts/parse_compare_gpu_mem.py`

### 对齐结果（空闲态示例）

```
hidumper GL = 43.10 MB
VK used_summary (ctx_302) = 40.98 MB
GLCL used_summary (ctx_304) = 1.83 MB
合计 = 42.81 MB
差值 = 0.29 MB ← render_service 归属目标应用的部分
```

### 活跃态差值更大

活跃渲染时 render_service 为目标应用分配更多显示缓冲，GL 与 used_summary 差值增大（可达 12-49 MB）。

### 常见错误

- ❌ 用 `device_alloc + host_alloc + OpenGL + driver + kmd` 推导 GL（差 7-24 MB）
- ❌ 用 `device_used + host_used` 推导 GL（漏了 host channels，差 3-23 MB）
- ✅ 用 `VK used_summary + GLCL used_summary` 推导 GL（差 0.3-12 MB，受 RS 归属影响）

---

## 四、GPU 上下文与进程的关系

### 同一进程可以有多个 GPU 上下文

```
ctx_302  46035  46035  used summary:42971136  com.tencent.wechat    ← 主线程创建的 VK
ctx_304  47070  46035  used summary:1916928   wechat                ← worker 线程创建的 GLCL
```

- 字段格式: `ctx_NNN  线程ID  进程ID  used summary:XXX  进程名`
- 同一进程（PID 相同）的不同线程可以创建不同的 GPU 上下文
- VK 上下文有 `Total U(device)`/`Total U(host)`，GLCL 上下文有 `Channel:` 和 `Total used memory`

### render_service 的影响

- render_service（pid=1751）的 GPU 显存可能远大于目标应用本身
- render_service 的部分显存归属目标应用（显示缓冲），计入目标应用的 hidumper GL
- 分析 gpumem 时**必须按 PID 过滤**，否则会混入 render_service 的数据

---

## 五、GPU 内存优化分析方法论

### 分析流程

1. **采集三源数据**: trace (GPU_VK 事件) + gpumem (used_summary) + hidumper (GL/Graph)
2. **以 GL / used_summary 为物理显存基准**，不以 trace 为基准
3. **用 gpumem channel 明细定位大块显存**（vulkan image / buffer / external / host vulkan *）
4. **用 trace 调用链定位分配来源**（哪个 SO / 哪个函数调用了 vkAllocateMemory）
5. **用截图对齐确认资源用途**（区分 swap chain / 相机预览 / 纹理 等）
6. **多次 trace 验证一致性**（区分确定性问题和偶发问题）
7. **确认渲染引擎**：从 gpumem 上下文名确认是 Impeller 还是 Skia（`VK_Impeller` = Impeller，`VK_UNKNOWN` 需看调用链）。微信等新 Flutter 应用走 Impeller，不走 Skia。分析时调用链描述和优化建议应使用正确的引擎名称。

### 优化方向判断原则

| 判断维度 | 方法 |
|---------|------|
| 是否泄漏 | trace 中 addr 是否有 alloc 无 free + gpumem used_summary 是否持续增长 |
| 是否可提前释放 | 截图对齐确认资源用途——swap chain 不能提前释放，临时资源可以 |
| 物理显存收益 | 用 used_summary 差值衡量，不用 trace 差值 |
| 是否确定性 | 多次 trace 验证（5/5 确认 vs 1/5 偶发） |

### 常见陷阱

| 陷阱 | 正确做法 |
|------|---------|
| 用 trace 数据作为物理显存基准 | 用 GL / used_summary |
| 直接比较 rel_sec 和 trace_time | 用绝对时间对齐（详见截图时间戳文档） |
| 假设 RT 是相机预览可提前释放 | 用截图确认 RT 用途 |
| 用 device_alloc + host_alloc 推导 GL | 用 VK used_summary + GLCL used_summary |
| gpumem 不按 PID 过滤 | 必须按目标应用 PID 过滤 |
| 假设 trace 包含 external | external 不走 vkAllocateMemory，trace 不含 |

---

## 六、工具链

### 采集脚本

| 脚本 | 作用 |
|------|------|
| `scripts/compare_gpu_mem_device.sh` | 设备端同时采集 hidumper + gpumem |
| `scripts/parse_compare_gpu_mem.py` | 解析对比数据，按 PID 过滤 |
| `scripts/capture_gpumem_device.sh` | 设备端采集 /proc/gpumem_process_info |
| `scripts/parse_gpumem_raw.py` | 解析 gpumem 为 summary + channels CSV |
| `scripts/align_screen_timestamps.py` | 截图时间戳对齐（加 trace_time 列） |

### 分析流程

1. `memory_analyze.sh` 抓取 trace + hidumper + smaps + gpumem + 截图
2. trace_streamer 解析 htrace → memory.db
3. `align_screen_timestamps.py` 对齐截图时间戳
4. `analyze_peak_memory.py` 生成峰值分析报告（含 Section 2.5 GPU 分析）
5. `compare_gpu_mem_device.sh` 单独验证 GL vs used_summary 对齐

### 注意事项

- gpumem 采集间隔建议 1 秒（与 hidumper 匹配）
- hiprofiler 落盘阶段需加超时（`-k` 参数导致进程不退出，已修复）
- 截图帧间隔 0.3-0.7s，无法捕捉亚秒级 UI 变化
- parse_compare_gpu_mem.py 必须按 PID 过滤，否则会抓到 render_service 的数据
