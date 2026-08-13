#!/bin/bash

# Windows Git Bash compatibility
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    export MSYS_NO_PATHCONV=1
    export PYTHONIOENCODING=utf-8
    PYTHON=python
else
    PYTHON=python3
fi
# 鸿蒙应用 GPU 内存 Trace 抓取和分析脚本
#
# 功能：
# 1. 抓取 GPU 相关内存 Trace 数据
# 2. 解析 trace 生成数据库
# 3. 分析 GPU 内存并生成报告
# 4. 支持使用带符号的 so 解析调用栈
#
# 使用方法：
#   ./gpu_analyze.sh --package com.example.app --duration 30
#   ./gpu_analyze.sh --package com.example.app --symbol-dir ./symbols/
#
# 参数：
#   --package, -p    目标应用包名（必需）
#   --duration, -d   抓取时长，秒（默认: 20）
#   --output, -o     输出目录名（可选，默认自动生成）
#   --symbol-dir, -s 带符号的 so 文件目录（可选）
#   --help, -h       显示帮助信息

set -e

# 默认参数
PACKAGE_NAME=""
DURATION=20
CONFIG_NAME="hiprofiler_gpu_0100.txt"
OUTPUT_NAME=""
SYMBOL_DIR=""

# 帮助信息
show_help() {
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  --package, -p <包名>       目标应用包名（必需）"
    echo "  --duration, -d <秒>        抓取时长（默认: 20）"
    echo "  --output, -o <目录名>      输出目录名（可选）"
    echo "  --symbol-dir, -s <目录>    带符号的 so 文件目录（可选）"
    echo "  --help, -h                 显示帮助信息"
    echo ""
    echo "GPU 追踪的资源类型:"
    echo "  RES_GPU_VK           - Vulkan 资源"
    echo "  RES_GPU_GLES_IMAGE   - OpenGL ES 图像资源"
    echo "  RES_GPU_GLES_BUFFER  - OpenGL ES 缓冲区资源"
    echo "  RES_GPU_CL_IMAGE     - OpenCL 图像资源"
    echo "  RES_GPU_CL_BUFFER    - OpenCL 缓冲区资源"
    echo ""
    echo "示例:"
    echo "  # 抓取京东应用 30 秒 GPU 内存数据"
    echo "  $0 --package com.jd.hm.mall --duration 30"
    echo ""
    echo "  # 指定输出目录名"
    echo "  $0 -p com.jd.hm.mall -d 60 -o jd_gpu_test1"
    echo ""
    echo "  # 使用带符号的 so 解析调用栈"
    echo "  $0 -p com.jd.hm.mall -d 30 -s ./symbols/"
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
        --output|-o)
            OUTPUT_NAME="$2"
            shift 2
            ;;
        --symbol-dir|-s)
            SYMBOL_DIR="$2"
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

# 检查必需参数
if [ -z "$PACKAGE_NAME" ]; then
    echo "错误: 必须指定目标应用包名 (--package)"
    show_help
fi

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# 检测操作系统并选择对应的 trace_streamer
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

CONFIG_FILE="${SKILL_ROOT}/configs/${CONFIG_NAME}"

# 创建临时配置文件并替换包名
TEMP_CONFIG="/tmp/hiprofiler_gpu_config_$$.txt"
# 替换 process_name
sed "s/process_name: \".*\"/process_name: \"${PACKAGE_NAME}\"/" "$CONFIG_FILE" | \
sed "s/--app [^ ]*/--app ${PACKAGE_NAME}/" > "$TEMP_CONFIG"

# 创建输出目录（带时间戳）
if [ -z "$OUTPUT_NAME" ]; then
    OUTPUT_NAME="gpu_$(date +%Y%m%d_%H%M%S)"
fi

OUTPUT_DIR="${SKILL_ROOT}/output/${OUTPUT_NAME}"
mkdir -p "$OUTPUT_DIR"

# 打印配置信息
echo "============================================"
echo "  鸿蒙应用 GPU 内存分析工具"
echo "============================================"
echo "目标应用: ${PACKAGE_NAME}"
echo "抓取时长: ${DURATION} 秒"
echo "配置文件: ${CONFIG_NAME}"
echo "输出目录: ${OUTPUT_DIR}"
echo "操作系统: ${OS_TYPE}"
echo ""

