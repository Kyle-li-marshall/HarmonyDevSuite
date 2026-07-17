# HarmonyAINativeSUITE
---

**"SUITE is all you need， Harmony AI Native SUITE is all you needed\."**

### 🗞️ News

🚀 2026\-07.15 — v1.0.1 基础能力支持：工程管理、Vibe Coding；生码和迁移能力支持：ATKmp（增量）、ATArkTs（增量）、文本用例E2E执行

🚀 2026\-06.23 — v1.0.0 基础能力支持：仪表盘、预设场景、历史任务管理；生码和迁移能力支持：ATKmp、ATArkTs

---

## 项目介绍
---

### 愿景

打造鸿蒙AI原生开发数据飞轮生态与一站式迁移开发平台，覆盖ATK、D2C、混合场景一键迁移、代码生成、评测迭代、智能进化及Skill套件全生命周期管理能力，全方位赋能安卓工程鸿蒙化、KMP跨端改造高效落地。

### 定位

**Harmony AI Native SUITE** 鸿蒙原生迁移开发解决方案中台，聚合多场景工程迁移、质量评测、自动化测试、智能检索、Skill套件全链路管理核心能力，内置生态核心场景、Skill工具能力、SubAgent智能代理。

### SUITE 能力释义

**S \- Smart 智能化**：AI智能解析工程代码、自动识别迁移风险、智能生成适配代码，实现迁移过程全流程智能赋能

**U \- Universal 全域兼容**：全域兼容Android、KMP、ArkTS多技术栈，覆盖单文件、模块、超大工程、混合工程全场景迁移适配

**I \- Integrated 深度集成**：深度串联代码解析、迁移转换、质量评测、自动化测试、资产生成工具链，实现一体化闭环作业

**T \- Total 全场景**：全覆盖ATK迁移、D2C转换、混合工程适配、工程评测、E2E测试、用例生成等鸿蒙迁移核心场景

**E \- Efficient 高效率**：一键批量迁移、极速工程检索、自动化资产生成，极致压缩鸿蒙应用迁移改造周期

### 共建

Harmony AI Native SUITE 由鸿蒙突击队原生孵化、主导研发，诚邀同行加入、携手共建、共创共赢。

一个人走得更快，一群人走得更远。加入我们，一起打造极致高效的鸿蒙跨端迁移开发工具套件！

## 项目优势
---

**🧠 功能优势**：功能矩阵完备、交互简洁易用，全覆盖鸿蒙迁移研发生命周期，助力开发者高效完成Android转鸿蒙、KMP跨端、RN跨端改造工作

**📚 组织优势**：开源共建、多部门协同迭代，具备完善的版本维护、问题修复、技术支撑机制，为项目长期开发运维提供强力保障

**🤝 能力优势**：全能力开源共享，支持内置场景便捷接入、页面在线直接试用，同时支持Skill能力打包导出，可灵活集成至各类Agent与研发流水线

## 整体方案
---

Harmony AI Native SUITE 以多场景Skill工具集\+智能SubAgent代理为核心，构建多层Loop能力，全链路闭环解决方案，一站式解决Android工程鸿蒙化、KMP跨端迁移等全流程难题，适配不同规模、不同技术栈的工程项目改造需求。

### 架构

```
┌─────────────────────────────────────────────┐
│                 Frontend (Vue 3)             │
│  Element Plus + Tailwind CSS + Vite          │
│  Port: 21001                                  │
├─────────────────────────────────────────────┤
│                 Backend (FastAPI)             │
│  Python + WebSocket + SSE                    │
│  Port: 21002                                  │
├─────────────────────────────────────────────┤
│              Agent Layer                      │
│  opencode / claude / deveco-coder / jiuwenswarm │
│  + Skills (.claude/skills + .deveco/skills + .opencode/) │
├─────────────────────────────────────────────┤
│           Target Projects                     │
│  Android Source / HarmonyOS / KMP /RN            │
└─────────────────────────────────────────────┘
```

## 快速开始
---

### 环境要求

- Python 3.11+
- Node.js 18+
- npm 或 pnpm
- opencode CLI（`npm install -g opencode-ai`）或 jiuwenswarm CLI

### 安装与启动

```bash
# 1. 创建虚环境并安装后端依赖
conda create -n myenv python=3.11
conda activate myenv

cd Platform/backend
pip install -r requestments.txt

# 1.1安装测试执行环境依赖
pip install hypium -i https://mirrors.huaweicloud.com/repository/pypi/simple
pip install xdevice -i https://mirrors.huaweicloud.com/repository/pypi/simple

# 2. 启动后端（端口 21002）
python -m uvicorn main:app --host 127.0.0.1 --port 21002

# 3. 安装前端依赖
cd Platform/frontend
npm install

# 4. 启动前端（端口 21001）
npm run dev
```

### 其他依赖准备
## 依赖工具安装
1、参考官网安装deveco studio：https://developer.huawei.com/consumer/cn/download/deveco-studio
2、参考官网安装android studio：https://developer.android.google.cn/studio?hl=zh-cn
3、安装Opencode（按需选一条命令安装）
```bash
npm i -g opencode-ai@latest
```
4、安装Devecocode
```bash
npm i -g @deveco/deveco-code
```

