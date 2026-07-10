# 流水线节点边界防护 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 阻止 `diff-analyze` 越界修改目标源码或执行迁移构建，并确保完成分析后才进入 `incremental-migrate`。

**Architecture:** 新增独立 `NodeBoundaryService` 负责目标源码快照、差异和命令违规检测；`PipelineService` 负责为单节点构造边界 Prompt，并在分析节点执行前后调用门禁。违规时沿用现有节点/任务失败广播，不自动回滚文件。

**Tech Stack:** Python 3.12、asyncio、Pydantic 模型、unittest、SHA-256 文件摘要。

---

### Task 1: 节点边界服务

**Files:**
- Create: `Platform/backend/services/node_boundary_service.py`
- Create: `Platform/backend/tests/test_node_boundary_service.py`

- [ ] **Step 1: 写失败测试**

测试目标源码新增、修改、删除都能被发现，`build/`、`.a2c/` 和 `test_pipeline_outputs/` 被忽略；日志中的 Gradle build/publish、ohpm、hvigor 被识别为分析阶段越权命令。

- [ ] **Step 2: 验证测试因模块不存在而失败**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_node_boundary_service -v`

Expected: `ModuleNotFoundError`。

- [ ] **Step 3: 实现最小服务**

```python
class NodeBoundaryService:
    def snapshot_target_sources(self, target_root: Path) -> dict[str, str]: ...
    def changed_files(self, before: dict[str, str], after: dict[str, str]) -> list[str]: ...
    def forbidden_analysis_command(self, line: str) -> str | None: ...
```

快照包含源码、Gradle/TOML/JSON5 配置，排除构建、缓存、VCS 和任务输出目录。

- [ ] **Step 4: 运行测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_node_boundary_service -v`

Expected: 全部 PASS。

### Task 2: 单节点 Prompt 裁剪

**Files:**
- Modify: `Platform/backend/services/pipeline_service.py`
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`

- [ ] **Step 1: 写失败测试**

调用 `_build_node_scoped_prompt`，断言 `diff-analyze` 不包含用户全流程中的 Phase 2 执行段，保留功能选择块，并包含 `CURRENT NODE EXECUTION BOUNDARY`、禁止源码修改和禁止构建命令。

- [ ] **Step 2: 验证失败**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_pipeline_node_boundary -v`

Expected: 缺少 `_build_node_scoped_prompt`。

- [ ] **Step 3: 实现 Prompt 构造并接入 `_run_single_e2e_node`**

```python
generated = runner.build_e2e_prompt([node], android_path, target_path, output_path)
selection = runner._feature_selection_block(full_prompt or "")
return generated + boundary + selection
```

所有 KMP 单节点使用系统生成的单节点 Prompt；`diff-analyze` 增加只读与禁止构建规则。

- [ ] **Step 4: 运行测试**

Expected: 全部 PASS。

### Task 3: 分析阶段硬门禁

**Files:**
- Modify: `Platform/backend/services/pipeline_service.py`
- Modify: `Platform/backend/tests/test_pipeline_node_boundary.py`

- [ ] **Step 1: 写失败异步测试**

Fake runner 在 `diff-analyze` 中修改 `composeApp/src/...kt` 时，断言节点和任务失败且错误包含路径；只写任务分析产物时正常完成；输出 `./gradlew assembleDebug` 时立即记录 `analysis_phase_command_violation`。

- [ ] **Step 2: 验证失败**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_pipeline_node_boundary -v`

Expected: 分析节点仍被标记完成。

- [ ] **Step 3: 在 `_run_single_e2e_node` 前后接入快照和日志检测**

违规时调用 `_complete_node(...FAILED...)`，设置 `task.status=FAILED`、`ended_at`，广播 `task_failed`，并抛出受控异常阻止后续 migrate。

- [ ] **Step 4: 运行节点边界和小 loop 回归**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest tests.test_pipeline_node_boundary tests.test_pipeline_migrate_validate_loop -v`

Expected: 全部 PASS。

### Task 4: 全量验证和重启

**Files:**
- Verify only.

- [ ] **Step 1: 运行完整测试**

Run: `cd Platform/backend && ../../.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`

Expected: 全部 PASS。

- [ ] **Step 2: 静态编译和 diff 检查**

Run: `cd Platform/backend && ../../.venv/bin/python -m py_compile services/node_boundary_service.py services/pipeline_service.py && git diff --check`

Expected: 退出码 0。

- [ ] **Step 3: 无活动任务时重启 21002 后端**

确认没有 `running` 任务后重启，避免中断流水线。
