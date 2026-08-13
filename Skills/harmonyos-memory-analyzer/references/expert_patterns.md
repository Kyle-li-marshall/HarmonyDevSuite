# 鸿蒙内存优化 — 专家经验库

本文档是从鸿蒙应用内存分析实战中提炼的场景识别规则库。AI 分析 trace 数据时自动加载本文件，逐场景匹配，给出对应优化建议。

---

## 使用说明

- **AI 自动加载**: 分析 trace 时自动加载本文件，逐场景匹配
- **人工添加新场景**: 复制底部"空白模板"，填入 8 个固定字段，追加到场景列表末尾，并在索引表加一行
- **场景独立自包含**: 每个场景卡片独立，互不依赖，可直接复制使用
- **专家经验沉淀**: 用户说"沉淀专家经验"后，AI 通过问答收集信息并自动整理为场景卡片。AI 分析中发现明确结论时也可主动建议沉淀。详见 SKILL.md"专家经验沉淀流程"

---

## 场景索引

| ID | 场景名 | 关键函数 | 典型大小 | 优先级 | 状态 |
|----|--------|---------|---------|--------|------|
| P001 | HEIF 解码器缓冲区泄漏 | HeifDecoderImpl::init() | 10-21 MB | P0 | ✅ |
| P002 | 图片解码尺寸过大 | ExtDecoder::DmaAlloc() | 48 MB | P0 | ✅ |
| P003 | 页面切换资源重叠 | 页面 A aboutToDisappear + 页面 B aboutToAppear | 100+ MB | P1 | ✅ |
| P004 | ION DMA Buffer 泄漏 | SurfaceBufferImpl::Alloc() | 102 MB | P0 | ✅ |
| P005 | PixelMap 转 Buffer 中间拷贝 | pixelMap2Buffer() | 8 MB | P1 | ✅ |
| P006 | Worker 线程反序列化大对象 | napi_deserialize() | 8 MB | P1 | ✅ |
| P007 | 图形引擎线程池缓冲 | zs::PooledThread::Run() | 15 MB | P2 | ✅ |
| P008 | TaskPool Context 深拷贝 | AttachApplicationContext() | 3-5 MB/模块 | P1 | ✅ |
| P009 | Preferences 数据库全量加载 | GRD_DBOpen() | 视规模 | P1 | ✅ |

---

## 场景详情

### P001: HEIF 解码器缓冲区泄漏

**优先级**: P0 (必须修复)

**Trace 信号**:
- **事件类型**: Native Memory Alloc (malloc)
- **典型大小**: 10 MB / 5 MB / 6 MB
- **关键函数**: `HeifDecoderImpl::init()`, `HeifParser::AssembleImages()`, `HeifIlocBox::ReadData()`
- **调用链特征**: 
  - 路径 A: `ImageSource::GetImagePropertyString()` → `HeifExifMetadataAccessor::Read()` → `HeifParser::AssembleImages()` → 已释放
  - 路径 B: `ImageSource::GetImageInfo()` → `ExtDecoder::DecodeHeader()` → `SkHeifCodec::MakeFromStream()` → `HeifDecoderImpl::init()` → 泄漏
  - 路径 C: `HeifDecoderImpl::init()` → `HeifParser::AssembleImages()` → 泄漏

**ArkTS 入口**:
- `image.createImageSource()` 后调用 `getImageInfo()` / `createPixelMap()`，但未调用 `imageSource.release()`

**根因分析**:
- **应用级问题**: 调用 `image.createImageSource()` 后未调用 `imageSource.release()`，导致 ImageSource 对象及其内部的 HeifDecoderImpl 帧缓冲区一直未被释放
- **泄漏机制**: `HeifDecoderImpl::init()` 在解码时分配帧缓冲区（10/5/6 MB），这些缓冲区随 ImageSource 对象生命周期管理。未调用 `release()` 则 ImageSource 不析构，缓冲区持续占用
- **三条路径差异**: 
  - 路径 A (EXIF 读取): HeifParser 对象被正确析构，缓冲区释放
  - 路径 B (直接 init): HeifDecoderImpl 分配的帧缓冲区未释放
  - 路径 C (init→HeifParser): HeifDecoderImpl 调用 HeifParser 分配的图像数据缓冲区未释放

