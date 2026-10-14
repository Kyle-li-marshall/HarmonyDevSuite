# Skill 与工具入口

| 内容 | 文件 |
| --- | --- |
| 核心源码检索 Skill | [large-repo-test/SKILL.md](skills/large-repo-test/SKILL.md) |
| A2H 手工用例绑定适配 | [a2h-case-binding/SKILL.md](skills/a2h-case-binding/SKILL.md) |
| 增量决策与补查协议 | [incremental_binding.md](skills/a2h-case-binding/references/incremental_binding.md) |
| 源码访问与恢复协议 | [evidence_contract.md](skills/large-repo-test/references/evidence_contract.md) |
| 独立检索的命令桥接 | [main.py](skills/large-repo-test/scripts/main.py) |

绑定运行时加载两个 Skill：LRTA 的 `a2h-case-binding` 和固定版本的 A2H `source-locator`。原始能力包保留三个文件和来源哈希，控制器调用原始台账脚本，未提供校准、用例修订或专业子 Agent 流程。

批量执行由 Python 维护最多四个独立会话；每条用例先准备材料，再绑定并按明确缺口补查。增量状态、原始分母、引用和完整性验收保持一致。适配 Skill 与协议会打包进 wheel，插件构建不依赖调用者所在目录。

模型服务及认证由用户的 Claude Code 环境管理。启动器、模型和权限使用配置文件及 CLI 覆写；完整权限需要显式选择。控制器检查实际 Skill 调用和请求的权限模式，程序检查不替代独立语义复核。详见 [绑定适配](../docs/a2h-integration.md) 和 [批量运行](../docs/a2h-batch.md)。
