# GPU 内存深度分析报告模板

> 本模板基于 `gpu_vk_deep_analysis.md` (微信 Vulkan 分析) 提炼，适用于任意 GPU 事件类型的深度分析。
> 使用时将 `{{变量}}` 替换为实际数据，删除不适用的章节。

---

# {{EVENT_TYPE}} 深度分析报告

> 数据源: `{{DB_PATH}}`
> 应用: {{APP_NAME}} ({{PACKAGE_NAME}}, PID {{PID}})
> 峰值时间: {{PEAK_TS_MS}} ms (hidumper 峰值, 对齐到 trace: {{PEAK_TS_NS}} ns)
> 峰值相对 trace 起点: ~{{PEAK_REL_SEC}} 秒
> 分析方法: temp_unreleased (按地址追踪, 考虑地址复用和部分释放)
> 生成时间: {{DATE}}

---

## 一、总览

| 指标 | 值 |
|------|-----|
| 分析范围内分配事件 | {{ALLOC_COUNT}} 次 |
| 分析范围内释放事件 | {{FREE_COUNT}} 次 |
| 总分配量 | {{ALLOC_MB}} MB |
| 总释放量 | {{FREE_MB}} MB |
| **未释放内存** | **{{UNRELEASED_MB}} MB** |
| 未释放地址数 | {{UNRELEASED_ADDR_COUNT}} 个 |
| GPU 后端 | {{GPU_BACKEND}} (Vulkan / OpenGL ES / 两者兼有) |
| 最终归属 | **{{TOP_LIBRARY}}** |

### 关键发现

> 列出 3-5 条最重要的发现，每条包含数据支撑。

1. **{{发现1标题}}** — {{发现1描述，含数据}}
2. **{{发现2标题}}** — {{发现2描述，含数据}}
3. **{{发现3标题}}** — {{发现3描述，含数据}}
4. **{{发现4标题}}** — {{发现4描述，含数据}}
5. **{{发现5标题}}** — {{发现5描述，含数据}}

### 数据采集 SQL

```sql
-- 基本统计
SELECT 
  event_type,
  COUNT(*) as cnt,
  ROUND(SUM(heap_size)/1024.0/1024.0, 2) as total_mb,
  ROUND(AVG(heap_size)/1024.0, 2) as avg_kb,
  ROUND(MIN(heap_size)/1024.0, 2) as min_kb,
  ROUND(MAX(heap_size)/1024.0/1024.0, 2) as max_mb
FROM native_hook
WHERE event_type IN ('{{ALLOC_EVENT}}', '{{FREE_EVENT}}')
  AND start_ts <= {{PEAK_TS_NS}}
GROUP BY event_type;
```

---

## 二、分配大小分布

| 大小区间 | 分配次数 | 总量 (MB) | 平均大小 (MB) |
|----------|---------|----------|--------------|
| ≥25MB | {{N1}} | {{MB1}} | {{AVG1}} |
| 10-25MB | {{N2}} | {{MB2}} | {{AVG2}} |
| 4-10MB | {{N3}} | {{MB3}} | {{AVG3}} |
| 1-4MB | {{N4}} | {{MB4}} | {{AVG4}} |
| 512KB-1MB | {{N5}} | {{MB5}} | {{AVG5}} |
| <512KB | {{N6}} | {{MB6}} | {{AVG6}} |
| **合计** | **{{TOTAL_N}}** | **{{TOTAL_MB}}** | **{{TOTAL_AVG}}** |

**特征**: {{描述分配大小的分布特征，是否存在固定大小的分配模式，暗示什么样的内存管理策略}}

### 数据采集 SQL

```sql
SELECT 
  CASE 
    WHEN heap_size >= 26843545 THEN '>=25MB'
    WHEN heap_size >= 10485760 THEN '10-25MB'
    WHEN heap_size >= 4194304 THEN '4-10MB'
    WHEN heap_size >= 1048576 THEN '1-4MB'
    WHEN heap_size >= 524288 THEN '512KB-1MB'
    ELSE '<512KB'
  END as size_bucket,
  COUNT(*) as alloc_count,
  ROUND(SUM(heap_size)/1024.0/1024.0, 2) as total_mb,
  ROUND(AVG(heap_size)/1024.0/1024.0, 2) as avg_mb
FROM native_hook
WHERE event_type = '{{ALLOC_EVENT}}'
  AND start_ts <= {{PEAK_TS_NS}}
GROUP BY size_bucket
ORDER BY 
  CASE size_bucket
    WHEN '>=25MB' THEN 1
    WHEN '10-25MB' THEN 2
    WHEN '4-10MB' THEN 3
    WHEN '1-4MB' THEN 4
    WHEN '512KB-1MB' THEN 5
    ELSE 6
  END;
```

