#!/bin/bash
# hidumper 后台内存采样脚本
#
# 在 trace 抓取期间，每隔 N 秒调用 hidumper --mem 采集一次进程内存快照
# 输出 CSV 格式，便于后续峰值分析
#
# 用法: ./capture_hidumper.sh <pid> <output_csv> [interval_sec]

PID="$1"
OUTPUT_CSV="$2"
INTERVAL="${3:-0.5}"

if [ -z "$PID" ] || [ -z "$OUTPUT_CSV" ]; then
    echo "用法: $0 <pid> <output_csv> [interval_sec]"
    exit 1
fi

echo "timestamp,pss_total,native_heap_size,native_heap_alloc,native_heap_free,arkts_heap,so_size,gl_size,graph_size,anonpage_other,filepage_other,swap_total" > "$OUTPUT_CSV"

while true; do
    TS=$("${PYTHON:-python}" -c "import time; print(int(time.time() * 1000))")
    
    OUTPUT=$(hdc shell "hidumper --mem ${PID}" 2>/dev/null)
    
    if [ -z "$OUTPUT" ]; then
        sleep "$INTERVAL"
        continue
    fi
    
    # Pss Total from smaps section: "            Total   1234567"
    PSS_TOTAL=$(echo "$OUTPUT" | awk '/^[[:space:]]*Total[[:space:]]+[0-9]/ {print $2; exit}')
    
    # native heap: "   native heap         101116 ..." -> $1=native, $2=heap, $3=Pss, $7=Swap, $10=Size, $11=Alloc, $12=Free
    NATIVE_LINE=$(echo "$OUTPUT" | grep "native heap" | head -1)
    NATIVE_PSS=$(echo "$NATIVE_LINE" | awk '{print $3}')
    NATIVE_SIZE=$(echo "$NATIVE_LINE" | awk '{print $10}')
    NATIVE_ALLOC=$(echo "$NATIVE_LINE" | awk '{print $11}')
    NATIVE_FREE=$(echo "$NATIVE_LINE" | awk '{print $12}')
    NATIVE_SWAP=$(echo "$NATIVE_LINE" | awk '{print $7}')
    
    # ark ts heap: "   ark ts heap          36116 ..." -> $1=ark, $2=ts, $3=heap, $4=Pss
    ARKTS=$(echo "$OUTPUT" | grep "ark ts heap" | head -1 | awk '{print $4}')
    
    # .so: "           .so         152583 ..." -> $1=.so, $2=Pss
    SO_SIZE=$(echo "$OUTPUT" | grep "\.so" | head -1 | awk '{print $2}')
    
    # GL: "            GL          26272 ..." -> $1=GL, $2=Pss
    GL=$(echo "$OUTPUT" | grep "GL" | grep -v "Graph" | head -1 | awk '{print $2}')
    
    # Graph: "         Graph          55564 ..." -> $1=Graph, $2=Pss
    GRAPH=$(echo "$OUTPUT" | grep "Graph" | head -1 | awk '{print $2}')
    
    # AnonPage other: "AnonPage other          17283 ..." -> $1=AnonPage, $2=other, $3=Pss
    ANON=$(echo "$OUTPUT" | grep "AnonPage other" | head -1 | awk '{print $3}')
    
    # FilePage other: "FilePage other         270319 ..." -> $1=FilePage, $2=other, $3=Pss
    FILEPAGE=$(echo "$OUTPUT" | grep "FilePage other" | head -1 | awk '{print $3}')
    
    echo "${TS},${PSS_TOTAL:-0},${NATIVE_PSS:-0},${NATIVE_SIZE:-0},${NATIVE_ALLOC:-0},${NATIVE_FREE:-0},${ARKTS:-0},${SO_SIZE:-0},${GL:-0},${GRAPH:-0},${ANON:-0},${FILEPAGE:-0},${NATIVE_SWAP:-0}" >> "$OUTPUT_CSV"
    
    sleep "$INTERVAL"
done