## 环境配置
XXX

##
访问 http://localhost:21001 即可使用。

### 端口配置

| 服务 | 端口 | 配置文件 |
|------|------|----------|
| 前端 (Vite) | 21001 | `Platform/backend/config/ports.yaml` |
| 后端 (FastAPI) | 21002 | `Platform/backend/config/ports.yaml` |

## 关键能力
---

支持ATK、D2C、Android\-KMP混合工程等多场景一键迁移适配
![image.png](https://raw.atomgit.com/user-images/assets/10074028/70941f18-97c3-4233-8825-56c9a2024cb5/image.png 'image.png')

![image.png](https://raw.atomgit.com/user-images/assets/10074028/9a090066-3dd1-46aa-a37b-203d0f813818/image.png 'image.png')

![image.png](https://raw.atomgit.com/user-images/assets/10074028/559e036e-ef70-4240-8d14-466b864171db/image.png 'image.png')

## 仓库目录说明

```Plain Text
HarmonyAINativeSUITE
├── Platform            # 前后端平台工程
├── Skills              # 全部工具能力套件总目录
│   ├── android-to-arkts-ks    # 快手SKILL套件：Android 转 ArkTS
│   ├── android-to-arkts-official # 鸿蒙官方SKILL套件：Android 转ArkTS
│   └── android-to-kmp         # ATK预置模块SKILL：Android 转KMP
├── SubAgents           # 智能AI代理模块（5+智能子代理）
└── .gitignore          # Git版本忽略配置
```

## Skill方式集成
支持基于场景一件打包下载Skill，并支持接入各类Code Agent，按如下方式放置Skill
| 工具 | 检测方式 | Skills 目录 |
| --- | --- | --- |
| OpenClaw | `~/.openclaw` 或 `openclaw` CLI | `~/.openclaw/skills` |
| Claude Code | `~/.claude` 或 `claude` CLI | `~/.claude/skills` |
| DevEco Code | `~/.config/deveco` 或 `deveco` CLI | `~/.config/deveco/skills` |
| OpenCode | `~/.config/opencode` 或 `opencode` CLI | `~/.config/opencode/skills` |
| Codex | `~/.codex` 或 `codex` CLI | `~/.codex/skills` |
| Cursor | `~/.cursor` 或 `cursor` CLI | `~/.cursor/skills` |
| Gemini | `~/.gemini` 或 `gemini` CLI | `~/.gemini/skills` |
| JiuwenSwarm | `~/.jiuwenswarm` 或 `jiuwenswarm-acp` / `jiuwenclaw-cli` CLI | `~/.jiuwenswarm/agent/workspace/skills` |

## 更多参考
---

安装完成后，JiuwenSwarm、OpenCode、Claude Code、DevEco Code、Codex、Cursor、Gemini 等编码 Agent 可直接识别并调用上述 Skill。

用户可以先阅读下面两个端到端指南，它们会从工具安装、API Key 配置、A2K skills 安装开始，一步步发起 Android → KMP 迁移：

- [使用 JiuwenSwarm 执行 Android → KMP 迁移](docs/jiuwenswarm-migration-guide.md)
- [使用 OpenCode 执行 Android → KMP 迁移](docs/opencode-migration-guide.md)

## 生成效果
---

下面展示同一组页面在原生 Android、迁移后鸿蒙和迁移后 Android 中的效果对比。示例选择 [NewPipe](https://github.com/TeamNewPipe/NewPipe) 应用进行迁移，使用 OpenCode + Qwen3.7 Max 执行。

| 页面 | Android 原工程 | 迁移后鸿蒙效果 | 迁移后 Android 效果 |
| --- | --- | --- | --- |
| 截图 1 | <img src="img/native-android-1.png" alt="Android 原工程截图 1" width="220"> | <img src="img/migrated-ohos-1.jpg" alt="迁移后鸿蒙截图 1" width="220"> | <img src="img/migrated-android-1.jpg" alt="迁移后 Android 截图 1" width="220"> |
| 截图 2 | <img src="img/native-android-2.png" alt="Android 原工程截图 2" width="220"> | <img src="img/migrated-ohos-2.jpg" alt="迁移后鸿蒙截图 2" width="220"> | <img src="img/migrated-android-2.jpg" alt="迁移后 Android 截图 2" width="220"> |
| 截图 3 | <img src="img/native-android-3.png" alt="Android 原工程截图 3" width="220"> | <img src="img/migrated-ohos-3.jpg" alt="迁移后鸿蒙截图 3" width="220"> | <img src="img/migrated-android-3.jpg" alt="迁移后 Android 截图 3" width="220"> |

## 特性清单与版本计划
| 能力模块 | 功能特性说明 | 版本号 | 版本状态 |
| ---- | ---- | ---- | ---- |
| SUITE基础能力基座 | • 用户交互&账号体系：支持邮箱、手机号注册账号 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 仪表盘：搭建产品核心仪表盘基座 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 预设场景：支持各类预设场景一键启动 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 历史任务管理：支持历史任务增删改查 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 模型配置：支持SUITE依赖模型参数配置 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 工程管理：优化首页展示，呈现核心功能入口与推荐内容 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 氛围编程：Web页面直连opencode、deveco code，打通云端编程能力 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| SUITE基础能力基座 | • 技能库管理：支持SKILL增删改查、一键下载安装全流程管理 | v1.0.2 | 待发布|
| SUITE基础能力基座 | • 节点自定义编排：支持基于节点维度进行自定义业务编排 | v1.1.0 | 待发布 |
| 开发Loop能力 | • 全量ATKmp转换：支持全量安卓工程转KMP工程 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 全量ATArkTs转换：支持全量安卓工程转ArkTs工程 | v1.0.0 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 开发Loop：基于源代码智能分析，生成L1-LX多级功能清单树 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 工程增量转换：支持安卓工程增量转KMP工程 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • 工程增量转换：支持安卓工程增量转ArkTs工程 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 开发Loop能力 | • ATCangJie全量/增量转换：支持安卓工程转仓颉工程 | v1.0.2 | 待发布 |
| 开发Loop能力 | • Figma转ComposeUI：设计稿一键生成ComposeUI代码 | v1.0.2 |待发布 |
| 开发Loop能力 | • Figma转Ark-UI：设计稿一键生成鸿蒙Ark-UI代码 | v1.0.2 | 待发布 |
| 开发Loop能力 | • ATRN全量/增量转换：支持安卓工程转RN工程（含三方库转换） | v1.0.3 | 待发布 |
| 开发Loop能力 | • Figma转RN代码：设计稿一键生成RN前端代码 | v1.0.3 | 待发布 |
| 开发Loop能力 | • Figma转CangJie-UI代码：设计稿一键生成仓颉UI代码 | v1.0.3 | 待发布 |
| 开发Loop能力 | • 鸿蒙原生设备操控：提供鸿蒙原生设备操控MCP能力 | v1.0.3 | 待发布 |
| 评测能力 | • 像素级页面还原度评测 | v1.0.2 | 待发布 |
| 评测能力 | • 像素+布局级双维度页面还原度评测 | v1.0.2 | 待发布 |
| 评测能力 | • 功能正确性评测：基于GUI用例实现自动化功能校验 | v1.0.3 | 待发布 |
| 评测能力 | • 综合质量评测-稳定性：提供Testing稳定性测试能力 | v1.0.4 | 待发布 |
| 评测能力 | • 综合质量评测-性能：提供Testing性能测试能力 | v1.0.4 | 待发布 |
| 评测能力 | • 综合质量评测-UX：提供Testing UX体验测试能力 | v1.0.4 | 待发布 |
| 测试Loop能力 | • 文本用例E2E执行：支持文本测试用例端到端自动化执行，打通测试闭环 | v1.0.1 | <span style="color:#009944;font-weight:bold">**已发布**</span> |
| 测试Loop能力 | • 支持自动生成测试用例 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 支持合并测试用例冗余步骤 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 支持测试用例标准化改写 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 用例执行脚本基于Memory+缓存优化，提升执行效率 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 支持视频播控等实时交互场景自动化操控 | v1.0.2 | 待发布 |
| 测试Loop能力 | • 测试结果智能归因：自动对测试问题进行归因分析 | v1.0.3 | 待发布 |
| DFX Loop能力 | • ArkTS OOM智能定位与修复 | v1.0.2 | 待发布 |
| DFX Loop能力 | • AppFreeze应用卡顿冻结问题定位与修复 | v1.0.2 | 待发布 |
| DFX Loop能力 | • JSCrash定位修复：接入Coding Agent，智能排查修复JS崩溃问题 | v1.0.3 | 待发布 |
| DFX Loop能力 | • CPPCrash定位修复：接入Coding Agent，智能排查修复CPP崩溃问题 | v1.0.3 | 待发布 |
| DFX Loop能力 | • Native OOM定位修复：接入Coding Agent，支持Native层OOM智能定位与修复 | v1.0.4 | 待发布 |


---

## 参与共建
---

欢迎Fork项目、提交PR优化能力、提交Issue反馈问题与需求，携手共建鸿蒙AI原生迁移工具生态，共创开源共赢价值。

## 参考链接
---

- [鸿蒙官方ArkTs迁移Skills](https://gitcode.com/SMAT/HomeTrans)
- [快手鸿蒙 AI Coding Skills](https://github.com/KwaiAppTeam/ks-arkts-skills)
- [kmp-migration ATK迁移S](https://gitcode.com/OpenHarmonyToolkitsPlaza/kmp-migration)
- [JiuwenSwarm 官方页面](https://openjiuwen.com/jiuwenswarm)
- [OpenCode 官方文档](https://opencode.ai/docs/)
- [OpenCode 配置文档](https://opencode.ai/docs/config)