---

## 三、线程分布

| TID | 线程名 | 分配次数 | 分配 (MB) | 释放次数 | 释放 (MB) |
|-----|--------|---------|----------|---------|----------|
| {{TID1}} | {{NAME1}} | {{AC1}} | {{AM1}} | {{FC1}} | {{FM1}} |
| ... | ... | ... | ... | ... | ... |

### 线程角色分析

> 分析每个线程的角色：
> - 哪个线程负责分配？(通常是 raster/render 线程)
> - 哪个线程负责释放？(通常是 GC/回收线程)
> - 分配和释放是否在同一线程？(分离模式 vs 同步模式)
> - 是否有 IO 线程参与分配？(资源加载触发)

**关键模式**: {{描述线程分配/释放的模式}}

### 数据采集 SQL

```sql
SELECT 
  t.tid,
  t.name as thread_name,
  COUNT(CASE WHEN nh.event_type = '{{ALLOC_EVENT}}' THEN 1 END) as alloc_count,
  ROUND(SUM(CASE WHEN nh.event_type = '{{ALLOC_EVENT}}' THEN nh.heap_size ELSE 0 END)/1024.0/1024.0, 2) as alloc_mb,
  COUNT(CASE WHEN nh.event_type = '{{FREE_EVENT}}' THEN 1 END) as free_count,
  ROUND(SUM(CASE WHEN nh.event_type = '{{FREE_EVENT}}' THEN nh.heap_size ELSE 0 END)/1024.0/1024.0, 2) as free_mb
FROM native_hook nh
LEFT JOIN thread t ON nh.itid = t.id
WHERE nh.event_type IN ('{{ALLOC_EVENT}}', '{{FREE_EVENT}}')
  AND nh.start_ts <= {{PEAK_TS_NS}}
GROUP BY nh.itid
ORDER BY alloc_mb DESC;
```

---

## 四、时间线分析

### 4.1 事件时序

> 列出所有分配/释放事件的时间序列表，标注关键转折点。

```
时间(s)  事件类型        大小(MB)  地址            累计(MB)
─────────────────────────────────────────────────────────────
{{REL_SEC}}  {{EVENT}}   {{SIZE}}  {{ADDR}}        {{CUMUL}}  ← {{备注}}
...
```

### 4.2 累计内存曲线

![GPU 时间线]({{TIMELINE_PNG}})

**关键指标**:
- **历史最高水位 (High-water mark)**: {{HWM_MB}} MB (出现在 {{HWM_SEC}}s)
- **峰值时刻持有量**: {{FINAL_MB}} MB ({{PEAK_REL_SEC}}s，经过释放后的最终值)
- **差值**: {{HWM_MB}} - {{FINAL_MB}} = {{DIFF_MB}} MB，这部分在峰值前被释放

> **说明**: {{HWM_MB}} MB 是分析期间 GPU 内存的历史最高瞬时值，不是最终未释放量。峰值时刻经过多轮释放后，实际持有量为 {{FINAL_MB}} MB。

**阶段划分** (根据累计曲线的波动模式):
1. **0-{{T1}}s ({{阶段1名称}})**: {{阶段1描述}}
2. **{{T1}}-{{T2}}s ({{阶段2名称}})**: {{阶段2描述}}
3. **{{T2}}-{{PEAK_REL_SEC}}s ({{阶段3名称}})**: {{阶段3描述}}

### 时间线图生成脚本

```python
# 使用 matplotlib 生成时间线图
# 包含两个子图:
#   上图: 累计内存曲线 (折线图 + 分配/释放标记)
#   下图: 单次分配大小 (柱状图，按大小区间着色)
# 标注: 峰值时刻竖线、历史最高水位、阶段分区
# 输出: {{OUTPUT_DIR}}/{{EVENT_PREFIX}}_timeline.png
```

### 数据采集 SQL

