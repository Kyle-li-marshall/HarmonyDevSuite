# AutoTest Dashboard

AutoTest Dashboard 是 [AutoTest](../README.md) 项目的可视化管理界面，提供任务管理、批量测试、用例管理、数据分析和 AI 调试等功能。

## 架构说明

采用前后端分离架构：

| 层级 | 技术栈 | 说明 |
|------|--------|------|
| 前端 | Vue 3 + TypeScript + Vite + Tailwind CSS | SPA 应用，通过 Vite 代理转发 API 请求 |
| 后端 | Python FastAPI + Uvicorn | RESTful API + WebSocket，提供任务调度、数据分析等服务 |
| 通信 | HTTP REST + WebSocket + SSE | 前端通过 `/api` 代理访问后端，WebSocket 用于实时推送，SSE 用于流式响应 |

```
浏览器 → Vite Dev Server (前端) → FastAPI (后端) → AutoTest 核心模块
         :20001                     :20002
```

## 快速启动

### 前置条件

- Python 3.10+
- Node.js 18+
- 已安装 AutoTest 项目依赖

### 一键启动（推荐）

```bash
cd dashboard
python scripts/restart_services.py
```

启动后访问 `http://localhost:20001`。

### 手动启动

**后端**：

```bash
cd dashboard/backend
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 20002
```

**前端**：

```bash
cd dashboard/frontend
npm install
npm run dev
```

### 仅重启后端

修改后端代码后，无需重启前端（Vite HMR 自动热更新）：

```bash
python scripts/restart_services.py --backend-only
```

### 停止服务

```bash
python scripts/stop_services.py
```

## 目录结构

```
dashboard/
├── backend/                    # 后端（Python FastAPI）
│   ├── main.py                 # 应用入口，注册路由和中间件
│   ├── constants.py            # 常量定义（路径、配置等）
│   ├── logger.py               # 日志配置
│   ├── middleware.py            # 请求日志中间件
│   ├── debug_session.py        # 调试会话管理
│   ├── models/                 # 数据模型（Pydantic）
│   ├── routes/                 # 路由模块
│   │   ├── tasks.py            # 任务管理路由
│   │   ├── batch.py            # 批量计划路由
│   │   ├── resources.py        # 资源管理路由
│   │   ├── cases.py            # 用例管理路由
│   │   ├── debug.py            # 调试路由
│   │   ├── analytics.py        # 数据分析路由
│   │   └── other_routes.py     # 配置、设备、WebSocket 等路由
│   ├── services/               # 业务逻辑层
│   ├── utils/                  # 工具函数
│   ├── scripts/                # 辅助脚本
│   ├── tests/                  # 后端测试
│   └── requirements.txt        # Python 依赖
├── frontend/                   # 前端（Vue 3 + TypeScript）
│   ├── src/
│   │   ├── api/                # API 调用封装
│   │   ├── components/         # 通用组件
│   │   ├── composables/        # 组合式函数
│   │   ├── router/             # 路由配置
│   │   ├── types/              # TypeScript 类型定义
│   │   ├── ui/                 # UI 组件库
│   │   ├── views/              # 页面视图
│   │   ├── App.vue             # 根组件
│   │   └── main.ts             # 入口文件
│   ├── package.json            # npm 依赖
│   └── vite.config.ts          # Vite 配置
├── config/
│   └── ports.yaml              # 端口配置
├── resources/                  # 资源文件（计划、用例等）
├── logs/                       # 运行日志
└── scripts/
    ├── restart_services.py     # 重启脚本
    ├── stop_services.py        # 停止脚本
    └── SERVICES_SCRIPTS.md     # 运维脚本文档
```

## 配置说明

### 端口配置

编辑 `config/ports.yaml`：

```yaml
frontend:
  port: 20001                           # 前端开发服务器端口
  proxy_target: "http://127.0.0.1:20002" # 后端 API 代理目标

backend:
  port: 20002                           # 后端服务端口
  host: "127.0.0.1"                     # 后端监听地址
```

修改后需运行 `python scripts/restart_services.py` 使配置生效。

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `CORS_ALLOWED_ORIGINS` | CORS 允许的来源，逗号分隔 | `*`（开发模式允许所有来源） |

生产环境建议设置：

```bash
export CORS_ALLOWED_ORIGINS="http://localhost:20001,https://your-domain.com"
```

## 开发指南

### 添加新 API

1. 在 `backend/routes/` 下创建或修改路由文件
2. 在 `backend/services/` 下实现对应的业务逻辑
3. 在 `backend/models/` 下定义请求/响应模型（Pydantic）
4. 在 `backend/main.py` 中注册路由（如为新建文件）
5. 在 `frontend/src/api/index.ts` 中添加前端 API 调用
6. 在 `frontend/src/types/` 中添加 TypeScript 类型定义

### 添加新页面

1. 在 `frontend/src/views/` 下创建页面组件
2. 在 `frontend/src/router/` 中注册路由
3. 按需创建 `frontend/src/composables/` 中的组合式函数

### 前端脚本

```bash
npm run dev             # 启动开发服务器
npm run build           # 构建生产版本（先执行类型检查）
npm run preview         # 预览生产构建
npm run test            # 运行测试
npm run test:watch      # 监听模式运行测试
npm run test:coverage   # 运行测试并生成覆盖率报告
```

### 后端注意事项

- 后端启动**不使用** `--reload` 参数（按 AGENTS.md 规范）
- 修改后端代码后通过 `python scripts/restart_services.py --backend-only` 重启
- 日志文件位于 `logs/` 目录

## 运维脚本

详见 [SERVICES_SCRIPTS.md](scripts/SERVICES_SCRIPTS.md)。

| 脚本 | 功能 |
|------|------|
| `scripts/restart_services.py` | 清理端口占用并重启前后端服务 |
| `scripts/restart_services.py --backend-only` | 仅重启后端服务 |
| `scripts/stop_services.py` | 停止所有服务并清理端口占用 |

## API 文档

详见 [docs/API.md](docs/API.md)。

## 故障排查

### 前端启动失败

检查 Node.js 和 npm 是否可用：

```bash
node --version
npm --version
```

### 后端启动失败

检查 Python 环境和依赖：

```bash
python --version
pip list | findstr uvicorn
```

### 端口被占用

```bash
# Windows
powershell -Command "Get-NetTCPConnection -LocalPort 20001,20002 -State Listen"

# Linux/Mac
lsof -i :20001,20002
```

或使用 `scripts/stop_services.py` 自动清理。
