#!/bin/bash
# 鸿蒙应用 Trace 抓取和分析脚本
#
# 功能：
# 1. 抓取 Native Memory 或 Ftrace 数据
# 2. 解析 trace 生成数据库
# 3. 分析内存并生成报告（仅 nativehook 类型）
#
# 使用方法：
#   ./memory_analyze.sh --package com.example.app --duration 30 [--type nativehook|ftrace]
#
# 参数：
#   --package, -p    目标应用包名（必需）
#   --duration, -d   抓取时长，秒（默认: 20）
#   --type, -t       抓取类型: nativehook 或 ftrace（默认: nativehook）
#   --config, -c     配置文件名（可选，默认根据类型自动选择）
#   --output, -o     输出目录名（可选，默认自动生成）
#   --help, -h       显示帮助信息

set -e

# Detect Python executable
# Windows: prefer 'python' over 'python3' (python3 may be Windows Store alias)
# macOS/Linux: prefer 'python3' over 'python'
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    if command -v python &>/dev/null; then
        PYTHON=python
    elif command -v python3 &>/dev/null; then
        PYTHON=python3
    else
        echo "错误: 未找到 python 或 python3"
        exit 1
    fi
else
    if command -v python3 &>/dev/null; then
        PYTHON=python3
    elif command -v python &>/dev/null; then
        PYTHON=python
    else
        echo "错误: 未找到 python 或 python3"
        exit 1
    fi
fi

# Disable MSYS path conversion on Windows Git Bash
# Without this, /data/local/tmp/... gets converted to C:/Git/data/local/tmp/...
if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
    export MSYS_NO_PATHCONV=1
    # Python on Chinese Windows defaults to GBK encoding, can't handle ✓ etc.
    export PYTHONIOENCODING=utf-8
fi

