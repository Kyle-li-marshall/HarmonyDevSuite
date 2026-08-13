#!/bin/bash
# 鸿蒙应用 Trace 抓取脚本
#
# 功能：单独抓取 trace 文件
#
# 使用方法：
#   ./capture_trace.sh --package com.example.app --duration 30 [--config hiprofiler_nativehook_0100.txt]

set -e

# 默认参数
PACKAGE_NAME=""
DURATION=20
CONFIG_NAME="hiprofiler_nativehook_0100.txt"
OUTPUT_NAME=""

# 帮助信息
show_help() {
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  --package, -p <包名>    目标应用包名（必需）"
    echo "  --duration, -d <秒>     抓取时长（默认: 20）"
    echo "  --config, -c <文件名>   配置文件名（默认: hiprofiler_nativehook_0100.txt）"
    echo "  --output, -o <目录名>   输出目录名（可选）"
    echo "  --help, -h              显示帮助信息"
    exit 0
}

# 解析参数
while [[ $# -gt 0 ]]; do
    case $1 in
        --package|-p)
            PACKAGE_NAME="$2"
            shift 2
            ;;
        --duration|-d)
            DURATION="$2"
            shift 2
            ;;
        --config|-c)
            CONFIG_NAME="$2"
            shift 2
            ;;
        --output|-o)
            OUTPUT_NAME="$2"
            shift 2
            ;;
        --help|-h)
            show_help
            ;;
        *)
            echo "未知参数: $1"
            show_help
            ;;
    esac
done

if [ -z "$PACKAGE_NAME" ]; then
    echo "错误: 必须指定目标应用包名 (--package)"
    show_help
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${SKILL_ROOT}/configs/${CONFIG_NAME}"

# 创建临时配置文件
TEMP_CONFIG="/tmp/hiprofiler_config_$$.txt"
sed "s/process_name: \".*\"/process_name: \"${PACKAGE_NAME}\"/" "$CONFIG_FILE" > "$TEMP_CONFIG"

# 确定输出目录
TRACE_TYPE="nativehook"
if [[ "$CONFIG_NAME" == *"ftrace"* ]]; then
    TRACE_TYPE="ftrace"
elif [[ "$CONFIG_NAME" == *"startup"* ]]; then
    TRACE_TYPE="startup"
fi

if [ -z "$OUTPUT_NAME" ]; then
    OUTPUT_NAME="${TRACE_TYPE}_$(date +%Y%m%d_%H%M%S)"
fi

OUTPUT_DIR="${SKILL_ROOT}/output/${OUTPUT_NAME}"
mkdir -p "$OUTPUT_DIR"

echo "============================================"
echo "  Trace 抓取工具"
echo "============================================"
echo "目标应用: ${PACKAGE_NAME}"
echo "抓取时长: ${DURATION} 秒"
echo "配置文件: ${CONFIG_NAME}"
echo "输出目录: ${OUTPUT_DIR}"
echo ""

# 检查依赖
if [ ! -f "$CONFIG_FILE" ]; then
    echo "错误: 配置文件不存在 ${CONFIG_FILE}"
    exit 1
fi

# 检查设备连接
echo "[0/4] 检查设备连接..."
if ! hdc shell "echo connected" &>/dev/null; then
    echo "错误: 未检测到设备连接"
    exit 1
fi
echo "设备已连接"

# 发送配置文件
echo "[1/4] 发送配置文件..."
hdc file send "$TEMP_CONFIG" /data/local/tmp/hiprofiler_config.txt

# 提示用户
echo ""
echo "=========================================="
echo "  >>> 即将抓取 ${DURATION} 秒 <<<"
echo ""
echo "  请进入要分析的目标页面"
echo "=========================================="
echo ""

echo "5 秒后开始..."
for i in 5 4 3 2 1; do
    echo -n "$i... "
    sleep 1
done
echo "开始!"

# 执行抓取
echo ""
echo "[2/4] 执行抓取..."
START_TIME=$(date +%s)

hdc shell "hiprofiler_cmd -c /data/local/tmp/hiprofiler_config.txt -o /data/local/tmp/memory.htrace -t ${DURATION} -s -k"

END_TIME=$(date +%s)
echo "抓取完成，耗时: $((END_TIME - START_TIME)) 秒"

# 拉取文件
echo ""
echo "[3/4] 拉取 trace 文件..."
HTRACE_FILE="${OUTPUT_DIR}/memory.htrace"
hdc file recv /data/local/tmp/memory.htrace "${HTRACE_FILE}"

if [ ! -f "$HTRACE_FILE" ]; then
    echo "错误: 未成功拉取 trace 文件"
    rm -f "$TEMP_CONFIG"
    exit 1
fi

HTRACE_SIZE=$(ls -lh "$HTRACE_FILE" | awk '{print $5}')

# 保存元数据
echo ""
echo "[4/4] 保存元数据..."
cat > "${OUTPUT_DIR}/metadata.json" << EOF
{
    "package_name": "${PACKAGE_NAME}",
    "duration": ${DURATION},
    "config": "${CONFIG_NAME}",
    "trace_type": "${TRACE_TYPE}",
    "capture_time": "$(date -Iseconds)",
    "htrace_file": "memory.htrace",
    "htrace_size": "${HTRACE_SIZE}"
}
EOF

# 清理临时文件
rm -f "$TEMP_CONFIG"

echo ""
echo "============================================"
echo "  抓取完成！"
echo "============================================"
echo ""
echo "输出目录: ${OUTPUT_DIR}"
echo "Trace 文件: ${HTRACE_FILE} (${HTRACE_SIZE})"
echo ""
echo "下一步: 使用 parse_trace.sh 解析 trace 文件"
echo "  ./scripts/parse_trace.sh --trace ${HTRACE_FILE}"
echo "============================================"