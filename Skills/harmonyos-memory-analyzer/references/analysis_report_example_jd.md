# 鸿蒙应用 Native Memory 分析报告

生成时间: 2026-03-24 17:37:48

数据库: /Users/ext.chenkang17/workspace/test/trace-test/harmonyos-memory-analyzer-enhanced/output/nativehook_20260324_173555/memory.db

---

## 1. 数据概况

- **统计记录数**: 2,376
- **总申请次数**: 356,352
- **总申请量**: 209.16 MB
- **总释放次数**: 244,006
- **总释放量**: 118.70 MB
- **净增量**: 90.46 MB

## 2. 内存类型分布

| 类型 | 数量 | 大小 |
|------|------|------|
| malloc | 2,365 | 127.73 MB |
| mmap(file) | 5 | 57.42 MB |
| mmap(anonymous) | 6 | 24.01 MB |

## 3. SO 库内存占用排行

| SO 库 | 分配点数 | 申请量 | 净增量 |
|-------|----------|--------|--------|
| /vendor/lib64/passthrough/libhvgr_v200.so | 27 | 85.89 MB | 0.40 MB |
| /system/lib/ld-musl-aarch64.so.1 | 632 | 62.11 MB | 58.18 MB |
| 1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so | 75 | 25.59 MB | 21.05 MB |
| /system/lib64/module/arkcompiler/stub.an | 490 | 14.12 MB | 5.47 MB |
| /system/bin/appspawn | 42 | 13.32 MB | 0.07 MB |
| /system/lib64/libv8_shared.so | 400 | 3.72 MB | 3.70 MB |
| /system/lib64/ndk/libffrt.so | 39 | 1.71 MB | 0.17 MB |
| /root/data/storage/el1/bundle/libs/arm64/libkmp.so | 13 | 1.06 MB | 0.75 MB |
| /system/lib64/chipset-sdk-sp/libbegetutil.z.so | 13 | 0.47 MB | 0.02 MB |
| /system/lib64/platformsdk/libuv.so | 102 | 0.39 MB | 0.28 MB |
| ata/storage/el1/bundle/libs/arm64/libc++_shared.so | 14 | 0.20 MB | 0.01 MB |
| ata/storage/el1/bundle/libs/arm64/libjdmpnative.so | 48 | 0.13 MB | 0.11 MB |
| /system/lib64/chipset-sdk-sp/libsurface.z.so | 4 | 0.10 MB | 0.00 MB |
| /system/lib64/chipset-sdk-sp/libeventhandler.z.so | 17 | 0.03 MB | 0.03 MB |
| ystem/lib64/appspawn/appspawn/libappspawn_ace.z.so | 10 | 0.03 MB | 0.03 MB |

## 4. 调用来源分析

| 来源库 | 调用次数 | 申请量 |
|--------|----------|--------|
| vendor/lib64/passthrough/libhvgr_v200.so | 54 | 86.42 MB |
| rkwebcore/libs/arm64/libarkweb_engine.so | 6 | 80.00 MB |
| ib64/chipset-sdk-sp/libeventhandler.z.so | 56 | 16.78 MB |
| em/lib64/platformsdk/libark_jsruntime.so | 282 | 8.61 MB |
| /system/lib64/libv8_shared.so | 906 | 5.72 MB |
| /system/lib64/platformsdk/libsqlite.z.so | 59 | 5.26 MB |
| /storage/el1/bundle/libs/arm64/libkmp.so | 19 | 1.12 MB |
| /system/lib64/module/libtaskpool.z.so | 9 | 0.72 MB |
| /lib64/appspawn/common/libjshooklib.z.so | 31 | 0.71 MB |
| ystem/lib64/chipset-sdk-sp/libutils.z.so | 24 | 0.63 MB |

## 5. 内存热点函数 Top 10