```sql
SELECT 
  event_type,
  ROUND((start_ts - {{TRACE_START_NS}}) / 1000000000.0, 2) as rel_sec,
  ROUND(heap_size / 1024.0 / 1024.0, 2) as size_mb,
  addr
FROM native_hook
WHERE event_type IN ('{{ALLOC_EVENT}}', '{{FREE_EVENT}}')
  AND start_ts <= {{PEAK_TS_NS}}
ORDER BY start_ts ASC;
```

---

## 五、未释放内存详情 (temp_unreleased 方法)

### 5.1 按地址明细

| # | 地址 | 分配次数 | 释放次数 | 分配(MB) | 释放(MB) | 未释放(MB) | 分配时刻(s) |
|---|------|---------|---------|---------|---------|-----------|------------|
| 1 | {{ADDR1}} | {{AC1}} | {{FC1}} | {{AM1}} | {{FM1}} | **{{UM1}}** | {{T1}} |
| ... | ... | ... | ... | ... | ... | ... | ... |
| | **合计** | | | | | **{{TOTAL_UM}}** | |

### 5.2 未释放内存分类

| 类别 | 地址数 | 大小(MB) | 占比 |
|------|--------|---------|------|
| 大块未释放 (≥10MB) | {{N1}} | {{MB1}} | {{P1}}% |
| 中块未释放 (4-10MB) | {{N2}} | {{MB2}} | {{P2}}% |
| 小块未释放 (<4MB) | {{N3}} | {{MB3}} | {{P3}}% |
| **合计** | **{{TOTAL_N}}** | **{{TOTAL_MB}}** | **100%** |

### 5.3 地址复用

> 检查是否有地址被多次分配（地址复用）。列出复用的地址及其分配/释放历史。

{{地址复用描述，如果没有复用则说明 "无地址复用"}}

### 数据采集 SQL

```sql
-- 按地址追踪未释放内存
WITH addr_stats AS (
  SELECT 
    addr,
    SUM(CASE WHEN event_type = '{{ALLOC_EVENT}}' THEN heap_size ELSE 0 END) as total_alloc,
    SUM(CASE WHEN event_type = '{{FREE_EVENT}}' THEN heap_size ELSE 0 END) as total_free,
    COUNT(CASE WHEN event_type = '{{ALLOC_EVENT}}' THEN 1 END) as alloc_count,
    COUNT(CASE WHEN event_type = '{{FREE_EVENT}}' THEN 1 END) as free_count,
    MAX(CASE WHEN event_type = '{{ALLOC_EVENT}}' THEN start_ts END) as last_alloc_ts
  FROM native_hook
  WHERE event_type IN ('{{ALLOC_EVENT}}', '{{FREE_EVENT}}')
    AND start_ts <= {{PEAK_TS_NS}}
  GROUP BY addr
  HAVING total_alloc > total_free
)
SELECT 
  addr,
  alloc_count, free_count,
  ROUND(total_alloc/1024.0/1024.0, 2) as alloc_mb,
  ROUND(total_free/1024.0/1024.0, 2) as free_mb,
  ROUND((total_alloc - total_free)/1024.0/1024.0, 2) as unreleased_mb,
  ROUND(({{PEAK_TS_NS}} - last_alloc_ts) / 1000000.0, 2) as since_alloc_ms
FROM addr_stats
ORDER BY unreleased_mb DESC;
```

---

## 六、调用链分析

### 6.1 调用链模式汇总

| callchain_id | 未释放量(MB) | 分配次数 | 推测资源类型 |
|-------------|-------------|---------|-------------|
| {{CC1}} | {{UM1}} | {{N1}} | **{{TYPE1}}** |
| {{CC2}} | {{UM2}} | {{N2}} | **{{TYPE2}}** |
| ... | ... | ... | ... |

### 6.2 主要调用链详解

> **符号化状态**: 检查 `symbols` 表是否有已解析符号。
> - 如果 `symbols` 表为空: 标注 "libflutter.so 内部帧仅有偏移地址，无函数名"
> - 如果有符号: 使用函数名替代偏移地址
>
> **标注规则**:
> - **系统库** (ld-musl, libuv, libvulkan 等) — 基于库名可确认，直接标注
> - **业务库内部帧** — 加 `[推测: ...]` 前缀，表明是基于偏移地址模式和调用位置的推测
> - **调用链间的共享/差异关系** — 基于偏移地址的事实对比，用 `[与 A 相同]`、`[A 独有]` 标注

---

#### 调用链 {{LABEL}}: callchain {{CC_ID}} ({{UM_MB}} MB, 占 {{PERCENT}}%)

