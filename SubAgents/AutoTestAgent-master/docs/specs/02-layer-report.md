# 02 - 报告层契约（report/）

> 路径：`AutoTest/report/`。最高层，负责记录测试事件→生成 HTML/Excel/JSON/截图/视频报告。
> **依赖：仅公共层；禁止依赖执行层/驱动层。**

## 1. 文件清单与职责

| 文件 | 职责 | 来源 |
|---|---|---|
| `generator.py` | `ReportGenerator(ReporterAbs)`：事件收集 + `save_all()` 委托渲染（497 行） | 原 `reporter/generator.py` |
| `renderers.py` | HTML/Markdown/JSON 渲染：`render_html`/`render_markdown`/`render_json`（402 行） | 拆分自原 `generator.py` |
| `summary.py` | 摘要生成 `generate_summary_report()` | 原 `reporter/summary.py` |
| `__init__.py` | 导出 `ReportGenerator` | — |

## 2. 核心契约

### 2.1 ReportGenerator
```python
class ReportGenerator(ReporterAbs):
    def __init__(self, task: str, task_name: str, output_dir: str | None = None) -> None: ...
    # 实现公共层 ReporterAbs 全部抽象方法
    def save_all(self) -> dict[str, str]: ...  # 返回 {format: filepath}
```
- 实现公共层 `common.protocols.reporter.ReporterAbs` 的全部事件方法（planner_*/execute_agent_*/task_*/token_usage/verify_*）。
- 事件数据类型用公共层 `common.types.report_types`（`ReportEvent`/`EventType`/`Step`/`TimeCalculate`）。
- 黑屏标记链路：`execute_agent_do_start(is_black_screen=...)`（感知预检结果，engine 传入）写入 `Step.is_black_screen`；
  verify 层据此（及像素兜底）把黑屏步骤的视觉断言降级为 DOM 布局断言。
- DOM 布局映射：`save_screenshot` 落盘时记录截图→布局文件路径映射（`screenPath/xxx.jpeg` ↔ `layout/xxx.json`），
  `get_layout_path(screenshot_path)` 供 verify 解析黑屏步骤的 DOM 文件（`ReporterAbs` 提供默认空实现）。
- 动作后取证落盘：`execute_agent_do_end(post_action_probes=[...])`（engine 传入，执行层 `ProbeResult` 列表，
  报告层 duck-typing 访问避免反向依赖）→ `_save_post_action_probes` 把结论拼接写入 `Step.post_action_check`、
  最后一份取证快照经 `save_screenshot(prefix="post_action")` 落盘写入 `Step.post_action_screenshot_path`
  （布局同步注册进映射，供 verify `dom_assert` 并入瞬时反馈证据）。
- `planner_llm_end` 仅在 `step_content[-1]` 为 planner 步骤时回填标题/描述（黑屏/DOM 模式下 planner 轮次
  无 planner 步骤，避免覆盖其他步骤标题污染 verify 时间线过滤）。

## 3. 依赖允许
- ✅ 公共层：`common.protocols.reporter.ReporterAbs`、`common.types.report_types.*`、`common.logger`、`common.config`
- ✅ 三方：`openai`（仅类型）、`PIL`、`cv2`、`ffmpeg`
- ❌ 执行层 `execution.*`
- ❌ 驱动层 `driver.*`（如需路径协作，经 `ReportEvent.data` 字典传入）

## 4. 输出产物
- 目录：`reports/<task_name>_<timestamp>/`（或指定 `output_dir`）。
- 子目录：`screenshots/`、`videos/`、`layouts/`。
- `save_all()` 返回 `{"html": ..., "json": ..., "excel": ...}`。

## 5. 技术债（拆分目标）
- 原 `generator.py` 918 行，集事件收集+HTML+Excel+截图+视频于一身。
- 拆分：`generator.py`(收集+协调) + `html_renderer.py` + `excel_renderer.py` + `media.py`，各 ≤600 行。

## 6. 验收标准
- `report/` 内 grep `from AutoTest.(execution|driver)` 为空。
- `ReportGenerator` 通过 `isinstance(gen, ReporterAbs)` 校验。
- 拆分后各文件 ≤600 行。
- 所有 `ReporterAbs` 抽象方法均有实现。