**优化方案**:
- **核心**: 在所有使用 `image.createImageSource()` 的代码路径上，确保 `finally` 块中调用 `imageSource.release()`
- **排查方向**: 全局搜索 `createImageSource`，逐个检查是否有对应的 `release()` 调用，特别关注以下场景：
  - 仅读取图片信息（`getImageInfo`）后就丢弃 imageSource 的地方
  - 异步回调中创建 imageSource 但异常路径未 release 的地方
  - 循环中批量创建 imageSource 但未及时 release 的地方

```typescript
// 正确模式: try/finally 确保释放
const imageSource = image.createImageSource(uri);
try {
  const imageInfo = await imageSource.getImageInfo();
  // 或: const pixelMap = await imageSource.createPixelMap({...});
} finally {
  await imageSource.release();
}
```

**验证方法**:
- **优化前**: trace 中 `HeifDecoderImpl::init()` 分配的 10/5/6 MB 对象未释放
- **优化后**: 同样调用链的分配对象在 `imageSource.release()` 后释放
- **验证指标**: 泄漏量从 21 MB → 0 MB



---

### P002: 图片解码尺寸过大

**优先级**: P0 (必须修复)

**Trace 信号**:
- **事件类型**: ION_Alloc_Event (DMA Buffer)
- **典型大小**: 48 MB (4096×3072×4)
- **关键函数**: `ExtDecoder::DmaAlloc()`, `ExtDecoder::DoHeifToRgbDecode()`
- **调用链特征**: 
  - `ImagePattern::StartDecoding()` → `ImageLoadingContext::MakeCanvasImageIfNeed()` → `ImageSource::CreatePixelMapEx()` → `ExtDecoder::Decode()` → `DmaAlloc()`
  - 无 ArkTS 业务代码直接参与，全部在 ArkUI 框架内部

**ArkTS 入口**:
- `<Image>` 组件布局触发，无直接 ArkTS 调用入口
- 间接可控: `.sourceSize()` 属性或预解码

**根因分析**:
- **应用级问题**: `<Image>` 组件未设置 `sourceSize`，框架按原图尺寸解码
- **计算公式**: DMA 缓冲区大小 = 解码后像素数 × 每像素字节数 (RGBA8888 = 4 bytes)
- **示例**: 4000×3000×4 = 48 MB，但显示区域只有 200×200

**优化方案**:

```typescript
// 方案 A: 使用 sourceSize 属性 (API 12+)
Image(item.uri)
  .width(200)
  .height(200)
  .sourceSize({ width: 200, height: 200 })  // 告诉框架只解码到这个尺寸

// 方案 B: 预解码为小尺寸 PixelMap
async function loadThumbnail(uri: string, w: number, h: number): Promise<PixelMap> {
  const source = image.createImageSource(uri);
  try {
    return await source.createPixelMap({
      desiredSize: { width: w, height: h },  // 按显示尺寸解码
      editable: false
    });
  } finally {
    await source.release();
  }
}

// 使用预解码的 PixelMap
Image(await loadThumbnail(item.uri, 200, 200))
```

**验证方法**:
- **优化前**: ION_Alloc_Event 大小 = 原图宽 × 原图高 × 4（如 48 MB）
- **优化后**: ION_Alloc_Event 大小 = 显示宽 × 显示高 × DPR² × 4
- **验证指标**: DMA 缓冲区降幅 = 1 - (显示像素 / 原图像素)



---

### P003: 页面切换资源重叠

**优先级**: P1 (应该优化)

**Trace 信号**:
- **事件类型**: 多场景并发存活
- **典型大小**: 页面 A 资源 + 页面 B 资源之和（通常 50-200 MB）
- **关键函数**: 页面 A 的 `aboutToDisappear` / 资源释放函数 + 页面 B 的 `aboutToAppear` / 初始化函数
- **调用链特征**: 
  - 页面 A 资源: 多个大对象（图层、缓冲区、解码器等）
  - 页面 B 资源: 新分配的大对象
  - 峰值时刻两者同时存活

**ArkTS 入口**:
- 无固定入口，任何页面导航/切换场景都可能触发
- 关键特征：页面 A 的大对象在页面 B 开始分配后仍然存活，两者内存叠加导致峰值

**根因分析**:
- **应用级问题**: 页面 A 的资源未在页面 B 启动前释放，导致两个页面的内存同时存活
- **时间线重叠**: 
  - 页面 A 分配大对象后，资源持续存活
  - 页面 B 开始分配新的大对象时，页面 A 的资源仍未释放
  - 峰值 = 页面 A 存活资源 + 页面 B 新分配资源

