#!/bin/bash
# Trace 解析脚本
#
# 功能：将 htrace 文件转换为 SQLite 数据库
#
# 使用方法：
#   ./parse_trace.sh --trace output/nativehook_xxx/memory.htrace

set -e

TRACE_FILE=""
OUTPUT_DIR=""

show_help() {
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  --trace, -t <文件>    htrace 文件路径（必需）"
    echo "  --output, -o <目录>   输出目录（可选，默认为 trace 文件所在目录）"
    echo "  --help, -h            显示帮助信息"
    exit 0
}

while [[ $# -gt 0 ]]; do
    case $1 in
        --trace|-t)
            TRACE_FILE="$2"
            shift 2
            ;;
        --output|-o)
            OUTPUT_DIR="$2"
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

if [ -z "$TRACE_FILE" ]; then
    echo "错误: 必须指定 trace 文件 (--trace)"
    show_help
fi

if [ ! -f "$TRACE_FILE" ]; then
    echo "错误: 文件不存在 ${TRACE_FILE}"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# 检测操作系统
OS_TYPE="$(uname -s)"
case "$OS_TYPE" in
    Darwin*)
        TRACE_STREAMER="${SKILL_ROOT}/tools/mac/trace_streamer"
        ;;
    Linux*)
        TRACE_STREAMER="${SKILL_ROOT}/tools/linux/trace_streamer"
        ;;
    MINGW*|MSYS*|CYGWIN*)
        TRACE_STREAMER="${SKILL_ROOT}/tools/windows/trace_streamer.exe"
        ;;
    *)
        echo "错误: 不支持的操作系统 $OS_TYPE"
        exit 1
        ;;
esac

if [ ! -f "$TRACE_STREAMER" ]; then
    echo "错误: trace_streamer 不存在 ${TRACE_STREAMER}"
    exit 1
fi

# 确定输出目录
if [ -z "$OUTPUT_DIR" ]; then
    OUTPUT_DIR="$(dirname "$TRACE_FILE")"
fi

DB_FILE="${OUTPUT_DIR}/memory.db"

echo "============================================"
echo "  Trace 解析工具"
echo "============================================"
echo "输入文件: ${TRACE_FILE}"
echo "输出目录: ${OUTPUT_DIR}"
echo "操作系统: ${OS_TYPE}"
echo ""

TRACE_SIZE=$(ls -lh "$TRACE_FILE" | awk '{print $5}')
echo "Trace 文件大小: ${TRACE_SIZE}"

echo ""
echo "正在解析..."
START_TIME=$(date +%s)

"$TRACE_STREAMER" "$TRACE_FILE" -e "$DB_FILE" 2>&1 | tail -5

END_TIME=$(date +%s)
echo ""
echo "解析完成，耗时: $((END_TIME - START_TIME)) 秒"

if [ ! -f "$DB_FILE" ]; then
    echo "错误: 数据库生成失败"
    exit 1
fi

DB_SIZE=$(ls -lh "$DB_FILE" | awk '{print $5}')
echo "数据库文件大小: ${DB_SIZE}"

# 检查数据库内容
echo ""
echo "数据库表概览:"
sqlite3 "$DB_FILE" ".tables" | head -10

echo ""
echo "记录统计:"
for table in native_hook native_hook_statistic native_hook_frame data_dict; do
    count=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM $table;" 2>/dev/null || echo "0")
    echo "  - $table: $count 条记录"
done

echo ""
echo "============================================"
echo "  解析完成！"
echo "============================================"
echo ""
echo "数据库文件: ${DB_FILE} (${DB_SIZE})"
echo ""
echo "下一步: 使用 analyze_memory_enhanced.py 分析内存"
echo "  python3 scripts/analyze_memory_enhanced.py ${DB_FILE}"
echo "============================================"