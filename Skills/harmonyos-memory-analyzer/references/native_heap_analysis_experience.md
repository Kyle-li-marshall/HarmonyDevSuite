# Native Heap 内存分析经验文档

> 基于 京东 (com.jd.hm.mall) AllocEvent 归因分析实践
> 更新时间: 2026-06-30

---

## 一、trace AllocEvent 与 hidumper native_heap_pss 的对账

### 数据口径差异

```
hidumper native_heap_pss = 
    jemalloc heap (malloc/free，trace 应捕获)
    + jemalloc meta (arena 元数据，trace 不捕获)
    + brk heap (brk 系统调用，trace 不捕获)
    + musl heap (小量)
```

trace AllocEvent net（alloc - free）< native_heap_pss，原因：
1. **hook 覆盖不全**：nativehook 可能只 hook 了部分分配函数，`posix_memalign`/`calloc`/`realloc` 等可能未被捕获
2. **jemalloc 内部分配**：jemalloc 自身的 arena 结构、tcache 不走应用层 malloc
3. **brk heap**：不经过 malloc，trace 不捕获

### 对账实例（京东）

```
trace AllocEvent net:     374 MB
hidumper native_heap_pss: 549 MB
差值:                     174 MB（hook 覆盖不全 + jemalloc 内部 + brk）

jemalloc 细分:
  jemalloc heap:   535 MB (97.3%) ← malloc/free，trace 应捕获
  jemalloc meta:   6.2 MB  (1.1%)  ← trace 不捕获
  brk heap:        7.6 MB  (1.4%)  ← trace 不捕获
```

**结论**：以 hidumper native_heap_pss 为真实 native heap 基准，trace 只覆盖部分（约 68%）。

### AllocEvent 分类对账方法

将未释放的 AllocEvent 按生命周期分类，可以精确对账 trace net 与 hidumper PSS：

| 类别 | 定义 | 对账意义 |
|------|------|---------|
| Cat A | 窗口内分配，到 trace 结束从未释放 | 真泄漏，永久占用 |
| Cat B | 窗口内分配又释放，但 alloc > free（净余） | 部分释放，有残留 |
| Cat C | 窗口内分配，峰值后释放 | 延迟释放，峰值时占用 |
| Cat D | 释放窗口前分配的旧内存 | 减少 net，不影响峰值 |

四类合计 = AllocEvent net，应与 hidumper native_heap_pss 吻合。

---

## 二、AllocEvent 归因策略

### 归因诉求区分（重要）

归因策略取决于分析目标，两种诉求选帧方向相反：

| 分析目标 | 选帧策略 | 离 hook 距离 | 典型结果 | 适用场景 |
|---------|---------|------------|---------|---------|
| **谁触发的** | 选外层帧 | 越远越好 | 业务入口函数（startRender、startWorkWrapper） | 内存优化分析，定位业务逻辑 |
| **谁实际申请的** | 选内层帧 | 越近越好 | 实际分配者（operator new、ObjectFactory、av_malloc） | SO 库内存归属，定位分配实现 |

**不能混用**：用内层帧做"谁触发的"分析会归因到析构函数/operator new；用外层帧做"谁实际申请的"分析会归因到业务入口而非实际分配者。

当前脚本 `analyze_outer_attribution.py` 默认用**外层帧**策略，适用于"谁触发的"诉求（内存优化分析）。

### 问题：最内层帧归因到析构函数

默认穿透取最内层非基础设施帧（最接近 malloc），容易取到：
- `~__value_func()` 析构函数
- `shared_ptr::~shared_ptr()` 引用计数释放
- `operator new` / `__libcpp_allocate` C++ 运行时

这些都不是业务逻辑，无法指导优化。

### 解决方案：最外层帧 + 三方库优先

