#!/system/bin/sh
# 设备端 smaps 采集脚本
# 用法: ./capture_mem.sh <pid_or_packagename> <interval_sec> <duration_sec>

PID_OR_PKG=$1
INTERVAL=$2
DURATION=$3
OUTPUT="/data/local/tmp/mem_capture.csv"
STATUS_FILE="/data/local/tmp/smaps_status.txt"

echo "timestamp,rss_kb,pss_kb,pss_anon_kb,pss_file_kb,pss_shmem_kb,anonymous_kb,swap_kb,shared_clean_kb,shared_dirty_kb,private_clean_kb,private_dirty_kb,referenced_kb,anon_hugepages_kb,shmem_pmd_mapped_kb,shared_hugetlb_kb,private_hugetlb_kb,swap_pss_kb,locked_kb" > $OUTPUT
echo "waiting" > $STATUS_FILE

END_TIME=$(($(date +%s) + DURATION))
DETECTED_PID=""
SAMPLE_COUNT=0

while [ $(date +%s) -lt $END_TIME ]; do
    if [ -z "$DETECTED_PID" ]; then
        if echo "$PID_OR_PKG" | grep -q '^[0-9]*$'; then
            DETECTED_PID=$PID_OR_PKG
        else
            DETECTED_PID=$(pidof $PID_OR_PKG 2>/dev/null)
        fi
        
        if [ -n "$DETECTED_PID" ]; then
            echo "detected:$DETECTED_PID" > $STATUS_FILE
        fi
    fi
    
    if [ -n "$DETECTED_PID" ]; then
        TS=$(date +%s%3N)
        SMAPS_DATA=$(cat /proc/$DETECTED_PID/smaps_rollup 2>/dev/null)
        
        if [ -n "$SMAPS_DATA" ]; then
        # 基础 PSS 字段
        RSS=$(echo "$SMAPS_DATA" | grep "^Rss:" | sed 's/.*: *//' | sed 's/ .*//')
        PSS=$(echo "$SMAPS_DATA" | grep "^Pss:" | sed 's/.*: *//' | sed 's/ .*//')
        PSS_ANON=$(echo "$SMAPS_DATA" | grep "^Pss_Anon:" | sed 's/.*: *//' | sed 's/ .*//')
        PSS_FILE=$(echo "$SMAPS_DATA" | grep "^Pss_File:" | sed 's/.*: *//' | sed 's/ .*//')
        PSS_SHMEM=$(echo "$SMAPS_DATA" | grep "^Pss_Shmem:" | sed 's/.*: *//' | sed 's/ .*//')
        ANONYMOUS=$(echo "$SMAPS_DATA" | grep "^Anonymous:" | sed 's/.*: *//' | sed 's/ .*//')
        SWAP=$(echo "$SMAPS_DATA" | grep "^Swap:" | sed 's/.*: *//' | sed 's/ .*//')
        
        # 扩展字段
        SHARED_CLEAN=$(echo "$SMAPS_DATA" | grep "^Shared_Clean:" | sed 's/.*: *//' | sed 's/ .*//')
        SHARED_DIRTY=$(echo "$SMAPS_DATA" | grep "^Shared_Dirty:" | sed 's/.*: *//' | sed 's/ .*//')
        PRIVATE_CLEAN=$(echo "$SMAPS_DATA" | grep "^Private_Clean:" | sed 's/.*: *//' | sed 's/ .*//')
        PRIVATE_DIRTY=$(echo "$SMAPS_DATA" | grep "^Private_Dirty:" | sed 's/.*: *//' | sed 's/ .*//')
        REFERENCED=$(echo "$SMAPS_DATA" | grep "^Referenced:" | sed 's/.*: *//' | sed 's/ .*//')
        ANON_HUGEPAGES=$(echo "$SMAPS_DATA" | grep "^AnonHugePages:" | sed 's/.*: *//' | sed 's/ .*//')
        SHMEM_PMD_MAPPED=$(echo "$SMAPS_DATA" | grep "^ShmemPmdMapped:" | sed 's/.*: *//' | sed 's/ .*//')
        SHARED_HUGETLB=$(echo "$SMAPS_DATA" | grep "^Shared_Hugetlb:" | sed 's/.*: *//' | sed 's/ .*//')
        PRIVATE_HUGETLB=$(echo "$SMAPS_DATA" | grep "^Private_Hugetlb:" | sed 's/.*: *//' | sed 's/ .*//')
        SWAP_PSS=$(echo "$SMAPS_DATA" | grep "^SwapPss:" | sed 's/.*: *//' | sed 's/ .*//')
        LOCKED=$(echo "$SMAPS_DATA" | grep "^Locked:" | sed 's/.*: *//' | sed 's/ .*//')
        
        echo "${TS},${RSS:-0},${PSS:-0},${PSS_ANON:-0},${PSS_FILE:-0},${PSS_SHMEM:-0},${ANONYMOUS:-0},${SWAP:-0},${SHARED_CLEAN:-0},${SHARED_DIRTY:-0},${PRIVATE_CLEAN:-0},${PRIVATE_DIRTY:-0},${REFERENCED:-0},${ANON_HUGEPAGES:-0},${SHMEM_PMD_MAPPED:-0},${SHARED_HUGETLB:-0},${PRIVATE_HUGETLB:-0},${SWAP_PSS:-0},${LOCKED:-0}" >> $OUTPUT
            SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
            echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
        fi
    fi
    
    sleep $INTERVAL
done

echo "done:$SAMPLE_COUNT" > $STATUS_FILE
