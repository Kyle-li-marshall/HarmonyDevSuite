# 鸿蒙应用 Native Memory 分析报告示例

生成时间: 2024-03-24 16:30:00

数据库: /path/to/memory.db

目标库: libdong_worker

---

## 1. 数据概况

- **统计记录数**: 15,234
- **总申请次数**: 45,678
- **总申请量**: 125.45 MB
- **总释放次数**: 43,210
- **总释放量**: 98.32 MB
- **净增量**: 27.13 MB

## 2. 内存类型分布

| 类型 | 数量 | 大小 |
|------|------|------|
| malloc | 12,456 | 85.23 MB |
| mmap(anonymous) | 2,156 | 35.67 MB |
| mmap(file) | 622 | 4.55 MB |

## 3. SO 库内存占用排行

| SO 库 | 分配点数 | 申请量 | 净增量 |
|-------|----------|--------|--------|
| libdong_worker.so | 3,456 | 15.24 MB | 8.56 MB |
| libjsvm.so | 2,134 | 12.35 MB | 6.78 MB |
| libc.so | 4,567 | 35.67 MB | 5.23 MB |
| libace_napi.z.so | 1,234 | 8.45 MB | 4.12 MB |
| libv8_shared.so | 876 | 6.78 MB | 3.45 MB |

## 4. 调用来源分析

| 来源库 | 调用次数 | 申请量 |
|--------|----------|--------|
| libark_jsruntime.so | 1,234 | 5.67 MB |
| libace_napi.z.so | 987 | 4.23 MB |
| libjsvm.so | 654 | 2.89 MB |
| libc.so | 543 | 1.56 MB |

## 5. 内存热点函数 Top 10

| 函数 | 库 | 次数 | 申请量 |
|------|-----|------|--------|
| JSThread::InvokeMethod | libjsvm.so | 456 | 2.34 MB |
| NativeEngine::CallFunction | libace_napi.z.so | 345 | 1.89 MB |
| Worker::ProcessMessage | libdong_worker.so | 234 | 1.45 MB |
| std::vector::reserve | libc.so | 567 | 1.23 MB |
| std::string::append | libc.so | 432 | 0.98 MB |

## 6. 最大分配调用栈

申请量: 256.00 KB

```
#0 JSThread::InvokeMethod (libjsvm.so)
#1 NativeEngine::CallFunction (libace_napi.z.so)
#2 Worker::HandleTask (libdong_worker.so)
#3 std::function::operator() (libc.so)
#4 std::thread::_State_impl::_M_run (libc.so)
```

## 7. 待符号化库清单

以下库的调用栈显示为偏移地址，需要提供带符号表的 so 文件进行符号化：

| 库名 | 偏移地址数量 | 影响内存量 | 优先级 |
|------|-------------|-----------|--------|
| libdong_worker.so | 313 | 15.24 MB | 高 |
| libjsvm.so | 62 | 35.59 KB | 中 |
| libv8_shared.so | 127 | 14.97 MB | 高 |

### 符号化方法

1. 获取带符号表的 so 文件（通常在编译输出目录的 `unstripped/` 或 `lib64/` 目录）
2. 使用 addr2line 工具解析偏移地址：
   ```bash
   addr2line -e libdong_worker.so 0x19b5a8
   ```
3. 或使用 llvm-symbolizer：
   ```bash
   llvm-symbolizer -e libdong_worker.so -f 0x19b5a8
   ```
4. 提供带符号版本的 so 后，可使用 `symbolize.py` 脚本继续分析

---

*报告由 harmonyos-memory-analyzer-enhanced 生成*