1. **优先归因到三方应用库**：调用栈中路径包含 `data/storage/el1/bundle` 的帧（应用自带的 SO 和 entry.hap），取最外层的三方库帧
2. **回退到系统库**：无三方库时，取最外层非基础设施帧
3. **基础设施库列表**（穿透时跳过）：
   - `ld-musl`, `libc++`, `libc++_shared`, `libc++_static`, `libstdc++`, `libc-sys`
   - `libnative_hook`, `libdfmalloc`
   - `libuv.so`, `libffrt.so`, `libtaskpool`, `libipc_single`
   - `libbegetutil`, `appspawn`, `libace_napi`
   - `stub.an`, `libark_jsruntime`, `libark_jsoptimizer`
   - `libdh-linux`, `libhmulibs`, `libappnative`

### 为什么最外层

```
depth=0  ld-musl (malloc)           ← 最内层，基础设施
depth=1  ld-musl                    ← 基础设施
depth=2  libc++_shared (operator new) ← C++ 运行时，不是业务
depth=3  libTaroV8 (some_helper)    ← utility
depth=4  libTaroV8 (createNode)     ← 业务函数
depth=5  libTaroV8 (startRender)    ← 最外层，业务入口 ✅
depth=6  libuv (uv_run)             ← 基础设施
```

最外层非基础设施帧 = 事件循环调度的 callback = 业务入口。

---

## 三、常见错误

| 错误 | 后果 | 正确做法 |
|------|------|---------|
| 用最内层帧归因 | 39 万个分配归因到 `~__value_func()` 析构函数 | 用最外层帧 |
| libc++_shared 归因为三方库 | 58 MB 归因到 operator new 而非真正调用者 | libc++_shared 加入基础设施列表 |
| 百分比计算 v['mb']/total_mb | v['mb'] 是字节，total_mb 是 MB，结果 2600 万% | v['mb']/1048576/total_mb*100 |
| 159 万 addr 逐个 Python 查询 | 超时（>10 分钟） | 用 SQL CTE + ROW_NUMBER 批量 |
| 关联子查询 WHERE depth=(SELECT MAX...) | 极慢 | 用 ROW_NUMBER() OVER (PARTITION BY ...) |
| ORDER BY depth 方向错误 | DESC 选了内层帧（readFile），ASC 才选外层帧（startWorkWrapper） | 确认 depth 方向：depth=0=外层用 ASC，depth=0=内层用 DESC |
| 误认为同一 callchain 的 addr 归因到同一函数 | readFile 75 个 addr 预期全归到 work，实际只 12 MB 归到 startWorkWrapper，其余分散 | 不同 callchain_id 最外层 app 帧不同，addr 会分散归因 |
| AllocEvent 和 ARKTS_HEAP 简单相加 | 同一物理内存被算两次 | 两者追踪不同层（native malloc vs ArkTS GC 对象），不应跨类型相加 |
| 用平均值代替实际大小 | 74MB÷148=512KB 误认为每次 512KB，实际是 1MB×74 + 8B×74 两种大小 | 按 heap_size GROUP BY 看实际分布，不用平均值 |
| 混淆峰值和总量 | 把全 trace 74 次当成峰值 44 次 | 明确标注"峰值时"和"全 trace"两个口径 |
| 每个	addr 多次 alloc | 误认为同一 addr 有 2 次 alloc | 按 addr GROUP BY 验证，1MB 和 8B 在不同 addr 上 |

---

## 四、libc++_shared.so 的特殊性

应用可能打包自己的 `libc++_shared.so`，路径为：
```
/proc/XXX/root/data/storage/el1/bundle/libs/arm64/libc++_shared.so
```

- 路径匹配三方库模式 `data/storage/el1/bundle`
- 但实际是 C++ 运行时（`operator new`、`__libcpp_allocate` 等）
- 不是业务逻辑，应加入基础设施库列表跳过
- 否则 58 MB 的 operator new 会被错误归因到 libc++_shared，而非真正的调用者（如 libTaroHarmonyLibraryV8、libjdmpnative 等）

系统也有 `libc++_shared.so`（`/system/lib64/libc++_shared.so`），两个版本功能相同。

---

## 五、大数据量 SQL 性能

### 问题

159 万个未释放 addr，逐个查询 callchain 会导致超时。

### 解决方案

用纯 SQL CTE + ROW_NUMBER() 批量处理：

