#!/system/bin/sh
# 设备端 DMA buffer 采集脚本（保存 /proc/process_dmabuf_info 原始数据）
#
# 用法: ./capture_dmabuf_device.sh <pid_or_packagename> <interval_sec> <duration_sec>
# 默认间隔 5 秒（DMA 变化不如 hidumper 频繁，不需要很频繁采样）
#
# 参数:
#   $1 - PID 或包名（用于检测 app 是否启动）
#   $2 - 采样间隔秒（默认: 5）
#   $3 - 持续时长秒（默认: 60）

PID_OR_PKG=$1
INTERVAL=${2:-5}
DURATION=${3:-60}
RAW_OUTPUT="/data/local/tmp/dmabuf_raw.txt"
STATUS_FILE="/data/local/tmp/dmabuf_status.txt"

echo "# DMABUF RAW DATA - TARGET:$PID_OR_PKG START:$(date +%s)" > $RAW_OUTPUT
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
        cat /proc/process_dmabuf_info 2>/dev/null >> $RAW_OUTPUT
        SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
        echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
    fi

    sleep $INTERVAL
done

echo "done:$SAMPLE_COUNT" > $STATUS_FILE
echo "Total samples: $SAMPLE_COUNT"