**优化方案**:
- **原则**: 确保页面 A 的大对象在页面 B 开始分配前释放，避免两个页面的内存峰值叠加
- **排查方向**: 从 trace 时间线中找到峰值时刻，检查该时刻有哪些页面的大对象同时存活，定位是哪个页面的资源未及时释放
- **常见原因**:
  - 页面 A 的 `aboutToDisappear` 未在页面 B 的 `aboutToAppear` 之前执行
  - 页面 A 的资源被全局变量/缓存持有，页面销毁后仍未释放
  - 页面 A 的异步操作（如编译、上传）未完成就跳转到页面 B，资源等待异步完成后才释放

**验证方法**:
- **优化前**: 峰值时刻存在两个页面的大对象同时存活
- **优化后**: 峰值时刻只有一个页面的大对象存活
- **验证指标**: 峰值 PSS 降低量 ≈ 被提前释放的页面资源大小



---

### P004: ION DMA Buffer 泄漏

**优先级**: P0 (必须修复)

**Trace 信号**:
- **事件类型**: ION_Alloc_Event (DMA Buffer)
- **典型大小**: 数十到上百 MB（多个 ION 对象累积）
- **关键函数**: `SurfaceBufferImpl::Alloc()`, `ExtDecoder::DmaAlloc()`
- **调用链特征**: 
  - `ImagePattern::StartDecoding()` → `ImageSource::CreatePixelMap()` → `ExtDecoder::Decode()` → `DmaAlloc()`
  - 28 个 ION 对象全部未释放

**ArkTS 入口**:
- `<Image>` 组件解码 HEIF，无直接 ArkTS 调用入口
- 间接可控: PixelMap 生命周期管理

**根因分析**:
- **应用级问题**: PixelMap 对象未被正确释放，导致其持有的 DMA buffer 无法回收
- **排查方向**: 从 trace 中找到未释放的 ION 对象，反查其对应的 PixelMap 被谁持有：
  - 全局 Map / 静态变量缓存了 PixelMap 但未 release
  - 闭包捕获了 PixelMap 引用，闭包未销毁
  - `<Image>` 组件绑定的 PixelMap 在组件销毁时未 release
  - 异步操作持有 PixelMap 引用，操作完成后未释放

**优化方案**:
- **核心**: 确保每个 PixelMap 都有明确的释放点
- **排查方向**: 全局搜索 `createPixelMap` 和 `PixelMap` 赋值，逐个检查释放路径：
  - 缓存场景：使用 LRU 策略，淘汰时调用 `pixelMap.release()`
  - 列表场景：`LazyForEach` 设置 `cachedCount` 限制同屏解码数量
  - 组件场景：`aboutToDisappear` 中调用 `this.pixelMap?.release()`
  - 异步场景：`try/finally` 确保异常路径也能释放

```typescript
// 列表场景: 限制同屏解码数量
LazyForEach(dataSource, (item: ItemData) => {
  ListItem() {
    Image(item.uri).width('100%').height(200)
  }
}, (item: ItemData) => item.id)
.cachedCount(2)  // 只预加载 2 个，减少并发 DMA 分配
```

**验证方法**:
- **优化前**: 多个 ION 对象全部未释放
- **优化后**: PixelMap.release() 后对应 ION buffer 释放
- **验证指标**: ION 未释放量降至 0 或接近 0



---

### P005: PixelMap 转 Buffer 中间拷贝

**优先级**: P1 (应该优化)

**Trace 信号**:
- **事件类型**: Native Memory Alloc (ArrayBuffer)
- **典型大小**: 8 MB
- **关键函数**: `pixelMap2Buffer()`, `napi_deserialize()`
- **调用链特征**: 
  - `createLayer()` → `pixelMap2Buffer()` → ArrayBuffer 创建
  - buffer 被下游对象长期持有（存活时间远大于实际使用时间）

**ArkTS 入口**:
- 图层创建函数中调用 `pixelMap2Buffer()` 将 PixelMap 转为 ArrayBuffer
- 转换后的 buffer 被图层对象长期持有

**根因分析**:
- **应用级问题**: PixelMap → ArrayBuffer 转换产生额外拷贝
- **内存翻倍**: 
  - PixelMap 数据 8 MB
  - pixelMap2Buffer 创建 ArrayBuffer 8 MB
  - 图层引擎再拷贝 8 MB
  - 总计 24 MB (3 倍)

