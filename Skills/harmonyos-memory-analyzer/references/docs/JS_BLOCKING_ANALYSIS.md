---
name: js-blocking-analysis
description: Taro JS线程阻塞分析流程。用于分析TARO_JS线程对京东主线程的阻塞情况，支持批量分析多组trace数据并统计平均值、中位数、极值等指标。当用户需要对比base和opt版本的JS阻塞性能时使用。
---

# Taro JS 线程阻塞分析流程

## 分析方法

### 阻塞定义

**阻塞** = 主线程 Sleeping 且 JS线程 Running 的重叠时间

即：主线程被JS执行阻塞，无法处理其他任务的时间段。

### 锚点定义

- **锚点**: `DispatchTouchEvent type=1` 开始时间（用户点击事件，手指抬起）
- **type=1**: 手指抬起，即点击完成
- **分析窗口**: 锚点后指定时长（如 1.5秒、2秒）

### 查找锚点SQL

```sql
-- 查找点击事件锚点
SELECT ts, name FROM callstack 
WHERE name LIKE 'H:DispatchTouchEvent%type=1%' 
  AND callid = (SELECT id FROM thread WHERE tid = ? AND is_main_thread = 1)
ORDER BY ts LIMIT 1;
```

### 阻塞率计算

```sql
-- 计算阻塞时长（主线程Sleep + JS Running重叠）
WITH window AS (
    SELECT ? as start_ts, ? as end_ts  -- 锚点和窗口结束时间
),
main_sleep AS (
    SELECT MAX(ts, start_ts) as seg_start, MIN(ts + dur, end_ts) as seg_end
    FROM thread_state WHERE tid = ? AND state = 'S'
      AND ts + dur > start_ts AND ts < end_ts
),
js_run AS (
    SELECT MAX(ts, start_ts) as seg_start, MIN(ts + dur, end_ts) as seg_end
    FROM thread_state WHERE tid = ? AND state = 'Running'
      AND ts + dur > start_ts AND ts < end_ts
),
overlap AS (
    SELECT MIN(m.seg_end, j.seg_end) - MAX(m.seg_start, j.seg_start) as overlap_dur
    FROM main_sleep m JOIN js_run j
    WHERE m.seg_end > j.seg_start AND j.seg_end > m.seg_start
)
SELECT SUM(overlap_dur) as total_blocking_ns, 
       SUM(overlap_dur) * 100.0 / window_duration as blocking_rate_pct
FROM overlap WHERE overlap_dur > 0;
```

---

## 分析脚本

### 1. 批量解析脚本: `batch_parse_traces.sh`

将目录下所有 htrace 文件解析为 SQLite 数据库。

```bash
# 解析目录下所有htrace文件
./scripts/batch_parse_traces.sh /path/to/trace_directory

# 输出到 parsed_dbs 子目录
# 例如: /path/to/trace_directory/parsed_dbs/hiprofiler_data_xxx.db
```

**脚本逻辑**:
1. 遍历目录下所有 `.htrace` 文件
2. 为每个文件创建隔离工作目录
3. 使用 `trace_streamer_mac -e` 解析
4. 将生成的 `.db` 文件移动到 `parsed_dbs` 目录
5. 清理临时工作目录

### 2. 批量阻塞分析脚本: `batch_blocking_analysis.py`

分析多个 trace 数据库，计算平均值、标准差、中位数等统计指标。

```bash
# 基本用法
python3 scripts/batch_blocking_analysis.py \
    --base-dir /path/to/base/parsed_dbs \
    --dongjs-dir /path/to/dongjs_opt/parsed_dbs \
    --window 1.5 \
    --output batch_blocking_report.md

# 参数说明
--base-dir    基准版本数据库目录
--dongjs-dir  dongjs-opt版本数据库目录
--window      分析窗口时长（秒），默认2.0
--output      报告输出路径
```

**输出内容**:
- 各 trace 详细结果（阻塞率、阻塞时间、各场景占比）
- 统计指标（平均值、标准差、最小值、最大值）
- 两个版本对比汇总
- 平均阻塞时间对比

---

## 分析流程

### 步骤1: 准备trace数据

确保 trace 文件按目录分类存放:

```
trace-test/
├── taro_base_trace/       # 基准版本
│   ├── hiprofiler_data_*.htrace (10个)
├── taro_dongjs_opt_trace/  # dongjs-opt版本
│   ├── hiprofiler_data_*.htrace (10个)
├── taro_base_trace1/
├── taro_dongjs_opt_trace1/
├── taro_base_trace2/
├── taro_dongjs_opt_trace2/
...
```

