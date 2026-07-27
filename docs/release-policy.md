# Release policy

`pyproject.toml` 中的 `[project].version` 是唯一应用版本源。Python 包元数据、
FastAPI、`/api/health`、Vite 构建注入和前端 About 均读取该值；发布 Tag 使用
`v<version>`。

发布前只执行三类治理检查：版本与 LICENSE/NOTICE 的最小一致性、从场景
YAML 生成的能力矩阵、Git 可见文件的秘密扫描。工程能否发布以完整后端
测试、前端测试/类型检查/构建以及浏览器 E2E 通过为主要门槛，不维护额外
的定制归档器或逐二进制哈希门禁。
