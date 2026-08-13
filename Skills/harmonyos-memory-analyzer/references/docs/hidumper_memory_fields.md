# hidumper --mem pid 输出字段详解

## 概述

`hidumper --mem <pid>` 命令用于获取指定进程的内存使用情况。该命令输出两类数据：

1. **smaps 数据**：来源于 Linux 内核的 `/proc/[pid]/smaps` 文件，提供 PSS/RSS/USS 等指标
2. **分类内存数据**：按内存类型分类的详细数据（native heap、ark ts heap、GL、Graph 等）

## 第一部分：smaps 数据字段

### 核心内存指标

#### 1. PSS (Proportional Set Size) - `pss_kb`

**定义**：进程实际占用的物理内存，共享内存按进程数分摊。

**计算公式**：
```
PSS = 私有内存 + (共享内存 / 共享该内存的进程数)
```

**示例**：
- 如果进程 A 和进程 B 共享 100 MB 内存
- 进程 A 的 PSS = 私有内存 + 50 MB（100 MB / 2）
- 进程 B 的 PSS = 私有内存 + 50 MB（100 MB / 2）

**用途**：最准确的进程内存占用指标，适合用于内存优化和性能调优。

**HarmonyOS 特点**：
- 系统服务（如 render_service）会被多个应用共享
- PSS 会按共享进程数分摊，更准确反映实际内存占用

#### 2. RSS (Resident Set Size) - `rss_kb`

**定义**：进程当前驻留在物理内存中的总大小，包括共享内存。

**计算公式**：
```
RSS = 私有内存 + 共享内存（不按进程数分摊）
```

**示例**：
- 如果进程 A 和进程 B 共享 100 MB 内存
- 进程 A 的 RSS = 私有内存 + 100 MB（完整计入）
- 进程 B 的 RSS = 私有内存 + 100 MB（完整计入）

**用途**：了解进程占用的物理内存总量，但会重复计算共享内存。

**注意**：RSS 会高估实际内存占用，因为共享内存被多个进程重复计算。

#### 3. USS (Unique Set Size) - `private_clean_kb + private_dirty_kb`

**定义**：进程独占的物理内存，不与其他进程共享。

**计算公式**：
```
USS = private_clean_kb + private_dirty_kb
```

**用途**：了解进程独占的内存，如果进程退出，这部分内存会被完全释放。

### PSS 细分指标

#### 4. PSS_Anon - `pss_anon_kb`

**定义**：匿名内存的 PSS（按进程数分摊）。

**包含**：
- 堆内存（malloc/new 分配）
- 栈内存
- 匿名 mmap 映射

**用途**：了解进程的匿名内存占用，这是应用可以直接优化的部分。

#### 5. PSS_File - `pss_file_kb`

**定义**：文件映射内存的 PSS（按进程数分摊）。

**包含**：
- 动态库代码段（.so 文件）
- 字体文件（.ttf）
- 应用资源文件（.hap、.hsp）

**用途**：了解文件映射的内存占用，通常是只读的。

#### 6. PSS_Shmem - `pss_shmem_kb`

**定义**：共享内存的 PSS（按进程数分摊）。

**包含**：
- 共享内存段（shmget/shmat）
- tmpfs 映射

**用途**：了解进程间共享内存的占用。

### 内存页类型

#### 7. Anonymous - `anonymous_kb`

**定义**：匿名内存的 RSS（不按进程数分摊）。

**包含**：
- 堆内存
- 栈内存
- 匿名 mmap 映射

**用途**：了解匿名内存的总占用。

#### 8. Shared_Clean - `shared_clean_kb`

**定义**：共享的干净页（只读，未被修改）。

**包含**：
- 动态库的代码段（.text）
- 只读数据段（.rodata）

**特点**：
- 可以被多个进程共享
- 不会被写回磁盘
- 可以被回收（如果内存紧张）

#### 9. Shared_Dirty - `shared_dirty_kb`

**定义**：共享的脏页（已被修改，需要写回）。

**包含**：
- 共享内存中被修改的页
- 写时复制（COW）后的页

**特点**：
- 可以被多个进程共享
- 需要写回磁盘或交换空间
- 不能被回收（除非写回）

#### 10. Private_Clean - `private_clean_kb`

**定义**：私有的干净页（进程独占，未被修改）。

**包含**：
- 进程私有的只读数据
- 写时复制前的页

**特点**：
- 进程独占
- 不会被写回磁盘
- 可以被回收

#### 11. Private_Dirty - `private_dirty_kb`

**定义**：私有的脏页（进程独占，已被修改）。

**包含**：
- 进程私有的已修改数据
- 堆内存中的脏页

**特点**：
- 进程独占
- 需要写回磁盘或交换空间
- 不能被回收（除非写回）

**用途**：了解进程独占的脏页，这是最需要关注的内存泄漏来源。

### 交换空间相关

#### 12. Swap - `swap_kb`

**定义**：进程被交换到磁盘的内存大小（RSS）。

**用途**：了解进程被交换到磁盘的内存，交换过多会影响性能。

