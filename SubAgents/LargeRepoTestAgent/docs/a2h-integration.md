# A2H 手工用例绑定适配

LRTA 提供索引、CodeSearch、局部关系、源码窗口与任务恢复；模型按照 LRTA 手工用例协议和 A2H 原始源码锚定规则完成绑定。输入转换、逐测试点完整性和补查控制由 LRTA 实现，不宣称这是上游已有手工绑定流程的原样迁移。

## 固定能力包

`integrations/_vendor/a2h/` 从提交 `e8ae27cdefb9ef6fd5081eab04e3ad646c4e7a0a` 精选三个原始文件：

- `skills/source-locator/SKILL.md`：源码理解、锚点和置信度规则。
- `skills/source-locator/scripts/source_locator.py`：原始台账入口。
- `skills/source-locator/scripts/ledger_writer.py`：台账实现。

只支持本流程使用的 `ledger-init`、`batch-append` 和 `mark-unmatched`。原始入口采用按命令延迟导入，保留的源码中提及其他命令不代表相应模块已集成。三个原始文件逐字保留并核对哈希，公开分发依据仍见 [第三方说明](../THIRD_PARTY.md)。

适配 Skill 的来源目录为 `.claude/skills/`，wheel 中安装到包内 `_skills/`。运行时复制原始 Skill 和绑定适配到任务插件，不再从调用者当前目录查找，也不需要相邻 A2H 仓库。

## 入口

```bash
lrta --config configs/my-repo.local.yaml a2h prepare \
  --cases /path/to/manual-cases.json --case CASE-001 --id binding-001
lrta --config configs/my-repo.local.yaml a2h retrieve binding-001
lrta --config configs/my-repo.local.yaml a2h run binding-001
```

`prepare` 固定输入和插件，`retrieve` 不调用模型；`run` 未见首包时自动检索。`run` 的模型、启动器和权限使用用户配置，并支持 CLI 覆写。宿主在 `<runtime_dir>/a2h/<任务ID>/` 运行，准备和执行可以从不同目录发起。

模型必须实际调用 `lrta-a2h:a2h-case-binding` 和 `lrta-a2h:source-locator`。程序验证成功的 Skill 调用、实际权限模式、原始要求、证据来源和引用；然后调用原始台账脚本保存锚点。报告记录 `host_configuration` 和实际 `permission_mode`。

## 输出边界

每条任务保存 `case.json`、`manifest.json`、初始检索材料、`decisions.json`、检查点、`bindings.json`、`source_locator/code_anchor_index.json` 与 `report.json`。原始用例和源码保持只读。

绑定完整性以原始前置条件成立为假设。环境条件、独立语义正确性和设备行为仍标记未验证；有缺口不报完整，重复无进展保存可恢复检查点。批量计时与续跑见 [批量绑定](a2h-batch.md)。

本入口不提供锚点校准、用例修订、设备执行或额外模型终审。调用方可消费绑定与证据输出继续自己的流程。
