# 新增预设场景：安卓逻辑 → KMP(包含功能E2E测试)

## Context
用户需要在现有 `android-to-kmp` (4节点，开发自研) 的基础上，新增一个包含功能E2E测试的预设场景。新场景在原有4个节点之后追加3个功能集成测试节点，共7个节点。

## 节点设计

### 开发自研阶段（原有4节点）
| # | ID | 名称 | Skill | 说明 |
|---|-----|------|-------|------|
| 1 | `analyze` | 需求分析 | `android-project-analyst-team` | 7角色并行分析 |
| 2 | `migrate` | 方案设计 & 迁移实现 | `android-to-kmp-migrator-team` | 10角色流水线迁移 |
| 3 | `validate` | 测试执行 & 验证 | `kmp-test-validator-team` | 9角色验证管道（开发自研） |
| 4 | `report` | 报告生成 & 自主修复 | — | 开发自研报告 |

### 功能集成测试阶段（新增3节点）
| # | ID | 名称 | Skill/SubAgent | 说明 |
|---|-----|------|----------------|------|
| 5 | `e2e-case-gen` | E2E用例生成 | — (通用LLM) | 基于需求和迁移结果，生成功能集成测试用例 |
| 6 | `e2e-case-run` | E2E用例执行 | `AutoTestAgent` | 在目标设备上执行E2E功能测试 |
| 7 | `e2e-report` | E2E测试报告 | — (通用LLM) | 汇总E2E测试结果，生成测试报告 |

## 修改文件

### 唯一修改：`Platform/backend/config/scenarios.yaml`

在 `android-to-kmp` 场景之后、`mixed` 场景之前，新增 `android-to-kmp-e2e` 场景：

```yaml
- id: android-to-kmp-e2e
  name: "安卓逻辑 → KMP(包含功能E2E测试)"
  icon: "⚙️→🧪"
  color: "#7B1FA2"
  description: "Android到KMP迁移 + 功能E2E集成测试（开发自研→用例生成→用例执行→报告生成）"
  category: "逻辑转换"
  pipeline:
    nodes:
      # --- 开发自研阶段 ---
      - analyze (同原场景)
      - migrate (同原场景)
      - validate (同原场景)
      - report (同原场景)
      # --- 功能集成测试阶段 ---
      - e2e-case-gen (新)
      - e2e-case-run (新, AutoTestAgent)
      - e2e-report (新)
```

**无需修改其他文件**：
- 后端模型（Pydantic）已通用支持任意节点结构
- 前端组件（PipelineFlow、NodeLogList、ScenarioCard）均基于通用节点渲染
- ScenarioService 自动加载 YAML 中新场景

## 验证
1. 重启后端服务，访问 `GET /api/scenarios` 确认返回 6 个场景
2. 前端场景选择页面确认新场景卡片正确显示（7个节点可视化）
3. 模拟启动任务确认 7 个节点的流水线正确初始化
