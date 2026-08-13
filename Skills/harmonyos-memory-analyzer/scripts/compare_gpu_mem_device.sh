#!/system/bin/sh
# 同时采集 hidumper --mem 和 /proc/gpumem_process_info，用于对比 GL 和 used summary
# 用法: ./compare_gpu_mem.sh <pid_or_packagename> <interval_sec> <duration_sec>

PID_OR_PKG=$1
INTERVAL=$2
DURATION=$3
OUTPUT="/data/local/tmp/gpu_compare_raw.txt"
STATUS_FILE="/data/local/tmp/gpu_compare_status.txt"

echo "# GPU COMPARE RAW - TARGET:$PID_OR_PKG START:$(date +%s)" > $OUTPUT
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
        echo "===SAMPLE_TS:$TS===" >> $OUTPUT
        echo "---HIDUMPER---" >> $OUTPUT
        hidumper --mem $DETECTED_PID 2>/dev/null >> $OUTPUT
        echo "---GPUMEM---" >> $OUTPUT
        cat /proc/gpumem_process_info 2>/dev/null >> $OUTPUT
        echo "---END---" >> $OUTPUT
        SAMPLE_COUNT=$((SAMPLE_COUNT + 1))
        echo "capturing:$DETECTED_PID:$SAMPLE_COUNT" > $STATUS_FILE
    fi

    sleep $INTERVAL
done

echo "# END:$(date +%s)" >> $OUTPUT
echo "done:$SAMPLE_COUNT" > $STATUS_FILE