**优化方案**:
- **核心**: 中间 buffer 的生命周期应尽可能短，传给引擎后立即释放
- **排查方向**: 从 trace 中找到 buffer 的分配时间点和释放时间点，计算存活时长。如果存活时长远大于实际使用时长，说明 buffer 被不必要地持有
- **常见原因**:
  - buffer 被图层对象持有，图层销毁时才释放（但图层生命周期很长）
  - buffer 传给了引擎但引擎内部做了拷贝，原始 buffer 已无用却未释放
  - 多个图层共享同一个 buffer 的引用，导致无法单独释放
- **优化思路**:
  - 确认引擎是否内部拷贝了数据：如果是，传完后立即 `buffer = null` + `pixelMap.release()`
  - 如果引擎支持直接接收 PixelMap（无需转 ArrayBuffer），避免中间转换
  - 如果引擎支持 `Transferable`，使用零拷贝传输

**验证方法**:
- **优化前**: buffer 存活时间远大于实际使用时间（如存活 18s，实际使用 < 1s）
- **优化后**: buffer 传完后立即释放，存活时间 < 1s
- **验证指标**: 该场景峰值降低 ≈ buffer 大小



---

### P006: Worker 线程反序列化大对象

**优先级**: P1 (应该优化)

**Trace 信号**:
- **事件类型**: Native Memory Alloc (ArrayBuffer)
- **典型大小**: 8 MB
- **关键函数**: `napi_deserialize()`, `NativeAreaAllocator::AllocateBuffer()`
- **调用链特征**: 
  - 主线程 `postMessage(pixelMap)` → Worker 线程 `napi_deserialize()` → 分配等大小 buffer
  - 反序列化产生的 buffer 存活时间较长（与 Worker 生命周期绑定）

**ArkTS 入口**:
- Worker 初始化函数中通过 `postMessage()` 传递大对象（如 PixelMap、ArrayBuffer）
- Worker 端接收消息时自动反序列化，产生等大小的内存分配

**根因分析**:
- **应用级问题**: 主线程通过 postMessage 传递大对象，Worker 反序列化产生等大小拷贝
- **内存翻倍**: 
  - 主线程持有原始对象 N MB
  - Worker 反序列化产生等大小拷贝 N MB
  - 总计 2N MB (2 倍)

**优化方案**:

```typescript
// 方案 1: 使用 Transferable 对象 (零拷贝传输)
const buffer = await pixelMap2Buffer(pixelMap);
worker.postMessage({ buffer }, [buffer]);  // Transferable，主线程失去所有权

// Worker 端接收
worker.onmessage = (e) => {
  const buffer = e.data.buffer;  // 直接使用，无需反序列化
  createNormalLayer(buffer);
};

// 方案 2: 只传 URI，Worker 自己加载
worker.postMessage({ uri: imageUri });  // 只传字符串，无大对象

// Worker 端加载
worker.onmessage = async (e) => {
  const pixelMap = await loadPixelMapByPath(e.data.uri);
  const buffer = await pixelMap2Buffer(pixelMap);
  createNormalLayer(buffer);
  pixelMap.release();
};
```

**验证方法**:
- **优化前**: Worker 端存在与传递对象等大小的反序列化分配
- **优化后**: 使用 Transferable 或只传 URI，Worker 端无反序列化大对象分配
- **验证指标**: Worker 初始化场景中 `napi_deserialize` 相关的大对象分配消失



---

### P007: 图形引擎线程池缓冲

**优先级**: P2 (可选优化)

**Trace 信号**:
- **事件类型**: Native Memory Alloc
- **典型大小**: 15 MB (5 个对象: 7+3+2.5+1.25+1.25 MB)
- **关键函数**: `zs::PooledThread::Run()`, `libzeusEngine.so` 内部
- **调用链特征**: 
  - 渲染引擎线程池分配临时缓冲区
  - 多个对象在同一时刻同时释放 (批量清理)

**ArkTS 入口**:
- 无直接 ArkTS 调用入口，全部在 Native 引擎内部

**根因分析**:
- **系统级行为**: 渲染引擎线程池的正常工作缓冲区
- **生命周期**: 图层初始化期间分配，初始化完成后批量释放
- **非泄漏**: 存活数秒后全部释放，属于正常行为

