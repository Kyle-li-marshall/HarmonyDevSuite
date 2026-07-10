# 使用 JiuwenSwarm 执行 Android → KMP 迁移

本指南面向第一次使用 A2K Helper 的用户，说明如何从安装 JiuwenSwarm、配置 API Key、安装 A2K skills 开始，发起一次 Android → Kotlin Multiplatform 迁移。

## 适用场景

适合希望通过 JiuwenSwarm TUI / 多智能体协作来跑完整工程迁移的场景。

## 0. 需要先准备什么

- 一台已安装 Python 3.9+ 的电脑
- 一个准备迁移成KMP的 Android 工程，例如 `/Users/me/projects/android-project`
- 一个 KMP 目标工程，例如 `/Users/me/projects/my-kmp-app`
- 一个可用的大模型 API Key，以及对应的模型名称和 Base URL

如果还没有 KMP 目标工程，可以先使用 [ohos-kmp-toolchain](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain) 创建初始工程。A2K Helper 不负责创建空的 KMP 工程，它会在已有 KMP 目标工程基础上迁移 Android 工程的 UI、逻辑、资源、数据流和 API 行为。

建议先确认 Android 工程和 KMP 工程各自能独立打开、构建。A2K 会尽量修复迁移过程中的问题，但输入工程本身越干净，迁移越稳定。

## 1. 创建 KMP 目标工程

如果已经有可用的 KMP 目标工程，可以跳过本节。

使用 [ohos-kmp-toolchain](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain) 创建工程：

1. 打开 [ohos-kmp-toolchain Releases](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain/releases/v0.2.0)，下载对应版本。
2. 在 IDE 中安装下载的插件。

![安装 ohos-kmp-toolchain 插件](../img/ohos-kmp-toolchain-plugin.png)

3. 在 IDE 中选择 `File -> New Project`。
4. 选择 `Bifrost-KMP` 模板，按向导创建 KMP 工程。

![选择 Bifrost-KMP 模板](../img/bifrost-kmp-new-project.png)

## 2. 安装 JiuwenSwarm

macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate

pip install -U pip
pip install jiuwenswarm jiuwenswarm-tui
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -U pip
pip install jiuwenswarm jiuwenswarm-tui
```

首次初始化并启动：

```bash
jiuwenswarm-init
jiuwenswarm-start
```

另开一个终端启动 TUI：

```bash
jiuwenswarm-tui
```

如果命令不存在，先确认虚拟环境已激活，或执行：

```bash
which jiuwenswarm-start
which jiuwenswarm-tui
```

## 3. 配置大模型 API Key

JiuwenSwarm 首次启动后通常会生成本地配置目录，并在 Web / TUI 中提供模型配置入口。建议可以在界面里配置：

1. 打开 JiuwenSwarm 的本地页面（默认是：http://localhost:5173/)
2. 选择模型 Provider
3. 填入 `API Key`、`Base URL`、`Model`
4. 保存后发送一句简单测试，例如「你好，请回复 OK」

![JiuwenSwarm 模型配置界面](../img/jiuwenswarm_setting.png)

如果你的团队要求使用环境变量，也可以先在当前 shell 中设置，例如：

```bash
export OPENAI_API_KEY="sk-xxx"
export OPENAI_BASE_URL="https://api.example.com/v1"
export OPENAI_MODEL="your-model-name"
```

不同模型服务商的变量名可能不同，请以你们模型网关或 JiuwenSwarm 配置页为准。不要把真实 API Key 提交到 Git 仓库。

## 4. 安装 A2K Helper 和迁移 Skills

```bash
npm install -g @a2k-team/a2k-helper
a2k-helper
```

在菜单中依次选择：

1. `安装配置`
2. `JiuwenSwarm`
3. 确认安装

安装完成后，A2K skills 会被复制到：

```text
~/.jiuwenswarm/agent/workspace/skills
```

你也可以检查：

```bash
ls ~/.jiuwenswarm/agent/workspace/skills
```

应该能看到：

```text
kmp-migration-orchestrator
android-project-analyst-team
android-to-kmp-migrator-team
kmp-test-validator-team
```

## 5. 通过 A2K Helper 发起迁移

再次运行：

```bash
a2k-helper
```

在菜单中选择：

1. `执行迁移`
2. `JiuwenSwarm`
3. 输入 Android 工程路径，例如 `/Users/me/projects/android-project`
4. 输入 KMP 工程路径，例如 `/Users/me/projects/my-kmp-app`
5. 选择迁移范围：
   - 首次迁移可以选 `完整工程 / app 模块`
   - 如果项目很大，可先选 `指定页面 / Screen`，例如 `登录页`
6. 补充要求可留空，也可以写「优先保证能编译，通过后再补 UI 细节」

A2K Helper 会打开 JiuwenSwarm TUI 会话，并生成一段迁移 prompt。按提示把 prompt 复制到输入框并回车执行。

## 6. 迁移完成后看什么

Agent 完成后，重点检查它输出的：

- 迁移范围
- 关键文件变更
- 执行过的构建 / 测试命令
- 构建 / 测试结果
- 已知差异或剩余问题

如果它提示 `ready_for_validation`，可以继续要求：

```text
请使用 $kmp-test-validator-team 对刚才的迁移结果做验证，检查 UI、导航、状态、数据流、API 行为是否和 Android 工程一致。
```

## 常见问题

### JiuwenSwarm 检测不到

确认命令在 PATH 中：

```bash
which jiuwenswarm-start
which jiuwenswarm-tui
```

如果使用 Python 虚拟环境安装 JiuwenSwarm，运行 `a2k-helper` 前也要先激活同一个虚拟环境。

### A2K Helper 没有检测到 JiuwenSwarm

运行：

```bash
a2k-helper config
```

检查配置文件里的 `commands` 和 `skillsDir` 是否符合本机实际路径。修改后重新运行 `a2k-helper`。

### 迁移中途失败

把失败信息直接发给 Agent，例如：

```text
刚才迁移失败了。请根据终端错误继续修复，不要重新开始。修复后重新运行构建验证。
```

### 项目太大，迁移很慢

先迁移一个独立页面或业务流程，例如：

```text
迁移范围：指定页面 / Screen
范围名称：登录页
```

页面跑通后，再逐步扩大到 feature、module 或完整工程。

## 参考链接

- [JiuwenSwarm 官方页面](https://openjiuwen.com/jiuwenswarm)
