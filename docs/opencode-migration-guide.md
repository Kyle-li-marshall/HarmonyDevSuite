# 使用 OpenCode 执行 Android → KMP 迁移

本指南面向第一次使用 A2K Helper 的用户，说明如何从安装 OpenCode、配置 API Key、安装 A2K skills 开始，发起一次 Android → Kotlin Multiplatform 迁移。

## 适用场景

适合习惯在终端中直接让编码 Agent 读取、编辑、构建项目的场景。

## 0. 需要先准备什么

- Node.js 18+
- 一个准备迁移成KMP的 Android 工程，例如 `/Users/me/projects/android-project`
- 一个 KMP 目标工程，例如 `/Users/me/projects/my-kmp-app`
- 一个可用的大模型 API Key

如果还没有 KMP 目标工程，可以先使用 [ohos-kmp-toolchain](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain) 创建初始工程。

## 1. 创建 KMP 目标工程

如果已经有可用的 KMP 目标工程，可以跳过本节。

使用 [ohos-kmp-toolchain](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain) 创建工程：

1. 打开 [ohos-kmp-toolchain Releases](https://gitcode.com/CPF-KMP-CMP/ohos-kmp-toolchain/releases/v0.2.0)，下载对应版本。
2. 在 IDE 中安装下载的插件。

![安装 ohos-kmp-toolchain 插件](../img/ohos-kmp-toolchain-plugin.png)

3. 在 IDE 中选择 `File -> New Project`。
4. 选择 `Bifrost-KMP` 模板，按向导创建 KMP 工程。

![选择 Bifrost-KMP 模板](../img/bifrost-kmp-new-project.png)

## 2. 安装 OpenCode

任选一种方式：

```bash
curl -fsSL https://opencode.ai/install | bash
```

或者：

```bash
npm install -g opencode-ai
```

验证安装：

```bash
opencode --version
```

## 3. 配置 OpenCode API Key

进入你的 KMP 工程目录并启动 OpenCode：

```bash
cd /Users/me/projects/my-kmp-app
opencode
```

在 OpenCode TUI 中输入：

```text
/connect
```

按界面提示选择模型 Provider，填入 API Key。

也可以用全局配置文件管理 API Key。OpenCode 的全局配置路径通常是：

```text
~/.config/opencode/opencode.json
```

示例：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "openai": {
      "options": {
        "apiKey": "{env:OPENAI_API_KEY}",
        "baseURL": "{env:OPENAI_BASE_URL}"
      }
    }
  }
}
```

然后在 shell 中设置：

```bash
export OPENAI_API_KEY="sk-xxx"
export OPENAI_BASE_URL="https://api.example.com/v1"
```

不要把真实 API Key 写进项目仓库。

## 4. 安装 A2K Helper 和迁移 Skills

```bash
npm install -g @a2k-team/a2k-helper
a2k-helper
```

在菜单中依次选择：

1. `安装配置`
2. `OpenCode`
3. 确认安装

安装完成后，A2K skills 会被复制到：

```text
~/.config/opencode/skills
```

检查：

```bash
ls ~/.config/opencode/skills
```

应该能看到：

```text
kmp-migration-orchestrator
android-project-analyst-team
android-to-kmp-migrator-team
kmp-test-validator-team
```

## 5. 通过 A2K Helper 发起迁移

```bash
a2k-helper
```

在菜单中选择：

1. `执行迁移`
2. `OpenCode`
3. 输入 Android 工程路径，例如 `/Users/me/projects/android-project`
4. 输入 KMP 工程路径，例如 `/Users/me/projects/my-kmp-app`
5. 选择迁移范围
6. 按需填写补充要求

A2K Helper 会自动拉起类似下面的 OpenCode 命令：

```bash
opencode /Users/me/projects/my-kmp-app --prompt "请使用 $kmp-migration-orchestrator ..."
```

你也可以不走菜单，直接在 OpenCode 中粘贴下面的模板：

```text
请使用 $kmp-migration-orchestrator 将下面的 Android 工程迁移到目标 KMP 工程。

Android 工程路径：/Users/me/projects/legacy-android
KMP 工程路径：/Users/me/projects/my-kmp-app
迁移范围：完整工程 / app 模块

迁移要求：
- 迁移后的 UI、导航、交互、状态、业务逻辑、数据流、资源、API 行为、持久化、错误处理和运行时行为必须与原 Android 工程保持一致。
- 目标 KMP 工程必须可编译、可运行。
- 按编排流程先分析 Android 工程，再迁移到 KMP 工程，最后执行构建/测试验证。
- 如果发现构建、测试或行为不一致问题，请直接修复并重新验证。
- 不要用临时 mock、TODO 或未解释的占位实现掩盖缺失逻辑。
- 完成后请给出迁移范围、关键文件变更、验证命令和结果、已知差异或剩余问题。
```

## 6. 常见问题

### OpenCode 检测不到

确认命令在 PATH 中：

```bash
which opencode
```

如果 `opencode --version` 可用但 A2K Helper 仍检测不到，运行：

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

- [OpenCode 官方文档](https://opencode.ai/docs/)
- [OpenCode 配置文档](https://opencode.ai/docs/config)