# 检查依赖
if [ ! -f "$CONFIG_FILE" ]; then
    echo "错误: 配置文件不存在 ${CONFIG_FILE}"
    exit 1
fi

if [ ! -f "$TRACE_STREAMER" ]; then
    echo "错误: trace_streamer 不存在 ${TRACE_STREAMER}"
    echo "请将对应平台的 trace_streamer 放入 tools/ 目录"
    exit 1
fi

# 检查设备连接
echo "[0/6] 检查设备连接..."
if ! hdc shell "echo connected" &>/dev/null; then
    echo "错误: 未检测到设备连接，请确保设备已通过 hdc 连接"
    exit 1
fi
echo "设备已连接"

# 获取设备上运行的进程
echo ""
echo "[1/6] 检查目标应用..."
PID=$(hdc shell "pidof ${PACKAGE_NAME}" 2>/dev/null | tr -d '\r\n')
if [ -z "$PID" ] || [ "$PID" == "0" ]; then
    echo "警告: 应用 ${PACKAGE_NAME} 当前未运行"
    echo "       请先启动应用再进行 GPU 内存分析"
    echo ""
    read -p "是否继续？(y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
else
    echo "应用 ${PACKAGE_NAME} 正在运行，PID: ${PID}"
fi

# 步骤2: 发送配置文件
echo ""
echo "[2/6] 发送配置文件..."
hdc file send "$TEMP_CONFIG" /data/local/tmp/hiprofiler_config.txt

# 步骤3: 提示用户
echo ""
echo "=========================================="
echo "  >>> 重要提示 <<<"
echo ""
echo "  即将开始抓取 ${DURATION} 秒的 GPU 内存数据"
echo ""
echo "  请在倒计时期间："
echo "  1. 进入要分析的目标页面（推荐有图像渲染的页面）"
echo "  2. 触发要分析的 GPU 操作（如滑动、图片加载等）"
echo ""
echo "  GPU 追踪的资源类型："
echo "  - Vulkan 资源 (RES_GPU_VK)"
echo "  - OpenGL ES 图像/缓冲区"
echo "  - OpenCL 图像/缓冲区"
echo "=========================================="
echo ""

# 倒计时提示
echo "将在 5 秒后开始抓取..."
for i in 5 4 3 2 1; do
    echo -n "  $i... "
    sleep 1
done
echo "开始!"
echo ""

# 步骤4: 执行抓取
echo "[3/6] 执行 hiprofiler 抓取 (${DURATION} 秒)..."
START_TIME=$(date +%s)

hdc shell "hiprofiler_cmd -c /data/local/tmp/hiprofiler_config.txt -o /data/local/tmp/memory.htrace -t ${DURATION} -s -k"

END_TIME=$(date +%s)
ACTUAL_DURATION=$((END_TIME - START_TIME))
echo "抓取完成，实际耗时: ${ACTUAL_DURATION} 秒"

# 步骤5: 拉取文件
echo ""
echo "[4/6] 拉取 trace 文件..."
HTRACE_FILE="${OUTPUT_DIR}/gpu.htrace"
hdc file recv /data/local/tmp/memory.htrace "${HTRACE_FILE}"

if [ ! -f "$HTRACE_FILE" ]; then
    echo "错误: 未成功拉取 trace 文件"
    rm -f "$TEMP_CONFIG"
    exit 1
fi

HTRACE_SIZE=$(ls -lh "$HTRACE_FILE" | awk '{print $5}')
echo "Trace 文件大小: ${HTRACE_SIZE}"

# 保存元数据
cat > "${OUTPUT_DIR}/metadata.json" << EOF
{
    "package_name": "${PACKAGE_NAME}",
    "trace_type": "gpu",
    "duration": ${DURATION},
    "actual_duration": ${ACTUAL_DURATION},
    "config": "${CONFIG_NAME}",
    "capture_time": "$(date -Iseconds)",
    "htrace_file": "gpu.htrace",
    "htrace_size": "${HTRACE_SIZE}",
    "resource_tags": [
        "RES_GPU_VK",
        "RES_GPU_GLES_IMAGE",
        "RES_GPU_GLES_BUFFER",
        "RES_GPU_CL_IMAGE",
        "RES_GPU_CL_BUFFER"
    ]
}
EOF

