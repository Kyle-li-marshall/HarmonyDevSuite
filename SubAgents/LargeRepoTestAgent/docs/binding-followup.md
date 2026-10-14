# 绑定缺口补查

绑定发现缺口后，重新打开相关测试点，补充源码并复核。原始用例、已保存的源码和旧结果保留；检索层不决定最终绑定状态，手工用例由 [A2H 适配 Skill](a2h-integration.md) 消费源码并判断。

接口支持绑定阶段发起补查、按相关语句块读取与续读、按缺口调整局部图，以及共享断言和源码引用。已知文件、符号或行号时优先定向定位。

## 使用

通过 `locate <相对路径> --line <行号>` 或 `--name <符号>` 找到 UID。`find <UID> <原文>` 返回该实体内的位置提示，正式引用前仍需保存对应源码窗口。

补查文件示例：

```json
{
  "requirement_ids": ["原测试点ID"],
  "reason": "缺少收到通知后更新列表的实现",
  "exploration": {
    "reads": [{"uid": "已定位UID", "start_line": 100, "max_lines": 160, "mode": "block"}]
  }
}
```

执行 `evidence expand <任务ID> --file <补查文件>`，随后 `evidence next <任务ID>`、提交反馈并导出。需要调用关系时在 exploration 中给出 seeds 和 graph；只指定源码窗口时不额外展开图。未读完的正文通过 continuations 中的行列位置以 `mode: lines` 续读。图中未展开的候选保留在 frontier。

`require_source_checks: true` 要求 supported 结论附带 checks，包括 claim、aspect、evidence_id、start_line、end_line 和 quote。工具校验引用来源、范围和摘录。是否覆盖原测试点仍需按源码语义复核，不能用引用校验替代语义判断。

`max_context_rounds: 0`、`max_total_context_tokens: 0` 取消任务累计上限。单次交付保留窗口预算并支持续读；重复无新增信息的同一请求需要调整，新的定向请求可以继续。

## 版本与结果边界

通过 `--reuse-export` 导入旧源码片段时，必须重新校验来源；旧完成结论不继承。代码或配置变化后使用新任务和运行目录，不修改历史任务绕过检查。

补查后由消费源码的业务 Skill 复核相关测试点；手工用例适配模式仅重看受影响部分。源码引用校验、模型提交的绑定状态、独立语义审核和运行测试结果分别记录。本地复测资料可统一放入 `experiments/<实验ID>/`，运行结果写入该实验的 `outputs/`；整个实验目录被 Git 忽略，完整记录由使用者单独管理，见 [仓库管理](repository-layout.md)。
