# AutoTest Web UI API 文档

> 基础路径：`/api`  
> 后端默认端口：`20002`  
> 前端开发服务器通过 Vite 代理转发 `/api` 请求到后端

---

## 目录

- [健康检查](#健康检查)
- [任务管理](#任务管理)
- [批量计划](#批量计划)
- [任务用例](#任务用例)
- [资源管理](#资源管理)
- [用例管理](#用例管理)
- [调试](#调试)
- [批量用例调试](#批量用例调试)
- [数据分析](#数据分析)
- [配置管理](#配置管理)
- [设备管理](#设备管理)
- [AI 分析](#ai-分析)
- [调试日志](#调试日志)
- [WebSocket](#websocket)
- [SPA 静态文件](#spa-静态文件)
- [错误码说明](#错误码说明)

---

## 健康检查

### 健康检查

- **方法**: `GET`
- **路径**: `/api/health`
- **描述**: 检查服务运行状态
- **响应**:

```json
{
  "status": "ok",
  "tasks": 10,
  "plans": 5
}
```

---

## 任务管理

### 创建任务

- **方法**: `POST`
- **路径**: `/api/tasks`
- **描述**: 创建并启动新的测试任务
- **请求体**:

```json
{
  "task": "打开微信应用",
  "task_name": "微信测试",
  "cases": [],
  "source_plans": [],
  "source_cases": []
}
```

- **响应**: `TaskStatus` 对象

### 获取任务列表

- **方法**: `GET`
- **路径**: `/api/tasks`
- **描述**: 获取所有任务列表，包含标注计算的准确率
- **响应**: `TaskStatus[]`

### 获取单个任务

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}`
- **描述**: 获取指定任务的状态
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**: `TaskStatus` 对象
- **错误**: `404` - 任务不存在

### 取消任务

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/cancel`
- **描述**: 取消正在运行的任务
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**:

```json
{
  "message": "Task cancelled",
  "task_id": "abc123"
}
```

- **错误**: `400` - 任务无法取消

### 删除任务

- **方法**: `DELETE`
- **路径**: `/api/tasks/{task_id}`
- **描述**: 删除指定任务
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **错误**: `404` - 任务不存在

### 批量删除任务

- **方法**: `DELETE`
- **路径**: `/api/tasks/batch`
- **描述**: 批量删除多个任务
- **请求体**:

```json
{
  "task_ids": ["task1", "task2"]
}
```

- **响应**:

```json
{
  "deleted": ["task1", "task2"]
}
```

### 获取任务日志

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/log`
- **描述**: 获取任务的 agent.log 日志内容（最大 10MB）
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**:

```json
{
  "log": "日志内容..."
}
```

### 获取任务 HTML 报告

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/report`
- **描述**: 获取任务的 HTML 报告页面
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**: HTML 页面
- **错误**: `404` - 报告不可用

### 获取任务报告文件

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/report/{file_path}`
- **描述**: 获取报告目录下的静态资源文件（截图等）
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `file_path` (string): 报告内文件相对路径
- **响应**: 文件内容
- **错误**: `404` - 文件不存在

### 获取任务报告数据

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/report-data`
- **描述**: 获取任务的结构化报告数据（事件列表、截图 URL、token 统计等）
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**: 报告数据对象，或 `null`（无报告时）
- **错误**: `404` - 任务不存在

### 打开任务目录

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/open-dir`
- **描述**: 在系统文件管理器中打开任务的报告目录
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**:

```json
{
  "message": "Directory opened",
  "path": "/path/to/report"
}
```

- **错误**: `404` - 任务或目录不存在

---

## 批量计划

### 创建计划

- **方法**: `POST`
- **路径**: `/api/batch/plans`
- **描述**: 创建批量测试计划（仅保存元数据，不执行）
- **请求体**: `BatchPlanRequest`
- **响应**: `BatchPlan` 对象

### 执行计划

- **方法**: `POST`
- **路径**: `/api/batch/execute`
- **描述**: 读取计划用例文件，创建任务并启动批量执行
- **请求体**: `BatchPlanRequest`
- **响应**: `TaskStatus` 对象（新创建的任务）
- **错误**:
  - `400` - 用例文件无效
  - `404` - 用例文件不存在

### 获取计划列表

- **方法**: `GET`
- **路径**: `/api/batch/plans`
- **描述**: 获取所有计划列表，按创建时间倒序
- **响应**: `BatchPlan[]`

### 获取单个计划

- **方法**: `GET`
- **路径**: `/api/batch/plans/{plan_id}`
- **描述**: 获取指定计划的详情
- **路径参数**:
  - `plan_id` (string): 计划唯一标识符
- **响应**: `BatchPlan` 对象
- **错误**: `404` - 计划不存在

### 删除计划

- **方法**: `DELETE`
- **路径**: `/api/batch/plans/{plan_id}`
- **描述**: 删除指定计划
- **路径参数**:
  - `plan_id` (string): 计划唯一标识符
- **响应**:

```json
{
  "message": "Plan deleted",
  "plan_id": "plan123"
}
```

- **错误**: `404` - 计划不存在

### 批量删除计划

- **方法**: `DELETE`
- **路径**: `/api/batch/plans/batch`
- **描述**: 批量删除多个计划
- **请求体**:

```json
{
  "plan_ids": ["plan1", "plan2"]
}
```

- **响应**:

```json
{
  "deleted": ["plan1", "plan2"]
}
```

### 获取计划执行状态

- **方法**: `GET`
- **路径**: `/api/plans/{plan_id}/execution-status`
- **描述**: 获取计划的历史执行情况（通过率、执行次数等）
- **路径参数**:
  - `plan_id` (string): 计划唯一标识符
- **响应**:

```json
{
  "plan_id": "plan123",
  "total_runs": 10,
  "pass_count": 8,
  "fail_count": 2,
  "pass_rate": 80.0,
  "avg_duration": 120.5,
  "max_duration": 300.0,
  "min_duration": 60.0,
  "last_run": {}
}
```

- **错误**: `404` - 无执行数据

---

## 任务用例

### 获取任务用例列表

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases`
- **描述**: 获取任务中所有用例的执行状态（已完成、运行中、待执行）
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
- **响应**: `BatchCaseResult[]`
- **错误**: `404` - 任务不存在

### 获取用例执行日志

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/log`
- **描述**: 获取任务中某个用例的 agent.log 日志
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `exec_index` (int): 用例执行序号
- **响应**:

```json
{
  "log": "日志内容..."
}
```

### 获取用例报告数据

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/report-data`
- **描述**: 获取用例的结构化报告数据
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `exec_index` (int): 用例执行序号
- **响应**: 报告数据对象，或 `null`

### 获取用例 HTML 报告

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/report`
- **描述**: 获取用例的 HTML 报告页面
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `exec_index` (int): 用例执行序号
- **响应**: HTML 页面

### 获取用例报告文件

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/report/{file_path}`
- **描述**: 获取用例报告目录下的静态资源文件
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `exec_index` (int): 用例执行序号
  - `file_path` (string): 文件相对路径
- **响应**: 文件内容

### 打开用例目录

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/open-dir`
- **描述**: 在系统文件管理器中打开用例的报告目录
- **路径参数**:
  - `task_id` (string): 任务唯一标识符
  - `exec_index` (int): 用例执行序号
- **响应**:

```json
{
  "message": "Directory opened",
  "path": "/path/to/case/report"
}
```

---

## 资源管理

### 创建资源计划

- **方法**: `POST`
- **路径**: `/api/plans/resources`
- **描述**: 创建新的测试计划资源文件（用例集合）
- **请求体**:

```json
{
  "category": "登录测试",
  "cases": [
    {
      "case_name": "用户登录",
      "test_steps": "打开应用，点击登录按钮",
      "bundle_name": "com.example.app"
    }
  ]
}
```

- **响应**:

```json
{
  "filename": "登录测试.json",
  "category": "登录测试",
  "total_cases": 1,
  "bundles": ["com.example.app"]
}
```

- **错误**:
  - `400` - category 未提供
  - `409` - 同名资源已存在

### 获取资源列表

- **方法**: `GET`
- **路径**: `/api/plans/resources`
- **描述**: 获取所有资源计划列表，包含执行统计数据
- **响应**:

```json
[
  {
    "filename": "登录测试.json",
    "category": "登录测试",
    "total_cases": 5,
    "bundles": ["com.example.app"],
    "last_run_status": "PASS",
    "last_run_time": "2026-05-30T10:00:00",
    "total_runs": 10,
    "pass_rate": 80.0,
    "avg_duration": 120.5
  }
]
```

### 获取单个资源

- **方法**: `GET`
- **路径**: `/api/plans/resources/{filename}`
- **描述**: 获取指定资源文件的完整内容
- **路径参数**:
  - `filename` (string): 资源文件名（含 `.json` 扩展名）
- **响应**:

```json
{
  "filename": "登录测试.json",
  "category": "登录测试",
  "cases": [],
  "total_cases": 5
}
```

- **错误**:
  - `403` - 文件名不合法
  - `404` - 文件不存在

### 更新资源

- **方法**: `PUT`
- **路径**: `/api/plans/resources/{filename}`
- **描述**: 更新资源文件内容或重命名类别
- **路径参数**:
  - `filename` (string): 资源文件名
- **请求体**:

```json
{
  "category": "登录测试_v2",
  "cases": []
}
```

- **响应**: 更新后的资源信息
- **错误**:
  - `403` - 文件名/类别名不合法
  - `404` - 文件不存在
  - `409` - 新类别名称已存在

### 删除资源

- **方法**: `DELETE`
- **路径**: `/api/plans/resources/{filename}`
- **描述**: 删除指定的资源文件
- **路径参数**:
  - `filename` (string): 资源文件名
- **响应**:

```json
{
  "message": "Plan resource deleted",
  "filename": "登录测试.json"
}
```

- **错误**:
  - `403` - 文件名不合法
  - `404` - 文件不存在

---

## 用例管理

### 创建用例

- **方法**: `POST`
- **路径**: `/api/cases`
- **描述**: 创建新的测试用例，保存到对应域名的 JSON 文件
- **请求体**:

```json
{
  "app_name": "微信",
  "bundle_name": "com.tencent.mm",
  "original_content": "测试登录功能",
  "test_steps": "1. 打开微信\n2. 点击登录",
  "domain": "AICoding"
}
```

- **响应**: 创建的用例数据（含 `_source` 和 `_index`）
- **错误**: `400` - 域名无效

### 查询用例列表

- **方法**: `GET`
- **路径**: `/api/cases`
- **描述**: 根据过滤条件查询测试用例
- **查询参数**:
  - `domain` (string, 可选): 按域名过滤
  - `app_name` (string, 可选): 按应用名过滤
  - `bundle_name` (string, 可选): 按包名过滤
- **响应**: 用例列表（含标注数据）

### 更新用例

- **方法**: `PUT`
- **路径**: `/api/cases`
- **描述**: 更新指定位置的测试用例
- **请求体**:

```json
{
  "app_name": "微信",
  "bundle_name": "com.tencent.mm",
  "original_content": "更新后的内容",
  "test_steps": "更新后的步骤",
  "domain": "AICoding",
  "_source": "aicoding",
  "_index": 0
}
```

- **错误**:
  - `400` - 域名无效
  - `404` - 文件或用例不存在

### 批量删除用例

- **方法**: `DELETE`
- **路径**: `/api/cases/batch`
- **描述**: 批量删除多个测试用例
- **请求体**:

```json
{
  "items": [
    { "_source": "aicoding", "_index": 0 },
    { "_source": "aicoding", "_index": 1 }
  ]
}
```

- **响应**:

```json
{
  "deleted": [
    { "_source": "aicoding", "_index": 0 },
    { "_source": "aicoding", "_index": 1 }
  ]
}
```

### AI 解析用例

- **方法**: `POST`
- **路径**: `/api/cases/ai-parse`
- **描述**: 使用 AI 模型将文本内容解析为结构化的测试用例
- **请求体**:

```json
{
  "content": "测试微信登录功能：\n1. 打开微信\n2. 输入账号密码\n3. 点击登录"
}
```

- **超时**: 300 秒
- **响应**:

```json
{
  "cases": [
    {
      "case_name": "微信登录",
      "test_steps": "...",
      "bundle_name": "com.tencent.mm"
    }
  ]
}
```

- **错误**:
  - `400` - 模型未配置
  - `422` - AI 返回内容无法解析
  - `500` - AI 解析失败

### 获取域名列表

- **方法**: `GET`
- **路径**: `/api/cases/domains`
- **描述**: 获取所有支持的有效域名列表
- **响应**: `string[]`

### 获取应用列表

- **方法**: `GET`
- **路径**: `/api/cases/apps`
- **描述**: 获取所有用例中的应用名称列表
- **响应**: `string[]`

### 标注用例结果

- **方法**: `PUT`
- **路径**: `/api/cases/{case_uuid}/annotation`
- **描述**: 保存人工对用例执行结果的确认
- **路径参数**:
  - `case_uuid` (string): 用例唯一标识符
- **请求体**: `CaseAnnotation` 对象
- **响应**: 保存后的标注数据

### 获取用例标注

- **方法**: `GET`
- **路径**: `/api/cases/{case_uuid}/annotation`
- **描述**: 获取用例的人工标注数据
- **路径参数**:
  - `case_uuid` (string): 用例唯一标识符
- **响应**: 标注数据，无标注时返回空对象 `{}`

### 获取用例执行历史

- **方法**: `GET`
- **路径**: `/api/cases/history`
- **描述**: 统计所有用例的历史执行情况（执行次数、通过率、时长、token 消耗等）
- **响应**: 以 `test_steps` 为 key 的执行状态字典

### 获取用例执行状态

- **方法**: `GET`
- **路径**: `/api/cases/execution-status`
- **描述**: 获取所有用例的当前执行情况
- **响应**: 以 `test_steps` 为 key 的执行状态字典

---

## 调试

### 检查调试会话

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/debug/session`
- **描述**: 检查任务是否存在调试会话及是否活跃
- **响应**:

```json
{
  "has_session": true,
  "active": false
}
```

### 启动调试会话

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/debug/start`
- **描述**: 启动任务的调试会话，加载历史执行记录
- **响应**:

```json
{
  "status": "started"
}
```

- `status` 值: `started`（新启动）或 `already_active`（已活跃）
- **错误**:
  - `400` - 无报告目录
  - `404` - 任务或调试文件不存在
  - `500` - 启动失败

### 获取调试历史

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/debug/history`
- **描述**: 获取任务的调试聊天记录
- **响应**:

```json
{
  "history": [
    { "role": "user", "content": "为什么点击失败？" },
    { "role": "assistant", "content": "..." }
  ]
}
```

### 调试聊天

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/debug/chat`
- **描述**: 与 AI 进行调试交互，流式返回响应（SSE）
- **请求体**:

```json
{
  "message": "为什么点击失败？"
}
```

- **响应**: `text/event-stream` 流式响应
- **错误**: `400` - 消息缺失

### 停止调试会话

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/debug/stop`
- **描述**: 停止调试会话并释放资源
- **响应**:

```json
{
  "status": "stopped"
}
```

---

## 批量用例调试

与单任务调试类似，但针对任务中的特定用例。路径中增加 `exec_index` 参数。

### 检查用例调试会话

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/debug/session`

### 启动用例调试

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/debug/start`

### 获取用例调试历史

- **方法**: `GET`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/debug/history`

### 用例调试聊天

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/debug/chat`
- **响应**: `text/event-stream` 流式响应

### 停止用例调试

- **方法**: `POST`
- **路径**: `/api/tasks/{task_id}/cases/{exec_index}/debug/stop`

> 请求参数和响应格式与[调试](#调试)章节中的单任务调试一致，仅路径中多了 `exec_index`（int，用例执行序号）。

---

## 数据分析

### 错误聚合分析

- **方法**: `GET`
- **路径**: `/api/analytics/errors`
- **描述**: 统计所有失败用例的错误原因，按类型聚合
- **响应**:

```json
{
  "total_failures": 20,
  "error_groups": 5,
  "errors": [
    {
      "reason": "元素未找到",
      "count": 10,
      "percentage": 50.0,
      "occurrences": []
    }
  ]
}
```

### 趋势数据

- **方法**: `GET`
- **路径**: `/api/analytics/trends`
- **描述**: 获取最近 N 天的任务和用例执行趋势
- **查询参数**:
  - `days` (int, 可选): 统计天数，默认 30，范围 1-365
- **响应**:

```json
{
  "daily_tasks": [
    { "date": "2026-05-01", "total": 5, "completed": 4, "failed": 1 }
  ],
  "daily_cases": [
    { "date": "2026-05-01", "total": 20, "pass": 15, "fail": 3, "unknown": 2 }
  ],
  "duration_distribution": [
    { "label": "<30s", "count": 5 },
    { "label": "30s-1m", "count": 10 }
  ],
  "status_distribution": {
    "PASS": 100,
    "FAIL": 20,
    "UNKNOWN": 5
  }
}
```

### 执行概览

- **方法**: `GET`
- **路径**: `/api/analytics/overview`
- **描述**: 获取测试执行的总体统计数据
- **响应**:

```json
{
  "total_tasks": 50,
  "completed_tasks": 40,
  "failed_tasks": 10,
  "total_plans": 10,
  "total_cases_executed": 200,
  "pass_count": 160,
  "fail_count": 40,
  "pass_rate": 80.0,
  "avg_duration": 120.5
}
```

---

## 配置管理

### 获取当前配置

- **方法**: `GET`
- **路径**: `/api/config`
- **描述**: 获取 AutoTest 的当前配置
- **响应**: `AppConfig` 对象

### 获取本地配置

- **方法**: `GET`
- **路径**: `/api/config/local`
- **描述**: 获取本地覆盖配置
- **响应**: `LocalConfig` 对象

### 更新本地配置

- **方法**: `PUT`
- **路径**: `/api/config/local`
- **描述**: 更新本地配置（仅允许白名单键，通过 Pydantic 验证）
- **请求体**: `LocalConfigUpdateRequest`
- **响应**: 更新后的 `AppConfig` 对象

---

## 设备管理

### 获取设备列表

- **方法**: `GET`
- **路径**: `/api/devices`
- **描述**: 获取已连接的设备列表
- **响应**: `DeviceListResponse` 对象

### 选择设备

- **方法**: `POST`
- **路径**: `/api/devices/{device_sn}/select`
- **描述**: 选择指定设备作为当前操作设备
- **路径参数**:
  - `device_sn` (string): 设备序列号
- **响应**:

```json
{
  "message": "Device selected",
  "device_sn": "abc123"
}
```

---

## AI 分析

### 分析报告

- **方法**: `POST`
- **路径**: `/api/analyze`
- **描述**: 使用 AI 分析测试报告，流式返回分析结果（SSE）
- **请求体**:

```json
{
  "report_data": {},
  "system_prompt": ""
}
```

- **响应**: `text/event-stream` 流式响应

### 分析任务

- **方法**: `POST`
- **路径**: `/api/analyze-task`
- **描述**: 使用 AI 分析整个任务的执行结果，流式返回（SSE）
- **请求体**:

```json
{
  "task_id": "abc123",
  "system_prompt": ""
}
```

- **响应**: `text/event-stream` 流式响应

---

## 调试日志

### 提交调试日志

- **方法**: `POST`
- **路径**: `/api/debug-logs`
- **描述**: 接收前端调试日志，写入文件（自动轮转，最大 10MB，保留 5 个备份）
- **请求体**:

```json
{
  "timestamp": "2026-05-30T10:00:00Z",
  "message": "调试信息",
  "data": "附加数据"
}
```

- **响应**:

```json
{
  "status": "ok"
}
```

### 获取调试日志

- **方法**: `GET`
- **路径**: `/api/debug-logs`
- **描述**: 获取最近 100 条调试日志
- **响应**:

```json
[
  { "line": "[2026-05-30T10:00:00Z] 调试信息 | 附加数据" }
]
```

### 清空调试日志

- **方法**: `DELETE`
- **路径**: `/api/debug-logs`
- **描述**: 清空所有前端调试日志
- **响应**:

```json
{
  "status": "ok"
}
```

---

## WebSocket

### WebSocket 连接

- **路径**: `/ws`
- **协议**: WebSocket
- **描述**: 实时推送任务状态更新
- **连接方式**:

```javascript
const ws = new WebSocket('ws://localhost:20002/ws')
ws.onmessage = (event) => {
  const data = JSON.parse(event.data)
  // 处理实时更新数据
}
```

- **说明**: 连接建立后，服务端会推送任务状态变更、用例执行进度等实时数据

---

## SPA 静态文件

### 静态文件服务

- **方法**: `GET`
- **路径**: `/{path}`
- **描述**: 服务前端构建产物的静态文件，未匹配的路径回退到 `index.html`（SPA 路由）
- **说明**: 仅在 `frontend/dist` 目录存在时生效（生产部署模式）

---

## 错误码说明

| HTTP 状态码 | 说明 |
|-------------|------|
| `200` | 请求成功 |
| `400` | 请求参数错误（如无效的域名、缺失的字段等） |
| `403` | 请求被拒绝（如文件名包含非法字符、路径穿越检测） |
| `404` | 资源不存在（任务、计划、文件等） |
| `409` | 资源冲突（如重名资源已存在） |
| `422` | 数据验证失败（如 AI 返回内容无法解析） |
| `500` | 服务器内部错误 |

### 错误响应格式

```json
{
  "detail": "错误描述信息"
}
```