#### 13. SwapPss - `swap_pss_kb`

**定义**：进程被交换到磁盘的内存大小（PSS，按进程数分摊）。

**用途**：更准确反映交换空间的实际占用。

### 大页内存

#### 14. AnonHugePages - `anon_hugepages_kb`

**定义**：匿名大页内存（通常是 2 MB 或 1 GB 的页）。

**用途**：了解大页内存的使用，大页可以减少 TLB miss，提高性能。

#### 15. ShmemPmdMapped - `shmem_pmd_mapped_kb`

**定义**：共享内存中使用 PMD（Page Middle Directory）映射的内存。

**用途**：了解共享内存的大页映射情况。

#### 16. Shared_Hugetlb - `shared_hugetlb_kb`

**定义**：共享的大页内存（Hugetlb）。

**用途**：了解共享大页内存的使用。

#### 17. Private_Hugetlb - `private_hugetlb_kb`

**定义**：私有的大页内存（Hugetlb）。

**用途**：了解私有大页内存的使用。

### 其他指标

#### 18. Referenced - `referenced_kb`

**定义**：最近被访问过的内存页。

**用途**：了解进程的活跃内存，如果 referenced 远小于 RSS，说明有很多内存未被访问。

#### 19. Locked - `locked_kb`

**定义**：被锁定在内存中的页（不能被交换到磁盘）。

**用途**：了解被锁定的内存，通常用于实时应用或关键数据。

## 第二部分：分类内存数据

`hidumper --mem <pid>` 还会输出按内存类型分类的详细数据，格式如下：

```
   native heap         101116    0    0    0    0    0    0    0    101116    101116    0
   ark ts heap          36116    0    0    0    0    0    0    0    36116    36116    0
           .so         152583    0    0    0    0    0    0    0    152583    152583    0
            GL          26272    0    0    0    0    0    0    0    26272    26272    0
         Graph          55564    0    0    0    0    0    0    0    55564    55564    0
AnonPage other          17283    0    0    0    0    0    0    0    17283    17283    0
FilePage other         270319    0    0    0    0    0    0    0    270319    270319    0
```

### 字段说明

每行数据的格式为：
```
<内存类型>    <Pss>    <Swap>    <Shared_Clean>    <Shared_Dirty>    <Private_Clean>    <Private_Dirty>    <Referenced>    <Anonymous>    <RSS>    <Size>
```

### 内存类型详解

#### 1. native heap - Native 堆内存

**定义**：通过 malloc/new 分配的堆内存。

**包含**：
- C/C++ 堆内存（malloc/calloc/realloc/new）
- 堆内存的分配和释放

**用途**：了解应用的堆内存占用，这是最常见的内存泄漏来源。

**优化建议**：
- 检查是否有内存泄漏（malloc 后未 free）
- 使用内存池减少频繁分配
- 使用智能指针管理内存

#### 2. ark ts heap - ArkTS 堆内存

**定义**：ArkTS 运行时的堆内存。

**包含**：
- ArkTS 对象（字符串、数组、对象等）
- ArkTS 运行时的内部数据结构

**用途**：了解 ArkTS 应用的内存占用。

**优化建议**：
- 减少 ArkTS 对象的创建
- 使用对象池复用对象
- 及时释放不再使用的对象

#### 3. .so - 动态库

**定义**：动态链接库的代码段和数据段。

**包含**：
- 动态库的代码段（.text）
- 动态库的数据段（.data、.bss）
- 动态库的只读数据段（.rodata）

**用途**：了解动态库的内存占用。

**优化建议**：
- 减少不必要的动态库依赖
- 使用延迟加载（dlopen）
- 优化动态库的大小

#### 4. GL - OpenGL ES 内存

**定义**：OpenGL ES 图形库使用的内存。

**包含**：
- OpenGL ES 纹理
- OpenGL ES 缓冲区
- OpenGL ES 着色器

**用途**：了解图形渲染的内存占用。

**优化建议**：
- 减少纹理大小
- 使用纹理压缩
- 及时释放不再使用的纹理和缓冲区

#### 5. Graph - 图形内存

**定义**：图形系统使用的内存（不包括 OpenGL ES）。

**包含**：
- 图形缓冲区
- 图形资源
- 图形缓存

**用途**：了解图形系统的内存占用。

**优化建议**：
- 减少图形缓冲区大小
- 及时释放不再使用的图形资源
- 使用图形资源池

#### 6. AnonPage other - 其他匿名页

**定义**：不属于 native heap、ark ts heap 的其他匿名内存页。

**包含**：
- 栈内存
- 匿名 mmap 映射
- 其他匿名内存

**用途**：了解其他匿名内存的占用。

**优化建议**：
- 减少栈大小
- 减少匿名 mmap 映射
- 检查是否有内存泄漏

#### 7. FilePage other - 其他文件页

**定义**：不属于 .so 的其他文件映射内存页。

**包含**：
- 字体文件（.ttf）
- 应用资源文件（.hap、.hsp）
- 其他文件映射

**用途**：了解文件映射的内存占用。

