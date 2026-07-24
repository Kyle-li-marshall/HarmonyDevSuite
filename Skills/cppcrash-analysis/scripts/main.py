# Copyright (c) 2021-2026 Huawei Device Co., Ltd.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""cppcrash 关键日志提取入口。

用法::

    python main.py -p <cppcrash日志文件或所在目录>

流程：收集日志文件 -> 解析 cppcrash 日志 -> 特征匹配 -> 输出关键日志报告。
"""

import argparse
import os
import sys

# 保证以 `python main.py` 或 `python scripts/main.py` 直接运行时能找到同目录模块
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from collector import collect_logs
from crash_log import parse_crash_log
from report import render_report


def build_report(log_path: str) -> str:
    """对外主接口：日志路径 -> 关键日志报告文本。"""
    found = collect_logs(log_path)
    if not found:
        raise ValueError(f'未在 {log_path} 中找到 cppcrash 日志')
    crash = parse_crash_log(found[0])
    return render_report(crash, other_logs=found[1:])


def main():
    parser = argparse.ArgumentParser(description='cppcrash 关键日志提取')
    parser.add_argument('-p', '--path', required=True, help='cppcrash日志文件或所在目录路径')
    args = parser.parse_args()
    # Windows 控制台默认编码可能不是 utf-8，避免中文输出报错
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    try:
        print(build_report(args.path))
    except Exception as err:
        print(f'关键日志提取失败：{err}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