```sql
WITH unreleased AS (...),         -- 未释放 addr
last_alloc AS (...),              -- 每个 addr 最后一次 alloc 的 callchain_id
app_frames AS (
    SELECT ..., ROW_NUMBER() OVER (PARTITION BY addr ORDER BY depth DESC) as rn
    FROM ... WHERE dd.data LIKE '%data/storage/el1/bundle%' AND {infra_conditions}
),
app_outer AS (SELECT addr, lib, sym FROM app_frames WHERE rn = 1),
sys_frames AS (...),               -- 同上但不过滤 bundle 路径
sys_outer AS (SELECT ... WHERE rn = 1)
SELECT COALESCE(ao.lib, so.lib, '(穿透失败)') FROM ...
```

**禁止**：关联子查询 `WHERE depth = (SELECT MAX(depth) FROM ... WHERE ...)`，在大表上极慢。
**替代**：`ROW_NUMBER() OVER (PARTITION BY addr ORDER BY depth DESC)` + `WHERE rn = 1`。

---

## 六、工具

| 脚本 | 作用 |
|------|------|
| `scripts/analyze_outer_attribution.py` | AllocEvent 归因分析（最外层帧 + 三方库优先） |

### 用法

```bash
python3 scripts/analyze_outer_attribution.py \
    --db output/xxx/memory.db \
    --hidumper output/xxx/hidumper_capture.csv \
    --output output/xxx/alloc_attribution_app_lib.md
```

---

## 七、窗口分析方法论（70-130s 滑动阶段）

### 问题：只统计 Cat A 导致差异无法解释

初始分析只统计了"窗口内分配且到 trace 结束从未释放"的地址（Cat A = 44 MB），但实际窗口 Net 是 78 MB，差异 34 MB 无法解释。

### 正确方法：四类拆解

窗口 Net = 78.1 MB 并非全部是"泄漏"，而是四类内存行为的叠加：

| 类别 | 大小 | 地址数 | 说明 |
|------|------|--------|------|
| **Cat A** | **+44.0 MB** | 100,445 | 窗口内分配，到 trace 结束从未释放（**真泄漏**） |
| **Cat B** | **+25.0 MB** | 281,924 | 窗口内分配又释放，但 alloc > free（**净余**） |
| **Cat C** | **+24.6 MB** | 175,672 | 窗口内分配，130s 之后才释放（**延迟释放**） |
| **Cat D** | **-15.6 MB** | 13,107 | 释放 70s 前分配的旧内存（**减少 net**） |
| **合计** | **78.1 MB** | 571,148 | 与 hidumper 完全吻合 ✅ |

### 分类逻辑

```python
# 分类每个地址
for addr in window_alloc_addrs:
    has_global_free = addr in global_free_set
    has_after_free = addr in after_window_free_set
    
    if not has_global_free:
        cat_a[addr] = alloc_sum  # 从未释放
    elif has_after_free:
        cat_c[addr] = alloc_sum - window_free_sum  # 延迟释放
    else:
        cat_b[addr] = alloc_sum - window_free_sum  # 窗口净余

# Cat D: 窗口内有 free 但 alloc 在窗口外
for addr in window_free_addrs:
    if addr not in window_alloc_addrs:
        cat_d[addr] = free_sum  # 释放旧内存

# 验证
total_net = sum(cat_a) + sum(cat_b) + sum(cat_c) - sum(cat_d)
assert abs(total_net - window_net) < 0.1  # 应该吻合
```

### 解读

- **Cat A (44 MB)** 是真正的泄漏，需要修复
- **Cat B (25 MB)** 是窗口内分配量 > 释放量的净差，说明有些地址在窗口内被多次 alloc 但只 free 了一部分
- **Cat C (25 MB)** 是延迟释放，这些内存在 130s 之后才被释放，说明生命周期跨越了窗口边界
- **Cat D (-16 MB)** 是旧内存释放，对窗口 net 是负贡献

---

## 八、已释放 vs 未释放差异分析

### 问题：误判所有创建都是泄漏

初始分析认为所有 StackNode 创建都是泄漏，建议完全禁止创建。

### 正确方法：先统计已释放 vs 未释放

