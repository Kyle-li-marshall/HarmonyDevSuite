#!/system/bin/sh
# 设备端 gpumem 采集脚本（保存 /proc/gpumem_process_info 原始数据）
# 用法: ./capture_gpumem_device.sh <pid_or_packagename> <interval_sec> <duration_sec>
# 默认间隔 1 秒，与 hidumper 采样率匹配

PID_OR_PKG=$1
INTERVAL=$2
DURATION=$3
RAW_OUTPUT="/data/local/tmp/gpumem_raw.txt"
STATUS_FILE="/data/local/tmp/gpumem_status.txt"

echo "# GPUMEM RAW DATA - TARGET:$PID_OR_PKG START:$(date +%s)" > $RAW_OUTPUT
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
        cat /proc/gpumem_process_info 2>/dev/null >> $RAW_OUTPUT
        SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
        echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
    fi

    sleep $INTERVAL
done

echo "# END:$(date +%s)" >> $RAW_OUTPUT
echo "done:$SAMPLE_COUNT" > $STATUS_FILE
