-- ============================================
-- 鸿蒙 Native Memory 分析常用 SQL 查询
-- ============================================

-- 1. 查看数据库中的所有表
SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;

-- 2. 查看表结构
.schema native_hook_statistic
.schema native_hook_frame
.schema data_dict

-- ============================================
-- 基本统计查询
-- ============================================

-- 3. 查看 native_hook_statistic 表记录数
SELECT COUNT(*) as total_records FROM native_hook_statistic;

-- 4. 查看总内存申请/释放统计
SELECT
    SUM(apply_count) as total_apply_count,
    printf('%.2f MB', SUM(apply_size)/1024.0/1024.0) as total_apply_size,
    SUM(release_count) as total_release_count,
    printf('%.2f MB', SUM(release_size)/1024.0/1024.0) as total_release_size,
    printf('%.2f MB', (SUM(apply_size) - SUM(release_size))/1024.0/1024.0) as net_increase
FROM native_hook_statistic;

-- 5. 按内存类型统计
SELECT
    CASE type
        WHEN 0 THEN 'malloc'
        WHEN 1 THEN 'mmap(file)'
        WHEN 2 THEN 'mmap(anonymous)'
        ELSE 'unknown'
    END as memory_type,
    COUNT(*) as count,
    printf('%.2f MB', SUM(apply_size)/1024.0/1024.0) as total_size
FROM native_hook_statistic
GROUP BY type
ORDER BY SUM(apply_size) DESC;

-- ============================================
-- SO 库内存分析查询
-- ============================================

-- 6. 查看所有 SO 库的内存占用排行
SELECT
    dd.data as library,
    COUNT(DISTINCT nhs.id) as allocation_points,
    SUM(nhs.apply_count) as apply_count,
    printf('%.2f MB', SUM(nhs.apply_size)/1024.0/1024.0) as total_apply,
    printf('%.2f MB', (SUM(nhs.apply_size) - SUM(nhs.release_size))/1024.0/1024.0) as net_increase
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id AND nhf.depth = 0
JOIN data_dict dd ON nhf.file_id = dd.id
GROUP BY dd.data
ORDER BY SUM(nhs.apply_size) DESC
LIMIT 20;

-- 7. 查看特定 SO 库的内存占用（替换 'libdong_worker.so' 为目标库名）
WITH target_ids AS (
    SELECT id FROM data_dict
    WHERE data LIKE '%libdong_worker.so%'
    AND data NOT LIKE '%+0x%'
)
SELECT
    COUNT(DISTINCT nhs.id) as allocation_points,
    SUM(nhs.apply_count) as apply_count,
    printf('%.2f MB', SUM(nhs.apply_size)/1024.0/1024.0) as total_apply,
    SUM(nhs.release_count) as release_count,
    printf('%.2f MB', SUM(nhs.release_size)/1024.0/1024.0) as total_release,
    printf('%.2f MB', (SUM(nhs.apply_size) - SUM(nhs.release_size))/1024.0/1024.0) as net_increase
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id
WHERE nhf.file_id IN (SELECT id FROM target_ids);

-- ============================================
-- 调用栈分析查询
-- ============================================

-- 8. 查看特定 SO 库的内存热点函数
WITH target_ids AS (
    SELECT id FROM data_dict
    WHERE data LIKE '%libdong_worker.so%'
    AND data NOT LIKE '%+0x%'
)
SELECT
    dd_sym.data as symbol,
    COUNT(*) as count,
    printf('%.2f KB', SUM(nhs.apply_size)/1024.0) as apply_size
FROM native_hook_frame nhf
JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
WHERE nhf.file_id IN (SELECT id FROM target_ids)
AND nhf.depth BETWEEN 0 AND 5
GROUP BY dd_sym.data
ORDER BY SUM(nhs.apply_size) DESC
LIMIT 20;

-- 9. 查看调用来源分析
WITH target_ids AS (
    SELECT id FROM data_dict
    WHERE data LIKE '%libdong_worker.so%'
    AND data NOT LIKE '%+0x%'
)
SELECT
    dd.data as source_library,
    COUNT(*) as count,
    printf('%.2f KB', SUM(nhs.apply_size)/1024.0) as apply_size
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id
JOIN data_dict dd ON nhs.last_lib_id = dd.id
WHERE nhf.file_id IN (SELECT id FROM target_ids)
GROUP BY dd.data
ORDER BY SUM(nhs.apply_size) DESC
LIMIT 10;