**全量统计**:
| 指标 | 数值 |
|------|------|
| StackNode 创建 | 97,716 个地址 (109,528 次) |
| **已释放** | **63,000 (64.5%)** |
| **未释放** | **34,716 (35.5%)** |

**销毁路径调用情况**:
| 销毁函数 | 出现的 callchain 数 | 对比创建 |
|---------|:---:|:---:|
| `DisposeNode` | **10** | vs 101,012 创建 |
| `UnregisterRenderNode` | **0** | vs 101,012 创建 |
| `RenderNode::Dispose/DisposeChildren` | **593** | vs 101,012 创建 |

**结论**: 创建路径完全正常（滑动就是创建组件），但销毁路径几乎没被触发。`UnregisterRenderNode` 在整个 trace 期间调用了 **0 次**，说明 `RenderNodeRegister` 全局 Map 中的节点从未被主动移除。

### 差异因素分析

#### 差异 1：按 callchain 两极分化

| 释放率 | 创建地址数 | 未释放数 | 说明 |
|--------|----------|---------|------|
| **100%** | 60,572 | **0** | 完全释放 |
| 51-99% | 1,043 | 344 | 大部分释放 |
| 1-50% | 4,327 | 2,598 | 少部分释放 |
| **0%** | 31,774 | **31,774** | 完全不释放 |

**关键发现**: 不是"每个 callchain 都漏一点"，而是**有些 callchain 100% 释放，有些 0% 释放**。这是两个完全不同的代码路径。

#### 差异 2：分配大小是核心区分因素

| 大小 | 已释放 | 未释放 | **释放率** | 未释放量 |
|------|-------|-------|----------|---------|
| < 64B | 34,277 | 20,418 | 62.7% | 0.41 MB |
| **64-256B** | **22,057** | **3,825** | **85.2%** | 0.60 MB |
| 256B-1KB | 1,637 | 1,184 | 58.0% | 0.36 MB |
| **1-4KB** | **5,032** | **9,288** | **35.1%** | **16.56 MB** |
| 4-16KB | 3 | 0 | 100.0% | 0.00 MB |

**关键发现**:
- **64-256B 节点释放率最高 (85.2%)** — 列表复用的标准节点，回收机制正常
- **1-4KB 节点释放率最低 (35.1%)** — 且贡献了 **16.56 MB** 未释放（占总泄漏的 93%）
- 1-4KB 节点是**带额外属性的复杂节点**（SetStackAttributes、SetStyle、SetBorderColor 等）

#### 差异 3：时间维度

| 时间段 | 已释放 | 未释放 | 释放率 | 说明 |
|--------|-------|-------|-------|------|
| 0-15s | 4,245 | 3,924 | 52.0% | 启动阶段 |
| 15-30s | 10,808 | 6,296 | 63.2% | 页面加载 |
| 75-90s | 16,700 | 1,913 | **89.7%** | 稳定滑动，复用正常 |
| 105-120s | 3,865 | -196 | **105.3%** | 释放了之前创建的节点 |
| 120-135s | 5,507 | -89 | **101.6%** | 释放了之前创建的节点 |
| **135-150s** | 11,135 | 5,324 | **67.7%** | trace 末尾，来不及回收 |

**关键发现**:
- **75-135s 释放率最高 (80-105%)** — 列表复用机制在稳定工作
- **135-150s 释放率低 (67.7%)** — trace 快结束了，创建的节点还没来得及被回收
- **0-15s 释放率低 (52.0%)** — 启动阶段大量初始化节点

---

## 九、系统库已知问题（HarfBuzz/Skia 缓存）

### 问题：parseRichText 资源释放不完整

初始分析认为 `parseRichText()` 的资源释放不完整。

### 正确分析：系统库缓存问题

