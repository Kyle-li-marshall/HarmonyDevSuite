# 手工用例格式

推荐使用 `lrta.cases/v1`。每条用例保留稳定的 ID、原始步骤、前置条件和测试点；原始 JSON 不由绑定流程修改。

```json
{
  "schema": "lrta.cases/v1",
  "cases": [
    {
      "id": "TASK-001",
      "domain": "任务管理",
      "title": "完成任务后更新状态",
      "preconditions": ["控制器使用有效的存储与展示实例。"],
      "steps": ["调用 TaskController.complete(\"task-1\")。"],
      "query_hints": ["TaskController complete", "TaskStore isCompleted"],
      "test_points": [
        {
          "id": "TASK-001/TP-1",
          "description": "完成操作将指定任务保存为已完成。",
          "expected": "TaskStore.isCompleted(\"task-1\") 返回 true。"
        }
      ]
    }
  ]
}
```

| 字段 | 约定 |
| --- | --- |
| `cases` | 非空数组 |
| `id` | 非空字符串，文件内唯一，不超过 200 字符 |
| `title` | 非空标题 |
| `domain` | 可选业务域；用于组织测试点 |
| `preconditions` | 前置条件数组；推荐保留可读原文，不提前把环境假设当作源码事实 |
| `steps` | 操作数组；元素为字符串，或包含 `action` 字符串的对象 |
| `query_hints` | 可选字符串数组；提供业务词、已知符号等线索，不等同于绑定答案 |
| `test_points` | 非空数组；每项有唯一 `id` 与非空 `description` |
| `test_points[].expected` | 推荐填写具体预期字符串；省略时沿用描述 |
| `expected_results` | 可选用例级预期数组，同样进入完整性要求 |

也支持 `normalized_manual_cases/v1`：用例 ID 为 `manual_case_id`、操作数组为 `actions`、测试点 ID 为 `test_point_id`；其他常用字段一致。业务平台的其他结构需要先转换，不能只改 schema 名称来跳过输入整理。

程序将测试点、操作、用例级预期与前置转换为固定要求。模型可以拆分复合断言，但不能删减原始分母。前置可能被分类为源码要求或需外部确认的环境假设；完整绑定始终以这些假设成立为条件。

完整示例见 [manual_cases.json](../examples/task-board/manual_cases.json)。这类输入测试点数量与后续模型拆出的子断言数量是两种口径，报告中不要混用。
