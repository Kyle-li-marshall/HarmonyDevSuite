# 执行进度

> 本文件由 AI 自动维护，记录迁移流程的逐步执行状态。
> 每个步骤执行前必须检查本文件，只允许执行当前第一个未完成步骤。
> 每个步骤启动前必须按 I/O 契约（见 execution.md "阶段 I/O 契约"章节）Read 输入文件，完成后将产出写入输出文件。

## 元信息

| 字段 | 值 |
|------|-----|
| 模块名 | <模块名> |
| 场景 | android-migration / pure-harmony |
| 创建时间 | <YYYY-MM-DD HH:mm> |
| 最后更新 | <YYYY-MM-DD HH:mm> |

## 当前步骤

**S00** — 输入就绪检查 [running]

## 进度表

| ID | 步骤 | 状态 | 输入 | 产出 | 备注 |
|----|------|:----:|------|------|------|
| S00 | 输入就绪检查 | ▶ | — | progress.md | |
| S01 | C1 需求确认 | ⬜ | task-info.md | resource-map.yaml, progress.md | |
| S02 | /platform-migration-reference | ⬜ | project-profile.yaml, task-info.md, architecture-cognition.md | reference/全套 | |
| S03 | C2 参考信息质量验收 | ⬜ | quality-checklist.md | progress.md | |
| S04 | 方案设计 Q1-Q6 + V1-V8 自检 | ⬜ | architecture.md, constraints.md, view_tree.json, gap-analysis.md, harmony.md, resource-map.yaml | 技术方案.md | |
| S05 | C3 方案验收确认 | ⬜ | 技术方案.md | progress.md | |
| S06 | C4 骨架→完善确认 | ⬜ | 技术方案.md(Q5) | 技术方案.md(如修订) | |
| S07 | C5 拆分计划+生码锚点确认 | ⬜ | 技术方案.md, view_tree.json | 技术方案.md(锚点完善), progress.md | |
| S08 | 加载 /arkui-codegen-plus | ⬜ | arkui-codegen-plus references | (加载到窗口) | |
| S09 | Phase 1 UI 骨架生成 | ⬜ | view_tree.json, ui-mapping.md, 技术方案.md(Q2) | .ets骨架文件, progress.md | |
| S10 | UI 确认 + Phase 1→2 过渡 | ⬜ | .ets骨架文件清单, 源端代码 | 源端方法对照表, progress.md | |
| S11 | Phase 2 逻辑补全 | ⬜ | 技术方案.md(锚点), resource-map.yaml, architecture.md锚点, 源码锚点 | .ets完整文件, 变更摘要+偏离记录, progress.md | 每模块前置加载→生码→check→build |
| S12 | /arkts-code-check | ⬜ | .ets文件 | review_report.md | |
| S13 | /harmony-build + /harmony-fix | ⬜ | .ets文件, project-profile.yaml | build logs, .ets修复(如有) | |
| S14 | L2 方案符合性复核 | ⬜ | 技术方案.md, 变更摘要+偏离记录 | progress.md | |
| S15 | L3 功能与回归验证 | ⬜ | .ets文件 | (人工验证) | |
| S16 | E1-E6 执行验收自检 | ⬜ | 变更摘要+偏离记录, build logs, 技术方案.md | progress.md | |
| S17 | C6 验证补充 | ⬜ | progress.md | progress.md | |
| S18 | C7 交付确认 | ⬜ | 技术方案.md, resource-map.yaml, 源端方法对照表, review_report.md, build logs | 交付报告.md, progress.md | |

## 回退记录

| 时间 | 从 | 回退到 | 原因 |
|------|-----|--------|------|
| (暂无) | | | |