**代码看起来正确**：
```cpp
OH_Drawing_TypographyStyle* typographyStyle = OH_Drawing_CreateTypographyStyle();
OH_Drawing_TextStyle* globalTextStyle = initTextStyle(deFontSize);
ArkUI_StyledString* m_StyledString = OH_ArkUI_StyledString_Create(typographyStyle, fontCollection);
OH_Drawing_DestroyTextStyle(globalTextStyle);  // ✅ 立即释放

for (const auto& node : nodes) {
    SetSingleTextStyle(m_StyledString, ...);  // adds text spans
}

OH_Drawing_Typography* typography = OH_ArkUI_StyledString_CreateTypography(m_StyledString);
OH_Drawing_TypographyLayout(typography, width);

result.height = OH_Drawing_TypographyGetHeight(typography);
result.width = ceil(OH_Drawing_TypographyGetLongestLineWithIndent(typography));

OH_ArkUI_StyledString_Destroy(m_StyledString);  // ✅ 释放
OH_Drawing_DestroyTypographyStyle(typographyStyle);  // ✅ 释放
OH_Drawing_DestroyTypography(typography);  // ✅ 释放
```

**但泄漏发生在 Skia/HarfBuzz 内部缓存**：
- `OH_Drawing_DestroyTypography()` 被正确调用
- 但 HarfBuzz 的 `hb_shape_plan_create_cached2` 全局缓存不随 Typography 销毁
- Skia 的 FontCollection 缓存也不释放

### 缓解方案

1. **使用 SharedFontCollection**：
```cpp
// 创建一次，复用
static OH_Drawing_FontCollection* g_fontCollection = nullptr;
if (!g_fontCollection) {
    g_fontCollection = OH_Drawing_CreateSharedFontCollection();
}

// 使用共享集合
ArkUI_StyledString* m_StyledString = OH_ArkUI_StyledString_Create(
    typographyStyle, 
    g_fontCollection  // 复用
);
```

2. **MeasureCache 加 LRU 淘汰**：
```cpp
class MeasureCache {
    static constexpr size_t MAX_CACHE_SIZE = 256;
    void enqueueCache(...) {
        if (cache.size() >= MAX_CACHE_SIZE) {
            cache.erase(cache.begin());  // 淘汰最旧
        }
        // ...
    }
};
```

### 教训

如果代码看起来正确但仍泄漏，检查系统库的已知问题。搜索 "HarfBuzz memory leak"、"Skia FontCollection cache" 等关键词。这类问题通常无法在应用层修复，只能缓解。

---

## 十、报告撰写规范

### 问题：报告标题未明确分析范围

初始报告标题为"内存泄漏分析报告"，但实际只分析了 Native Heap 维度，容易误导读者认为这是完整分析。

### 正确方法：明确标注分析范围

**标题**：
```markdown
# 京东应用内存泄漏分析报告（Native Heap 维度）
```

**头部说明**：
```markdown
**分析范围**: 本报告仅分析 Native Heap 维度泄漏，其他维度待后续分析
```

**统计表格**：
| 类型 | Alloc 总量 | Free 总量 | **未释放量** | 未释放率 | 分析状态 |
|------|-----------|----------|-------------|---------|---------|
| Native Heap | 6797 MB | 6237 MB | **560.6 MB** | 8.2% | ✅ 已分析 |
| ArkTS Heap | 1126 MB | 905 MB | **220.8 MB** | 19.6% | ⏳ 待分析 |
| Mmap | 6432 MB | 4937 MB | **1495.4 MB** | 23.2% | ⏳ 待分析 |

### 调用栈必须标注调用次数

**错误**：
```markdown
ArkTS → startRender()
  → SilkCallback::waitUntil()
    → HandleCommandsAndMountUIRoot()
```

**正确**：
```markdown
ArkTS → startRender()                    [109,528 次]
  → SilkCallback::waitUntil()
    → HandleCommandsAndMountUIRoot()
      → RenderTreeManager::Create()      [97,716 个地址]
```

### 包含对比分析

**错误**：只列出泄漏路径

**正确**：对比已释放和未释放的差异
```markdown
### 已释放 vs 未释放的差异

| 大小 | 已释放 | 未释放 | 释放率 |
|------|-------|-------|-------|
| 64-256B | 22,057 | 3,825 | 85.2% |
| 1-4KB | 5,032 | 9,288 | 35.1% |
```

### 教训