**分配统计**: {{ALLOC_N}} 次分配, 每次 {{SINGLE_MB}} MB, 合计 {{TOTAL_MB}} MB

**完整调用栈**:
```
depth  0: {{LIB0}} +{{OFFSET0}}    [推测: {{FUNC0}}]
depth  1: {{LIB1}} +{{OFFSET1}}    [推测: {{FUNC1}}]
...
depth  N: {{LIBN}} +{{OFFSETN}}    ← {{KNOWN_FUNC}}
...
```

**结构特征**:
- {{特征1: 是否经过 libuv 事件循环}}
- {{特征2: 与其他调用链的共享/分叉关系}}
- {{特征3: 调用栈深度、代码区域分布}}
- {{特征4: 独有帧的代码区域}}

**推测行为**: {{基于结构特征推测这条调用链在做什么，分配的是什么类型的 GPU 资源}}

**GPU 优化角度**:
- {{优化方向1}}
- {{优化方向2}}
- {{验证方法}}

> 对每条主要调用链重复以上模板。

---

## 七、生命周期分析

### 7.1 已释放分配的生命周期

| 指标 | 值 |
|------|-----|
| 已匹配分配-释放对 | {{PAIR_COUNT}} 对 |
| 平均生命周期 | {{AVG_LIFETIME}} ms |
| 最短生命周期 | {{MIN_LIFETIME}} ms |
| 最长生命周期 | {{MAX_LIFETIME}} ms |
| 平均分配大小 | {{AVG_SIZE}} MB |

### 7.2 生命周期模式

| 模式 | 数量 | 生命周期 | 说明 |
|------|------|---------|------|
| 即时释放 | {{N1}} 对 | ~{{T1}} ms | {{DESC1}} |
| 短生命周期 | {{N2}} 对 | {{T2_MIN}}-{{T2_MAX}} 秒 | {{DESC2}} |
| 长生命周期 | {{N3}} 对 | {{T3_MIN}}-{{T3_MAX}} 秒 | {{DESC3}} |

### 7.3 未释放分配的存活时间

| 分配时刻(s) | 存活时间(s) | 大小(MB) | 说明 |
|------------|------------|---------|------|
| {{T1_RANGE}} | {{ALIVE1}} | {{MB1}} | {{DESC1}} |
| {{T2_RANGE}} | {{ALIVE2}} | {{MB2}} | {{DESC2}} |
| ... | ... | ... | ... |

**关键发现**: {{总结未释放分配的存活时间模式，区分"尚未到释放时机" vs "可能的常驻资源"}}

### 数据采集 SQL

```sql
-- 生命周期分析: 匹配 alloc 和 free
WITH allocs AS (
  SELECT addr, start_ts as alloc_ts, heap_size,
    ROW_NUMBER() OVER (PARTITION BY addr ORDER BY start_ts) as rn
  FROM native_hook
  WHERE event_type = '{{ALLOC_EVENT}}' AND start_ts <= {{PEAK_TS_NS}}
),
frees AS (
  SELECT addr, start_ts as free_ts, heap_size,
    ROW_NUMBER() OVER (PARTITION BY addr ORDER BY start_ts) as rn
  FROM native_hook
  WHERE event_type = '{{FREE_EVENT}}' AND start_ts <= {{PEAK_TS_NS}}
),
matched AS (
  SELECT 
    a.addr, a.heap_size as alloc_size, f.heap_size as free_size,
    ROUND((f.free_ts - a.alloc_ts) / 1000000.0, 2) as lifetime_ms
  FROM allocs a
  JOIN frees f ON a.addr = f.addr AND a.rn = f.rn
)
SELECT 
  COUNT(*) as matched_pairs,
  ROUND(AVG(lifetime_ms), 2) as avg_lifetime_ms,
  ROUND(MIN(lifetime_ms), 2) as min_lifetime_ms,
  ROUND(MAX(lifetime_ms), 2) as max_lifetime_ms,
  ROUND(AVG(alloc_size)/1024.0/1024.0, 2) as avg_alloc_mb
FROM matched;
```

---

## 八、GPU 内存优化建议

### 8.1 当前 GPU 内存画像