**优化方案**:
- **应用侧无法直接优化**，这是引擎内部的正常行为（分配后批量释放，非泄漏）
- **如果峰值影响较大**，可从以下方向减少影响：
  - 减少单次创建的图层数量（分批创建，避免线程池同时分配多个大缓冲区）
  - 与引擎团队沟通：是否支持 Buffer Pool 复用，减少峰值分配量
- **判断标准**: 如果这些对象最终全部释放（非泄漏），且峰值在可接受范围内，可暂不处理

**验证方法**:
- **优化前**: 多个缓冲区同时分配，峰值 = 所有缓冲区之和
- **优化后**: 分批创建或引擎侧 Buffer Pool 复用，峰值降低
- **验证指标**: 该场景峰值降低量 = 减少的并发缓冲区数量 × 单个缓冲区大小



---

## 分析方法论

### Step 1: 峰值定位

```bash
# 使用 hidumper 时间序列定位峰值时刻
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx/memory.db \
    --hidumper output/nativehook_xxx/mem_capture.csv \
    --output output/nativehook_xxx/peak_memory_report.md
```

### Step 2: 大对象筛选

```sql
-- 筛选峰值时刻存活的大对象 (≥ 1MB)
SELECT callchain_id, SUM(size) as total_size
FROM native_hook
WHERE timestamp <= <peak_time> AND (release_timestamp IS NULL OR release_timestamp > <peak_time>)
GROUP BY callchain_id
HAVING total_size >= 1048576
ORDER BY total_size DESC;
```

### Step 3: 调用链分析

```sql
-- 查询调用栈
SELECT nhf.depth, nhf.vaddr, s.funcname, dd.data as file_name
FROM native_hook_frame nhf
LEFT JOIN symbols s ON nhf.symbol_id = s.id
LEFT JOIN data_dict dd ON nhf.file_id = dd.id
WHERE nhf.callchain_id = <callchain_id>
ORDER BY nhf.depth;
```

### Step 4: 符号化

```bash
# 使用 addr2line 符号化未解析的地址
llvm-symbolizer -e /path/to/libxxx.so -f <offset>
```

### Step 5: 场景匹配

逐场景匹配专家经验库:
1. 检查关键函数是否出现
2. 检查分配大小是否匹配
3. 检查调用链特征是否一致
4. 给出对应优化建议

### Step 6: 优化验证

```bash
# 优化后重新抓取 trace，对比峰值
python3 scripts/analyze_peak_memory.py \
    --db output/nativehook_xxx_optimized/memory.db \
    --hidumper output/nativehook_xxx_optimized/mem_capture.csv \
    --output output/nativehook_xxx_optimized/peak_memory_report.md
```

### Step 7: 效果评估

对比优化前后:
- 峰值 PSS 降幅
- 大对象数量降幅
- 泄漏量降幅

---

## 常见陷阱

### 陷阱 1: 误判泄漏

**现象**: trace 结束时对象未释放

**误判**: 认为是泄漏

**正确判断**: 
- 检查对象是否在峰值时刻存活
- 检查对象是否在应用生命周期内释放
- trace 结束时未释放可能是正常行为 (应用仍在运行)

### 陷阱 2: 误判峰值根因

**现象**: 峰值时刻某 SO 占用高

**误判**: 认为该 SO 是峰值根因

**正确判断**: 
- 检查调用链穿透归属
- 系统 SO (libace_compatible.z.so 等) 可能是框架层分配
- 真正根因在 ArkTS 业务代码

### 陷阱 3: 符号化不完整

**现象**: 调用栈显示为偏移地址

**误判**: 认为无法分析

**正确判断**: 
- 使用 addr2line 符号化
- 检查是否有带符号表的 SO 文件
- 未符号化的地址仍可通过偏移量匹配场景

---

## 优化效果评估矩阵

