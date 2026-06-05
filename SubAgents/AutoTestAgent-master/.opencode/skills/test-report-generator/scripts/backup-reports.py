import json
import sys
import os
import shutil
import glob
import argparse

def main():
    parser = argparse.ArgumentParser(description="备份非双方通过用例的执行报告")
    parser.add_argument("--project", required=True, help="项目名")
    parser.add_argument("--limit", type=int, default=0, help="限制用例数量，0表示全部")
    args = parser.parse_args()

    test_set_path = f"tests/testset/{args.project}.json"
    reports_path = f"tests/testset/{args.project}_reports.json"
    backup_base = f"reports_summary/{args.project}/用例报告备份"

    with open(test_set_path, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    with open(reports_path, "r", encoding="utf-8") as f:
        reports = json.load(f)

    if args.limit > 0:
        test_cases = test_cases[:args.limit]

    os.makedirs(backup_base, exist_ok=True)

    report_map = {}
    for r in reports:
        report_map[r["uuid"]] = r

    fail_uuids = []
    for case in test_cases:
        manual = case.get("manual_result", "")
        auto = case.get("auto_result", "")
        if not (manual == "PASS" and auto == "PASS"):
            fail_uuids.append(case["uuid"])

    report_links = {}

    for uuid in fail_uuids:
        report = report_map.get(uuid)
        if not report:
            print(f"SKIP: {uuid} (无执行记录)")
            continue

        src_dir = report.get("report_dir", "")
        if not src_dir or not os.path.exists(src_dir):
            print(f"SKIP: {uuid} (目录不存在: {src_dir})")
            continue

        dest_dir = os.path.join(backup_base, uuid)
        if os.path.exists(dest_dir):
            print(f"EXISTS: {uuid}")
        else:
            shutil.copytree(src_dir, dest_dir)
            print(f"COPIED: {uuid}")

        optimize_files = []
        html_files = []
        for root, dirs, files in os.walk(dest_dir):
            for f in files:
                if f.endswith("_optimize.html"):
                    optimize_files.append(os.path.join(root, f))
                elif f.endswith(".html"):
                    html_files.append(os.path.join(root, f))

        if optimize_files:
            optimize_files.sort(key=os.path.getmtime, reverse=True)
            rel_path = os.path.relpath(optimize_files[0], os.getcwd()).replace("\\", "/")
            report_links[uuid] = rel_path
            print(f"  HTML: {rel_path}")
        elif html_files:
            html_files.sort(key=os.path.getmtime, reverse=True)
            rel_path = os.path.relpath(html_files[0], os.getcwd()).replace("\\", "/")
            report_links[uuid] = rel_path
            print(f"  HTML: {rel_path}")
        else:
            report_links[uuid] = "NO_HTML"
            print(f"  HTML: 未找到")

    print()
    print("=== 备份完成 ===")
    print(f"备份目录: {backup_base}")
    print(f"共处理: {len(fail_uuids)} 个用例")
    print()
    print("=== 报告链接映射 ===")
    for uuid, link in report_links.items():
        print(f"{uuid}|{link}")

if __name__ == "__main__":
    main()
