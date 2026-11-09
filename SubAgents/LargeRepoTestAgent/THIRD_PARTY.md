# 第三方来源与分发说明

LRTA 自身代码沿用 SUITE 根目录的许可证，完整文本保留在本目录的 [LICENSE](LICENSE)，并随 Python 发行包提供。第三方组件保留各自的版权和许可声明。

项目维护者已确认 A2HTestAgentSkills 和 CodeSearch 具有本项目所需的分发许可。本文件记录采用的固定版本、保留范围与 LRTA 适配方式；上游文件中的版权和许可声明保持原样，不另行指定第三方许可证。

## A2HTestAgentSkills

| 项目 | 内容 |
| --- | --- |
| 上游 | `https://gitcode.com/darwin_gui_test_agent/A2HTestAgentSkills.git` |
| 固定提交 | `e8ae27cdefb9ef6fd5081eab04e3ad646c4e7a0a` |
| 包内路径 | `src/large_repo_test_agent/integrations/_vendor/a2h/` |
| 保留内容 | `source-locator/SKILL.md`、`scripts/source_locator.py`、`scripts/ledger_writer.py` |
| 内容校验 | 三个原始文件逐字保留，逐文件 SHA-256 记录在包内 `manifest.json` |

LRTA 使用原始入口的 `ledger-init`、`batch-append` 与 `mark-unmatched`。原始 Skill 中提到的全仓解析、校准和其他流水线不属于当前集成的子集。手工用例转换、分页源码访问、增量决策与验收由 LRTA 自身实现，详见 [A2H 适配](docs/a2h-integration.md)。

更新原始文件通过 `scripts/vendor_a2h.py` 显式执行，同时审查来源提交、文件哈希和适配测试；不在运行过程中修改固定能力包。

## CodeSearch

| 项目 | 内容 |
| --- | --- |
| 上游 | `https://gitcode.com/OpenHarmonyToolkitsPlaza/codesearch.git` |
| 固定提交 | `5731f61c618ef522a667db5577df1d1269513f38` |
| 归档 | `codesearch-0.1.0.tgz` |
| SHA-256 | `37806154bce8bc2365f885bda09dff2a9ac112f34357fe7dcaca08ce0acdc700` |
| LRTA 补丁身份 | `lrta-codesearch-20260923-v4` |
| 安装入口 | `scripts/install_codesearch.py` |

项目提供安装器、后端适配、受控补丁与测试。上游归档、Node 依赖、源码副本和生成关系库由使用者本地安装或构建，不包含在 Python 发行包中。安装器固定提交与归档哈希；补丁仅应用到经过校验的文件。补丁范围与运行机制见 [CodeSearch 后端](docs/codesearch.md)。

## Lucide 图标

| 项目 | 内容 |
| --- | --- |
| 上游 | `https://github.com/lucide-icons/lucide` |
| 固定版本 | `0.468.0` |
| 原始路径 | `icons/<名称>.svg` |
| 项目路径 | `.claude/skills/lrta-case-graph/assets/icons/` |
| 许可证 | ISC，原文见随附的 [LICENSE](.claude/skills/lrta-case-graph/assets/icons/LICENSE) |

图谱 Skill 随附所用 SVG 及来源说明，并将它们复制到离线交付目录。原有版权声明保留；页面不从 CDN 加载图标或字体。Python wheel 使用现有 Skill 资源规则包含这些文件，安装后位于 `large_repo_test_agent/_skills/lrta-case-graph/assets/icons/`。

## 其他依赖

Python 包运行依赖声明于本目录的 `pyproject.toml`，由 SUITE 根 `pyproject.toml` 的 `lrta` 依赖组引入，统一使用根 `uv.lock` 和 `.venv`。Node.js、npm、Git 和 Claude Code 来自用户环境。模型服务、认证和可选网关由用户配置，不随本项目分发。
