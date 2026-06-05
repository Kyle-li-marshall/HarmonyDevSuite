"""
测试用例管理器
用于生成示例测试用例jsonl文件和将文本步骤转换为用例jsonl
"""
import argparse
import json
import os
import random
import sys
from datetime import datetime

UTF_8 = "utf-8"


def generate_sample_testcases(output_file: str, count: int = 2):
    """
    生成示例测试用例jsonl文件

    Args:
        output_file: 输出文件路径
        count: 生成的用例数量（默认2个：一个全量字段，一个最简字段）
    """
    sample_testcases = [
        {
            "case_id": "test-001",
            "case_name": "亮度调节到最大",
            "description": "测试亮度是否调节到最大",
            "app_package": "com.example.app",
            "app_name": "示例应用",
            "setup": "确保设备已连接，应用已安装",
            "test_steps": "动作：打开com.huawei.hmos.settings -> 进入显示设置 -> 亮度调节到最大",
            "teardown": "关闭应用，返回桌面",
            "timeout": 300
        },
        {
            "case_id": "test-002",
            "case_name": "亮度调节",
            "test_steps": "打开设置->亮度调节到最大"
        }
    ]

    output_dir = os.path.dirname(output_file)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(output_file, 'w', encoding=UTF_8) as f:
        for testcase in sample_testcases[:count]:
            f.write(json.dumps(testcase, ensure_ascii=False) + '\n')

    print(f"已生成 {min(count, len(sample_testcases))} 个示例测试用例到: {output_file}")
    print("\n生成的用例内容：")
    for i, testcase in enumerate(sample_testcases[:count], 1):
        print(f"\n--- 用例 {i} ---")
        print(json.dumps(testcase, ensure_ascii=False, indent=2))
    
    print("\n用例字段说明：")
    print("  - case_id: 用例唯一标识符（必选）")
    print("  - case_name: 用例名称")
    print("  - description: 用例描述")
    print("  - app_package: 被测应用包名")
    print("  - app_name: 被测应用显示名称")
    print("  - setup: 预置条件步骤")
    print("  - test_steps: 测试步骤（必选）")
    print("  - teardown: 环境清理步骤")
    print("  - timeout: 用例超时时间（秒）")


def generate_case_id():
    """
    生成自动的case_id
    格式：TestCase_<date>_xxxx，其中xxxx为随机数
    """
    date_str = datetime.now().strftime("%Y%m%d")
    random_num = random.randint(1000, 9999)
    return f"TestCase_{date_str}_{random_num}"


def convert_text_to_case(output_file: str, test_steps: str = None, steps_file: str = None,
                         case_id: str = None, case_name: str = "", description: str = "",
                         app_package: str = "", app_name: str = "", setup: str = "",
                         teardown: str = "", timeout: int = 300):
    """
    将文本步骤描述转换为用例json文件

    Args:
        output_file: 输出文件路径
        test_steps: 测试步骤文本（字符串）
        steps_file: 包含测试步骤的txt文件路径
        case_id: 用例ID，未指定则自动生成
        case_name: 用例名称
        description: 用例描述
        app_package: 被测应用包名
        app_name: 被测应用显示名称
        setup: 预置条件步骤
        teardown: 环境清理步骤
        timeout: 超时时间（秒）
    """
    # 获取测试步骤
    if steps_file:
        if not os.path.exists(steps_file):
            print(f"错误：文件 {steps_file} 不存在")
            return 1
        with open(steps_file, 'r', encoding=UTF_8) as f:
            test_steps = f.read().strip()
    elif not test_steps:
        print("错误：必须指定 --steps 或 --steps-file")
        return 1

    # 生成case_id
    if not case_id:
        case_id = generate_case_id()

    # 构建用例
    testcase = {
        "case_id": case_id,
        "case_name": case_name,
        "description": description,
        "app_package": app_package,
        "app_name": app_name,
        "setup": setup,
        "test_steps": test_steps.replace('\\n', '\n'),
        "teardown": teardown,
        "timeout": timeout
    }

    output_dir = os.path.dirname(output_file)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    with open(output_file, 'w', encoding=UTF_8) as f:
        f.write(json.dumps(testcase, ensure_ascii=False) + '\n')

    print(f"已生成测试用例到: {output_file}")
    print("\n生成的用例内容：")
    print(json.dumps(testcase, ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(description='测试用例管理器')
    subparsers = parser.add_subparsers(dest='command', help='可用命令')

    # sample命令：生成示例测试用例
    sample_parser = subparsers.add_parser('sample', help='生成示例测试用例文件')
    sample_parser.add_argument('--output', required=True, help='输出文件路径')
    sample_parser.add_argument('--count', type=int, default=3, help='生成的用例数量（默认3）')

    # convert命令：将文本步骤转换为用例json
    convert_parser = subparsers.add_parser('convert', help='将文本步骤转换为用例json')
    convert_parser.add_argument('--output', required=True, help='输出文件路径')
    convert_parser.add_argument('--steps', help='测试步骤文本')
    convert_parser.add_argument('--steps-file', help='包含测试步骤的txt文件路径')
    convert_parser.add_argument('--case-id', help='用例ID，未指定则自动生成')
    convert_parser.add_argument('--case-name', default='', help='用例名称')
    convert_parser.add_argument('--description', default='', help='用例描述')
    convert_parser.add_argument('--app-package', default='', help='被测应用包名')
    convert_parser.add_argument('--app-name', default='', help='被测应用显示名称')
    convert_parser.add_argument('--setup', default='', help='预置条件步骤')
    convert_parser.add_argument('--teardown', default='', help='环境清理步骤')
    convert_parser.add_argument('--timeout', type=int, default=300, help='超时时间（秒），默认300')

    args = parser.parse_args()

    if args.command == 'sample':
        generate_sample_testcases(args.output, args.count)
        return 0
    elif args.command == 'convert':
        return convert_text_to_case(
            output_file=args.output,
            test_steps=args.steps,
            steps_file=args.steps_file,
            case_id=args.case_id,
            case_name=args.case_name,
            description=args.description,
            app_package=args.app_package,
            app_name=args.app_name,
            setup=args.setup,
            teardown=args.teardown,
            timeout=args.timeout
        )
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())