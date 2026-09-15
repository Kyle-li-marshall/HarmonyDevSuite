"""多设备用例级 HTML 报告生成。

每条多设备用例执行结束后，在用例报告目录（plan.json 所在目录）生成
``index.html``：终局结论、已执行段明细（设备、步骤、结果、原因、段报告
链接）与未执行段。平台"查看报告"（get_case_html 取 case 目录第一个
HTML）将直接命中本页，段链接以相对路径指向各段时间戳目录内的报告。
"""

from __future__ import annotations

import html
import os

from AutoTest.common.logger import logger
from AutoTest.multi_device.plan import MultiDevicePlan, load_plan
from AutoTest.multi_device.screenshots import list_all_screenshots

CASE_INDEX_FILENAME = "index.html"

_STYLE = """
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; margin: 0; padding: 20px; background-color: #f5f5f5; }
.container { max-width: 1100px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
h1 { color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; font-size: 22px; }
h2 { color: #333; font-size: 17px; margin-top: 28px; }
.meta-info { background-color: #f9f9f9; padding: 15px; border-radius: 5px; margin-bottom: 20px; color: #666; font-size: 14px; line-height: 1.8; }
.conclusion { padding: 14px 18px; border-radius: 6px; margin: 18px 0; font-size: 15px; }
.conclusion.pass { background-color: #e8f5e9; color: #2e7d32; border-left: 4px solid #4CAF50; }
.conclusion.fail { background-color: #ffebee; color: #c62828; border-left: 4px solid #F44336; }
table { width: 100%; border-collapse: collapse; margin-top: 12px; }
th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #eee; font-size: 13px; vertical-align: top; }
th { background-color: #f5f5f5; font-weight: 600; color: #333; }
tr:hover { background-color: #fafafa; }
.steps { max-width: 420px; white-space: pre-wrap; word-break: break-word; }
.reason { max-width: 260px; color: #c62828; white-space: pre-wrap; word-break: break-word; }
.muted { color: #999; }
.status-badge { display: inline-block; padding: 3px 10px; border-radius: 12px; color: white; font-weight: bold; font-size: 12px; }
.status-pass { background-color: #4CAF50; }
.status-fail { background-color: #F44336; }
.status-unknown { background-color: #FF9800; }
.status-skipped { background-color: #9E9E9E; }
.report-link { display: inline-block; padding: 5px 10px; background-color: #2196F3; color: white; text-decoration: none; border-radius: 4px; font-size: 12px; }
.report-link:hover { background-color: #1976D2; }
.no-report { color: #999; font-size: 12px; }
"""


def _find_first_html(directory: str, base_dir: str) -> str:
    """递归查找 directory 下第一个 HTML，返回相对 base_dir 的 ./ 路径。"""
    if not directory or not os.path.isdir(directory):
        return ""
    for root, _dirs, files in os.walk(directory):
        for name in sorted(files):
            if name.endswith(".html"):
                rel = os.path.relpath(os.path.join(root, name), base_dir).replace("\\", "/")
                return "./" + rel
    return ""


def _result_badge(result: str) -> str:
    if result == "PASS":
        return '<span class="status-badge status-pass">通过</span>'
    if result == "FAIL":
        return '<span class="status-badge status-fail">不通过</span>'
    return '<span class="status-badge status-unknown">未知</span>'