- 报告标题必须明确分析范围
- 列出未分析的维度及待分析状态
- 调用栈必须标注调用次数
- 包含对比分析（已释放 vs 未释放）
- 避免读者误以为是完整分析

---

## 十一、Trace 采集注意事项

### 问题：Trace 文件未完全落盘就拉取

第一次采集 150s trace，脚本在 hiprofiler 进程退出后立即拉取文件，但文件大小仍在增长（从 2.2 GB → 3.0 GB），导致拉取的文件不完整。

### 症状

- 设备端文件大小: 3,260,953,184 字节
- 本地文件大小: 3,176,420,268 字节
- 差异: 84 MB

### 解决方案

1. **检查设备端文件大小是否稳定**（连续两次查询相同）
2. **等待 hiprofiler 进程完全退出后再拉取**
3. **拉取后验证本地文件大小与设备端一致**

**脚本修复**：`memory_analyze.sh` 中增加文件大小稳定性检查：
```bash
# 等待文件大小稳定
while true; do
    SIZE1=$(hdc shell "stat -c %s /data/local/tmp/memory.htrace")
    sleep 2
    SIZE2=$(hdc shell "stat -c %s /data/local/tmp/memory.htrace")
    if [ "$SIZE1" = "$SIZE2" ]; then
        break
    fi
done
```

### hiprofiler 进程卡死不退出

**问题**：hiprofiler_cmd 进程在 trace 完成后不退出，导致脚本无限等待。

**解决方案**：设置超时机制，超时后强制 kill：
```bash
timeout 180 bash -c 'while pgrep hiprofiler_cmd > /dev/null; do sleep 1; done'
if [ $? -ne 0 ]; then
    hdc shell "killall hiprofiler_cmd"
fi
```

### 检查清单

- [ ] 设备端 trace 文件大小稳定（连续两次查询相同）
- [ ] hiprofiler 进程完全退出
- [ ] 本地文件大小与设备端一致
- [ ] hidumper CSV 文件完整（采样点数 > 0）
- [ ] smaps CSV 文件完整（采样点数 > 0）

---

## 十二、工具脚本

| 脚本 | 作用 |
|------|------|
| `scripts/analyze_outer_attribution.py` | AllocEvent 归因分析（最外层帧 + 三方库优先） |
| `scripts/scroll_leak_analysis.py` | 滑动阶段泄漏分析（78 MB 完整拆解） |
| `scripts/silk_taro_detail.py` | Silk Taro 泄漏细化 |

### scroll_leak_analysis.py 使用方法

```bash
python3 scripts/scroll_leak_analysis.py memory.db output.md 70 130
```

**参数**:
- `memory.db`: trace 解析后的数据库
- `output.md`: 输出报告路径
- `70 130`: 分析窗口（秒）

**输出**:
- Cat A/B/C/D 分类统计
- 穿透归属 Top 10
- 时间趋势（5s 窗口）

### silk_taro_detail.py 使用方法

```bash
python3 scripts/silk_taro_detail.py memory.db output.md 70 130
```

**输出**:
- Silk Taro 调用链签名分组
- Top 15 调用链完整栈帧
- 按 Silk 函数聚合
- 按 libace_compatible 函数聚合

### 符号化脚本

```bash
# 批量符号化
for offset in 0x20a8ac 0x425ee4 0x425f98; do
    llvm-symbolizer --obj=libJDSilkTaroNativeOH.so \
                    --functions=linkage \
                    --demangle \
                    $offset
done
```

---

## 十三、常见问题 FAQ

### Q1: 为什么 trace 未释放量 (560 MB) > hidumper PSS 增长 (348 MB)？

**A**: 这是正常的。trace 统计的是应用层净分配（`SUM(alloc) - SUM(free)`），hidumper PSS 是物理内存占用。差异来自：
- 虚拟地址预留未 fault-in（malloc 返回地址但未 touch）
- swap out（物理页被换出到磁盘）
- 堆管理器碎片和元数据

### Q2: 为什么 Cat B 的地址在窗口内有 free 但 alloc > free？

**A**: 这些地址可能被多次分配（地址重用）。例如：
- 地址 X 在 75s 分配 100B
- 地址 X 在 80s 释放 100B
- 地址 X 在 85s 再次分配 200B
- 窗口内 alloc = 300B, free = 100B, net = 200B

