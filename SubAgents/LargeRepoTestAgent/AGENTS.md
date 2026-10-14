# LRTA 开发边界

本目录是 SUITE 中的独立源码检索与用例绑定 CLI，属于根 uv workspace。安装和开发共用根 `uv.lock`、`.venv` 与开发依赖；不要创建子目录锁文件或第二套环境。

- 保留源码、原始用例、完整性要求和真实计时，不通过删减测试点或修改历史状态获得完整结果。
- 内置 A2H Skill 是随 Python 包发布的固定工具资源，保留原文、来源和哈希；任务插件及检查点属于 LRTA 自身的可恢复执行协议，不注册到平台 SkillManager。
- CLI 不读写平台 `task.json`，不 import 平台服务，也不在平台公共层添加流程分支。后续平台接入遵循根指南中的静态 YAML、Adapter 和进程管理边界。
- 普通回归使用合成模型宿主，真实 CodeSearch 检查需明确启用，真实模型调用单独记录。
- 在本目录运行 `bash scripts/check.sh`；完整后端检查使用 `bash scripts/check.sh --codesearch`。安装包与文档命令验证见 `docs/testing.md`。
- 文档与 Skill 使用中文；业务运行产物、认证、索引和安装依赖不进入 Git。