| 场景 | 典型降幅 | 优化难度 | 优先级 | 验证指标 |
|------|---------|---------|--------|---------|
| P001: HEIF 解码器泄漏 | 泄漏量 → 0 | 低 | P0 | 泄漏对象全部释放 |
| P002: 图片解码尺寸过大 | 原图大小 × (1 - 显示像素/原图像素) | 低 | P0 | ION 缓冲区降至显示尺寸 |
| P003: 页面切换资源重叠 | ≈ 页面 A 存活资源大小 | 中 | P1 | 峰值时刻只有一个页面存活 |
| P004: ION DMA Buffer 泄漏 | 泄漏量 → 0 | 中 | P0 | ION 未释放对象全部释放 |
| P005: PixelMap 转 Buffer | ≈ buffer 大小 | 低 | P1 | buffer 存活时间大幅缩短 |
| P006: Worker 反序列化 | ≈ 传递对象大小 | 低 | P1 | Worker 端无反序列化大对象 |
| P007: 图形引擎缓冲 | ≈ 并发缓冲区减少量 | 高 | P2 | 引擎峰值降低 |

---

## AI 使用指南

### Step 1: 自动加载

分析 trace 时，AI 自动加载 `references/expert_patterns.md`。

### Step 2: 峰值分析

执行峰值分析脚本，获取峰值时刻和大对象列表。

### Step 3: 场景匹配

逐场景匹配:
1. 遍历大对象列表
2. 检查每个对象的调用链
3. 匹配专家经验库中的场景
4. 给出对应优化建议

### Step 4: 生成报告

输出格式:
```
## 专家经验匹配

### 匹配场景: P001 - HEIF 解码器缓冲区泄漏
- **匹配依据**: 调用链包含 HeifDecoderImpl::init()，分配 10 MB
- **优化建议**: 显式调用 imageSource.release()
- **预期效果**: -21 MB

### 匹配场景: P002 - 图片解码尺寸过大
- **匹配依据**: ION_Alloc_Event 48 MB，无 sourceSize 设置
- **优化建议**: 使用 .sourceSize({ width: 200, height: 200 })
- **预期效果**: -48 MB
```

### Step 5: 优化验证

优化后重新分析，对比效果。

---

### P008: TaskPool Context 深拷贝

**场景名**: TaskPool Context 深拷贝

**优先级**: P1

**Trace 信号**:
- 调用链含 `napi_deserialize` → `AttachApplicationContext` → `BindNativeFunction` → `napi_create_function`
- SO `libace_napi.z.so` 帧含 `FunctionRef::NewConcurrent`
- 每模块 3-5 MB 未释放，128-256B 小对象占 60%
- `[url:` ArkTS 帧显示 `taskpool.execute(fn, context, ...)`

**ArkTS 入口**: `taskpool.execute(fn, context, ...)` — 传入 Context 对象到 TaskPool Worker

**根因分析**:
- **[框架约束]**: HarmonyOS TaskPool Worker 是隔离的 JS 环境，无法通过全局 API 获取 Context，只能通过参数序列化传入
- **[深拷贝机制]**: `napi_deserialize(context)` → `AttachApplicationContext` → `CreateJsApplicationContext` → `BindNativeFunction` → 为 Context 的每个 native 方法（~300 个）创建 JS Function 包装对象（~150 B/个），再加属性设置开销
- **[为什么发生]**: 每次 `taskpool.execute(fn, context)` 创建新 Worker 时都重建全部 native 方法绑定

**优化方案**:

```typescript
// 方案 A: Worker 复用（框架侧，ArkTS 内唯一能消除此开销的方案）
// 持久化 Worker，Context 只传一次，后续请求复用
import worker from '@ohos.worker';

// 方案 B: 减少传参频率（应用侧）
// 批量提交：N 个任务合并为 1 次 TaskPool 调用
// 从 N 次序列化降为 N/batch_size 次

// 方案 C: C++ 改造（根治方案）
// native 代码通过 IPC/HDI 访问系统能力，不需要 JS Context 对象
// 可完全消除序列化开销（~3-5 MB/模块）
```

**验证方法**:
- **优化前**: `AttachApplicationContext` 调用链 5,000+ 次，3-5 MB 未释放
- **优化后**: Worker 复用后调用链降为个位数，<0.5 MB
- **验证指标**: napi_create_function 地址数 / FunctionRef::NewConcurrent 未释放 MB

---

### P009: Preferences 数据库全量加载

**场景名**: Preferences 数据库全量加载

**优先级**: P1

**Trace 信号**:
- 调用链含 `GRD_DBOpen` (libarkdata_db_core.z.so)
- 上游 ArkTS 帧为 `PreferencesUtil.init` 或类似 Preferences 初始化函数
- smaps filepage 含多个 `.db.map` 文件
- PSS 视数据库大小和访问量而定（小库 ~0.25 MB，大库可达 1+ MB）
- 数据库数量和总量 PSS 视应用规模而定

