#!/system/bin/sh
# 设备端 smaps 采集脚本
# 用法: ./capture_smaps_detail_device.sh <pid_or_packagename> <interval_sec> <duration_sec> [mode]
# mode: normal (普通设备，用 hidumper --mem-smaps) | developer (开发者设备，用 cat /proc/pid/smaps)

PID_OR_PKG=$1
INTERVAL=$2
DURATION=$3
MODE=${4:-developer}
RAW_OUTPUT="/data/local/tmp/smaps_detail_raw.txt"
STATUS_FILE="/data/local/tmp/smaps_detail_status.txt"

echo "# SMAPS DETAIL RAW DATA - TARGET:$PID_OR_PKG START:$(date +%s) MODE:$MODE" > $RAW_OUTPUT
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
        echo "===SAMPLE_TS:$(date +%s%3N)===" >> $RAW_OUTPUT
        if [ "$MODE" = "normal" ]; then
            # 普通设备: /proc/pid/smaps 无权限，用 hidumper --mem-smaps 替代
            hidumper --mem-smaps $DETECTED_PID 2>/dev/null | cat >> $RAW_OUTPUT
        else
            # 开发者设备: 直接读 /proc/pid/smaps
            cat /proc/$DETECTED_PID/smaps >> $RAW_OUTPUT 2>/dev/null
        fi
        SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
        echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
    fi
    
    sleep $INTERVAL
done

echo "# END:$(date +%s)" >> $RAW_OUTPUT
echo "done:$SAMPLE_COUNT" > $STATUS_FILE