# 解析 trace
echo ""
echo "[5/6] 解析 trace 文件..."
DB_FILE="${OUTPUT_DIR}/gpu.db"
"$TRACE_STREAMER" "$HTRACE_FILE" -e "$DB_FILE" 2>&1 | tail -3

if [ ! -f "$DB_FILE" ]; then
    echo "错误: 数据库转换失败"
    rm -f "$TEMP_CONFIG"
    exit 1
fi

DB_SIZE=$(ls -lh "$DB_FILE" | awk '{print $5}')
echo "数据库文件大小: ${DB_SIZE}"

# 分析 GPU 内存
echo ""
echo "[6/6] 分析 GPU 内存数据..."
REPORT_FILE="${OUTPUT_DIR}/gpu_analysis_report.md"

# 构建分析命令
ANALYZE_CMD=""$PYTHON" \"${SCRIPT_DIR}/analyze_gpu_memory.py\" \"$DB_FILE\" --output \"$REPORT_FILE\""
if [ -n "$SYMBOL_DIR" ] && [ -d "$SYMBOL_DIR" ]; then
    ANALYZE_CMD="$ANALYZE_CMD --symbol-dir \"$SYMBOL_DIR\""
    echo "使用符号目录: ${SYMBOL_DIR}"
fi

if [ -f "${SCRIPT_DIR}/analyze_gpu_memory.py" ]; then
    eval "$ANALYZE_CMD"
else
    # 使用通用分析脚本
    echo "使用通用内存分析脚本..."
    "$PYTHON" "${SCRIPT_DIR}/analyze_memory_enhanced.py" "$DB_FILE" --output "$REPORT_FILE" --gpu
fi

# 清理临时文件
rm -f "$TEMP_CONFIG"

# 输出结果
echo ""
echo "============================================"
echo "  GPU 内存分析完成！"
echo "============================================"
echo ""
echo "输出目录: ${OUTPUT_DIR}"
echo ""
echo "文件列表:"
echo "  - Trace:    ${HTRACE_FILE} (${HTRACE_SIZE})"
echo "  - 数据库:   ${DB_FILE} (${DB_SIZE})"
if [ -f "$REPORT_FILE" ]; then
    REPORT_SIZE=$(ls -lh "$REPORT_FILE" | awk '{print $5}')
    echo "  - 分析报告: ${REPORT_FILE} (${REPORT_SIZE})"
fi
echo "  - 元数据:   ${OUTPUT_DIR}/metadata.json"
echo ""

# 显示报告摘要
if [ -f "$REPORT_FILE" ]; then
    echo "----------------------------------------"
    echo "分析报告摘要:"
    echo "----------------------------------------"
    head -50 "$REPORT_FILE"
    echo ""
    echo "... 更多内容请查看完整报告 ..."
fi

echo ""
echo "进一步分析命令:"
echo "  # 查看 GPU 资源分配统计"
echo "  sqlite3 ${DB_FILE} \"SELECT * FROM native_hook WHERE tag LIKE '%GPU%';\""
echo ""
echo "  # 查看调用栈"
echo "  sqlite3 ${DB_FILE} \"SELECT * FROM native_hook_frame LIMIT 20;\""
echo ""
if [ -z "$SYMBOL_DIR" ]; then
    echo "提示: 如果报告显示 [无符号]，请提供带符号的 so 文件重新分析:"
    echo "  $0 -p ${PACKAGE_NAME} -d ${DURATION} -s ./symbols/ --analyze-only"
    echo ""
    echo "  符号目录结构示例:"
    echo "    symbols/"
    echo "    ├── libarkweb_engine.so"
    echo "    ├── libnweb_ohos_adapter.z.so"
    echo "    └── ..."
fi
echo "============================================"