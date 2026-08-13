#!/usr/bin/env python3
"""
SO 文件符号化工具

功能：
1. 解析数据库中的偏移地址
2. 使用带符号的 so 文件进行符号化
3. 更新数据库或生成报告

用法:
    python3 symbolize.py --db memory.db --so libxxx.so --symbol-file /path/to/libxxx.so
"""

import argparse
import sqlite3
import subprocess
import sys
import re
from pathlib import Path
from typing import Dict, List, Tuple, Optional


class Symbolizer:
    """符号化工具"""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row

    def close(self):
        self.conn.close()

    def get_offsets_for_library(self, library_name: str) -> List[Tuple[int, str, int]]:
        """获取指定库的所有偏移地址"""
        cursor = self.conn.cursor()

        query = """
            SELECT DISTINCT
                dd_sym.id,
                dd_sym.data,
                SUM(nhs.apply_size) as total_size
            FROM native_hook_frame nhf
            JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
            JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            WHERE dd_sym.data LIKE ?
            GROUP BY dd_sym.id, dd_sym.data
            ORDER BY total_size DESC
        """
        cursor.execute(query, (f'{library_name}+0x%',))

        results = []
        for row in cursor.fetchall():
            results.append((row['id'], row['data'], row['total_size']))

        return results

    def extract_offset(self, symbol_str: str) -> Optional[str]:
        """从符号字符串中提取偏移地址"""
        match = re.search(r'\+0x([0-9a-fA-F]+)', symbol_str)
        if match:
            return match.group(1)
        return None

    def symbolize_with_addr2line(self, symbol_file: str, offset: str) -> Optional[str]:
        """使用 addr2line 进行符号化"""
        try:
            result = subprocess.run(
                ['addr2line', '-e', symbol_file, '-f', f'0x{offset}'],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if len(lines) >= 1:
                    func_name = lines[0]
                    if func_name and func_name != '??':
                        return func_name
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass
        return None

    def symbolize_with_llvm(self, symbol_file: str, offset: str) -> Optional[str]:
        """使用 llvm-symbolizer 进行符号化"""
        try:
            result = subprocess.run(
                ['llvm-symbolizer', '-e', symbol_file, '-f', f'0x{offset}'],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                if len(lines) >= 1:
                    func_name = lines[0]
                    if func_name and func_name != '??':
                        return func_name
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass
        return None

    def symbolize_offset(self, symbol_file: str, offset: str) -> Optional[str]:
        """尝试多种工具进行符号化"""
        # 先尝试 addr2line
        result = self.symbolize_with_addr2line(symbol_file, offset)
        if result:
            return result

        # 再尝试 llvm-symbolizer
        result = self.symbolize_with_llvm(symbol_file, offset)
        if result:
            return result

        return None

    def symbolize_library(self, library_name: str, symbol_file: str, update_db: bool = False) -> Dict[str, any]:
        """符号化指定库的所有偏移地址"""
        if not Path(symbol_file).exists():
            return {'error': f'符号文件不存在: {symbol_file}'}

        offsets = self.get_offsets_for_library(library_name)
        if not offsets:
            return {'error': f'未找到库 {library_name} 的偏移地址'}

        results = {
            'total_offsets': len(offsets),
            'symbolized': 0,
            'failed': 0,
            'details': []
        }

        symbol_map = {}  # offset_id -> symbolized_name

        for offset_id, symbol_str, total_size in offsets:
            offset = self.extract_offset(symbol_str)
            if not offset:
                results['failed'] += 1
                continue

            symbolized = self.symbolize_offset(symbol_file, offset)
            if symbolized:
                results['symbolized'] += 1
                symbol_map[offset_id] = symbolized
                results['details'].append({
                    'original': symbol_str,
                    'symbolized': symbolized,
                    'size': total_size
                })
            else:
                results['failed'] += 1

        if update_db and symbol_map:
            self.update_symbols(symbol_map, library_name)

        return results

    def update_symbols(self, symbol_map: Dict[int, str], library_name: str):
        """更新数据库中的符号"""
        cursor = self.conn.cursor()

        for offset_id, symbolized_name in symbol_map.items():
            # 插入新的符号记录
            cursor.execute(
                "INSERT OR IGNORE INTO data_dict (data) VALUES (?)",
                (symbolized_name,)
            )

            # 获取新符号的 ID
            cursor.execute("SELECT id FROM data_dict WHERE data = ?", (symbolized_name,))
            new_id = cursor.fetchone()[0]

            # 更新 native_hook_frame 表
            cursor.execute(
                "UPDATE native_hook_frame SET symbol_id = ? WHERE symbol_id = ?",
                (new_id, offset_id)
            )

        self.conn.commit()
        print(f"已更新 {len(symbol_map)} 个符号")

    def list_unsymbolized_libraries(self) -> List[Dict]:
        """列出所有待符号化的库"""
        cursor = self.conn.cursor()

        query = """
            SELECT
                REPLACE(SUBSTR(dd_sym.data, 1, INSTR(dd_sym.data, '+') - 1), '(', '') as library,
                COUNT(DISTINCT dd_sym.data) as offset_count,
                SUM(nhs.apply_size) as affected_memory
            FROM native_hook_frame nhf
            JOIN native_hook_statistic nhs ON nhf.callchain_id = nhs.callchain_id
            JOIN data_dict dd_sym ON nhf.symbol_id = dd_sym.id
            WHERE dd_sym.data LIKE '%+0x%'
            GROUP BY library
            ORDER BY affected_memory DESC
        """
        cursor.execute(query)

        return [dict(row) for row in cursor.fetchall()]


def main():
    parser = argparse.ArgumentParser(description='SO 文件符号化工具')
    parser.add_argument('--db', required=True, help='数据库文件路径')
    parser.add_argument('--so', help='目标 SO 库名 (如: libdong_worker.so)')
    parser.add_argument('--symbol-file', help='带符号的 SO 文件路径')
    parser.add_argument('--list', action='store_true', help='列出所有待符号化的库')
    parser.add_argument('--update', action='store_true', help='更新数据库')
    parser.add_argument('--output', '-o', help='输出报告路径')

    args = parser.parse_args()

    if not Path(args.db).exists():
        print(f"错误: 数据库文件不存在 {args.db}")
        sys.exit(1)

    symbolizer = Symbolizer(args.db)

    try:
        if args.list:
            # 列出待符号化的库
            libraries = symbolizer.list_unsymbolized_libraries()
            print("\n待符号化的库列表:")
            print("=" * 60)
            for lib in libraries:
                size_mb = (lib['affected_memory'] or 0) / (1024 * 1024)
                print(f"  {lib['library']}: {lib['offset_count']} 个偏移, {size_mb:.2f} MB")

        elif args.so and args.symbol_file:
            # 执行符号化
            print(f"\n符号化库: {args.so}")
            print(f"符号文件: {args.symbol_file}")
            print("=" * 60)

            results = symbolizer.symbolize_library(args.so, args.symbol_file, args.update)

            print(f"\n结果:")
            print(f"  总偏移数: {results['total_offsets']}")
            print(f"  成功: {results['symbolized']}")
            print(f"  失败: {results['failed']}")

            if results['details']:
                print(f"\n符号化详情 (前 10 个):")
                for detail in results['details'][:10]:
                    print(f"  {detail['original']} -> {detail['symbolized']}")

            if args.output:
                import json
                with open(args.output, 'w', encoding='utf-8') as f:
                    json.dump(results, f, indent=2, ensure_ascii=False)
                print(f"\n结果已保存到: {args.output}")

        else:
            print("请指定 --list 或 --so 和 --symbol-file 参数")
            parser.print_help()

    finally:
        symbolizer.close()


if __name__ == '__main__':
    main()