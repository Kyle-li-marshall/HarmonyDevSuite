# DMA Buffer 分析经验

> 数据源：`/proc/process_dmabuf_info`
> 适用场景：分析应用的 DMA/Graph 内存归因、ArkWeb DMA 开销、页面切换 DMA 生命周期

## 1. 数据源说明

### 1.1 获取方式

```bash
# 设备端直接读取
cat /proc/process_dmabuf_info

# 通过 hdc 远程读取
hdc shell "cat /proc/process_dmabuf_info"
```

### 1.2 字段含义

| 字段 | 含义 | 分析价值 |
|------|------|---------|
| Process | 持有 FD 的进程名 | 哪些进程在用 DMA |
| pid | 持有 FD 的进程 PID | 进程标识 |
| fd | 文件描述符编号 | 同一进程的多个 FD |
| size_bytes | buffer 大小（字节） | 内存占用量化 |
| ino | buffer inode 唯一标识 | **去重关键**——同 ino = 同一个物理 buffer 被多进程共享 |
| exp_pid | 分配者 PID | 谁创建的 buffer |
| exp_task_comm | 分配者进程名 | 如 allocator_host |
| buf_name | buffer 名称 | 如 mm_heap_helpers |
| exp_name | 导出者名称 | 如 18911 |
| can_reclaim | 是否可回收（0/1） | 内存压力时能否释放 |
| is_reclaim | 是否正在回收（0/1） | 回收状态 |
| buf_type | **buffer 用途** | **最重要的字段**——hw-video-decoder / pixelmap / web / xcomponent / canvas / last_buffer |
| reclaim_info | 回收信息 | 如 xcomponent-s-xxx |
| leak_type | 泄漏类型 | 如 external / NULL |
| ahost-cpid | host 消费者 PID | 跨设备引用 |
| ahost-iova | host IO 虚拟地址 | IO 映射 |
| ahost-usage | host 使用量 | 使用情况 |

## 2. 分析维度

### 2.1 按进程归因

| 进程 | 说明 |
|------|------|
| com.xxx.app | 应用自身的 DMA |
| av_codec_servic | 视频解码服务（为应用解码视频） |
| composer_host | 合成器（渲染 UI） |
| render_service | 渲染服务 |
| media_service | 媒体处理服务 |

### 2.2 按 buf_type 归因（最重要）

| buf_type | 说明 | 典型场景 |
|----------|------|---------|
| hw-video-decoder | 视频解码帧 | 商品视频、直播 |
| pixelmap | 图片解码缓冲区 | 商品图、广告图 |
| web | WebView 渲染 surface（活跃） | WebView 页面 |
| last_buffer | 待释放的 buffer | 页面切换后的残留 |
| xcomponent | XComponent 渲染 surface | 原生渲染组件 |
| canvas | Canvas 画布 | 自定义绘制 |

### 2.3 共享去重（ino 去重）

同一个 DMA buffer（同 ino）被多个进程通过 FD 引用：

```
av_codec_servic (解码) → composer_host (合成) → com.xxx.app (显示)
```

**实际物理内存只算一次**。按 ino 去重后得到真实物理 DMA 占用。

hidumper 的 Graph/Dma 是 PSS 口径（按共享比例分摊），dmabuf_info 按 ino 去重得到实际物理占用。

### 2.4 页面切换生命周期

对比前后两次抓取，分析 buffer 创建/释放节奏：

| buf_type | 含义 |
|----------|------|
| web | 活跃 buffer，正在使用 |
| last_buffer | 标记待释放，但未立即释放 |

如果 last_buffer 持续累积 → 可能存在 DMA 泄漏。

## 3. ArkWeb DMA 分析规则

### 3.1 基本规则

- 一个 Web 组件占用 **1-5 个 DMA buffer** 属于正常开销
- buffer 名为 `web`（活跃）或 `last_buffer`（待释放）
- buffer 带 `web-surface-id` 标记（如 `web-surface-web1785230419280`）
- **相同 web-surface-id = 同一个 Web 组件**

