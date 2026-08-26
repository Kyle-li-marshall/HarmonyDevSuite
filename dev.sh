#!/usr/bin/env bash
# HarmonyAINativeSUITE 一键启动脚本
# 用法:
#   ./dev.sh           — 同时启动前后端
#   ./dev.sh --backend — 仅启动后端
#   ./dev.sh --build   — 构建前端生产包并启动后端（生产模式）
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$REPO_DIR/Platform/backend"
FRONTEND_DIR="$REPO_DIR/Platform/frontend"

# --- 跨平台 venv 路径 ---
case "$OSTYPE" in
  msys|win32|cygwin)
    VENV_PYTHON="$REPO_DIR/.venv/Scripts/python.exe"
    IS_WINDOWS=true
    ;;
  *)
    VENV_PYTHON="$REPO_DIR/.venv/bin/python"
    IS_WINDOWS=false
    ;;
esac

# --- 颜色输出 ---
RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m'

info()  { echo -e "${CYAN}[INFO]${NC}  $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
fail()  { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# --- 检查依赖 ---
check_prerequisites() {
  command -v uv >/dev/null 2>&1 || fail "uv 未安装，请先安装: curl -LsSf https://astral.sh/uv/install.sh | sh"
  command -v npm >/dev/null 2>&1 || fail "npm 未安装，请先安装 Node.js"
  command -v git >/dev/null 2>&1 || fail "git 未安装"
}

# --- 确保依赖已安装 ---
ensure_deps() {
  # 后端虚拟环境
  if [ ! -f "$VENV_PYTHON" ]; then
    info "首次运行: 创建虚拟环境并安装后端依赖..."
    cd "$REPO_DIR"
    uv sync --all-groups
    ok "后端依赖安装完成"
  fi

  # 根 node_modules (Skill npm 包)。安装状态包含 package.json 与
  # package-lock.json 指纹，代码更新后会自动重新同步 .skills/。
  if ! (cd "$REPO_DIR" && node scripts/install_skills.js --check >/dev/null 2>&1); then
    info "安装或更新 Skill npm 包..."
    cd "$REPO_DIR"
    npm install
    node scripts/install_skills.js
    ok "Skill 安装完成 → .skills/"
  fi

  # 前端 node_modules
  if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
    info "首次运行: 安装前端依赖..."
    npm --prefix "$FRONTEND_DIR" ci
    ok "前端依赖安装完成"
  fi
}

# --- 读取端口配置 ---
BACKEND_PORT=21002
FRONTEND_PORT=21001
PORTS_FILE="$BACKEND_DIR/config/ports.yaml"
if [ -f "$PORTS_FILE" ] && [ -f "$VENV_PYTHON" ]; then
  BACKEND_PORT=$("$VENV_PYTHON" -c "import yaml; print(yaml.safe_load(open('$PORTS_FILE'))['backend']['port'])" 2>/dev/null || echo 21002)
  FRONTEND_PORT=$("$VENV_PYTHON" -c "import yaml; print(yaml.safe_load(open('$PORTS_FILE'))['frontend']['port'])" 2>/dev/null || echo 21001)
fi

# --- 解析参数 ---
BACKEND_ONLY=false
PROD_MODE=false
for arg in "$@"; do
  case "$arg" in
    --backend) BACKEND_ONLY=true ;;
    --build)   PROD_MODE=true ;;
    *) warn "未知参数: $arg" ;;
  esac
done

# --- 主流程 ---
check_prerequisites
ensure_deps

# 重新读取端口配置（确保 venv 已创建后可用）
if [ -f "$PORTS_FILE" ]; then
  BACKEND_PORT=$("$VENV_PYTHON" -c "import yaml; print(yaml.safe_load(open('$PORTS_FILE'))['backend']['port'])" 2>/dev/null || echo "$BACKEND_PORT")
  FRONTEND_PORT=$("$VENV_PYTHON" -c "import yaml; print(yaml.safe_load(open('$PORTS_FILE'))['frontend']['port'])" 2>/dev/null || echo "$FRONTEND_PORT")