-- 10. 查看完整调用栈（根据 callchain_id）
SELECT
    nhf.depth,
    dd_sym.data as symbol,
    dd_file.data as file
FROM native_hook_frame nhf
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
JOIN data_dict dd_file ON nhf.file_id = dd_file.id
WHERE nhf.callchain_id = ?  -- 替换 ? 为具体的 callchain_id
ORDER BY nhf.depth;

-- 11. 查看最大内存分配的调用栈
WITH max_alloc AS (
    SELECT callchain_id, apply_size
    FROM native_hook_statistic
    ORDER BY apply_size DESC
    LIMIT 1
)
SELECT
    nhf.depth,
    dd_sym.data as symbol,
    dd_file.data as file,
    printf('%.2f KB', ma.apply_size/1024.0) as allocation_size
FROM max_alloc ma
JOIN native_hook_frame nhf ON ma.callchain_id = nhf.callchain_id
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
JOIN data_dict dd_file ON nhf.file_id = dd_file.id
ORDER BY nhf.depth;

-- ============================================
-- 符号化相关查询
-- ============================================

-- 12. 识别所有待符号化的库
SELECT
    REPLACE(SUBSTR(dd_sym.data, 1, INSTR(dd_sym.data, '+') - 1), '(', '') as library,
    COUNT(DISTINCT dd_sym.data) as offset_count,
    COUNT(*) as frame_count,
    printf('%.2f MB', SUM(nhs.apply_size)/1024.0/1024.0) as affected_memory
FROM native_hook_frame nhf
JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
WHERE dd_sym.data LIKE '%+0x%'
GROUP BY library
ORDER BY SUM(nhs.apply_size) DESC
LIMIT 20;

-- 13. 查看特定库的所有偏移地址
SELECT
    dd_sym.data as offset,
    COUNT(*) as count,
    printf('%.2f KB', SUM(nhs.apply_size)/1024.0) as apply_size
FROM native_hook_frame nhf
JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
WHERE dd_sym.data LIKE 'libdong_worker.so+0x%'  -- 替换为目标库名
GROUP BY dd_sym.data
ORDER BY SUM(nhs.apply_size) DESC
LIMIT 20;

-- 14. 检查符号化覆盖率
SELECT
    CASE
        WHEN dd_sym.data LIKE '%+0x%' THEN '未符号化'
        ELSE '已符号化'
    END as status,
    COUNT(*) as count,
    printf('%.2f MB', SUM(nhs.apply_size)/1024.0/1024.0) as memory_size
FROM native_hook_frame nhf
JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
WHERE nhf.depth = 0
GROUP BY status;

-- ============================================
-- 高级分析查询
-- ============================================

-- 15. 查看内存分配的时间分布（如果有时间戳）
SELECT
    timestamp / 1000000 as time_ms,
    COUNT(*) as alloc_count,
    printf('%.2f KB', SUM(apply_size)/1024.0) as size
FROM native_hook_statistic
GROUP BY timestamp / 1000000
ORDER BY time_ms;

-- 16. 查看大块内存分配（> 100KB）
SELECT
    nhs.id,
    nhs.apply_size,
    dd_sym.data as symbol,
    dd_file.data as file
FROM native_hook_statistic nhs
JOIN native_hook_frame nhf ON nhs.callchain_id = nhf.callchain_id AND nhf.depth = 0
JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
JOIN data_dict dd_file ON nhf.file_id = dd_file.id
WHERE nhs.apply_size > 102400
ORDER BY nhs.apply_size DESC
LIMIT 20;

-- 17. 查看内存泄漏嫌疑点（申请多释放少的调用栈）
SELECT
    nhs.callchain_id,
    nhs.apply_count,
    nhs.release_count,
    nhs.apply_count - nhs.release_count as leak_count,
    printf('%.2f KB', (nhs.apply_size - nhs.release_size)/1024.0) as potential_leak
FROM native_hook_statistic nhs
WHERE nhs.apply_count > nhs.release_count * 2
ORDER BY (nhs.apply_size - nhs.release_size) DESC
LIMIT 20;