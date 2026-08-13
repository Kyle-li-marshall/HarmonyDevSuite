# 截图时间戳对齐原理

## 问题

trace 事件和截图使用不同的时间基准：

| 数据源 | 时间字段 | 时间基准 | 示例值 |
|--------|---------|---------|--------|
| native_hook | start_ts | boottime（系统启动后纳秒） | 1133909327515084 |
| 截图 timestamps.csv | device_ts_ns | realtime（epoch 纳秒，1970年起） | 1782392460252004819 |
| 截图 timestamps.csv | rel_sec | 相对截图脚本启动的秒数 | 43.582 |
| hidumper | timestamp | realtime（epoch 毫秒） | 1782390925501 |

直接比较 rel_sec 和 trace_time 会导致 **~4.6 秒的系统偏差**，因为两者的参考点不同。

## 根本原因

```
时间轴:
                    clock_snapshot      第一条 trace 事件
                    (trace 配置阶段)     (应用启动后)
                    ↓                   ↓
─────────────────────┼───────────────────┼──────────────────→
截图脚本启动         T_snapshot          T_first_event
                    ↑                   ↑
                    boottime 基准       rel_sec 基准
                    (trace_time=0)      (rel_sec=0)
                    
                    |←— 4.587 秒 —→|
                    clock_snapshot 到第一事件的时间差
                    = hiprofiler 启动到应用产生事件的延迟
```

- `trace_time = (start_ts - boottime) / 1e9`，参考点是 clock_snapshot 时刻
- `rel_sec` 参考点是第一条 trace 事件时刻（截图脚本如此设计）
- 两者差 4.587 秒（本次 trace），每次 trace 的差值不同

## 对齐方法：绝对时间转换

### 原理

clock_snapshot 同时记录了 boottime 和 realtime，两者的差值是系统启动时刻的 epoch 时间（在同一个启动会话内恒定）：

```
offset = clock_snapshot.realtime - clock_snapshot.boottime
       = 系统启动时刻的 epoch 时间（纳秒）
```

### 转换公式

```
# trace 事件 → 绝对时间
event_realtime = start_ts + offset

# 截图 → trace_time（用于和 trace 事件比较）
screenshot_trace_time = (device_ts_ns - clock_snapshot.realtime) / 1e9

# 推导:
#   trace_time = (start_ts - boottime) / 1e9
#   event_realtime = start_ts + offset = start_ts + (realtime - boottime)
#   => start_ts = event_realtime - realtime + boottime
#   => trace_time = (event_realtime - realtime) / 1e9
#   对截图: screenshot_trace_time = (device_ts_ns - realtime) / 1e9
```

### 验证结果（nativehook_wechat_20260625_210008）

| 事件 | trace_time | 截图 trace_time | 差值 |
|------|-----------|----------------|------|
| 启动 GPU alloc | 13.30s | 13.311s | +0.011s |
| RT free (朋友圈) | 35.30s | 35.301s | +0.001s |
| 14.38MB alloc | 43.79s | 43.611s | -0.179s |
| cycling 峰值 | 52.00s | 51.629s | -0.371s |
| RT free (删除) | 53.90s | 53.889s | -0.011s |

误差 0.001-0.48 秒，平均 0.17 秒。误差来源是截图帧间隔（0.3-0.7s），不是时间转换本身。

## 实现方案

在 trace 解析后，给 timestamps.csv 增加 `trace_time` 列：

```python
import sqlite3, csv

db = sqlite3.connect('memory.db')
realtime = db.execute(
    "SELECT ts FROM clock_snapshot WHERE clock_name='realtime'"
).fetchone()[0]
db.close()

with open('screen_capture/timestamps.csv') as f:
    rows = list(csv.DictReader(f))

for r in rows:
    r['trace_time'] = (int(r['device_ts_ns']) - realtime) / 1e9

with open('screen_capture/timestamps.csv', 'w') as f:
    fieldnames = list(rows[0].keys())
    if 'trace_time' not in fieldnames:
        fieldnames.append('trace_time')
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
```

## 限制

- 设备不能在 trace 期间重启（offset 会变）
- 系统时钟不能在 trace 期间被 NTP 校正（极少见）
- 精度受限于截图帧间隔（0.3-0.7s），不是时间转换精度

## 常见错误

**错误做法**：直接比较 rel_sec 和 trace_time
```python
# 错误！rel_sec 和 trace_time 差 ~4.6s 的系统偏移
diff = rel_sec - trace_time  # 看起来 0.2s，实际 4.6s
```

**正确做法**：用绝对时间或转换后的 trace_time
```python
# 正确！都用 trace_time 基准
diff = screenshot_trace_time - trace_time  # 实际 0.001-0.48s
```
