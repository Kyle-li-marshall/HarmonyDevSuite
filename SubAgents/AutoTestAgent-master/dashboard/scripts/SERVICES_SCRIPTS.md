# Dashboard 服务管理脚本

用于启动、停止和重启前后端服务的自动化脚本。

## 文件说明

| 脚本 | 功能 | 用途 |
|------|------|------|
| `restart_services.py` | 重启服务 | 清理端口占用并重新启动前后端 |
| `stop_services.py` | 停止服务 | 停止前后端服务并清理端口占用 |

## 使用方法

### 重启服务

```bash
cd dashboard
python scripts/restart_services.py
```

输出示例：
```
============================================================
Dashboard 服务重启脚本
============================================================
[配置] 前端端口: 20001
[配置] 后端端口: 20002, 主机: 0.0.0.0

步骤 1: 清理端口占用
------------------------------------------------------------
[清理] 检查端口 20001 占用情况...
[清理] 端口 20001 未被占用
[清理] 检查端口 20002 占用情况...
[清理] 杀死进程 PID=12345（占用端口 20002）
[清理] 端口 20002 已清理完成

步骤 2: 启动后端服务
------------------------------------------------------------
[后端] 启动服务 - 端口: 20002, 主机: 0.0.0.0
[后端] 服务已启动（后台运行）

步骤 3: 启动前端服务
------------------------------------------------------------
[前端] 启动服务 - 端口: 20001
[前端] 服务已启动（后台运行）

步骤 4: 验证服务状态
------------------------------------------------------------
[检查] ✓ 后端 已成功启动
[检查] ✓ 前端 已成功启动

============================================================
重启完成
============================================================
[成功] 所有服务已正常启动
[访问] 前端地址: http://localhost:20001
[访问] 后端地址: http://localhost:20002
```

### 停止服务

```bash
cd dashboard
python scripts/stop_services.py
```

输出示例：
```
============================================================
Dashboard 服务停止脚本
============================================================
[配置] 前端端口: 20001
[配置] 后端端口: 20002

停止服务...
------------------------------------------------------------
[停止] 杀死进程 PID=12345（端口 20001）
[停止] 端口 20001 已停止
[停止] 杀死进程 PID=67890（端口 20002）
[停止] 端口 20002 已停止

============================================================
所有服务已停止
============================================================
```

## 端口配置

端口配置文件：`dashboard/config/ports.yaml`

```yaml
frontend:
  port: 20001
  proxy_target: "http://127.0.0.1:20002"

backend:
  port: 20002
  host: "0.0.0.0"
```

修改配置文件后，重新运行 `python scripts/restart_services.py` 即可使用新端口。

## 特性

### ✅ 自动清理端口占用

脚本会自动检测并清理占用端口的进程：
- Windows: 使用 `Get-NetTCPConnection` 和 `Stop-Process`
- Linux/Mac: 使用 `lsof` 和 `kill`

### ✅ 后台运行

服务启动后会在后台运行，脚本退出不会停止服务：
- Windows: 使用 `Start-Process -WindowStyle Minimized`
- Linux/Mac: 使用 `preexec_fn=os.setpgrp`

### ✅ 服务验证

启动后会验证服务是否正常运行：
- 检查端口监听状态
- 显示访问地址

### ✅ 跨平台支持

- Windows 10/11
- Linux (Ubuntu, CentOS 等)
- macOS

## 注意事项

1. **Python 环境**：需要 Python 3.8+ 和 PyYAML 包
   ```bash
   pip install pyyaml
   ```

2. **后端不使用 reload**：按照 AGENTS.md 规范，后端启动不使用 `--reload` 参数

3. **服务持久化**：服务在后台运行，重启系统后需要重新运行脚本

4. **日志位置**：
   - Windows: 无日志文件（服务窗口最小化）
   - Linux/Mac: `backend/backend.log`, `frontend/frontend.log`

## 快捷命令

在 `dashboard` 目录下：

```bash
# 重启服务
python scripts/restart_services.py

# 停止服务
python scripts/stop_services.py

# 检查服务状态（Windows）
powershell -Command "Get-NetTCPConnection -LocalPort 20001,20002 -State Listen"

# 检查服务状态（Linux/Mac）
lsof -i :20001,20002
```

## 故障排查

### 前端启动失败

检查 npm 是否可用：
```bash
npm --version
```

如果 npm 未安装，请先安装 Node.js。

### 后端启动失败

检查 Python 环境：
```bash
python --version
pip list | grep uvicorn
```

如果 uvicorn 未安装：
```bash
pip install uvicorn
```

### 端口仍被占用

手动清理端口（Windows）：
```powershell
# 查找占用进程
Get-NetTCPConnection -LocalPort 20002 | Select-Object OwningProcess

# 杀死进程
Stop-Process -Id <PID> -Force
```

手动清理端口（Linux/Mac）：
```bash
# 查找占用进程
lsof -ti :20002

# 杀死进程
kill -9 <PID>
```

---

*最后更新: 2026-05-29*