| 资源类型 | 推测来源 | 大小(MB) | 占比 | 优化潜力 |
|---------|---------|---------|------|---------|
| {{TYPE1}} | {{SOURCE1}} | {{MB1}} | {{P1}}% | {{POTENTIAL1}} |
| {{TYPE2}} | {{SOURCE2}} | {{MB2}} | {{P2}}% | {{POTENTIAL2}} |
| ... | ... | ... | ... | ... |
| **合计** | | **{{TOTAL_MB}}** | **100%** | |

### 8.2 优化建议 (按收益排序)

#### 建议 1: {{优化标题}} (潜在收益: ~{{SAVING_MB}} MB)

**现状**: {{当前状况描述}}

**优化方向**:
- {{方向1}}
- {{方向2}}

**验证方法**: {{如何验证优化效果}}

> 对每条建议重复以上模板。

### 8.3 优化优先级总结

| 优先级 | 优化项 | 潜在收益 | 实施难度 | 依赖 |
|-------|--------|---------|---------|------|
| P0 | {{ITEM1}} | ~{{MB1}} MB | {{DIFF1}} | {{DEP1}} |
| P1 | {{ITEM2}} | ~{{MB2}} MB | {{DIFF2}} | {{DEP2}} |
| P2 | {{ITEM3}} | ~{{MB3}} MB | {{DIFF3}} | {{DEP3}} |

---

## 九、与其他 GPU 后端对比

| 指标 | {{THIS_BACKEND}} | {{OTHER_BACKEND}} |
|------|-----------------|-------------------|
| 分配事件 | {{AC1}} | {{AC2}} |
| 释放事件 | {{FC1}} | {{FC2}} |
| 总分配 | {{AM1}} MB | {{AM2}} MB |
| 未释放 | {{UM1}} MB | {{UM2}} MB |

**结论**: {{对比结论}}

---

## 十、方法说明

### temp_unreleased 方法 vs 简单 alloc-free 方法

| 对比项 | temp_unreleased (本报告) | 简单 alloc-free |
|--------|------------------------|----------------|
| 计算方式 | 按地址追踪，每个地址的 alloc - free | 总 alloc - 总 free |
| 地址复用处理 | 正确处理同一地址的多次分配/释放 | 不考虑地址复用 |
| 部分释放处理 | 正确处理 alloc > free 的部分释放 | 不考虑 |
| 本案例结果 | {{UM_TEMP}} MB ({{N_ADDR}} 地址) | {{UM_SIMPLE}} MB |
| 差异 | {{差异说明}} | — |

---

## 附录: 变量对照表

| 变量 | 说明 | GPU_VK 示例值 |
|------|------|--------------|
| `{{EVENT_TYPE}}` | 事件类型标题 | GPU_VK_Alloc_Event |
| `{{ALLOC_EVENT}}` | 分配事件名 | GPU_VK_Alloc_Event |
| `{{FREE_EVENT}}` | 释放事件名 | GPU_VK_Free_Event |
| `{{EVENT_PREFIX}}` | 事件前缀 (用于文件名) | gpu_vk |
| `{{GPU_BACKEND}}` | GPU 后端类型 | Vulkan |
| `{{PEAK_TS_MS}}` | hidumper 峰值时间 (ms) | 1782289641238 |
| `{{PEAK_TS_NS}}` | 对齐后的 trace 峰值时间 (ns) | 1031090029104501 |
| `{{TRACE_START_NS}}` | trace 起始时间 (ns) | 1031039380724073 |
| `{{PEAK_REL_SEC}}` | 峰值相对 trace 起点的秒数 | 50.5 |
| `{{DB_PATH}}` | 数据库路径 | output/.../memory.db |
| `{{APP_NAME}}` | 应用名 | 微信 |
| `{{PACKAGE_NAME}}` | 包名 | com.tencent.wechat |
| `{{PID}}` | 进程 ID | 37785 |
| `{{TIMELINE_PNG}}` | 时间线图文件名 | gpu_vk_timeline.png |
| `{{OUTPUT_DIR}}` | 输出目录 | output/nativehook_xxx/ |

### 适配其他 GPU 事件

| GPU 后端 | ALLOC_EVENT | FREE_EVENT | EVENT_PREFIX |
|---------|-------------|------------|-------------|
| Vulkan | GPU_VK_Alloc_Event | GPU_VK_Free_Event | gpu_vk |
| OpenGL ES | GPU_GLES_Alloc_Event | GPU_GLES_Free_Event | gpu_gles |
| Mmap | MmapEvent | MunmapEvent | mmap |
| ION DMA | ION_Alloc_Event | ION_Free_Event | ion |
