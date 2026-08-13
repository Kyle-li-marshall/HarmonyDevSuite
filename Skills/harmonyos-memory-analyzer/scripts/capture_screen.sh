#!/bin/bash

# Windows Git Bash compatibility
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    export MSYS_NO_PATHCONV=1
    export PYTHONIOENCODING=utf-8
    PYTHON=python
else
    PYTHON=python3
fi
# 鸿蒙设备定时截屏脚本
#
# 在 trace 采集期间后台运行，定时截取设备屏幕并记录时间戳。
# 截屏帧存储在设备端，采集结束后由 memory_analyze.sh 拉取到主机。
#
# 用法:
#   ./capture_screen.sh <output_dir_on_host> <duration_sec> [interval_sec]
#
# 参数:
#   interval_sec: 截屏间隔（秒），默认 0 = 不额外等待（自然 ~0.3s/帧）
#                 设为 0.5 则每帧间隔约 0.5s（sleep 补偿 capture 耗时）
#
# 输出:
#   <output_dir>/screen_capture/frames/     - jpeg 截屏帧
#   <output_dir>/screen_capture/raw_timestamps.csv - 原始时间戳日志
#
# 时间戳格式 (raw_timestamps.csv):
#   frame_id,device_ts_ns,host_ts_s,filename
#   - device_ts_ns: 设备 realtime 时钟 (纳秒)，与 trace clock_snapshot 同源
#   - host_ts_s: 主机 wall clock (秒)，用于调试

set -e

OUTPUT_DIR="$1"
DURATION="${2:-60}"
SCREEN_INTERVAL="${3:-0}"

if [ -z "$OUTPUT_DIR" ]; then
    echo "用法: $0 <output_dir> [duration_sec]"
    exit 1
fi

SCREEN_DIR="${OUTPUT_DIR}/screen_capture"
FRAMES_DIR="${SCREEN_DIR}/frames"
RAW_CSV="${SCREEN_DIR}/raw_timestamps.csv"
DEVICE_FRAME_DIR="/data/local/tmp/screen_frames"

mkdir -p "$FRAMES_DIR"

# 清理设备端旧帧
hdc shell "rm -rf ${DEVICE_FRAME_DIR} && mkdir -p ${DEVICE_FRAME_DIR}" 2>/dev/null

# 写入 CSV 头
echo "frame_id,device_ts_ns,host_ts_s,filename" > "$RAW_CSV"

FRAME_ID=0
START_TIME=$(date +%s)
FAILED=0
MAX_FAIL=5

echo "  📸 屏幕截屏已启动 (时长: ${DURATION}s, 设备目录: ${DEVICE_FRAME_DIR})"

while true; do
    ELAPSED=$(( $(date +%s) - START_TIME ))
    if [ "$ELAPSED" -ge "$DURATION" ]; then
        break
    fi

    # 设备端截屏 + 获取设备时间戳 (一条命令，减少 round-trip)
    FILENAME=$(printf "%06d.jpeg" "$FRAME_ID")
    DEVICE_PATH="${DEVICE_FRAME_DIR}/${FILENAME}"

    RESULT=$(hdc shell "snapshot_display -f ${DEVICE_PATH} 2>/dev/null && date +%s%N" 2>/dev/null)

    if [ $? -eq 0 ] && [ -n "$RESULT" ]; then
        DEVICE_TS=$(echo "$RESULT" | tail -1 | tr -d '\r\n')
        HOST_TS=$("${PYTHON:-python}" -c "import time; print(f'{time.time():.6f}')" 2>/dev/null || date +%s)

        if [ -n "$DEVICE_TS" ] && echo "$DEVICE_TS" | grep -qE '^[0-9]{16,20}$'; then
            echo "${FRAME_ID},${DEVICE_TS},${HOST_TS},${FILENAME}" >> "$RAW_CSV"
            FRAME_ID=$((FRAME_ID + 1))
            FAILED=0
        else
            FAILED=$((FAILED + 1))
        fi
    else
        FAILED=$((FAILED + 1))
    fi

    # 连续失败过多，退出
    if [ "$FAILED" -ge "$MAX_FAIL" ]; then
        echo "  ⚠️  截屏连续失败 ${MAX_FAIL} 次，停止截屏"
        break
    fi

    # 不额外 sleep — snapshot_display 本身耗时 ~300ms，已经是自然间隔
    # 如果设置了 SCREEN_INTERVAL > 0，sleep 补偿到目标间隔
    if [ -n "$SCREEN_INTERVAL" ] && [ "$SCREEN_INTERVAL" != "0" ]; then
        "${PYTHON:-python}" -c "import time; time.sleep(max(0, ${SCREEN_INTERVAL} - 0.3))" 2>/dev/null
    fi
done

# 拉取设备端截屏帧到主机
echo "  📥 拉取截屏帧 (${FRAME_ID} 帧)..."
if [ "$FRAME_ID" -gt 0 ]; then
    # Convert local path for hdc on Windows
    LOCAL_FRAMES_DIR="$FRAMES_DIR"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        if [[ "$FRAMES_DIR" == /?/* ]]; then
            local drive="${FRAMES_DIR:1:1}"
            local rest="${FRAMES_DIR:3}"
            LOCAL_FRAMES_DIR="$(echo "$drive" | tr '[:lower:]' '[:upper:]'):\\${rest//\//\\}"
        elif [[ "$FRAMES_DIR" == ?:/?* ]]; then
            LOCAL_FRAMES_DIR="${FRAMES_DIR//\//\\}"
        fi
    fi
    hdc file recv "${DEVICE_FRAME_DIR}/." "$LOCAL_FRAMES_DIR/" 2>/dev/null
    # 清理设备端
    hdc shell "rm -rf ${DEVICE_FRAME_DIR}" 2>/dev/null
fi

echo "  ✅ 截屏完成: ${FRAME_ID} 帧 → ${FRAMES_DIR}"