**ArkTS 入口**: `preferences.getPreferences(context, name)` — 启动时批量打开多个 Preferences 数据库

**根因分析**:
- **[应用级问题]**: 启动时 `init()` 全量打开所有 Preferences 数据库（典型 20-30 个）
- **[为什么发生]**: 每个 Preferences 实例占用 PSS（视数据库大小和访问量而定，小库 ~0.25 MB，大库可达 1+ MB），启动后常驻内存
- **[smaps 特征]**: `.db.map` 文件在 filepage other 类别，PSS 随数据库实际访问页面增长

**优化方案**:

```typescript
// 方案 A: 延迟加载（P0，收益 ~60-70%）
// 只启动时打开核心库（登录/隐私/主设置），其余延迟到首次访问
class PrefManager {
  private static featurePrefs: Map<string, preferences.Preferences> = new Map();

  static async initCore(context: Context) {
    // 仅打开启动必须的 4-5 个库
    await preferences.getPreferences(context, 'mainSettings');
    await preferences.getPreferences(context, 'loginStore');
    await preferences.getPreferences(context, 'privacyStore');
  }

  static async getPref(context: Context, name: string): Promise<preferences.Preferences> {
    if (!this.featurePrefs.has(name)) {
      this.featurePrefs.set(name, await preferences.getPreferences(context, name));
    }
    return this.featurePrefs.get(name)!;
  }
}

// 方案 B: 用完移除（收益视使用频率而定）
// HarmonyOS 提供 removePreferencesFromCache() 从内存移除实例（文件保留）
// 适用于一次性读取配置后不再频繁访问的场景
import preferences from '@ohos.data.preferences';

// 读取配置后移除内存实例，下次需要时重新 getPreferences 加载
async function readConfigOnce(context: Context, name: string) {
  const pref = await preferences.getPreferences(context, name);
  const value = await pref.get('key', '');
  await preferences.removePreferencesFromCache(context, name); // 移除内存实例
  return value;
}

// deletePreferences(context, name) 会删除文件+内存，仅用于不再需要的数据

// 方案 C: 合并数据库（P1，收益 ~50-60%）
// 29 个库合并为 5-8 个，用 key 前缀区分功能域
// 如 'push_token' → 'feature_push_token'，减少实例数量
```

**验证方法**:
- **优化前**: smaps `.db.map` 文件 29 个，PSS 9.68 MB；trace GRD_DBOpen 调用链在启动阶段密集出现
- **优化后**: 启动时 .db.map 文件 4-5 个，PSS 2-3 MB；其余延迟加载
- **验证指标**: 启动 5s 内 GRD_DBOpen 调用链数量 / smaps .db.map PSS 总量

---

## 空白模板 (复制此模板添加新场景)

```
### PXXX: [场景名称]

**优先级**: P0 / P1 / P2

**Trace 信号**:
- **事件类型**: [Native Memory Alloc / ION_Alloc_Event / 其他]
- **典型大小**: [XX MB]
- **关键函数**: [函数名列表]
- **调用链特征**: [调用链路径描述]

**ArkTS 入口** (两种写法，按实际情况选择):
- 应用级问题: `[文件名:行号]` → `[函数名]` (从 trace 调用栈中确认的 ArkTS 入口)
- 系统级问题: `[触发 API 描述]` — 任何调用此 API 的代码都可能触发，不限于特定文件

**根因分析**:
- **[系统级 bug / 应用级问题]**: [问题描述]
- **[为什么发生]**: [原因分析]

**优化方案**:

```typescript
// [方案描述]
[代码示例]
```

**验证方法**:
- **优化前**: [trace 信号描述]
- **优化后**: [预期变化]
- **验证指标**: [具体数值对比]


```

---

*专家经验库版本: 1.3*
*最后更新: 2026-07-18*

---

## 状态说明

| 状态 | 含义 | 触发条件 |
|------|------|---------|
| ✅ 已验证 | 2+ trace 中匹配成功 | 自动验证通过或 AI 分析中有 trace 数据支撑 |
| ⏳ 待验证 | 已加入但未经多 trace 验证 | Q&A 生成或优化报告提取后 |
| ❓ 未复现 | 3+ trace 未匹配 | 自动检测 |
| 🚫 已过时 | API 变更或不再适用 | 人工标记 |
*场景数量: 7*