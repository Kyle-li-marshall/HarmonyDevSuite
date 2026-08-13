#!/bin/bash
# 轻量级内存监控脚本
#
# 只抓 hidumper + smaps detailed + 截图，不抓 hiprofiler trace
# 用于关联 UI 状态和内存变化，无需 trace_streamer 解析
#
# 使用方法:
#   ./monitor_memory.sh --package com.example.app --duration 60 [--screen-interval 0.5]
#
# 参数:
#   --package, -p          目标应用包名（必需）
#   --duration, -d         抓取时长，秒（默认: 60）
#   --screen-interval, -s  截屏间隔，秒（默认: 0.5）
#   --hidumper-interval    hidumper 间隔，秒（默认: 2）
#   --smaps-interval       smaps 间隔，秒（默认: 5）
#   --output, -o           输出目录名（可选，默认自动生成）
#   --help, -h             显示帮助信息

set -e

# Windows Git Bash compatibility
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    export MSYS_NO_PATHCONV=1
    export PYTHONIOENCODING=utf-8
fi

# Detect Python executable
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    if command -v python &>/dev/null; then PYTHON=python
    elif command -v python3 &>/dev/null; then PYTHON=python3
    else echo "错误: 未找到 python"; exit 1; fi
else
    if command -v python3 &>/dev/null; then PYTHON=python3
    elif command -v python &>/dev/null; then PYTHON=python
    else echo "错误: 未找到 python3"; exit 1; fi
fi