def _segment_rows(plan: MultiDevicePlan, case_dir: str) -> str:
    rows = []
    dash = '<span class="muted">-</span>'
    for seg in plan.executed:
        latest = seg.latest_attempt()
        result = latest.result if latest else "UNKNOWN"
        badge = _result_badge(result)
        reason = html.escape((latest.reason if latest else "") or "")
        if reason and result == "PASS":
            reason = ""
        reason_html = reason if reason else dash
        seg_link = (
            _find_first_html(latest.attempt_dir, case_dir) if latest else ""
        )
        link_html = (
            f'<a href="{seg_link}" target="_blank" class="report-link">段报告</a>'
            if seg_link
            else '<span class="no-report">无报告</span>'
        )
        shots = latest.screenshot_count if latest else 0
        time_range = ""
        if latest and latest.start_time and latest.end_time:
            time_range = f"{html.escape(latest.start_time)} ~ {html.escape(latest.end_time)}"
        time_html = time_range if time_range else dash
        rows.append(
            "<tr>"
            f"<td>{html.escape(seg.id)}</td>"
            f"<td>{html.escape(seg.device)}</td>"
            f'<td class="steps">{html.escape(seg.steps)}</td>'
            f"<td>{badge}</td>"
            f'<td class="reason">{reason_html}</td>'
            f"<td>{time_html}</td>"
            f"<td>{shots}</td>"
            f"<td>{link_html}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _pending_rows(plan: MultiDevicePlan) -> str:
    if not plan.pending:
        return ""
    rows = []
    for seg in plan.pending:
        rows.append(
            "<tr>"
            f"<td>{html.escape(seg.id)}</td>"
            f"<td>{html.escape(seg.device)}</td>"
            f'<td class="steps">{html.escape(seg.steps)}</td>'
            "</tr>"
        )
    return (
        "<h2>未执行段（用例提前终止）</h2>"
        "<table><thead><tr><th>段ID</th><th>设备</th><th>计划步骤</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def render_case_index(plan: MultiDevicePlan, case_dir: str) -> str:
    """渲染多设备用例级 index.html 内容。"""
    esc = html.escape
    if plan.conclusion is not None:
        cls = "pass" if plan.conclusion.status == "PASS" else "fail"
        conclusion_html = (
            f'<div class="conclusion {cls}">终局结论：'
            f'{_result_badge(plan.conclusion.status)} '
            f'{esc(plan.conclusion.reason)}</div>'
        )
    else:
        conclusion_html = (
            '<div class="conclusion fail">终局结论：'
            '<span class="status-badge status-unknown">未产生终局结论</span> '
            '用例在规划或执行阶段异常终止，详见 plan.json 与 planner-rounds/</div>'
        )

    total_shots = sum(len(list_all_screenshots(a.attempt_dir)) for s in plan.executed for a in s.attempts)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>多设备用例报告 - {esc(plan.case_name)}</title>
<style>{_STYLE}</style>
</head>
<body>
<div class="container">
    <h1>📱 多设备协同用例报告</h1>
    <div class="meta-info">
        <div><strong>用例名称:</strong> {esc(plan.case_name)}</div>
        <div><strong>协同设备（设备即角色，预登录）:</strong> {esc('、'.join(plan.devices))}</div>
        <div><strong>计划版本:</strong> v{plan.version}　<strong>已执行段:</strong> {len(plan.executed)}　<strong>截图总数:</strong> {total_shots}</div>
        <div><strong>用例原文:</strong> {esc(plan.test_steps)}</div>
    </div>
    {conclusion_html}
    <h2>已执行段明细</h2>
    <table>
        <thead><tr><th>段ID</th><th>设备</th><th>步骤</th><th>结果</th><th>原因</th><th>起止时间</th><th>截图数</th><th>操作</th></tr></thead>
        <tbody>{_segment_rows(plan, case_dir)}</tbody>
    </table>
    {_pending_rows(plan)}
    <p class="muted">证据文件：plan.json（分段计划唯一事实）、planner-rounds/（每轮 Planner 决策）、segments/&lt;段ID&gt;/（段报告与全量截图链）</p>
</div>
</body>
</html>"""


def write_case_index(plan_path: str) -> str | None:
    """按 plan.json 生成用例级 index.html，返回文件路径；失败返回 None。"""
    try:
        plan = load_plan(plan_path)
    except Exception as e:  # noqa: BLE001 - 报告生成是尽力而为
        logger.warning(f"[MultiDeviceReport] 读取 plan.json 失败，跳过用例报告: {e}")
        return None
    case_dir = os.path.dirname(os.path.abspath(plan_path))
    index_path = os.path.join(case_dir, CASE_INDEX_FILENAME)
    try:
        with open(index_path, "w", encoding="utf-8") as f:
            f.write(render_case_index(plan, case_dir))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[MultiDeviceReport] 写入用例报告失败: {e}")
        return None
    logger.info(f"[MultiDeviceReport] 用例报告已生成: {index_path}")
    return index_path
