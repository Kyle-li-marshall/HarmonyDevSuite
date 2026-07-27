# HarmonyAINativeSUITE 问题清单

> 来源：`docs/engineering-assessment-2026-07-23.md`  
> 关联方案：`docs/progressive-remediation-plan-2026-07-23.md`  
> 最后审计：2026-07-27
> 维护规则：每完成一个步骤，更新对应问题为「进行中/已关闭」并指向可重复执行的测试、检查脚本或文档证据；提交后可再补 commit。

## 优先级定义

- **P0 / 发布阻断**：扩大使用范围前必须处理，可能导致任意文件修改、密钥泄漏或任务事实错误。
- **P1 / 近期处理**：持续开发会快速放大成本，或在重启、并发、安装时造成高概率故障。
- **P2 / 计划治理**：不立即阻断本地使用，但应进入明确迭代。

## 问题清单

| ID | 优先级 | 标题 | 处理步骤 | 状态 |
| --- | --- | --- | --- | --- |
| SEC-01 | P0 | 高权限 API 无认证，且默认允许任意跨域调用 | 步骤 0、步骤 2 | 已关闭 |
| SEC-02 | P0 | Skill/SubAgent 路径解析可逃逸允许目录 | 步骤 1 | 已关闭 |
| SEC-03 | P0 | 密钥写入受 Git 跟踪的运行时配置 | 步骤 3、12 | 已关闭（当前树由 `scripts/scan_secrets.py` 约束；历史密钥仍须独立轮换/清理） |
| REL-01 | P1 | 运行时状态是类级全局字典 | 步骤 5、步骤 8 | 已关闭（`TaskRuntimeRegistry` 统一持有任务、进程、端口和设备流；容器隔离测试覆盖） |
| REL-02 | P1 | 任务 JSON 无锁、非原子覆盖 | 步骤 5、步骤 8 | 已关闭（revision、锁、fsync、原子替换和并发反例已覆盖） |
| REL-03 | P1 | 重启恢复会伪造终态 | 步骤 5 | 已关闭（缺少完成证据的运行任务恢复为 `interrupted`） |
| REL-04 | P1 | 缺少受控关闭和后台任务监督 | 步骤 6 | 已关闭（主流程及 AgentStatus、HomeGraph、设备、Vibe 边缘入口纳入 Supervisor） |
| BUILD-01 | P1 | Python 和安装入口互相冲突 | 步骤 4 | 已关闭 |
| TEST-01 | P1 | 没有统一测试命令和 CI | 步骤 4 | 已关闭 |
| ARCH-01 | P1 | 四个超大热点承载过多变化原因 | 步骤 7、9、10 | 进行中（旧 `AgentRunner` 和场景执行服务已删除，`PipelineService` 已收缩为静态任务 Facade；`routes/tasks.py` 与 `PipelineRunView.vue` 仍待继续拆分） |
| ARCH-02 | P1 | 依赖方向倒置 | 步骤 7 | 已关闭（生产 Router 经 `ApplicationContainer` 注入，导入/双容器反例覆盖） |
| ARCH-03 | P1 | 存在并行且不一致的「空间站」模型 | 步骤 8、9 | 已关闭（`FileTaskRepository`、`TaskDirectoryService` 与 RuntimeRegistry 分别成为持久化/目录/运行句柄唯一 owner） |
| ASYNC-01 | P1 | 异步 API 中包含阻塞和无界操作 | 步骤 3（上传）、步骤 6 | 已关闭（上传有界流式处理，生产子进程与后台任务由 Supervisor 回收） |
| FE-TEST-01 | P2 | 前端源码字符串测试与脆弱大视图 | 步骤 4、步骤 10 | 已关闭（组件/composable 行为测试及 Playwright 通用/特殊流程 E2E 与视觉基线） |
| FE-PERF-01 | P2 | 全量注册 Element Plus 与大首包 | 步骤 10 | 已关闭（Element Plus 按需导入、路由级拆包，构建产物受既定 gzip 门槛验收） |
| REPO-01 | P2 | 二进制和重复资料直接进入 Git | 步骤 11、独立运维 | 待处理（两套 `harmonyos_references` 实体目录仍分别保留；27 个 JAR 及其他二进制仍直接进入 Git） |
| SUPPLY-01 | P2 | 运行时下载依赖缺少固定版本与校验 | 本轮明确不做 | 不处理 |
| GOV-01 | P2 | 根项目没有许可证 | 步骤 12 | 已关闭（完整 Apache-2.0、NOTICE 与单一版本元数据由 `scripts/check_release.py` 做最小一致性校验） |
| DOC-01 | P2 | 文档与实现不一致 | 步骤 0、步骤 4、步骤 12 | 已关闭（README 能力摘要和 `docs/capability-matrix.md` 由 23 个场景 YAML 生成校验） |

## 本轮明确不做

参见方案 §3.1 与 §3.2：动态流程、Artifact 抽象、SQLite 迁移、Skill/工具版本锁、Command 白名单、远程 Agent attach、人工暂停/输入等均不在本轮范围。

## 状态流转

- **待处理**：尚未开始。
- **进行中**：对应步骤已开始，但尚有可验证的工程责任未移除。
- **已关闭**：对应根因已修复，且存在可重复执行的回归测试或检查脚本。
- **不处理**：本轮明确不做，待未来触发条件出现。