### 步骤2: 批量解析trace

```bash
# 解析两个目录的trace文件（可并行执行）
./scripts/batch_parse_traces.sh /path/to/taro_base_trace &
./scripts/batch_parse_traces.sh /path/to/taro_dongjs_opt_trace &
wait

# 解析后的数据库位置
# /path/to/taro_base_trace/parsed_dbs/*.db
# /path/to/taro_dongjs_opt_trace/parsed_dbs/*.db
```

### 步骤3: 运行阻塞分析

```bash
# 1.5秒窗口分析
python3 scripts/batch_blocking_analysis.py \
    --base-dir /path/to/taro_base_trace/parsed_dbs \
    --dongjs-dir /path/to/taro_dongjs_opt_trace/parsed_dbs \
    --window 1.5 \
    --output batch_blocking_report_1.5s.md

# 2秒窗口分析
python3 scripts/batch_blocking_analysis.py \
    --base-dir /path/to/taro_base_trace/parsed_dbs \
    --dongjs-dir /path/to/taro_dongjs_opt_trace/parsed_dbs \
    --window 2.0 \
    --output batch_blocking_report_2.0s.md
```

### 步骤4: 查看报告

报告保存在指定输出路径，包含:
- 详细数据表格
- 统计指标汇总
- 版本对比结论

---

## 单个样本验证

### 手动验证阻塞时长

```bash
# 查找线程信息
sqlite3 parsed_dbs/hiprofiler_data_xxx.db "
SELECT tid, name FROM thread 
WHERE name LIKE 'com.jd.hm.mall%' AND is_main_thread = 1;
SELECT tid, name FROM thread WHERE name LIKE 'TARO_JS%';
"

# 查找点击事件锚点
sqlite3 parsed_dbs/hiprofiler_data_xxx.db "
SELECT ts FROM callstack 
WHERE name LIKE 'H:DispatchTouchEvent%type=1%' 
ORDER BY ts LIMIT 1;
"

# 计算阻塞时长
sqlite3 parsed_dbs/hiprofiler_data_xxx.db "
-- 使用上述SQL模板，代入具体参数
"
```

### 阻塞时长分布分析

```bash
# 分析阻塞时长分布
sqlite3 parsed_dbs/hiprofiler_data_xxx.db "
SELECT 
    CASE 
        WHEN overlap_dur < 50000 THEN '<0.05ms'
        WHEN overlap_dur < 100000 THEN '0.05-0.1ms'
        WHEN overlap_dur < 500000 THEN '0.1-0.5ms'
        WHEN overlap_dur < 1000000 THEN '0.5-1ms'
        WHEN overlap_dur < 5000000 THEN '1-5ms'
        ELSE '>5ms'
    END as duration_range,
    COUNT(*) as count,
    SUM(overlap_dur) / 1000000.0 as total_ms
FROM overlap GROUP BY 1 ORDER BY overlap_dur;
"
```

---

## 已分析数据汇总

### 数据组说明

| 数据组 | BASE目录 | OPT目录 | 窗口 | 样本数 |
|--------|---------|---------|------|:-----:|
| trace | taro_base_trace | taro_dongjs_opt_trace | 2s | base:9, opt:10 |
| trace1 | taro_base_trace1 | taro_dongjs_opt_trace1 | 1s | base:7, opt:9 |
| trace1 | taro_base_trace1 | taro_dongjs_opt_trace1 | 1.5s | base:7, opt:9 |
| trace1 | taro_base_trace1 | taro_dongjs_opt_trace1 | 2s | base:7, opt:9 |
| trace2 | taro_base_trace2 | taro_dongjs_opt_trace2 | 1s | base:10, opt:9 |
| trace2 | taro_base_trace2 | taro_dongjs_opt_trace2 | 1.5s | base:10, opt:9 |
| trace2 | taro_base_trace2 | taro_dongjs_opt_trace2 | 2s | base:10, opt:9 |

### 阻塞率对比汇总

#### 阻塞率

