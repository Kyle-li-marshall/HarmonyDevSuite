import json
import sys
import argparse

def main():
    parser = argparse.ArgumentParser(description="四象限交叉分类统计")
    parser.add_argument("--project", required=True, help="项目名")
    parser.add_argument("--limit", type=int, default=0, help="限制用例数量，0表示全部")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text", help="输出格式")
    args = parser.parse_args()

    test_set_path = f"tests/testset/{args.project}.json"
    reports_path = f"tests/testset/{args.project}_reports.json"

    with open(test_set_path, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    with open(reports_path, "r", encoding="utf-8") as f:
        reports = json.load(f)

    if args.limit > 0:
        test_cases = test_cases[:args.limit]

    report_map = {}
    for r in reports:
        report_map[r["uuid"]] = r

    results = []
    for case in test_cases:
        uuid = case["uuid"]
        manual = case.get("manual_result", "")
        auto = case.get("auto_result", "")
        report = report_map.get(uuid, {})
        duration = report.get("duration_seconds", 0)
        report_dir = report.get("report_dir", "")
        analysis = case.get("analysis", "")

        key = f"{manual}-{auto}"
        classification_map = {
            "PASS-PASS": "both_pass",
            "PASS-FAIL": "false_positive",
            "FAIL-FAIL": "both_fail",
            "FAIL-PASS": "false_negative",
        }
        classification = classification_map.get(key, "unknown")

        results.append({
            "uuid": uuid,
            "case_name": case.get("case_name", ""),
            "manual_result": manual,
            "auto_result": auto,
            "duration": duration,
            "report_dir": report_dir,
            "classification": classification,
            "analysis": analysis,
        })

    total = len(results)
    both_pass = sum(1 for r in results if r["classification"] == "both_pass")
    false_positive = sum(1 for r in results if r["classification"] == "false_positive")
    both_fail = sum(1 for r in results if r["classification"] == "both_fail")
    false_negative = sum(1 for r in results if r["classification"] == "false_negative")

    consistency_rate = round((both_pass + both_fail) / total * 100, 1) if total > 0 else 0
    pass_rate = round(both_pass / total * 100, 1) if total > 0 else 0

    summary = {
        "total": total,
        "both_pass": both_pass,
        "false_positive": false_positive,
        "both_fail": both_fail,
        "false_negative": false_negative,
        "consistency_rate": consistency_rate,
        "pass_rate": pass_rate,
    }

    if args.format == "json":
        output = {"summary": summary, "cases": results}
        print(json.dumps(output, ensure_ascii=False, indent=2))

    elif args.format == "csv":
        print("uuid,case_name,manual_result,auto_result,duration,report_dir,classification")
        for r in results:
            print(f"{r['uuid']},{r['case_name']},{r['manual_result']},{r['auto_result']},{r['duration']},{r['report_dir']},{r['classification']}")
        print()
        print("total,both_pass,false_positive,both_fail,false_negative,consistency_rate,pass_rate")
        print(f"{total},{both_pass},{false_positive},{both_fail},{false_negative},{consistency_rate},{pass_rate}")

    else:
        label_map = {
            "both_pass": "双方通过",
            "false_positive": "误报",
            "both_fail": "双方不通过",
            "false_negative": "漏报",
        }
        print("=== 四象限分类统计 ===")
        print(f"总用例数: {total}")
        print(f"双方通过 (PASS/PASS): {both_pass} ({round(both_pass/total*100,1) if total else 0}%)")
        print(f"误报 (PASS/FAIL): {false_positive} ({round(false_positive/total*100,1) if total else 0}%)")
        print(f"双方不通过 (FAIL/FAIL): {both_fail} ({round(both_fail/total*100,1) if total else 0}%)")
        print(f"漏报 (FAIL/PASS): {false_negative} ({round(false_negative/total*100,1) if total else 0}%)")
        print()
        print(f"一致率: {consistency_rate}% (({both_pass} + {both_fail}) / {total})")
        print(f"通过率: {pass_rate}% ({both_pass} / {total})")
        print()
        print("=== 详细分类 ===")
        for r in results:
            label = label_map.get(r["classification"], "未知")
            print(f"{r['uuid'][:8]} | {r['case_name']} | {r['manual_result']}/{r['auto_result']} | {label} | {r['duration']}s")

if __name__ == "__main__":
    main()