### Q3: 为什么 Cat D 的归属大部分是 unknown？

**A**: Cat D 的地址在 70s 前分配，窗口内只有 free 事件。free 事件的 callchain 通常很短（只有 `free()` → `hook_free()`），无法穿透归属。这是方法论的局限，可以接受。

### Q4: 如何判断一个调用栈是正常行为还是泄漏？

**A**: 
1. 统计调用次数：高频（> 10,000）通常是正常行为
2. 统计已释放比例：> 80% 说明回收机制正常
3. 分析差异因素：如果特定大小/时间的节点释放率低，说明是部分泄漏

### Q5: 每次 malloc 多大怎么看？

**A**: 按 `heap_size` `GROUP BY` 看实际分布，不要用总量÷次数算平均值。

**案例**：readFile 总量 74MB / 148次 = 512KB（平均值），但实际分布是：
- 1,048,576 bytes (1 MB) × 74 次 = 74 MB（buffer 数据）
- 8 bytes × 74 次 = 592 bytes（JS 对象头）

平均值 512KB 既不是 1MB 也不是 8B，完全误导。每次 readFile 产生 2 次 malloc（1MB buffer + 8B 对象头，在不同 addr 上），平均值把两种大小混在一起了。

### Q6: 峰值和总量怎么区分？

**A**: 明确标注两个口径：
- **峰值时**：`start_ts <= peak_ts` 的 alloc，反映峰值时刻的实际占用
- **全 trace**：所有 alloc，反映整个 trace 期间的总量

**案例**：readFile 峰值时 44 次（44MB），全 trace 74 次（74MB）。报告里的数字取决于用哪个口径。

### Q7: 如果代码看起来正确但仍泄漏，怎么办？

**A**:
1. 检查系统库已知问题（搜索 "XXX memory leak"）
2. 检查全局缓存（如 MeasureCache、FontCollection）
3. 检查引用计数（shared_ptr 循环引用）
4. 使用 RAII Guard 确保异常安全

---

## 七、多维度优化分析方法论

分析一个应用的内存优化方向时，不应只看 Native Heap，应从多个维度系统性分析。

### 分析维度

| 维度 | 数据来源 | 关注指标 |
|------|---------|---------|
| Native Heap | trace AllocEvent 归因 | 未释放量 + 释放率 + 分配次数 |
| ARKTS Heap | trace ARKTS_HEAP_Alloc_Event | 未释放量 + 释放率（通常 < Native） |
| GPU | trace GPU_GLES_Alloc_Event + gpumem | 未释放量 + GPU 纹理趋势 |
| 图片内存 | monitor 模式 smaps_detail | Create PixelMap + EXTRawData ashmem |
| 系统开销 | trace filepage + SO mapping | 代码段 + 文件页 + Swap |

### 每个维度的 3 个优化方向

每个维度给出 3 个方向，从应用角度聚类（非系统库），避免零散：

1. **按模块聚类**：同一框架/模块的多个 SO 合并分析（如 Taro = libJDSilkTaroNativeOH + libTaroHarmonyLibraryV8）
2. **按场景聚类**：启动期 vs 运行期 vs 页面切换
3. **按可操作性排序**：ArkTS 代码 > 三方库 > 系统库（不可改的排最后）

### 交叉验证

- **trace vs hidumper 对账**：AllocEvent net 应接近 native_heap_pss（差值 = hook 覆盖 + jemalloc 开销）
- **trace vs monitor**：trace 的 GPU 峰值 vs monitor 的 PixelMap ashmem 趋势，确认是否同步
- **ARKTS Heap 释放率**：72% 说明 GC 不力，有引用泄漏；96% 说明回收正常

### 输出格式

每个优化方向应包含：
- 数据依据（具体 MB + 分配次数 + 释放率）
- 优化措施（具体到函数/文件）
- 预期收益（量化）
- 难度评估（低/中/高）

最后给出优先级矩阵表，按"收益/难度"排序。

---

*最后更新: 2026-07-07*
