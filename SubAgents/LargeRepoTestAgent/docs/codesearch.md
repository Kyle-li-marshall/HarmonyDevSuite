# CodeSearch 后端维护

本项目通过 CLI 建库，通过 MCP 查询 BM25 与关系上下文，不使用手工导入的搜索结果替代真实后端。未配置 embedding 服务，也不提供向量语义搜索。候选命中必须映射到本地实体，随后校验源码哈希并读取正文；Graph 边始终保留提取来源和候选状态。

上游来自 `OpenHarmonyToolkitsPlaza/codesearch`，固定提交为 `5731f61c618ef522a667db5577df1d1269513f38`，归档为 `codesearch-0.1.0.tgz`，SHA-256 为 `37806154bce8bc2365f885bda09dff2a9ac112f34357fe7dcaca08ce0acdc700`。安装入口是 `scripts/install_codesearch.py`，本地补丁身份为 `lrta-codesearch-20260923-v4`。版本固定用于复现，不表示该发行包是上游最新版。

补丁位于 `src/large_repo_test_agent/backends/codesearch_patches.py`。已覆盖小模块解析线程提前终止、Java 调用边源 ID 不一致、大文件解析上限、批量数组追加导致的栈溢出，以及查询结果与数据库连接的释放顺序。补丁按已知文件哈希应用，未知版本拒绝自动修改；升级后不能直接续用旧补丁构建的库。

v4 的资源管理代码位于同目录的 `codesearch_lifecycle.js`，由补丁工具注入固定版本的适配器。连接关闭等待查询、结果读取和列信息读取完成；多语句结果作为一组管理，所有结果不再使用后才释放底层拥有者；数据库关闭先等待关联连接退出。重复关闭复用同一 Promise，`closeKuzu` 的关闭错误不再被吞掉。建库日志会记录结果释放、连接关闭和数据库关闭阶段。

已安装且文件哈希匹配的 v3 可原地升级，不需要重新下载依赖：

```bash
../../.venv/bin/python -m large_repo_test_agent.backends.codesearch_patches .tools/codesearch/node_modules/codesearch
```

升级实现后先执行 `index build`，再执行 `backend build --mode single`。本地索引包含实现指纹，不能只执行 `index verify` 后直接重建后端，也不能修改清单绕过版本检查。升级不删除旧任务和失败日志。

建库使用受控源码副本和隔离 HOME，避免上游修改被测仓库。正常退出后还会启动独立只读进程，检查 File、Function、Class、Method 四类全文索引以及关系计数。只有检查通过才发布后端指针；失败写入 `failed.json` 和日志，不把原生崩溃或工具超时转换成成功。

回归入口为 `bash scripts/check.sh --codesearch`。这些测试在临时合成仓库上检查建库、搜索、关系、行号映射、多模块、增量、连接释放和失败不发布。Telegram 当前库另用 `bash scripts/check_telegram_codesearch.sh` 检查，脚本会先确认后端，再提取真实 UID，搜索失败就停止，不继续执行空 UID 查询。

生命周期回归位于 `tests/integration/test_codesearch_lifecycle.py`，使用临时内存数据库，不读取业务仓库。覆盖多语句后续结果失效、读取期间释放结果、数据库退出与异步读取竞态等问题。目标仓库的全量构建和运行行为仍需独立验证。

仍存在的边界包括大方法文本覆盖不完整、同名符号的候选消歧限制、静态关系不能确认运行时行为，以及本地目录库和后端库的重复存储。不能由小样例通过推导千万行容量或业务关系准确率。

第三方归档和 `node_modules` 只放在被忽略的 `.tools/`，不进入 Python 发行包。来源、固定版本和分发方式见 [第三方说明](../THIRD_PARTY.md)。模型服务与数据访问范围由使用者配置。