fi

# 清理端口上可能残留的旧进程
kill_port() {
  local port=$1
  local pids
  if command -v lsof >/dev/null 2>&1; then
    pids=$(lsof -ti "tcp:${port}" 2>/dev/null || true)
  else
    # Windows: 使用 netstat 查找监听端口的 PID
    pids=$(netstat -ano 2>/dev/null | grep -E ":${port}\s" | grep -iE "listen" | awk '{print $NF}' | sort -u || true)
  fi
  if [ -z "$pids" ]; then return; fi
  warn "端口 ${port} 被占用，正在清理旧进程..."
  for pid in $pids; do
    kill "$pid" 2>/dev/null || true
  done
  sleep 1
  for pid in $pids; do
    kill -9 "$pid" 2>/dev/null || true
  done
}

kill_port "$BACKEND_PORT"
if [ "$BACKEND_ONLY" = false ] && [ "$PROD_MODE" = false ]; then
  kill_port "$FRONTEND_PORT"
fi

if [ "$PROD_MODE" = true ]; then
  info "构建前端生产包..."
  npm --prefix "$FRONTEND_DIR" run build
  ok "前端构建完成 → $FRONTEND_DIR/dist"
  info "以生产模式启动后端（同时提供静态文件服务）..."
  cd "$BACKEND_DIR"
  exec "$VENV_PYTHON" -m uvicorn main:app --host 127.0.0.1 --port "$BACKEND_PORT"
fi

# --- 开发模式：启动前后端 ---
PIDS=()

cleanup() {
  echo ""
  info "正在停止所有服务..."
  for pid in "${PIDS[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
  sleep 1
  for pid in "${PIDS[@]:-}"; do
    kill -9 "$pid" 2>/dev/null || true
  done
  ok "所有服务已停止"
}
trap cleanup EXIT INT TERM TSTP

# 启动后端
info "启动后端 → http://127.0.0.1:${BACKEND_PORT}"
cd "$BACKEND_DIR"
"$VENV_PYTHON" -m uvicorn main:app --host 127.0.0.1 --port "$BACKEND_PORT" &
BACKEND_PID=$!
PIDS+=("$BACKEND_PID")
ok "后端已启动 (PID: $BACKEND_PID)"

if [ "$BACKEND_ONLY" = false ]; then
  # 等待后端就绪
  info "等待后端就绪..."
  for i in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:${BACKEND_PORT}/api/health" >/dev/null 2>&1; then
      ok "后端已就绪"
      break
    fi
    sleep 1
    if [ "$i" -eq 30 ]; then
      warn "后端 30s 内未就绪，继续启动前端..."
    fi
  done

  # 启动前端
  info "启动前端 → http://127.0.0.1:${FRONTEND_PORT}"
  npm --prefix "$FRONTEND_DIR" run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" &
  FRONTEND_PID=$!
  PIDS+=("$FRONTEND_PID")
  ok "前端已启动 (PID: $FRONTEND_PID)"
fi

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  HarmonyAINativeSUITE 已启动${NC}"
echo -e "${GREEN}========================================${NC}"
if [ "$BACKEND_ONLY" = false ]; then
  echo -e "  前端:  ${CYAN}http://127.0.0.1:${FRONTEND_PORT}${NC}"
fi
echo -e "  后端:  ${CYAN}http://127.0.0.1:${BACKEND_PORT}${NC}"
echo -e "  健康:  ${CYAN}http://127.0.0.1:${BACKEND_PORT}/api/health${NC}"
echo ""
echo -e "${YELLOW}  按 Ctrl+C 停止所有服务${NC}"
echo ""

# 等待进程退出（macOS bash 3.2 不支持 wait -n）
while true; do
  alive=false
  for pid in "${PIDS[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
      alive=true
      break
    fi
  done
  if [ "$alive" = false ]; then
    break
  fi
  sleep 1
done
warn "检测到服务退出，正在清理..."
cleanup
