# 测试用例管理器 Web版

基于 Flask + 原生 HTML/CSS/JS 的轻量化测试用例管理与执行系统。

## 特点

- 无需 npm/node.js，纯 Python 后端 + 原生前端
- 单进程运行，一个命令启动
- 跨平台支持（Windows/macOS/Linux）

## 快速启动

```bash
# 1. 安装依赖
cd testcase-manager/backend
pip install -r requirements.txt

# 2. 启动服务
python app.py

# 3. 打开浏览器访问
# http://127.0.0.1:5000
```

## 功能

| 功能 | 说明 |
|------|------|
| 分类管理 | 新建/删除/重命名测试用例分类 |
| 用例管理 | 添加/编辑/删除用例 |
| 测试执行 | 调用AutoTest后端批量执行 |
| 结果判定 | 人工确认 vs 自动结果对比 |
| 实时日志 | 执行过程实时显示 |

## 配置

首次使用需配置：

1. **测试集目录** - 存放用例JSONL文件的目录
2. **AutoTest目录** - 包含 `main.py` 的AutoTest项目目录

配置保存在 `backend/config.json`

## 目录结构

```
testcase-manager/
├── backend/
│   ├── app.py              # Flask 主应用
│   ├── batch_execute.py    # 执行脚本
│   ├── config.json         # 配置文件(自动生成)
│   └── requirements.txt    # Python依赖
├── frontend/
│   ├── index.html          # 主页面
│   ├── css/style.css       # 样式
│   ├── js/
│   │   ├── api.js          # API封装
│   │   └── app.js          # 主逻辑
│   └── static/             # 静态资源
└── README.md
```

## 用例格式

用例存储在 JSONL 文件中（每行一个JSON）：

```json
{
  "uuid": "abc123...",
  "case_name": "用例名称",
  "test_steps": "动作：xxx\n预期结果：xxx",
  "manual_result": "",
  "auto_result": "",
  "analysis": ""
}
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/config` | GET/POST | 配置管理 |
| `/api/categories` | GET/POST | 分类列表 |
| `/api/category` | POST | 创建分类 |
| `/api/category/<name>` | DELETE/PUT | 删除/重命名分类 |
| `/api/reports/<category>` | GET/POST | 执行报告 |
| `/api/execute` | POST | 执行测试 |
| `/api/open-path` | POST | 打开目录 |

## 对比 Electron版

| 项目 | Electron版 | Web版 |
|------|-----------|-------|
| 技术栈 | Electron+Vue+Element | Flask+原生HTML |
| 依赖 | node.js+npm | 仅Python |
| 启动 | npm run electron:dev | python app.py |
| 安装包 | ~100MB exe | 无需打包 |
| 适用场景 | 独立部署 | 开发/内部使用 |