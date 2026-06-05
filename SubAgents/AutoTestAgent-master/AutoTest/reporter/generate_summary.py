import os
import json
import glob
import argparse
from ..logger import logger
from datetime import datetime
import re


def parse_args():
    parser = argparse.ArgumentParser(description="Generate a summary HTML report from task JSON files.")
    parser.add_argument("report_dir", nargs="?", default="reports", help="Directory containing report files")
    return parser.parse_args()


def get_task_status(events):
    for event in reversed(events):
        if event.get("event_type") == "task_end":
            content = event.get("content", "")

            # Check for error explicitly first (legacy/english check)
            if "Task completed: Error:" in content:
                return "FAIL"

            # Regex for Chinese task result
            match = re.search(r"结果\s*[:：]\s*(不?通过)", content)
            if match:
                return "PASS" if match.group(1) == "通过" else "FAIL"

    return "UNKNOWN"


def format_duration(start_str, end_str):
    if not start_str or not end_str:
        return "N/A"
    try:
        start = datetime.fromisoformat(start_str)
        end = datetime.fromisoformat(end_str)
        delta = end - start
        total_seconds = int(delta.total_seconds())
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}"
    except Exception:
        return "N/A"


def generate_summary_html(tasks, output_dir):
    html_content = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>测试任务汇总报告</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #333;
            border-bottom: 2px solid #4CAF50;
            padding-bottom: 10px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .stats {
            font-size: 16px;
            font-weight: normal;
            color: #666;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
        }
        th, td {
            padding: 12px 15px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }
        
        /* Column widths */
        th:nth-child(1) { width: 80px; } /* 状态 */
        th:nth-child(2) { width: 150px; }  /* 测试用例 */
        th:nth-child(3) { width: auto; }  /* 任务 */
        th:nth-child(4) { width: 180px; } /* 开始时间 */
        th:nth-child(5) { width: 100px; } /* 持续时间 */
        th:nth-child(6) { width: 80px; }  /* 事件数 */
        th:nth-child(7) { width: 100px; } /* 操作 */
        
        td {
            white-space: nowrap;
        }

        td:nth-child(2) {
            max-width: 150px;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        
        td:nth-child(3) {
            max-width: 500px;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        th {
            background-color: #f8f9fa;
            font-weight: 600;
            color: #333;
        }
        tr:hover {
            background-color: #f1f1f1;
        }
        .status-badge {
            display: inline-block;
            padding: 4px 8px;
            border-radius: 4px;
            color: white;
            font-weight: bold;
            font-size: 12px;
            text-transform: uppercase;
        }
        .status-pass { background-color: #4CAF50; }
        .status-fail { background-color: #F44336; }
        .status-unknown { background-color: #9E9E9E; }
        
        .link-btn {
            display: inline-block;
            padding: 6px 12px;
            background-color: #2196F3;
            color: white;
            text-decoration: none;
            border-radius: 4px;
            font-size: 14px;
            transition: background-color 0.2s;
        }
        .link-btn:hover {
            background-color: #0b7dda;
        }
        .filter-bar {
            margin-bottom: 20px;
            padding: 15px;
            background-color: #f8f9fa;
            border-radius: 5px;
            display: flex;
            gap: 15px;
            align-items: center;
        }
        .filter-btn {
            padding: 6px 12px;
            border: 1px solid #ddd;
            background: white;
            cursor: pointer;
            border-radius: 4px;
        }
        .filter-btn.active {
            background-color: #2196F3;
            color: white;
            border-color: #2196F3;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>
            测试任务汇总
            <span class="stats">
                总计: <span id="total-count">0</span> | 
                通过: <span id="pass-count" style="color: #4CAF50">0</span> | 
                失败: <span id="fail-count" style="color: #F44336">0</span>
            </span>
        </h1>
        
        <div class="filter-bar">
            <strong>筛选:</strong>
            <button class="filter-btn active" onclick="filterTable('all')">全部</button>
            <button class="filter-btn" onclick="filterTable('PASS')">通过</button>
            <button class="filter-btn" onclick="filterTable('FAIL')">失败</button>
            <button class="filter-btn" onclick="filterTable('UNKNOWN')">未知</button>
        </div>

        <table id="task-table">
            <thead>
                <tr>
                    <th>状态</th>
                    <th>测试用例</th>
                    <th>任务</th>
                    <th>开始时间</th>
                    <th>持续时间</th>
                    <th>事件数</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>
"""

    pass_count = 0
    fail_count = 0
    unknown_count = 0

    # Sort tasks by start time descending
    sorted_tasks = sorted(tasks, key=lambda x: x.get('start_time', ''), reverse=True)

    for task in sorted_tasks:
        status = task['status']
        if status == 'PASS':
            pass_count += 1
            badge_class = 'status-pass'
        elif status == 'FAIL':
            fail_count += 1
            badge_class = 'status-fail'
        else:
            unknown_count += 1
            badge_class = 'status-unknown'

        # Truncate task name to avoid layout issues
        full_task_name = task['task_name']
        display_task_name = full_task_name
        limit_number = 25
        if len(display_task_name) > limit_number:
            display_task_name = display_task_name[:limit_number] + "..."

        # Truncate test case to avoid layout issues
        test_case_limit_number = 16
        full_test_case = task['test_case']
        display_test_case = full_test_case
        if len(display_test_case) > test_case_limit_number:
            display_test_case = display_test_case[:test_case_limit_number] + "..."

        html_content += f"""
                <tr class="task-row" data-status="{status}">
                    <td><span class="status-badge {badge_class}">{status}</span></td>
                    <td title="{full_test_case}">{display_test_case}</td>
                    <td title="{full_task_name}">{display_task_name}</td>
                    <td>{task['start_time'].replace('T', ' ').split('.')[0]}</td>
                    <td>{task['duration']}</td>
                    <td>{task['event_count']}</td>
                    <td>
                        <a href="{task['html_path']}" class="link-btn" target="_blank">查看报告</a>
                    </td>
                </tr>
"""

    html_content += f"""
            </tbody>
        </table>
    </div>

    <script>
        // Update counts
        document.getElementById('total-count').textContent = '{len(tasks)}';
        document.getElementById('pass-count').textContent = '{pass_count}';
        document.getElementById('fail-count').textContent = '{fail_count}';

        function filterTable(status) {{
            const rows = document.querySelectorAll('.task-row');
            const buttons = document.querySelectorAll('.filter-btn');
            
            // Update buttons
            buttons.forEach(btn => {{
                if (btn.textContent === (status === 'all' ? '全部' : (status === 'PASS' ? '通过' : (status === 'FAIL' ? '失败' : '未知')))) {{
                    btn.classList.add('active');
                }} else {{
                    btn.classList.remove('active');
                }}
            }});

            // Filter rows
            rows.forEach(row => {{
                if (status === 'all' || row.dataset.status === status) {{
                    row.style.display = '';
                }} else {{
                    row.style.display = 'none';
                }}
            }});
        }}
    </script>
</body>
</html>
"""

    output_path = os.path.join(output_dir, "summary.html")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return output_path


def generate_summary(report_dir):
    report_dir = os.path.abspath(report_dir)

    if not os.path.exists(report_dir):
        logger.error(f"Directory '{report_dir}' does not exist.")
        return None

    logger.info(f"Scanning for JSON reports in: {report_dir}")

    tasks = []
    # Recursively find all json files
    json_files = glob.glob(os.path.join(report_dir, "**/*.json"), recursive=True)

    for json_file in json_files:
        # Skip layout json files
        if "layout" in json_file:
            continue

        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Basic validation to ensure it's a task report
            if not isinstance(data, dict) or 'events' not in data or 'task' not in data:
                continue

            task_name = data.get('task', 'Unknown Task')
            test_case = data.get('test_case', '')
            if not test_case:
                # Fallback: try to guess from file path if not present in JSON
                # Assume path is like .../test_case/timestamp.json or .../test_case/report.json
                try:
                    parent_dir = os.path.basename(os.path.dirname(json_file))
                    # If parent dir is a timestamp (digits + dashes/underscores), go up one more level
                    if re.match(r'^[\d\-_]+$', parent_dir):
                        test_case = os.path.basename(os.path.dirname(os.path.dirname(json_file)))
                    else:
                        test_case = parent_dir
                except:
                    test_case = 'Unknown'

            start_time = data.get('start_time', '')
            end_time = data.get('end_time', '')
            events = data.get('events', [])

            status = get_task_status(events)
            duration = format_duration(start_time, end_time)

            # Check if corresponding HTML file exists
            base_path = os.path.splitext(json_file)[0]
            html_path = base_path + ".html"

            if os.path.exists(html_path):
                # Calculate relative path for the link
                rel_html_path = os.path.relpath(html_path, report_dir)

                tasks.append({
                    'task_name': task_name,
                    'test_case': test_case,
                    'start_time': start_time,
                    'duration': duration,
                    'status': status,
                    'event_count': len(events),
                    'html_path': rel_html_path
                })

        except Exception as e:
            logger.warning(f"Skipping {json_file}: {e}")

    if not tasks:
        logger.info("No valid task reports found.")
        return None

    summary_path = generate_summary_html(tasks, report_dir)
    logger.info(f"Successfully generated summary report: {summary_path}")
    logger.info(f"Found {len(tasks)} tasks.")
    return summary_path


def main():
    args = parse_args()

    generate_summary(args.report_dir)


if __name__ == "__main__":
    main()