| 数据组 | 窗口 | BASE均值 | BASE中位数 | OPT均值 | OPT中位数 | 均值差异 | 中位数差异 |
|--------|:----:|:--------:|:---------:|:-------:|:--------:|:-------:|:---------:|
| trace | 2s | 15.64% | 15.82% | 13.21% | 13.29% | ↓2.43% | ↓2.53% |
| trace1 | 1s | 21.08% | 21.16% | 17.52% | 17.70% | ↓3.56% | ↓3.46% |
| trace1 | 1.5s | 17.14% | 17.48% | 13.53% | 13.64% | ↓3.61% | ↓3.84% |
| trace1 | 2s | 14.15% | 14.01% | 11.56% | 12.10% | ↓2.59% | ↓1.91% |
| trace2 | 1s | 20.80% | 21.07% | 19.09% | 19.09% | ↓1.71% | ↓2.43% |
| trace2 | 1.5s | 17.02% | 16.73% | 15.82% | 15.22% | ↓1.20% | ↓1.51% |
| trace2 | 2s | 14.07% | 14.15% | 13.35% | 13.06% | ↓0.72% | ↓1.09% |

#### 阻塞时间

| 数据组 | 窗口 | BASE均值 | BASE中位数 | OPT均值 | OPT中位数 | 均值差异 | 中位数差异 |
|--------|:----:|:--------:|:---------:|:-------:|:--------:|:-------:|:---------:|
| trace | 2s | 312.78ms | 316.41ms | 264.21ms | 265.77ms | ↓48.57ms | ↓50.64ms |
| trace1 | 1s | 210.77ms | 211.62ms | 175.19ms | 176.97ms | ↓35.58ms | ↓34.65ms |
| trace1 | 1.5s | 257.10ms | 262.23ms | 202.94ms | 204.56ms | ↓54.15ms | ↓57.67ms |
| trace1 | 2s | 283.04ms | 280.16ms | 264.21ms | 245.78ms | ↓18.83ms | ↓34.38ms |
| trace2 | 1s | 208.0ms | 210.7ms | 190.9ms | 190.9ms | ↓17.14ms | ↓24.26ms |
| trace2 | 1.5s | 255.23ms | 251.04ms | 237.29ms | 228.27ms | ↓17.94ms | ↓22.77ms |
| trace2 | 2s | 281.45ms | 283.11ms | 267.12ms | 261.15ms | ↓14.33ms | ↓21.96ms |

### 极值对比（trace2, 1.5s窗口）

| 指标 | BASE | OPT | OPT更优 |
|------|:----:|:---:|:------:|
| 最小值 | 14.80% (221.94ms) | 13.51% (202.61ms) | ↓1.29%, ↓19.33ms |
| 最大值 | 21.34% (320.17ms) | 18.35% (275.23ms) | ↓2.99%, ↓44.94ms |
| 极差 | 6.54% (98.23ms) | 4.84% (72.62ms) | ↓1.70%, ↓25.61ms |

### 关键发现

1. **1秒窗口阻塞率最高**：说明阻塞集中在点击后早期阶段
   - trace1: 1s窗口阻塞率21.08% > 1.5s窗口17.14% > 2s窗口14.15%
   - trace2: 1s窗口阻塞率20.80% > 1.5s窗口17.02% > 2s窗口14.07%
2. **trace1优化效果最大**：1s窗口均值降低3.56%，阻塞时间减少35.58ms
3. **中位数差异普遍大于均值差异**：排除极端值后优化效果更明显
4. **trace2优化效果最小**：1s窗口均值仅降低1.71%，阻塞时间减少17.14ms
5. **dongjs-opt版本更稳定**：极差更小，波动范围更窄，标准差更小

---

## 常见问题

### Q: 某些trace跳过分析？

原因：无法找到点击事件锚点（`DispatchTouchEvent type=1`）

解决：
1. 检查trace是否包含用户点击操作
2. 使用不同锚点类型（如 `evaluateJavaScript` 结束时间）

### Q: 如何分析点击后200ms窗口？

修改SQL中的窗口范围：
```sql
-- 窗口改为200ms
SELECT ? as start_ts, ? + 200000000 as end_ts
```

或修改脚本参数（需要扩展支持）。

### Q: 如何手动计算中位数？

```python
import statistics
data = [14.80, 17.42, 18.24, ...]
median = statistics.median(data)
```

---

## 附录：阻塞时长分布示例

以 `hiprofiler_data_201315` (1.5s窗口) 为例：

| 时长范围 | 段数 | 总时长(ms) | 占比 |
|---------|:----:|:---------:|:----:|
| <0.05ms | 308 | 7.62 | 3.23% |
| 0.05-0.1ms | 219 | 16.25 | 6.89% |
| 0.1-0.5ms | 181 | 37.92 | 16.08% |
| 0.5-1ms | 49 | 37.60 | 15.94% |
| **1-5ms** | 52 | **112.75** | **47.80%** |
| 5-10ms | 4 | 23.75 | 10.07% |

**最长阻塞段**: 6.64ms（发生在点击后约823ms）

---

*文档更新时间: 2026-05-12*