# Convert MSYS path to Windows path with backslashes for hdc (D:\path)
hdcpath() {
    local p="$1"
    if [[ "$p" == /?/* ]]; then
        local drive="${p:1:1}"
        local rest="${p:3}"
        local upper_drive=$(echo "$drive" | tr '[:lower:]' '[:upper:]')
        echo "${upper_drive}:\\${rest//\//\\}"
    elif [[ "$p" == ?:/?* ]]; then
        echo "${p//\//\\}"
    else
        echo "$p"
    fi
}

# Convert MSYS path to Windows path with forward slashes (D:/path)
# Used for trace_streamer.exe (doesn't handle backslashes)
fspath() {
    local p="$1"
    if [[ "$p" == /?/* ]]; then
        local drive="${p:1:1}"
        local rest="${p:3}"
        echo "$(echo "$drive" | tr '[:lower:]' '[:upper:]'):/${rest}"
    else
        echo "$p"
    fi
}

# Run command with MSYS path auto-conversion enabled
# Temporarily unsets MSYS_NO_PATHCONV so Git Bash auto-converts MSYS paths
# to Windows paths for Windows executables (python.exe, trace_streamer.exe)
win_exec() {
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        local _saved="${MSYS_NO_PATHCONV:-}"
        unset MSYS_NO_PATHCONV
        "$@"
        local _rc=$?
        if [ -n "$_saved" ]; then
            export MSYS_NO_PATHCONV="$_saved"
        fi
        return $_rc
    else
        "$@"
    fi
}

# Helper: convert path for hdc on Windows (Git Bash/MSYS)
# hdc is a Windows executable and needs Windows-style paths (C:\...)
# MSYS_NO_PATHCONV=1 prevents Git Bash from converting device paths (/data/local/tmp/...)
hdc_send() {
    local local_file="$1"
    local remote_path="$2"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        local_file=$(hdcpath "$local_file")
        MSYS_NO_PATHCONV=1 hdc file send "$local_file" "$remote_path"
    else
        hdc file send "$local_file" "$remote_path"
    fi
}

hdc_recv() {
    local remote_path="$1"
    local local_path="$2"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        local_path=$(hdcpath "$local_path")
        MSYS_NO_PATHCONV=1 hdc file recv "$remote_path" "$local_path"
    else
        hdc file recv "$remote_path" "$local_path"
    fi
}

# 默认参数
PACKAGE_NAME=""
DURATION=20
TRACE_TYPE="nativehook"
CONFIG_NAME=""
OUTPUT_NAME=""
ENABLE_SCREEN=false
ENABLE_ATTRIBUTION=false
ENABLE_DMABUF=true
DEVICE_MODE="developer"

# 帮助信息
show_help() {
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  --package, -p <包名>    目标应用包名（必需）"
    echo "  --duration, -d <秒>     抓取时长（默认: 20）"
    echo "  --type, -t <类型>       抓取类型: nativehook、ftrace、hidumper-only 或 data（默认: nativehook）"
    echo "  --config, -c <文件名>   配置文件名（可选，默认根据类型自动选择）"
    echo "  --output, -o <目录名>   输出目录名（可选）"
    echo "  --screen                采集期间同步截屏（~3FPS），生成时间对齐的截屏帧"
    echo "  --attribution           启用归因分析（仅事件模式，生成 attribution_report.md）"
    echo "  --no-dmabuf              禁用 DMA buffer 采集（默认开启）"
    echo "  --normal-device         普通设备模式（hidumper 使用管道重定向，smaps 使用 hidumper --mem-smaps）"
    echo "  --help, -h              显示帮助信息"
    echo ""
    echo "抓取类型说明:"
    echo "  nativehook    - 抓取 Native Memory 数据，支持内存分析"
    echo "  ftrace        - 抓取 Ftrace 数据，仅归档不支持内存分析"
    echo "  hidumper-only - 仅采集 hidumper --mem 和 smaps 数据，不采 trace"
    echo "  data          - 同 hidumper-only，但使用轻量分析（仅峰值+画图）"
    echo ""
    echo "示例:"
    echo "  # 抓取 Native Memory（默认）"
    echo "  $0 --package com.jd.hm.mall --duration 30"
    echo ""
    echo "  # 抓取 Ftrace"
    echo "  $0 --package com.jd.hm.mall --type ftrace --duration 30"
    echo ""
    echo "  # 仅采集 hidumper+smaps（不采 trace）"
    echo "  $0 --package com.jd.hm.mall --type hidumper-only --duration 60"
    echo ""
    echo "  # 使用自定义配置"
    echo "  $0 -p com.example.app -d 60 -c hiprofiler_nativehook_startup.txt"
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
        --type|-t)
            TRACE_TYPE="$2"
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
        --screen)
            ENABLE_SCREEN=true
            shift
            ;;
        --attribution)
            ENABLE_ATTRIBUTION=true
            shift
            ;;
        --dmabuf)
            ENABLE_DMABUF=true
            shift
            ;;
        --no-dmabuf)
            ENABLE_DMABUF=false
            shift
            ;;
        --normal-device)
            DEVICE_MODE="normal"
            shift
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

# 验证 trace 类型
if [[ "$TRACE_TYPE" != "nativehook" && "$TRACE_TYPE" != "ftrace" && "$TRACE_TYPE" != "hidumper-only" && "$TRACE_TYPE" != "data" ]]; then
    echo "错误: 不支持的抓取类型 '$TRACE_TYPE'，请使用 nativehook、ftrace、hidumper-only 或 data"
    exit 1
fi

# 根据类型选择配置文件
if [ -z "$CONFIG_NAME" ]; then
    if [[ "$TRACE_TYPE" == "ftrace" ]]; then
        CONFIG_NAME="hiprofiler_ftrace_0100.txt"
    elif [[ "$TRACE_TYPE" == "hidumper-only" || "$TRACE_TYPE" == "data" ]]; then
        CONFIG_NAME="none"
    else
        CONFIG_NAME="hiprofiler_nativehook_event.txt"
    fi
fi

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

# 检测操作系统并选择对应的 trace_streamer（按平台目录组织）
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

# 创建临时配置文件并替换包名（hidumper-only 跳过）
TEMP_CONFIG="${SCRIPT_DIR}/.hiprofiler_config_$$.txt"
if [[ "$TRACE_TYPE" == "nativehook" ]]; then
    sed "s/process_name: \".*\"/process_name: \"${PACKAGE_NAME}\"/" "$CONFIG_FILE" > "$TEMP_CONFIG"
elif [[ "$TRACE_TYPE" == "ftrace" ]]; then
    # ftrace 配置需要替换 hitrace_app_package_names
    sed "s/hitrace_app_package_names: \".*\"/hitrace_app_package_names: \"${PACKAGE_NAME}\"/" "$CONFIG_FILE" > "$TEMP_CONFIG"
fi
# hidumper-only 不需要配置文件，TEMP_CONFIG 保持为空

# 创建输出目录
if [ -z "$OUTPUT_NAME" ]; then
    # 从包名提取应用简称：com.jd.hm.mall → jd, com.xingin.xhs_hos → xhs, com.tencent.wechat → wechat
    APP_SHORT=$(echo "$PACKAGE_NAME" | awk -F'.' '{
        if ($2 == "jd") print "jd";
        else if ($2 == "xingin") print "xhs";
        else if ($2 == "tencent") print "wechat";
        else if ($2 == "sina") print "weibo";
        else if (NF >= 3) print $3;
        else print $2;
    }')
    OUTPUT_NAME="${TRACE_TYPE}_${APP_SHORT}_$(date +%Y%m%d_%H%M%S)"
fi

OUTPUT_DIR="${SKILL_ROOT}/output/${OUTPUT_NAME}"
mkdir -p "$OUTPUT_DIR"

# 打印配置信息
echo "============================================"
if [[ "$TRACE_TYPE" == "ftrace" ]]; then
    echo "  鸿蒙应用 Ftrace 抓取工具"
else
    echo "  鸿蒙应用 Native Memory 分析工具"
fi
echo "============================================"
echo "目标应用: ${PACKAGE_NAME}"
echo "抓取类型: ${TRACE_TYPE}"
echo "抓取时长: ${DURATION} 秒"
echo "配置文件: ${CONFIG_NAME}"
echo "输出目录: ${OUTPUT_DIR}"
echo "操作系统: ${OS_TYPE}"
echo ""

# 检查依赖（hidumper-only 不需要配置文件）
if [[ "$TRACE_TYPE" != "hidumper-only" && "$TRACE_TYPE" != "data" ]]; then
    if [ ! -f "$CONFIG_FILE" ]; then
        echo "错误: 配置文件不存在 ${CONFIG_FILE}"
        exit 1
    fi
fi

if [[ "$TRACE_TYPE" == "nativehook" ]]; then
    if [ ! -f "$TRACE_STREAMER" ]; then
        echo "错误: trace_streamer 不存在 ${TRACE_STREAMER}"
        echo "请将对应平台的 trace_streamer 放入 tools/ 目录"
        exit 1
    fi
fi

# 检查设备连接
echo "[0/4] 检查设备连接..."
if ! hdc shell "echo connected" &>/dev/null; then
    echo "错误: 未检测到设备连接，请确保设备已通过 hdc 连接"
    exit 1
fi
echo "设备已连接"

# 获取设备上运行的进程
echo ""
echo "[1/4] 检查目标应用..."
PID=$(hdc shell "pidof ${PACKAGE_NAME}" 2>/dev/null | tr -d '\r\n')
if [ -z "$PID" ] || [ "$PID" == "0" ]; then
    echo "提示: 应用 ${PACKAGE_NAME} 当前未运行"
    echo "       如果需要抓取启动阶段，请确保应用已关闭"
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
        rm -f "$TEMP_CONFIG"
        exit 0
    fi
fi

# 上传内存采集脚本到设备（nativehook 和 hidumper-only 类型需要）
if [[ "$TRACE_TYPE" == "nativehook" || "$TRACE_TYPE" == "hidumper-only" || "$TRACE_TYPE" == "data" ]]; then
    echo ""
    echo "[1.5/4] 准备内存监控脚本..."
    # SCRIPT_DIR 已在启动时设置并转换为 Windows 路径，此处不重置
    
    # 上传 hidumper 采集脚本
    DEVICE_HIDUMPER_SCRIPT="${SCRIPT_DIR}/capture_hidumper_device.sh"
    if [ -f "$DEVICE_HIDUMPER_SCRIPT" ]; then
        hdc_send "$DEVICE_HIDUMPER_SCRIPT" /data/local/tmp/capture_hidumper.sh 2>/dev/null
        hdc shell "chmod +x /data/local/tmp/capture_hidumper.sh" 2>/dev/null
        echo "  ✓ hidumper 采集脚本已上传"
    else
        echo "警告: capture_hidumper_device.sh 不存在，跳过 hidumper 采集"
        DEVICE_HIDUMPER_SCRIPT=""
    fi
    
    # 上传 smaps 详细采集脚本（hidumper --mem-smaps）
    DEVICE_SMAPS_DETAIL_SCRIPT="${SCRIPT_DIR}/capture_smaps_detail_device.sh"
    if [ -f "$DEVICE_SMAPS_DETAIL_SCRIPT" ]; then
        hdc_send "$DEVICE_SMAPS_DETAIL_SCRIPT" /data/local/tmp/capture_smaps_detail.sh 2>/dev/null
        hdc shell "chmod +x /data/local/tmp/capture_smaps_detail.sh" 2>/dev/null
        echo "  ✓ smaps 详细采集脚本已上传"
    else
        echo "警告: capture_smaps_detail_device.sh 不存在，跳过 smaps 详细采集"
        DEVICE_SMAPS_DETAIL_SCRIPT=""
    fi

    # 上传 gpumem 采集脚本
    DEVICE_GPUMEM_SCRIPT="${SCRIPT_DIR}/capture_gpumem_device.sh"
    if [ -f "$DEVICE_GPUMEM_SCRIPT" ]; then
        hdc_send "$DEVICE_GPUMEM_SCRIPT" /data/local/tmp/capture_gpumem.sh 2>/dev/null
        hdc shell "chmod +x /data/local/tmp/capture_gpumem.sh" 2>/dev/null
        echo "  ✓ gpumem 采集脚本已上传"
    else
        echo "警告: capture_gpumem_device.sh 不存在，跳过 gpumem 采集"
        DEVICE_GPUMEM_SCRIPT=""
    fi

    # 上传 dmabuf 采集脚本（strip CR for device shell compatibility）
    DEVICE_DMABUF_SCRIPT="${SCRIPT_DIR}/capture_dmabuf_device.sh"
    if [ -f "$DEVICE_DMABUF_SCRIPT" ] && [ "$ENABLE_DMABUF" = true ]; then
        DMABUF_TMP="${SCRIPT_DIR}/.dmabuf_tmp_$$"
        tr -d '\r' < "$DEVICE_DMABUF_SCRIPT" > "$DMABUF_TMP"
        hdc_send "$DMABUF_TMP" /data/local/tmp/capture_dmabuf.sh 2>/dev/null
        rm -f "$DMABUF_TMP"
        hdc shell "chmod +x /data/local/tmp/capture_dmabuf.sh" 2>/dev/null
        echo "  ✓ dmabuf 采集脚本已上传"
    else
        DEVICE_DMABUF_SCRIPT=""
        if [ "$ENABLE_DMABUF" = false ]; then
            echo "  ⊘ dmabuf 采集已禁用"
        fi
    fi
fi

# 步骤2: 先提示用户准备操作（在文件上传之前，让用户尽早知道）
echo ""
echo "=========================================="
echo "  >>> 重要提示 <<<"
echo ""
echo "  即将开始抓取 ${DURATION} 秒的 ${TRACE_TYPE} 数据"
echo ""
echo "  请在准备阶段（文件上传 + 倒计时）期间："
echo "  1. 进入要分析的目标页面"
echo "  2. 触发要分析的操作"
echo ""
echo "=========================================="
echo ""

# 步骤3: 发送配置文件（hidumper-only 跳过）
if [[ "$TRACE_TYPE" != "hidumper-only" && "$TRACE_TYPE" != "data" ]]; then
    echo "[2/5] 发送配置文件..."
    hdc_send "$TEMP_CONFIG" /data/local/tmp/hiprofiler_config.txt
fi

# 步骤4: 倒计时提示（所有准备工作已完成，倒计时结束后立即开始抓取）
echo ""
echo "[3/5] 准备就绪，倒计时后开始抓取..."
echo ""
for i in 5 4 3 2 1; do
    printf "\r  ⏱  %d 秒后开始抓取..." "$i"
    sleep 1
done
printf "\r  🚀 开始抓取!                          \n"
echo ""

# 步骤5: 执行抓取
START_TIME=$(date +%s)

# 启动屏幕截屏（如果启用）
SCREEN_PID=""
if [[ "$ENABLE_SCREEN" == "true" ]]; then
    SCREEN_SCRIPT="${SCRIPT_DIR}/capture_screen.sh"
    if [ -f "$SCREEN_SCRIPT" ]; then
        SCREEN_DURATION=$((DURATION + 15))
        echo "启动屏幕截屏 (${SCREEN_DURATION} 秒，比 trace 多 15 秒)..."
        bash "$SCREEN_SCRIPT" "$OUTPUT_DIR" "$SCREEN_DURATION" &
        SCREEN_PID=$!
    else
        echo "警告: capture_screen.sh 不存在: ${SCREEN_SCRIPT}，跳过截屏"
    fi
fi

if [[ "$TRACE_TYPE" == "hidumper-only" || "$TRACE_TYPE" == "data" ]]; then
    echo "[4/5] 执行 hidumper+smaps 采集 (${DURATION} 秒)..."
    
    # hidumper-only 模式：只运行内存采集脚本，不采 trace
    TRACE_PID=""
    HIDUMPER_DEVICE_PID=""
    SMAPS_DETAIL_PID=""
    
    # 传递 PID 或包名，设备端脚本会动态检测
    TARGET=${PID:-$PACKAGE_NAME}
    
    if [ -n "$DEVICE_HIDUMPER_SCRIPT" ]; then
        if [[ -n "$PID" ]]; then
            echo "启动 hidumper 内存监控 (PID: ${PID}, 间隔 0 秒)..."
        else
            echo "启动 hidumper 内存监控 (包名: ${PACKAGE_NAME}, 等待应用启动, 间隔 0 秒)..."
        fi
        hdc shell "/data/local/tmp/capture_hidumper.sh ${TARGET} 0 ${DURATION} ${DEVICE_MODE}" &
        HIDUMPER_DEVICE_PID=$!
    fi
    
    if [ -n "$DEVICE_SMAPS_DETAIL_SCRIPT" ]; then
        if [[ -n "$PID" ]]; then
            echo "启动 smaps 详细监控 (PID: ${PID}, 间隔 0.5 秒)..."
        else
            echo "启动 smaps 详细监控 (包名: ${PACKAGE_NAME}, 等待应用启动, 间隔 0.5 秒)..."
        fi
        hdc shell "/data/local/tmp/capture_smaps_detail.sh ${TARGET} 0.5 ${DURATION} ${DEVICE_MODE}" &
        SMAPS_DETAIL_PID=$!
    fi
    
    GPUMEM_DEVICE_PID=""
    if [ -n "$DEVICE_GPUMEM_SCRIPT" ]; then
        if [[ -n "$PID" ]]; then
            echo "启动 gpumem 监控 (PID: ${PID}, 间隔 1 秒)..."
        else
            echo "启动 gpumem 监控 (包名: ${PACKAGE_NAME}, 等待应用启动, 间隔 1 秒)..."
        fi
        hdc shell "/data/local/tmp/capture_gpumem.sh ${TARGET} 1 ${DURATION}" &
        GPUMEM_DEVICE_PID=$!
    fi

    # 启动 dmabuf 采集（间隔 5 秒，低频）
    DMABUF_DEVICE_PID=""
    if [ -n "$DEVICE_DMABUF_SCRIPT" ]; then
        echo "启动 dmabuf 监控 (间隔 5 秒)..."
        hdc shell "/data/local/tmp/capture_dmabuf.sh ${TARGET} 5 ${DURATION}" &
        DMABUF_DEVICE_PID=$!
    fi
else
    echo "[4/5] 执行 hiprofiler 抓取 (${DURATION} 秒)..."
    
    # 启动 trace 抓取（后台）
    hdc shell "hiprofiler_cmd -c /data/local/tmp/hiprofiler_config.txt -o /data/local/tmp/memory.htrace -t ${DURATION} -s -k" &
    TRACE_PID=$!
fi

# 启动内存采集脚本（如果 PID 存在，或在抓取过程中动态检测）
HIDUMPER_DEVICE_PID=""
SMAPS_DETAIL_PID=""
GPUMEM_DEVICE_PID=""
if [[ "$TRACE_TYPE" == "nativehook" ]]; then
    # 如果应用已经在运行，立即启动采集脚本
    if [[ -n "$PID" ]]; then
        if [ -n "$DEVICE_HIDUMPER_SCRIPT" ]; then
            echo "启动 hidumper 内存监控 (PID: ${PID}, 间隔 0 秒)..."
            hdc shell "/data/local/tmp/capture_hidumper.sh ${PID} 0 ${DURATION} ${DEVICE_MODE}" &
            HIDUMPER_DEVICE_PID=$!
        fi
        
        if [ -n "$DEVICE_SMAPS_DETAIL_SCRIPT" ]; then
            echo "启动 smaps 详细监控 (PID: ${PID}, 间隔 0.5 秒)..."
            hdc shell "/data/local/tmp/capture_smaps_detail.sh ${PID} 0.5 ${DURATION} ${DEVICE_MODE}" &
            SMAPS_DETAIL_PID=$!
        fi
        
        if [ -n "$DEVICE_GPUMEM_SCRIPT" ]; then
            echo "启动 gpumem 监控 (PID: ${PID}, 间隔 1 秒)..."
            hdc shell "/data/local/tmp/capture_gpumem.sh ${PID} 1 ${DURATION}" &
            GPUMEM_DEVICE_PID=$!
        fi
        
        if [ -n "$DEVICE_DMABUF_SCRIPT" ]; then
            echo "启动 dmabuf 监控 (PID: ${PID}, 间隔 5 秒)..."
            hdc shell "/data/local/tmp/capture_dmabuf.sh ${PID} 5 ${DURATION}" &
            DMABUF_DEVICE_PID=$!
        fi
        
        sleep 0.5
    else
        # 应用未运行，在 trace 抓取过程中轮询检测应用启动
        echo "等待应用启动..."
        ELAPSED=0
        NEW_PID=""
        while [[ $ELAPSED -lt $DURATION ]]; do
            sleep 1
            ELAPSED=$((ELAPSED + 1))
            
            # 检测应用是否已启动
            NEW_PID=$(hdc shell "pidof ${PACKAGE_NAME}" 2>/dev/null | tr -d '\r\n')
            if [[ -n "$NEW_PID" && "$NEW_PID" != "0" ]]; then
                echo "检测到应用启动 (PID: ${NEW_PID}, 已等待 ${ELAPSED} 秒)"
                PID="$NEW_PID"
                break
            fi
        done
        
        # 在主 shell 中启动采集脚本
        if [[ -n "$NEW_PID" ]]; then
            HIDUMPER_REMAINING=$((DURATION - ELAPSED))
            if [[ $HIDUMPER_REMAINING -gt 0 ]]; then
                if [ -n "$DEVICE_HIDUMPER_SCRIPT" ]; then
                    echo "启动 hidumper 内存监控 (PID: ${NEW_PID}, 间隔 0 秒, 剩余 ${HIDUMPER_REMAINING} 秒)..."
                    hdc shell "/data/local/tmp/capture_hidumper.sh ${NEW_PID} 0 ${HIDUMPER_REMAINING} ${DEVICE_MODE}" &
                    HIDUMPER_DEVICE_PID=$!
                fi
                
                if [ -n "$DEVICE_SMAPS_DETAIL_SCRIPT" ]; then
                    echo "启动 smaps 详细监控 (PID: ${NEW_PID}, 间隔 0.5 秒, 剩余 ${HIDUMPER_REMAINING} 秒)..."
                    hdc shell "/data/local/tmp/capture_smaps_detail.sh ${NEW_PID} 0.5 ${HIDUMPER_REMAINING} ${DEVICE_MODE}" &
                    SMAPS_DETAIL_PID=$!
                fi
                
                if [ -n "$DEVICE_GPUMEM_SCRIPT" ]; then
                    echo "启动 gpumem 监控 (PID: ${NEW_PID}, 间隔 1 秒, 剩余 ${HIDUMPER_REMAINING} 秒)..."
                    hdc shell "/data/local/tmp/capture_gpumem.sh ${NEW_PID} 1 ${HIDUMPER_REMAINING}" &
                    GPUMEM_DEVICE_PID=$!
                fi
                
                if [ -n "$DEVICE_DMABUF_SCRIPT" ]; then
                    echo "启动 dmabuf 监控 (PID: ${NEW_PID}, 间隔 5 秒, 剩余 ${HIDUMPER_REMAINING} 秒)..."
                    hdc shell "/data/local/tmp/capture_dmabuf.sh ${NEW_PID} 5 ${HIDUMPER_REMAINING}" &
                    DMABUF_DEVICE_PID=$!
                fi
            else
                echo "警告: 应用启动太晚，无剩余时间进行内存采集"
            fi
        else
            echo "警告: 在 ${DURATION} 秒内未检测到应用启动，跳过内存采集"
        fi
    fi
fi

# 实时显示抓取进度
CAPTURE_ELAPSED=0
CAPTURE_PHASE="capturing"  # capturing | waiting_disk

if [[ "$TRACE_TYPE" == "hidumper-only" || "$TRACE_TYPE" == "data" ]]; then
    HIDUMPER_STATUS_FILE="/data/local/tmp/capture_status.txt"
    SMAPS_STATUS_FILE="/data/local/tmp/smaps_status.txt"
    PREV_HIDUMPER_STATUS=""
    PREV_SMAPS_STATUS=""
    APP_DETECTED=false
    CAPTURE_START_TIME=0
    WAIT_SECONDS=0
    
    while [[ "$APP_DETECTED" == "false" ]]; do
        sleep 1
        WAIT_SECONDS=$((WAIT_SECONDS + 1))
        printf "\r  ⏳ 等待应用启动... (已等待 %d 秒)" "$WAIT_SECONDS"
        
        HIDUMPER_STATUS=$(hdc shell "cat $HIDUMPER_STATUS_FILE 2>/dev/null" | tr -d '\r\n')
        SMAPS_STATUS=$(hdc shell "cat $SMAPS_STATUS_FILE 2>/dev/null" | tr -d '\r\n')
        
        if [[ "$HIDUMPER_STATUS" == detected:* ]] || [[ "$HIDUMPER_STATUS" == capturing:* ]]; then
            APP_PID=$(echo "$HIDUMPER_STATUS" | cut -d: -f2)
            echo ""
            echo "  ✅ 检测到应用启动! (PID: $APP_PID) 开始采集..."
            APP_DETECTED=true
            CAPTURE_START_TIME=$(date +%s)
        elif [[ "$SMAPS_STATUS" == detected:* ]] || [[ "$SMAPS_STATUS" == capturing:* ]]; then
            APP_PID=$(echo "$SMAPS_STATUS" | cut -d: -f2)
            echo ""
            echo "  ✅ 检测到应用启动! (PID: $APP_PID) 开始采集..."
            APP_DETECTED=true
            CAPTURE_START_TIME=$(date +%s)
        fi
    done
    
    CAPTURE_ELAPSED=0
    while [ $CAPTURE_ELAPSED -lt $DURATION ]; do
        sleep 1
        CAPTURE_ELAPSED=$((CAPTURE_ELAPSED + 1))
        PROGRESS=$((CAPTURE_ELAPSED * 100 / DURATION))
        if [ $PROGRESS -gt 100 ]; then PROGRESS=100; fi
        
        BAR_LEN=30
        FILLED=$((PROGRESS * BAR_LEN / 100))
        EMPTY=$((BAR_LEN - FILLED))
        BAR=$(printf '█%.0s' $(seq 1 $FILLED 2>/dev/null) 2>/dev/null || printf '%*s' $FILLED '' | tr ' ' '█')
        SPACE=$(printf '%*s' $EMPTY '' 2>/dev/null || printf '%*s' $EMPTY '')
        
        HIDUMPER_STATUS=$(hdc shell "cat $HIDUMPER_STATUS_FILE 2>/dev/null" | tr -d '\r\n')
        SMAPS_STATUS=$(hdc shell "cat $SMAPS_STATUS_FILE 2>/dev/null" | tr -d '\r\n')
        
        HIDUMPER_SAMPLES=$(echo "$HIDUMPER_STATUS" | cut -d: -f3)
        SMAPS_SAMPLES=$(echo "$SMAPS_STATUS" | cut -d: -f3)
        printf "\r  ⏳ 采集中 [%s%s] %3d%% | %d/%d 秒 | hidumper: %s 样本 | smaps: %s 样本" \
            "$BAR" "$SPACE" "$PROGRESS" "$CAPTURE_ELAPSED" "$DURATION" \
            "${HIDUMPER_SAMPLES:-0}" "${SMAPS_SAMPLES:-0}"
    done
    
    echo ""
    if [[ "$APP_DETECTED" == "true" ]]; then
        HIDUMPER_SAMPLES=$(hdc shell "cat $HIDUMPER_STATUS_FILE 2>/dev/null" | tr -d '\r\n' | cut -d: -f2)
        SMAPS_SAMPLES=$(hdc shell "cat $SMAPS_STATUS_FILE 2>/dev/null" | tr -d '\r\n' | cut -d: -f2)
        printf "  ✅ 采集完成! 已采集 %d/%d 秒 | hidumper: %s 样本 | smaps: %s 样本\n" \
            "$DURATION" "$DURATION" "${HIDUMPER_SAMPLES:-0}" "${SMAPS_SAMPLES:-0}"
    else
        printf "  ⚠️  采集完成，但未检测到应用启动\n"
    fi
else
    # nativehook/ftrace 模式：监控 trace 进程 + 落盘
    while kill -0 $TRACE_PID 2>/dev/null; do
    if [ "$CAPTURE_PHASE" = "capturing" ]; then
        sleep 1
        CAPTURE_ELAPSED=$((CAPTURE_ELAPSED + 1))
        PROGRESS=$((CAPTURE_ELAPSED * 100 / DURATION))
        if [ $PROGRESS -gt 100 ]; then PROGRESS=100; fi
        
        # 生成进度条
        BAR_LEN=30
        FILLED=$((PROGRESS * BAR_LEN / 100))
        EMPTY=$((BAR_LEN - FILLED))
        BAR=$(printf '█%.0s' $(seq 1 $FILLED 2>/dev/null) 2>/dev/null || printf '%*s' $FILLED '' | tr ' ' '█')
        SPACE=$(printf '%*s' $EMPTY '' 2>/dev/null || printf '%*s' $EMPTY '')
        
        printf "\r  ⏳ 抓取中 [%s%s] %3d%% | 已抓取 %d/%d 秒" "$BAR" "$SPACE" "$PROGRESS" "$CAPTURE_ELAPSED" "$DURATION"
        
        # 检查是否已达到配置的抓取时间
        if [ $CAPTURE_ELAPSED -ge $DURATION ]; then
            CAPTURE_PHASE="waiting_disk"
            WAIT_DISK_ELAPSED=0
            printf "\r  ✅ 抓取完成! [%s] 100%% | 已抓取 %d/%d 秒    \n" "$(printf '█%.0s' $(seq 1 30 2>/dev/null) 2>/dev/null || printf '%*s' 30 '' | tr ' ' '█')" "$DURATION" "$DURATION"
            echo "  ⏳ 等待 trace 落盘..."
        fi
    else
        # 等待落盘阶段，每 5 秒刷新一次
        sleep 5
        WAIT_DISK_ELAPSED=$((WAIT_DISK_ELAPSED + 5))
        printf "\r  ⏳ 等待 trace 落盘... 已等待 %d 秒" "$WAIT_DISK_ELAPSED"
        if [ $WAIT_DISK_ELAPSED -ge 300 ]; then
            printf "\r  ⚠️ trace 落盘等待超时 (%d 秒)，继续后续流程...          \n" "$WAIT_DISK_ELAPSED"
            break
        fi
    fi
    done
    
    if [ "$CAPTURE_PHASE" = "waiting_disk" ]; then
        printf "\r  ✅ trace 落盘完成! 已等待 %d 秒    \n" "$WAIT_DISK_ELAPSED"
    else
        printf "\r  ✅ 抓取完成! [%s] 100%% | 已抓取 %d/%d 秒    \n" "$(printf '█%.0s' $(seq 1 30 2>/dev/null) 2>/dev/null || printf '%*s' 30 '' | tr ' ' '█')" "$DURATION" "$DURATION"
    fi
fi
echo ""

# 等待 hidumper 采集完成（如果已启动）
if [[ -n "$HIDUMPER_DEVICE_PID" ]]; then
    echo "等待 hidumper 采集完成..."
    wait $HIDUMPER_DEVICE_PID 2>/dev/null || true
    sleep 1  # 确保文件写入完成
fi

if [[ -n "$GPUMEM_DEVICE_PID" ]]; then
    echo "等待 gpumem 采集完成..."
    wait $GPUMEM_DEVICE_PID 2>/dev/null || true
fi

if [[ -n "$DMABUF_DEVICE_PID" ]]; then
    echo "等待 dmabuf 采集完成..."
    wait $DMABUF_DEVICE_PID 2>/dev/null || true
fi

# 等待屏幕截屏完成（如果已启动）
if [[ -n "$SCREEN_PID" ]]; then
    echo "等待屏幕截屏完成..."
    wait $SCREEN_PID 2>/dev/null || true
    SCREEN_PID=""
fi

# 等待设备端 hiprofiler 进程完全结束（hidumper-only 跳过）
# 重要：不要主动 kill hiprofiler_cmd！
# hiprofiler_cmd 退出流程: 采集完成 → StopSession → DestroySession → DONE
# frame 数据（native_hook_frame 表）在 DestroySession 阶段写入文件。
# 如果基于文件大小稳定性 kill 进程，会打断此阶段，导致 frame 数据丢失。
# 修复记录: E025 - 主动 kill hiprofiler_cmd 导致 native_hook_frame 表缺失
if [[ "$TRACE_TYPE" != "hidumper-only" && "$TRACE_TYPE" != "data" ]]; then
    echo ""
    echo "  ⏳ 等待 hiprofiler 进程自行退出..."
    WAIT_ELAPSED=0
    MAX_HIPROFILER_WAIT=900
    while hdc shell "ps -ef | grep hiprofiler_cmd | grep -v grep" 2>/dev/null | grep -q hiprofiler; do
        sleep 3
        WAIT_ELAPSED=$((WAIT_ELAPSED + 3))
        CURRENT_SIZE=$(hdc shell "ls -lh /data/local/tmp/memory.htrace 2>/dev/null" | awk '{print $5}')
        printf "\r  ⏳ 等待 hiprofiler 进程退出... 已等待 %d 秒 | 文件大小: %s" "$WAIT_ELAPSED" "${CURRENT_SIZE:-N/A}"
        
        if [ $WAIT_ELAPSED -ge $MAX_HIPROFILER_WAIT ]; then
            printf "\r  ⚠️ 等待超时 (%d 秒)，hiprofiler_cmd 可能卡死，强制结束...          \n" "$WAIT_ELAPSED"
            hdc shell "killall hiprofiler_cmd 2>/dev/null" || true
            sleep 2
            break
        fi
    done
    CURRENT_SIZE=$(hdc shell "ls -lh /data/local/tmp/memory.htrace 2>/dev/null" | awk '{print $5}')
    printf "\r  ✅ hiprofiler 进程已结束! 已等待 %d 秒 | 文件大小: %s    \n" "$WAIT_ELAPSED" "${CURRENT_SIZE:-N/A}"
    
    # 等待文件完全落盘（通过文件修改时间稳定性检查）
    echo ""
    echo "  ⏳ 等待文件完全落盘..."
    STABLE_CHECK_COUNT=0
    PREV_MTIME=""
    MAX_STABLE_CHECKS=3
    BASE_WAIT_TIME=300
    EXTEND_INTERVAL=120
    HARD_CAP=1200
    MAX_WAIT_TIME=$BASE_WAIT_TIME
    FILE_WAIT_ELAPSED=0
    
    while [ $FILE_WAIT_ELAPSED -lt $MAX_WAIT_TIME ]; do
        CURRENT_MTIME=$(hdc shell "stat -c %Y /data/local/tmp/memory.htrace 2>/dev/null")
        
        if [ -z "$CURRENT_MTIME" ]; then
            echo "  ⚠️  无法获取文件信息，等待..."
            sleep 3
            FILE_WAIT_ELAPSED=$((FILE_WAIT_ELAPSED + 3))
            continue
        fi
        
        if [ "$CURRENT_MTIME" = "$PREV_MTIME" ]; then
            STABLE_CHECK_COUNT=$((STABLE_CHECK_COUNT + 1))
            printf "\r  ⏳ 文件修改时间稳定检查: %d/%d (已等待 %d/%d 秒)" "$STABLE_CHECK_COUNT" "$MAX_STABLE_CHECKS" "$FILE_WAIT_ELAPSED" "$MAX_WAIT_TIME"
            
            if [ $STABLE_CHECK_COUNT -ge $MAX_STABLE_CHECKS ]; then
                printf "\r  ✅ 文件修改时间已稳定，落盘完成                          \n"
                break
            fi
        else
            STABLE_CHECK_COUNT=0
            PREV_MTIME="$CURRENT_MTIME"
            printf "\r  ⏳ 文件仍在写入 (mtime=%s, 已等待 %d/%d 秒)..." "$CURRENT_MTIME" "$FILE_WAIT_ELAPSED" "$MAX_WAIT_TIME"
        fi
        
        sleep 3
        FILE_WAIT_ELAPSED=$((FILE_WAIT_ELAPSED + 3))
        
        # 到期但 mtime 仍在变化：动态延长（不超过硬上限）
        if [ $FILE_WAIT_ELAPSED -ge $MAX_WAIT_TIME ] && [ $MAX_WAIT_TIME -lt $HARD_CAP ]; then
            MAX_WAIT_TIME=$((MAX_WAIT_TIME + EXTEND_INTERVAL))
            if [ $MAX_WAIT_TIME -gt $HARD_CAP ]; then
                MAX_WAIT_TIME=$HARD_CAP
            fi
            printf "\n  ⏳ 文件仍在写入，延长等待至 %d 秒...\n" "$MAX_WAIT_TIME"
        fi
    done
    
    if [ $FILE_WAIT_ELAPSED -ge $MAX_WAIT_TIME ]; then
        echo ""
        echo "  ⚠️  等待超时 (${MAX_WAIT_TIME} 秒)，继续拉取文件..."
    fi
fi

END_TIME=$(date +%s)
ACTUAL_DURATION=$((END_TIME - START_TIME))
echo "抓取完成，实际耗时: ${ACTUAL_DURATION} 秒"

# 等待 hidumper 采集完成
# 步骤6: 拉取文件（hidumper-only 跳过 trace 文件）
HTRACE_FILE=""
HTRACE_SIZE=""
if [[ "$TRACE_TYPE" != "hidumper-only" && "$TRACE_TYPE" != "data" ]]; then
    echo ""
    echo "[5/5] 拉取 trace 文件..."
    HTRACE_FILE="${OUTPUT_DIR}/memory.htrace"
    
    # 获取设备上的文件大小
    DEVICE_FILE_SIZE=$(hdc shell "ls -l /data/local/tmp/memory.htrace 2>/dev/null" | awk '{print $5}')
    echo "设备端文件大小: ${DEVICE_FILE_SIZE:-未知} 字节"
    
    # 拉取文件（带重试验证）
    PULL_RETRY=0
    MAX_PULL_RETRIES=2
    while [ $PULL_RETRY -le $MAX_PULL_RETRIES ]; do
        if [ $PULL_RETRY -gt 0 ]; then
            echo "  🔄 第 ${PULL_RETRY} 次重试拉取..."
            sleep 10
            # 重新获取设备端大小（可能还在变化）
            DEVICE_FILE_SIZE=$(hdc shell "ls -l /data/local/tmp/memory.htrace 2>/dev/null" | awk '{print $5}')
            echo "  设备端文件大小: ${DEVICE_FILE_SIZE:-未知} 字节"
        fi
        
        hdc_recv /data/local/tmp/memory.htrace "${HTRACE_FILE}"
        
        if [ ! -f "$HTRACE_FILE" ]; then
            echo "错误: 未成功拉取 trace 文件"
            rm -f "$TEMP_CONFIG"
            exit 1
        fi
        
        LOCAL_FILE_SIZE=$(ls -l "$HTRACE_FILE" | awk '{print $5}')
        echo "本地文件大小: ${LOCAL_FILE_SIZE} 字节"
        
        if [ -z "$DEVICE_FILE_SIZE" ] || [ "$DEVICE_FILE_SIZE" = "$LOCAL_FILE_SIZE" ]; then
            echo "✅ 文件大小匹配"
            break
        fi
        
        echo "⚠️  文件大小不匹配! 设备: ${DEVICE_FILE_SIZE}, 本地: ${LOCAL_FILE_SIZE}, 差异: $((DEVICE_FILE_SIZE - LOCAL_FILE_SIZE)) 字节"
        
        if [ $PULL_RETRY -lt $MAX_PULL_RETRIES ]; then
            echo "  文件可能仍在落盘，等待 30 秒后重试..."
            sleep 30
        else
            echo "  ⚠️ 已达最大重试次数，文件可能不完整"
        fi
        
        PULL_RETRY=$((PULL_RETRY + 1))
    done
    
    HTRACE_SIZE=$(ls -lh "$HTRACE_FILE" | awk '{print $5}')
    echo "Trace 文件大小: ${HTRACE_SIZE}"
fi

# 拉取内存监控数据（nativehook 和 hidumper-only 都需要）
HIDUMPER_DEVICE_CSV=""
if [[ "$TRACE_TYPE" == "nativehook" && -n "$PID" ]] || [[ "$TRACE_TYPE" == "hidumper-only" ]] || [[ "$TRACE_TYPE" == "data" ]]; then
    echo ""
    echo "[5.1] 拉取内存监控数据..."
    
    # 拉取 hidumper 数据
    if [ -n "$DEVICE_HIDUMPER_SCRIPT" ]; then
        HIDUMPER_RAW="${OUTPUT_DIR}/hidumper_raw.txt"
        HIDUMPER_DEVICE_CSV="${OUTPUT_DIR}/hidumper_capture.csv"
        if hdc_recv /data/local/tmp/hidumper_raw.txt "${HIDUMPER_RAW}" 2>/dev/null && [ -f "$HIDUMPER_RAW" ]; then
            HIDUMPER_RAW_SIZE=$(ls -lh "$HIDUMPER_RAW" | awk '{print $5}')
            echo "  ✓ hidumper 原始数据: ${HIDUMPER_RAW_SIZE}"
            
            # 在主机端解析原始数据
            if win_exec "$PYTHON" "${SCRIPT_DIR}/parse_hidumper_raw.py" "$HIDUMPER_RAW" "$HIDUMPER_DEVICE_CSV"; then
                HIDUMPER_DEVICE_SIZE=$(ls -lh "$HIDUMPER_DEVICE_CSV" | awk '{print $5}')
                HIDUMPER_SAMPLE_COUNT=$(tail -n +2 "$HIDUMPER_DEVICE_CSV" | wc -l | tr -d ' ')
                echo "  ✓ hidumper 解析完成: ${HIDUMPER_DEVICE_SIZE}, ${HIDUMPER_SAMPLE_COUNT} 个样本"
            else
                echo "  ⚠ 警告: hidumper 数据解析失败"
                HIDUMPER_DEVICE_CSV=""
            fi
        else
            echo "  ⚠ 警告: 未能拉取 hidumper 数据"
            HIDUMPER_DEVICE_CSV=""
        fi
    fi
    
    # 拉取 smaps 详细数据
    SMAPS_DETAIL_CSV=""
    if [ -n "$DEVICE_SMAPS_DETAIL_SCRIPT" ]; then
        SMAPS_DETAIL_RAW="${OUTPUT_DIR}/smaps_detail_raw.txt"
        if hdc_recv /data/local/tmp/smaps_detail_raw.txt "${SMAPS_DETAIL_RAW}" 2>/dev/null && [ -f "$SMAPS_DETAIL_RAW" ]; then
            SMAPS_DETAIL_SIZE=$(ls -lh "$SMAPS_DETAIL_RAW" | awk '{print $5}')
            SMAPS_DETAIL_SAMPLES=$(grep -c "===SAMPLE_TS:" "$SMAPS_DETAIL_RAW" 2>/dev/null || echo "0")
            echo "  ✓ smaps 详细数据: ${SMAPS_DETAIL_SIZE}, ${SMAPS_DETAIL_SAMPLES} 个样本"
            
            SMAPS_DETAIL_CSV="${OUTPUT_DIR}/smaps_detail.csv"
            if win_exec "$PYTHON" "${SCRIPT_DIR}/parse_smaps_detail_raw.py" "$SMAPS_DETAIL_RAW" "$SMAPS_DETAIL_CSV"; then
                SMAPS_DETAIL_CSV_SIZE=$(ls -lh "$SMAPS_DETAIL_CSV" | awk '{print $5}')
                echo "  ✓ smaps 详细解析完成: ${SMAPS_DETAIL_CSV_SIZE}"
            else
                echo "  ⚠ 警告: smaps 详细数据解析失败"
                SMAPS_DETAIL_CSV=""
            fi
        else
            echo "  ⚠ 警告: 未能拉取 smaps 详细数据"
            SMAPS_DETAIL_RAW=""
        fi
    fi
    
    # 拉取 gpumem 数据
    GPUMEM_CSV=""
    GPUMEM_CHANNELS_CSV=""
    if [ -n "$DEVICE_GPUMEM_SCRIPT" ]; then
        GPUMEM_RAW="${OUTPUT_DIR}/gpumem_raw.txt"
        if hdc_recv /data/local/tmp/gpumem_raw.txt "${GPUMEM_RAW}" 2>/dev/null && [ -f "$GPUMEM_RAW" ]; then
            GPUMEM_RAW_SIZE=$(ls -lh "$GPUMEM_RAW" | awk '{print $5}')
            GPUMEM_SAMPLES=$(grep -c "===SAMPLE_TS:" "$GPUMEM_RAW" 2>/dev/null || echo "0")
            echo "  ✓ gpumem 原始数据: ${GPUMEM_RAW_SIZE}, ${GPUMEM_SAMPLES} 个样本"
            
            GPUMEM_CSV="${OUTPUT_DIR}/gpumem_capture.csv"
            GPUMEM_CHANNELS_CSV="${OUTPUT_DIR}/gpumem_channels.csv"
            if win_exec "$PYTHON" "${SCRIPT_DIR}/parse_gpumem_raw.py" "$GPUMEM_RAW" "$GPUMEM_CSV" "$GPUMEM_CHANNELS_CSV"; then
                GPUMEM_CSV_SIZE=$(ls -lh "$GPUMEM_CSV" | awk '{print $5}')
                echo "  ✓ gpumem 解析完成: ${GPUMEM_CSV_SIZE}"
            else
                echo "  ⚠ 警告: gpumem 数据解析失败"
                GPUMEM_CSV=""
                GPUMEM_CHANNELS_CSV=""
            fi
        else
            echo "  ⚠ 警告: 未能拉取 gpumem 数据"
            GPUMEM_CSV=""
            GPUMEM_CHANNELS_CSV=""
        fi
    fi
    
    # 拉取 dmabuf 数据
    DMABUF_RAW=""
    if [ -n "$DEVICE_DMABUF_SCRIPT" ]; then
        DMABUF_RAW="${OUTPUT_DIR}/dmabuf_raw.txt"
        if hdc_recv /data/local/tmp/dmabuf_raw.txt "${DMABUF_RAW}" 2>/dev/null && [ -f "$DMABUF_RAW" ]; then
            DMABUF_RAW_SIZE=$(ls -lh "$DMABUF_RAW" | awk '{print $5}')
            DMABUF_SAMPLES=$(grep -c "===SAMPLE_TS:" "$DMABUF_RAW" 2>/dev/null || echo "0")
            echo "  ✓ dmabuf 原始数据: ${DMABUF_RAW_SIZE}, ${DMABUF_SAMPLES} 个样本"
            
            if win_exec "$PYTHON" "${SCRIPT_DIR}/parse_dmabuf.py" -i "$DMABUF_RAW" -o "${OUTPUT_DIR}"; then
                echo "  ✓ dmabuf 解析完成"
            else
                echo "  ⚠ 警告: dmabuf 数据解析失败"
            fi
            
            if win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_dmabuf.py" -i "$DMABUF_RAW" -o "${OUTPUT_DIR}/dmabuf_analysis.md"; then
                echo "  ✓ dmabuf 分析报告: dmabuf_analysis.md"
            else
                echo "  ⚠ 警告: dmabuf 分析报告生成失败"
            fi
        else
            # Fallback: 采集脚本可能未运行，尝试直接抓取单次快照
            echo "  ⚠ dmabuf 采集脚本未运行，尝试直接抓取单次快照..."
            if hdc shell "cat /proc/process_dmabuf_info" > "$DMABUF_RAW" 2>/dev/null && [ -f "$DMABUF_RAW" ] && [ -s "$DMABUF_RAW" ]; then
                DMABUF_RAW_SIZE=$(ls -lh "$DMABUF_RAW" | awk '{print $5}')
                echo "  ✓ dmabuf 单次快照: ${DMABUF_RAW_SIZE}"
                
                if win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_dmabuf.py" -i "$DMABUF_RAW" -o "${OUTPUT_DIR}/dmabuf_analysis.md"; then
                    echo "  ✓ dmabuf 分析报告: dmabuf_analysis.md"
                else
                    echo "  ⚠ 警告: dmabuf 分析报告生成失败"
                fi
            else
                echo "  ⚠ 警告: 未能抓取 dmabuf 数据"
                DMABUF_RAW=""
            fi
        fi
    fi
fi
cat > "${OUTPUT_DIR}/metadata.json" << EOF
{
    "package_name": "${PACKAGE_NAME}",
    "trace_type": "${TRACE_TYPE}",
    "duration": ${DURATION},
    "actual_duration": ${ACTUAL_DURATION},
    "config": "${CONFIG_NAME}",
    "capture_time": "$(date +%Y-%m-%dT%H:%M:%S%z)",
    "htrace_file": "memory.htrace",
    "htrace_size": "${HTRACE_SIZE}",
    "pid": "${PID}",
    "hidumper_capture_csv": "$(basename "${HIDUMPER_DEVICE_CSV:-}")",
    "smaps_detail_raw": "$(basename "${SMAPS_DETAIL_RAW:-}")",
    "smaps_detail_csv": "$(basename "${SMAPS_DETAIL_CSV:-}")",
    "gpumem_raw": "$(basename "${GPUMEM_RAW:-}")",
    "gpumem_capture_csv": "$(basename "${GPUMEM_CSV:-}")",
    "gpumem_channels_csv": "$(basename "${GPUMEM_CHANNELS_CSV:-}")",
    "dmabuf_raw": "$(basename "${DMABUF_RAW:-}")"
}
EOF

# 清理临时文件
rm -f "$TEMP_CONFIG"

# 根据类型决定后续处理
if [[ "$TRACE_TYPE" == "ftrace" ]]; then
    # ftrace 类型：仅归档，不做内存分析
    echo ""
    echo "============================================"
    echo "  Ftrace 抓取完成！"
    echo "============================================"
    echo ""
    echo "输出目录: ${OUTPUT_DIR}"
    echo ""
    echo "文件列表:"
    echo "  - Trace:    ${HTRACE_FILE} (${HTRACE_SIZE})"
    echo "  - 元数据:   ${OUTPUT_DIR}/metadata.json"
    echo ""
    echo "注意: Ftrace 类型不支持内存分析，仅做数据归档"
    echo "如需分析内存，请使用 --type nativehook"
    echo "============================================"
elif [[ "$TRACE_TYPE" == "hidumper-only" ]]; then
    # hidumper-only 类型：深度分析 hidumper+smaps 数据
    echo ""
    echo "[5/5] 分析 hidumper+smaps 数据..."
    REPORT_FILE="${OUTPUT_DIR}/hidumper_analysis.md"
    
    if [ -f "${SCRIPT_DIR}/analyze_hidumper_only.py" ]; then
        if [ -n "$HIDUMPER_DEVICE_CSV" ]; then
            win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_hidumper_only.py" "$HIDUMPER_DEVICE_CSV" -o "$REPORT_FILE"
        else
            echo "警告: 缺少 hidumper 数据，跳过分析"
        fi
    else
        echo "警告: 分析脚本不存在，跳过自动分析"
        echo "可手动执行: $PYTHON scripts/analyze_hidumper_only.py ${HIDUMPER_DEVICE_CSV}"
    fi
    
    # 输出结果
    echo ""
    echo "============================================"
    echo "  hidumper-only 采集完成！"
    echo "============================================"
    echo ""
    echo "输出目录: ${OUTPUT_DIR}"
    echo ""
    echo "文件列表:"
    if [ -n "$HIDUMPER_DEVICE_CSV" ] && [ -f "$HIDUMPER_DEVICE_CSV" ]; then
        echo "  - hidumper: ${HIDUMPER_DEVICE_CSV} (${HIDUMPER_DEVICE_SIZE})"
    fi
    if [ -f "$REPORT_FILE" ]; then
        REPORT_SIZE=$(ls -lh "$REPORT_FILE" | awk '{print $5}')
        echo "  - 分析报告: ${REPORT_FILE} (${REPORT_SIZE})"
    fi
    echo ""
    echo "注意: hidumper-only 模式不采集 trace，仅提供内存快照分析"
    echo "如需精确峰值分析，请使用 --type nativehook"
    echo "============================================"
elif [[ "$TRACE_TYPE" == "data" ]]; then
    # data 类型：轻量分析（仅峰值+画图）
    echo ""
    echo "[5/5] 轻量分析数据..."
    
    if [ -f "${SCRIPT_DIR}/analyze_data_mode.py" ]; then
        if [ -n "$HIDUMPER_DEVICE_CSV" ]; then
            win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_data_mode.py" "$HIDUMPER_DEVICE_CSV" -o "$OUTPUT_DIR"
        else
            echo "警告: 缺少 hidumper 数据，跳过分析"
        fi
    else
        echo "警告: 分析脚本不存在，跳过自动分析"
        echo "可手动执行: $PYTHON scripts/analyze_data_mode.py ${HIDUMPER_DEVICE_CSV} -o ${OUTPUT_DIR}"
    fi
    
    # 输出结果
    echo ""
    echo "============================================"
    echo "  data 模式采集完成！"
    echo "============================================"
    echo ""
    echo "输出目录: ${OUTPUT_DIR}"
    echo ""
    echo "文件列表:"
    if [ -n "$HIDUMPER_DEVICE_CSV" ] && [ -f "$HIDUMPER_DEVICE_CSV" ]; then
        echo "  - hidumper: ${HIDUMPER_DEVICE_CSV}"
    fi
    if [ -f "${OUTPUT_DIR}/memory_time_series.png" ]; then
        echo "  - 图表:     ${OUTPUT_DIR}/memory_time_series.png"
    fi
    echo ""
    echo "注意: data 模式仅提供轻量分析（峰值检测+趋势图）"
    echo "如需深度分析，请使用 --type hidumper-only 或 --type nativehook"
    echo "============================================"
else
    # nativehook 类型：解析和分析
    echo ""
    echo "[5/6] 解析 trace 文件..."
    echo "  解析中（trace 文件较大，请耐心等待 30-60 秒）..."
    DB_FILE="${OUTPUT_DIR}/memory.db"
    TS_OUTPUT="${OUTPUT_DIR}/.ts_output.txt"
    if [[ "$(uname -s)" == MINGW* ]] || [[ "$(uname -s)" == MSYS* ]]; then
        "$(fspath "$TRACE_STREAMER")" "$(fspath "$HTRACE_FILE")" -e "$(fspath "$DB_FILE")" -tn 16 > "$TS_OUTPUT" 2>&1 || true
    else
        "$TRACE_STREAMER" "$HTRACE_FILE" -e "$DB_FILE" -tn 16 > "$TS_OUTPUT" 2>&1 || true
    fi
    tail -5 "$TS_OUTPUT" 2>/dev/null
    rm -f "$TS_OUTPUT" 2>/dev/null

    if [ ! -f "$DB_FILE" ]; then
        echo "错误: 数据库转换失败"
        exit 1
    fi

    DB_SIZE=$(ls -lh "$DB_FILE" | awk '{print $5}')
    echo "数据库文件大小: ${DB_SIZE}"

    if [[ "$ENABLE_SCREEN" == "true" && -d "${OUTPUT_DIR}/screen_capture" ]]; then
        ALIGN_SCRIPT="${SCRIPT_DIR}/align_screen_timestamps.py"
        if [ -f "$ALIGN_SCRIPT" ]; then
            echo "  对齐截屏时间戳..."
            win_exec "$PYTHON" "$ALIGN_SCRIPT" --db "$DB_FILE" --screen-dir "${OUTPUT_DIR}/screen_capture"
        fi
    fi

    # 分析内存
    echo ""
    echo "[6/7] 分析内存数据..."
    REPORT_FILE="${OUTPUT_DIR}/analysis_report.md"

    # 根据 statistics_interval 选择分析脚本
    STATS_INTERVAL=$(grep "statistics_interval:" "$CONFIG_FILE" 2>/dev/null | awk '{print $2}' | tr -d '\r')
    
    if [ "$STATS_INTERVAL" = "0" ]; then
        # 事件模式：使用 analyze_peak_memory.py
        echo "  检测到事件模式 (statistics_interval=0)，使用 analyze_peak_memory.py"
        
        # 并行执行分析脚本
        PEAK_PID=""
        ATTR_PID=""
        
        if [ -f "${SCRIPT_DIR}/analyze_peak_memory.py" ]; then
            win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_peak_memory.py" \
                --db "$DB_FILE" \
                --hidumper "${OUTPUT_DIR}/hidumper_capture.csv" \
                --hidumper-detail "${OUTPUT_DIR}/hidumper_capture.csv" \
                --gpumem "${GPUMEM_CSV:-}" \
                --gpumem-channels "${GPUMEM_CHANNELS_CSV:-}" \
                --output "$REPORT_FILE" &
            PEAK_PID=$!
            echo "  启动峰值内存分析 (PID: $PEAK_PID)"
        else
            echo "警告: 分析脚本不存在，跳过自动分析"
            echo "可手动执行: $PYTHON scripts/analyze_peak_memory.py --db ${DB_FILE} --hidumper ${OUTPUT_DIR}/hidumper_capture.csv --hidumper-detail ${OUTPUT_DIR}/hidumper_capture.csv --gpumem ${GPUMEM_CSV:-} --gpumem-channels ${GPUMEM_CHANNELS_CSV:-} --output ${REPORT_FILE}"
        fi
        
        # 归因分析（可选，仅事件模式）
        if [ "$ENABLE_ATTRIBUTION" = "true" ]; then
            ATTRIBUTION_REPORT="${OUTPUT_DIR}/attribution_report.md"
            if [ -f "${SCRIPT_DIR}/analyze_attribution.py" ]; then
                win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_attribution.py" \
                    --db "$DB_FILE" \
                    --hidumper "${OUTPUT_DIR}/hidumper_capture.csv" \
                    --smaps-detail "${OUTPUT_DIR}/smaps_detail.csv" \
                    --output "$ATTRIBUTION_REPORT" &
                ATTR_PID=$!
                echo "  启动归因分析 (PID: $ATTR_PID)"
            else
                echo "警告: 归因分析脚本不存在，跳过"
                echo "可手动执行: $PYTHON scripts/analyze_attribution.py --db ${DB_FILE} --hidumper ${OUTPUT_DIR}/hidumper_capture.csv --smaps-detail ${OUTPUT_DIR}/smaps_detail.csv --output ${ATTRIBUTION_REPORT}"
            fi
        fi
        
        # 等待所有后台分析完成
        if [ -n "$PEAK_PID" ]; then
            if wait $PEAK_PID 2>/dev/null; then
                echo "  峰值内存分析完成"
            else
                echo "  ⚠ 峰值内存分析失败，请检查错误信息"
                echo "  可手动执行: $PYTHON scripts/analyze_peak_memory.py --db ${DB_FILE} --hidumper ${OUTPUT_DIR}/hidumper_capture.csv --output ${REPORT_FILE}"
            fi
        fi
        if [ -n "$ATTR_PID" ]; then
            if wait $ATTR_PID 2>/dev/null; then
                echo "  归因分析完成"
            else
                echo "  ⚠ 归因分析失败，请检查错误信息"
            fi
        fi
    else
        # 统计模式：使用 analyze_memory_enhanced.py
        echo "  检测到统计模式 (statistics_interval=${STATS_INTERVAL:-默认})，使用 analyze_memory_enhanced.py"
        if [ -f "${SCRIPT_DIR}/analyze_memory_enhanced.py" ]; then
            win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_memory_enhanced.py" "$DB_FILE" --output "$REPORT_FILE"
        else
            echo "警告: 分析脚本不存在，跳过自动分析"
            echo "可手动执行: $PYTHON scripts/analyze_memory_enhanced.py ${DB_FILE}"
        fi
    fi

    # hidumper 深度分析
    echo ""
    echo "[7/7] 分析 hidumper 数据..."
    HIDUMPER_REPORT_FILE="${OUTPUT_DIR}/hidumper_analysis.md"
    
    if [ -f "${SCRIPT_DIR}/analyze_hidumper_only.py" ]; then
        if [ -n "$HIDUMPER_DEVICE_CSV" ]; then
            win_exec "$PYTHON" "${SCRIPT_DIR}/analyze_hidumper_only.py" "$HIDUMPER_DEVICE_CSV" -o "$HIDUMPER_REPORT_FILE"
        else
            echo "警告: 缺少 hidumper 数据，跳过 hidumper 深度分析"
        fi
    else
        echo "警告: 分析脚本不存在，跳过 hidumper 深度分析"
        echo "可手动执行: $PYTHON scripts/analyze_hidumper_only.py ${HIDUMPER_DEVICE_CSV}"
    fi

    # 输出结果
    echo ""
    echo "============================================"
    echo "  分析完成！"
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
    if [ -f "$HIDUMPER_REPORT_FILE" ]; then
        HIDUMPER_REPORT_SIZE=$(ls -lh "$HIDUMPER_REPORT_FILE" | awk '{print $5}')
        echo "  - hidumper 分析报告: ${HIDUMPER_REPORT_FILE} (${HIDUMPER_REPORT_SIZE})"
    fi
    if [ "$ENABLE_ATTRIBUTION" = "true" ] && [ -f "${OUTPUT_DIR}/attribution_report.md" ]; then
        ATTR_REPORT_SIZE=$(ls -lh "${OUTPUT_DIR}/attribution_report.md" | awk '{print $5}')
        echo "  - 归因分析报告: ${OUTPUT_DIR}/attribution_report.md (${ATTR_REPORT_SIZE})"
    fi
    if [ -n "$HIDUMPER_DEVICE_CSV" ] && [ -f "$HIDUMPER_DEVICE_CSV" ]; then
        echo "  - hidumper: ${HIDUMPER_DEVICE_CSV} (${HIDUMPER_DEVICE_SIZE})"
    fi
    if [[ "$ENABLE_SCREEN" == "true" && -f "${OUTPUT_DIR}/screen_capture/timestamps.csv" ]]; then
        FRAME_COUNT=$(wc -l < "${OUTPUT_DIR}/screen_capture/timestamps.csv" | tr -d ' ')
        FRAME_COUNT=$((FRAME_COUNT - 1))
        echo "  - 截屏帧:   ${OUTPUT_DIR}/screen_capture/ (${FRAME_COUNT} 帧)"
    fi
    echo ""
    echo "进一步分析命令:"
    echo "  sqlite3 ${DB_FILE} \"SELECT * FROM native_hook_statistic LIMIT 10;\""
    echo "  $PYTHON scripts/analyze_memory_enhanced.py ${DB_FILE} --so libxxx.so"
    if [ -n "$HIDUMPER_DEVICE_CSV" ]; then
        echo "  $PYTHON scripts/analyze_hidumper.py ${HIDUMPER_DEVICE_CSV} ${DB_FILE}"
    fi
    echo "============================================"
fi