**优化建议**：
- 减少字体文件数量
- 使用字体子集化
- 减少应用资源文件大小

### 实际输出示例

```
   native heap         101116    0    0    0    0    0    0    0    101116    101116    0
   ark ts heap          36116    0    0    0    0    0    0    0    36116    36116    0
           .so         152583    0    0    0    0    0    0    0    152583    152583    0
            GL          26272    0    0    0    0    0    0    0    26272    26272    0
         Graph          55564    0    0    0    0    0    0    0    55564    55564    0
AnonPage other          17283    0    0    0    0    0    0    0    17283    17283    0
FilePage other         270319    0    0    0    0    0    0    0    270319    270319    0
```

**解读**：
- native heap: 101 MB（堆内存）
- ark ts heap: 36 MB（ArkTS 堆内存）
- .so: 152 MB（动态库）
- GL: 26 MB（OpenGL ES 内存）
- Graph: 55 MB（图形内存）
- AnonPage other: 17 MB（其他匿名页）
- FilePage other: 270 MB（其他文件页，包括字体、资源文件等）

## 内存关系图

```
RSS (Resident Set Size)
├── 共享内存 (Shared)
│   ├── Shared_Clean (共享干净页)
│   └── Shared_Dirty (共享脏页)
└── 私有内存 (Private)
    ├── Private_Clean (私有干净页)
    └── Private_Dirty (私有脏页)

PSS (Proportional Set Size)
├── 共享内存 / 共享进程数
└── 私有内存

USS (Unique Set Size)
└── Private_Clean + Private_Dirty (进程独占)

分类内存数据
├── native heap (堆内存)
├── ark ts heap (ArkTS 堆内存)
├── .so (动态库)
├── GL (OpenGL ES 内存)
├── Graph (图形内存)
├── AnonPage other (其他匿名页)
└── FilePage other (其他文件页)
```

## 内存优化建议

### 1. 关注 USS

USS 是进程独占的内存，如果进程退出，这部分内存会被完全释放。优化 USS 可以直接减少内存占用。

### 2. 关注 Private_Dirty

Private_Dirty 是进程独占的脏页，是最需要关注的内存泄漏来源。如果 Private_Dirty 持续增长，可能存在内存泄漏。

### 3. 减少共享内存

如果 PSS 远小于 RSS，说明有很多共享内存。可以通过减少共享内存来优化内存占用。

### 4. 减少交换

如果 Swap 过大，说明内存紧张，系统正在将内存交换到磁盘。可以通过减少内存占用来减少交换。

### 5. 使用大页内存

如果应用有大量内存访问，可以考虑使用大页内存（AnonHugePages）来减少 TLB miss，提高性能。

### 6. 优化分类内存

- **native heap**：检查内存泄漏，使用内存池
- **ark ts heap**：减少 ArkTS 对象创建，使用对象池
- **.so**：减少动态库依赖，使用延迟加载
- **GL**：减少纹理大小，使用纹理压缩
- **Graph**：减少图形缓冲区，及时释放图形资源
- **AnonPage other**：减少栈大小，减少匿名 mmap
- **FilePage other**：减少字体文件，使用字体子集化

## 实际案例

### 案例 1：京东应用内存分析

```
PSS: 789.81 MB
├── PSS_Anon: 526.36 MB (66.6%)
├── PSS_File: 263.42 MB (33.4%)
└── PSS_Shmem: 0 MB (0%)

RSS: 1046.18 MB
├── Anonymous: 845.43 MB (80.8%)
├── Shared_Clean: 242.75 MB (23.2%)
└── Shared_Dirty: 0 MB (0%)

USS: 约 500 MB (估算)
├── Private_Clean: 约 200 MB
└── Private_Dirty: 约 300 MB

分类内存数据：
├── native heap: 101 MB
├── ark ts heap: 36 MB
├── .so: 152 MB
├── GL: 26 MB
├── Graph: 55 MB
├── AnonPage other: 17 MB
└── FilePage other: 270 MB
```

**分析**：
- PSS 为 789.81 MB，是实际内存占用
- RSS 为 1046.18 MB，比 PSS 大 256 MB，说明有 256 MB 的共享内存
- USS 约 500 MB，是进程独占的内存
- FilePage other 为 270 MB，包括字体文件（.ttf）和应用资源文件（.hap、.hsp）
- 优化 USS 可以直接减少 500 MB 内存占用

## 总结

`hidumper --mem <pid>` 提供了两类数据：

1. **smaps 数据**：PSS/RSS/USS 等指标，了解进程的物理内存占用
2. **分类内存数据**：按内存类型分类的详细数据，了解内存的分布和使用模式

关键指标包括：

1. **PSS**：最准确的进程内存占用指标
2. **USS**：进程独占的内存，优化 USS 可以直接减少内存占用
3. **Private_Dirty**：最需要关注的内存泄漏来源
4. **Swap**：了解交换空间的使用，交换过多会影响性能
5. **分类内存数据**：了解各类内存的占用，针对性优化

通过分析这些指标，可以识别内存泄漏、优化内存占用、提高应用性能。