# Helper functions for hdc path conversion on Windows
hdc_send() {
    local local_file="$1"; local remote_path="$2"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        if [[ "$local_file" == /?/* ]]; then
            local drive="${local_file:1:1}"; local rest="${local_file:3}"
            local_file="$(echo "$drive" | tr '[:lower:]' '[:upper:]'):\\${rest//\//\\}"
        fi
        MSYS_NO_PATHCONV=1 hdc_send "$local_file" "$remote_path"
    else hdc_send "$local_file" "$remote_path"; fi
}
hdc_recv() {
    local remote_path="$1"; local local_path="$2"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        if [[ "$local_path" == /?/* ]]; then
            local drive="${local_path:1:1}"; local rest="${local_path:3}"
            local_path="$(echo "$drive" | tr '[:lower:]' '[:upper:]'):\\${rest//\//\\}"
        fi
        MSYS_NO_PATHCONV=1 hdc_recv "$remote_path" "$local_path"
    else hdc_recv "$remote_path" "$local_path"; fi
}

# 默认参数
PACKAGE_NAME=""
DURATION=60
SCREEN_INTERVAL=0.5
HIDUMPER_INTERVAL=2
SMAPS_INTERVAL=5
OUTPUT_NAME=""

# 解析参数
while [[ $# -gt 0 ]]; do
    case "$1" in
        --package|-p)      PACKAGE_NAME="$2"; shift 2 ;;
        --duration|-d)     DURATION="$2"; shift 2 ;;
        --screen-interval|-s) SCREEN_INTERVAL="$2"; shift 2 ;;
        --hidumper-interval)  HIDUMPER_INTERVAL="$2"; shift 2 ;;
        --smaps-interval)     SMAPS_INTERVAL="$2"; shift 2 ;;
        --output|-o)      OUTPUT_NAME="$2"; shift 2 ;;
        --help|-h)
            echo "用法: $0 [选项]"
            echo "  --package, -p <包名>          目标应用包名（必需）"
            echo "  --duration, -d <秒>           抓取时长（默认: 60）"
            echo "  --screen-interval, -s <秒>    截屏间隔（默认: 0.5）"
            echo "  --hidumper-interval <秒>      hidumper 间隔（默认: 2）"
            echo "  --smaps-interval <秒>         smaps 间隔（默认: 5）"
            echo "  --output, -o <目录名>         输出目录名（可选）"
            exit 0
            ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
done

if [ -z "$PACKAGE_NAME" ]; then
    echo "错误: 必须指定 --package"
    exit 1
fi

# 路径
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
APP_SHORT=$(echo "$PACKAGE_NAME" | sed 's/.*\.//')
if [ -z "$OUTPUT_NAME" ]; then
    OUTPUT_NAME="monitor_${APP_SHORT}_${TIMESTAMP}"
fi
OUTPUT_DIR="${PROJECT_ROOT}/output/${OUTPUT_NAME}"

mkdir -p "$OUTPUT_DIR"

echo "============================================"
echo "  轻量级内存监控"
echo "============================================"
echo "目标应用: ${PACKAGE_NAME}"
echo "抓取时长: ${DURATION} 秒"
echo "截屏间隔: ${SCREEN_INTERVAL} 秒"
echo "hidumper 间隔: ${HIDUMPER_INTERVAL} 秒"
echo "smaps 间隔: ${SMAPS_INTERVAL} 秒"
echo "输出目录: ${OUTPUT_DIR}"
echo ""

# [1] 检查设备
echo "[1/4] 检查设备连接..."
if ! hdc list targets 2>/dev/null | grep -qE '^[0-9A-F]{10,}'; then
    echo "错误: 未检测到设备"
    exit 1
fi
echo "设备已连接"

# [2] 检查应用
echo ""
echo "[2/4] 检查目标应用..."
PID=$(hdc shell "pidof ${PACKAGE_NAME}" 2>/dev/null | tr -d '\r\n')
if [ -z "$PID" ] || [ "$PID" == "0" ]; then
    echo "应用 ${PACKAGE_NAME} 当前未运行"
    echo "请在抓取开始后启动应用..."
    PID=""
else
    echo "应用 ${PACKAGE_NAME} 正在运行，PID: ${PID}"
    echo ""
    echo "  >>> 提醒 <<<"
    echo "  应用已在运行，如需抓取启动阶段，请手动关闭应用后重新运行本脚本"
    echo "  如继续抓取，将只捕获当前运行状态的内存数据"
    echo ""
    read -p "继续抓取当前运行状态？(y/n, 默认: y): " continue_choice
    if [[ "${continue_choice:-y}" != "y" ]]; then
        echo "已取消，请手动关闭应用后重新运行"
        exit 0
    fi
fi

# [3] 上传采集脚本
echo ""
echo "[3/4] 准备采集脚本..."
DEVICE_HIDUMPER="${SCRIPT_DIR}/capture_hidumper_device.sh"
DEVICE_SMAPS="${SCRIPT_DIR}/capture_smaps_detail_device.sh"
HOST_SCREEN="${SCRIPT_DIR}/capture_screen.sh"

for script in "$DEVICE_HIDUMPER" "$DEVICE_SMAPS"; do
    if [ ! -f "$script" ]; then
        echo "错误: 未找到 ${script}"
        exit 1
    fi
done

hdc_send "$DEVICE_HIDUMPER" /data/local/tmp/capture_hidumper_device.sh 2>/dev/null
hdc_send "$DEVICE_SMAPS" /data/local/tmp/capture_smaps_detail_device.sh 2>/dev/null
hdc shell "chmod +x /data/local/tmp/capture_hidumper_device.sh /data/local/tmp/capture_smaps_detail_device.sh" 2>/dev/null
echo "  采集脚本已上传"

# [4] 开始采集
echo ""
echo "[4/4] 准备就绪，倒计时后开始采集..."
for i in 5 4 3 2 1; do
    printf "\r  ⏱  %d 秒后开始..." "$i"
    sleep 1
done
printf "\r  🚀 开始采集!                    \n"

START_TIME=$(date +%s)
END_TIME=$((START_TIME + DURATION))

# 如果应用未运行，等待启动
if [ -z "$PID" ]; then
    echo "等待应用启动..."
    while [ $(date +%s) -lt $END_TIME ]; do
        PID=$(hdc shell "pidof ${PACKAGE_NAME}" 2>/dev/null | tr -d '\r\n')
        if [ -n "$PID" ] && [ "$PID" != "0" ]; then
            ELAPSED=$(( $(date +%s) - START_TIME ))
            echo "检测到应用启动 (PID: ${PID}, 已等待 ${ELAPSED} 秒)"
            break
        fi
        sleep 1
    done
    if [ -z "$PID" ]; then
        echo "错误: 超时未检测到应用启动"
        exit 1
    fi
fi

REMAINING=$((END_TIME - $(date +%s)))
if [ $REMAINING -le 0 ]; then
    echo "错误: 等待应用启动耗尽了抓取时长"
    exit 1
fi

echo "开始并行采集 (PID: ${PID}, 剩余 ${REMAINING} 秒)..."

# 启动 hidumper 采集（设备端）
hdc shell "/data/local/tmp/capture_hidumper_device.sh ${PID} ${HIDUMPER_INTERVAL} ${REMAINING}" &
HIDUMPER_PID=$!

# 启动 smaps 采集（设备端）
hdc shell "/data/local/tmp/capture_smaps_detail_device.sh ${PID} ${SMAPS_INTERVAL} ${REMAINING}" &
SMAPS_PID=$!

# 启动截屏采集（主机端）
bash "$HOST_SCREEN" "$OUTPUT_DIR" "$REMAINING" "$SCREEN_INTERVAL" &
SCREEN_PID=$!

# 等待采集完成
echo ""
while [ $(date +%s) -lt $END_TIME ]; do
    ELAPSED=$(( $(date +%s) - START_TIME ))
    PCT=$((ELAPSED * 100 / DURATION))
    printf "\r  ⏳ 采集中 [%-30s] %d%% | %d/%d 秒" "$(printf '#%.0s' $(seq 1 $((PCT/4))))" "$PCT" "$ELAPSED" "$DURATION"
    sleep 1
done
printf "\r  ✅ 采集完成! [%-30s] 100%% | %d/%d 秒  \n" "$(printf '#%.0s' $(seq 1 30))" "$DURATION" "$DURATION"

# 等待设备端脚本退出
echo "等待设备端采集脚本退出..."
wait $HIDUMPER_PID 2>/dev/null || true
wait $SMAPS_PID 2>/dev/null || true
wait $SCREEN_PID 2>/dev/null || true

# 拉取数据
echo ""
echo "[5/5] 拉取数据..."

# hidumper
HIDUMPER_RAW="${OUTPUT_DIR}/hidumper_raw.txt"
hdc_recv /data/local/tmp/hidumper_raw.txt "$HIDUMPER_RAW" 2>/dev/null
if [ -f "$HIDUMPER_RAW" ]; then
    echo "  hidumper 原始数据: $(ls -lh "$HIDUMPER_RAW" | awk '{print $5}')"
    "$PYTHON" "${SCRIPT_DIR}/parse_hidumper_raw.py" "$HIDUMPER_RAW" "${OUTPUT_DIR}/hidumper_capture.csv" 2>/dev/null
    if [ -f "${OUTPUT_DIR}/hidumper_capture.csv" ]; then
        SAMPLES=$(wc -l < "${OUTPUT_DIR}/hidumper_capture.csv")
        echo "  hidumper 解析完成: ${SAMPLES} 个样本"
    fi
else
    echo "  ⚠️ hidumper 数据拉取失败"
fi

# smaps
SMAPS_RAW="${OUTPUT_DIR}/smaps_detail_raw.txt"
hdc_recv /data/local/tmp/smaps_detail_raw.txt "$SMAPS_RAW" 2>/dev/null
if [ -f "$SMAPS_RAW" ]; then
    echo "  smaps 原始数据: $(ls -lh "$SMAPS_RAW" | awk '{print $5}')"
    "$PYTHON" "${SCRIPT_DIR}/parse_smaps_detail_raw.py" "$SMAPS_RAW" "${OUTPUT_DIR}/smaps_detail.csv" 2>/dev/null
    if [ -f "${OUTPUT_DIR}/smaps_detail.csv" ]; then
        RECORDS=$(wc -l < "${OUTPUT_DIR}/smaps_detail.csv")
        echo "  smaps 解析完成: ${RECORDS} 条记录"
    fi
else
    echo "  ⚠️ smaps 数据拉取失败"
fi

# 截图已在 capture_screen.sh 中拉取
SCREEN_DIR="${OUTPUT_DIR}/screen_capture"
if [ -d "${SCREEN_DIR}/frames" ]; then
    FRAME_COUNT=$(ls "${SCREEN_DIR}/frames/" 2>/dev/null | wc -l | tr -d ' ')
    echo "  截屏帧: ${FRAME_COUNT} 张"
else
    echo "  ⚠️ 截屏数据未找到"
fi

# 清理设备端
hdc shell "rm -f /data/local/tmp/hidumper_raw.txt /data/local/tmp/smaps_detail_raw.txt /data/local/tmp/capture_status.txt /data/local/tmp/smaps_detail_status.txt" 2>/dev/null

# 生成 metadata.json
cat > "${OUTPUT_DIR}/metadata.json" << EOF
{
    "package": "${PACKAGE_NAME}",
    "pid": "${PID}",
    "duration_sec": ${DURATION},
    "screen_interval": ${SCREEN_INTERVAL},
    "hidumper_interval": ${HIDUMPER_INTERVAL},
    "smaps_interval": ${SMAPS_INTERVAL},
    "timestamp": "${TIMESTAMP}",
    "start_time": ${START_TIME}
}
EOF

# 清理设备端截屏
hdc shell "rm -rf /data/local/tmp/screen_frames" 2>/dev/null

# 汇总
END=$(date +%s)
ACTUAL=$((END - START_TIME))
echo ""
echo "============================================"
echo "  采集完成！耗时: ${ACTUAL} 秒"
echo "============================================"
echo "输出目录: ${OUTPUT_DIR}"
echo ""
echo "文件列表:"
for f in "$OUTPUT_DIR"/*; do
    if [ -d "$f" ]; then
        echo "  $(basename "$f")/"
    else
        echo "  $(basename "$f")  ($(ls -lh "$f" | awk '{print $5}'))"
    fi
done
