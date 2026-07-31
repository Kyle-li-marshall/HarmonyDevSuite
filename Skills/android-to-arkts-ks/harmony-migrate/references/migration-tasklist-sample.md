# 迁移任务列表

> 按模块依赖顺序排列，自底向上迁移。
> **每条任务必须以"使用harmony-migrate迁移"开头**，这是发送给 Agent 的待办事项，防止上下文压缩后模型忘记应使用哪个 Skill 执行。
> 存放位置：`$HARMONY_REPO/.harmony_migrate/migration-tasklist.md`

## 任务列表

1. 使用harmony-migrate迁移 <模块1> 模块（无上游依赖）
2. 使用harmony-migrate迁移 <模块2> 模块（依赖 <模块1>）
3. 使用harmony-migrate迁移 <模块3> 模块（依赖 <模块1>）
...

## 执行状态

| # | 模块 | 状态 |
|---|------|:----:|
| 1 | <模块1> | ⬜ |
| 2 | <模块2> | ⬜ |
| 3 | <模块3> | ⬜ |
...