| 函数 | 库 | 次数 | 申请量 |
|------|-----|------|--------|
| or/lib64/passthrough/libhvgr_v200.so+0x2bc104 | ough/libhvgr_v200.so | 3 | 85824.00 KB |
| /system/lib/ld-musl-aarch64.so.1+0x1d8138 | ld-musl-aarch64.so.1 | 598 | 63164.58 KB |
| core/libs/arm64/libarkweb_engine.so+0x47c8830 | /libarkweb_engine.so | 8 | 57518.00 KB |
| core/libs/arm64/libarkweb_engine.so+0x48212ec | /libarkweb_engine.so | 8 | 57518.00 KB |
| core/libs/arm64/libarkweb_engine.so+0x47f9f78 | /libarkweb_engine.so | 4 | 57344.09 KB |
| core/libs/arm64/libarkweb_engine.so+0x47fa4e8 | /libarkweb_engine.so | 4 | 57344.09 KB |
| core/libs/arm64/libarkweb_engine.so+0x47fa99c | /libarkweb_engine.so | 4 | 57344.09 KB |
| core/libs/arm64/libarkweb_engine.so+0x48038ac | /libarkweb_engine.so | 4 | 57344.09 KB |
| core/libs/arm64/libarkweb_engine.so+0x4803a58 | /libarkweb_engine.so | 4 | 57344.09 KB |
| core/libs/arm64/libarkweb_engine.so+0x4803fec | /libarkweb_engine.so | 4 | 57344.09 KB |

## 6. 最大分配调用栈

申请量: 57344.00 KB

```
#0 /system/lib/ld-musl-aarch64.so.1+0x1d8138 (/system/lib/ld-musl-aarch64.so.1)
  #1 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x48212ec (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
    #2 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x48038ac (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
      #3 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x4803a58 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
        #4 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x4803fec (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
          #5 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x47f9f78 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
            #6 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x47fa4e8 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
              #7 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x47fa99c (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                #8 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x47c8830 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                  #9 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x5fb8788 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                    #10 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x5fb37e0 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                      #11 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x5fc59a0 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                        #12 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x489b6f8 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                          #13 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x4890e80 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
                            #14 /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so+0x488aee4 (/proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so)
```

## 7. 待符号化库清单

以下库的调用栈显示为偏移地址，需要提供带符号表的 so 文件进行符号化：

| 库名 | 偏移地址数量 | 影响内存量 | 优先级 |
|------|-------------|-----------|--------|
| /proc/32980/root/data/storage/el1/bundle/arkwebcore/libs/arm64/libarkweb_engine.so | 163 | 1290.51 MB | 高 |
| /vendor/lib64/passthrough/libhvgr_v200.so | 21 | 87.44 MB | 高 |
| /system/lib64/libv8_shared.so | 869 | 86.69 MB | 高 |
| /system/lib/ld-musl-aarch64.so.1 | 8 | 68.07 MB | 高 |
| /system/bin/appspawn | 6 | 65.43 MB | 高 |
| /system/lib64/chipset-sdk-sp/libbegetutil.z.so | 4 | 54.59 MB | 高 |
| /system/lib64/chipset-sdk-sp/libeventhandler.z.so | 20 | 50.22 MB | 高 |
| /system/lib64/platformsdk/libsqlite.z.so | 48 | 31.20 MB | 高 |
| /system/lib64/platformsdk/libark_jsruntime.so | 198 | 26.09 MB | 高 |
| /system/lib64/platformsdk/libappkit_native.z.so | 4 | 23.95 MB | 高 |
| /system/lib64/platformsdk/libnative_rdb.z.so | 50 | 21.17 MB | 高 |
| /system/lib64/module/data/librelationalstore.z.so | 33 | 20.29 MB | 高 |
| /system/lib64/appspawn/appspawn/libappspawn_ace.z.so | 1 | 13.82 MB | 高 |
| /proc/32980/root/data/storage/el1/bundle/libs/arm64/libdong_worker.so | 79 | 5.24 MB | 中 |
| /proc/32980/root/data/storage/el1/bundle/libs/arm64/libjdmpnative.so | 148 | 3.79 MB | 中 |
| /system/lib64/platformsdk/libuv.so | 7 | 2.56 MB | 中 |
| /system/lib64/module/libtaskpool.z.so | 16 | 2.51 MB | 中 |
| /proc/32980/root/data/storage/el1/bundle/libs/arm64/libkmp.so | 16 | 2.26 MB | 中 |
| /system/lib64/platformsdk/libcurl_shared_http3.z.so | 247 | 1.19 MB | 中 |
| /system/lib64/module/libbuffer.z.so | 5 | 0.47 MB | 低 |

### 符号化方法

1. 获取带符号表的 so 文件（通常在编译输出目录的 `unstripped/` 或 `lib64/` 目录）
2. 使用 addr2line 工具解析偏移地址：
   ```bash
   addr2line -e libxxx.so 0x19b5a8
   ```
3. 或使用 llvm-symbolizer：
   ```bash
   llvm-symbolizer -e libxxx.so -f 0x19b5a8
   ```
4. 提供带符号版本的 so 后，可使用 `symbolize.py` 脚本继续分析

---

*报告由 harmonyos-memory-analyzer-enhanced 生成*