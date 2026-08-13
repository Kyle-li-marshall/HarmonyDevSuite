#!/system/bin/sh
# 设备端 hidumper 采集脚本（只保存原始数据）
# 用法: ./capture_hidumper_device.sh <pid_or_packagename> <interval_sec> <duration_sec> [mode]
# mode: normal (普通设备，hidumper 输出用管道重定向) | developer (开发者设备，直接重定向)

PID_OR_PKG=$1
INTERVAL=$2
DURATION=$3
MODE=${4:-developer}
RAW_OUTPUT="/data/local/tmp/hidumper_raw.txt"
STATUS_FILE="/data/local/tmp/capture_status.txt"

echo "# HIDUMPER RAW DATA - TARGET:$PID_OR_PKG START:$(date +%s) MODE:$MODE" > $RAW_OUTPUT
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
            # 普通设备: hidumper 检测到 stdout 是文件时拒绝输出，用管道绕过
            hidumper --mem $DETECTED_PID 2>/dev/null | cat >> $RAW_OUTPUT
        else
            # 开发者设备: 直接重定向
            hidumper --mem $DETECTED_PID 2>/dev/null >> $RAW_OUTPUT
        fi
        SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
        echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
    fi
    
    sleep $INTERVAL
done

echo "# END:$(date +%s)" >> $RAW_OUTPUT
echo "done:$SAMPLE_COUNT" > $STATUS_FILE