### 3.2 Web 组件计数

按 `web-surface-` 前缀的 buffer 分组，提取不同的 surface ID：

```
web-surface-web1785230419280  → Web 组件 #1
web-surface-web1785230944153  → Web 组件 #2
web-surface-MantoPageview-xxx → Web 组件 #3（MantoPageview）
```

### 3.3 多 Web 组件优化

如果发现多个活跃 Web 组件（多个不同的 web-surface-id）：

**优化方向**：对非活跃的 Web 组件主动设置 Inactive

参考文档：
- Web onActive 检查：https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-web-on-active-check
- Web 离线模式：https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/web-offline-mode

### 3.4 buffer 大小差异

不同页面的 Web buffer 大小可能不同：
- 9.9 页面：9 MB/buffer（9412608 bytes，可能分辨率较低）
- 首页：13.4 MB/buffer（14036992 bytes，可能分辨率较高）

buffer 大小 = width × height × 4 (RGBA) + padding，可以反推分辨率。

## 4. 与其他数据源的交叉验证

### 4.1 与 hidumper Graph/Dma

| 数据源 | 口径 | 说明 |
|--------|------|------|
| process_dmabuf_info（ino 去重） | 实际物理 DMA | 不被多进程共享重复算 |
| hidumper Graph/Dma | PSS 分摊 | 按共享比例分摊到进程 |

dmabuf_info 的去重总量应 ≥ hidumper 的 Graph（因为 PSS 是分摊后的）。

### 4.2 与 trace ION_Alloc_Event

| 数据源 | 看到什么 |
|--------|---------|
| trace ION_Alloc_Event | FD 生命周期（dup/close 次数、时间线） |
| process_dmabuf_info | buffer 类型、大小、共享关系、用途 |

两者结合 = **FD 时间线 + buffer 语义** = 完整的 DMA 生命周期分析。

注意：trace 的 ION_Alloc_Event 记录的是 dup()/close() FD 操作（引用计数），不是物理分配。物理 DMA buffer 在 dmabuf_info 中查看。

### 4.3 与 gpumem

| 数据源 | 覆盖范围 |
|--------|---------|
| process_dmabuf_info | 所有 DMA buffer（包括非 GPU 的） |
| gpumem external | GPU 外部内存（通过 ION/dma-buf 共享，显式标记 "not in total memory"） |

gpumem 的 external 通道对应 dmabuf_info 中的部分 buffer（如 vulkan external memory）。

## 5. 实际案例

### 5.1 JD 应用首页 vs 9.9 包邮页面

| | 首页 | 9.9 页面 | 变化 |
|--|------|---------|------|
| 总 JD DMA | 247.3 MB | 522.9 MB | +275.6 MB |
| hw-video-decoder | 192.0 MB | 419.0 MB | +227.1 MB |
| web-surface | 0 | 44.9 MB (5×9MB) | +44.9 MB |
| pixelmap | 26.6 MB | 26.6 MB | 不变 |

### 5.2 页面切换 DMA 残留

从 9.9 页面返回首页后：
- 新建 web surface：3 × 13.4 MB = 40.3 MB（活跃）
- 旧 web surface：1 × 9 MB（last_buffer，待释放）
- 旧 MantoPageview：1 × 13.4 MB（last_buffer，待释放）

**last_buffer 未立即释放**，造成临时内存叠加。

## 6. 分析检查清单

1. 按 ino 去重，计算真实物理 DMA 总量
2. 按 buf_type 排序，找最大消耗
3. 统计 web-surface-id，确认 Web 组件数量
4. 如果多个 Web 组件 → 提示设置 Inactive
5. 检查 last_buffer 是否持续累积
6. 与 hidumper Graph/Dma 交叉验证
7. 对比前后两次抓取，分析页面切换 DMA 变化
