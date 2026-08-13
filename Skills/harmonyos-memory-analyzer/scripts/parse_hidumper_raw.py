#!/usr/bin/env python3
"""
解析设备端保存的 hidumper 原始数据为 CSV 格式

用法: python3 parse_hidumper_raw.py <raw_file> <output_csv>
"""

import sys
import re
from pathlib import Path


def parse_hidumper_raw(raw_file: str, output_csv: str):
    """解析 hidumper 原始数据文件"""
    
    with open(raw_file, 'r') as f:
        content = f.read()
    
    samples = re.split(r'===SAMPLE_TS:(\d+)===', content)
    
    header = "timestamp,pss_total,native_heap_pss,native_heap_size,native_heap_alloc,native_heap_free,arkts_heap,so_size,gl_size,graph_size,anonpage_other,filepage_other,swap_total,ttf_size,hap_size,db_size,stack_size,arkweb_pa_heap,jsvm_heap,musl_heap"
    
    rows = []
    
    for i in range(1, len(samples), 2):
        ts = samples[i]
        data = samples[i + 1] if i + 1 < len(samples) else ""
        
        pss_total_raw = extract_field(data, r'^\s*Total\s+(\d+)\s+\d+\s+\d+')
        pss_total = pss_total_raw
        native_pss = extract_field(data, r'native heap\s+(\d+)')
        native_size = extract_field(data, r'native heap\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)')
        native_alloc = extract_field(data, r'native heap\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)')
        native_free = extract_field(data, r'native heap\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)')
        swap_total = extract_field(data, r'^\s*Total\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+(\d+)')
        
        arkts = extract_field(data, r'ark ts heap\s+(\d+)')
        so_size = extract_field(data, r'\.so\s+(\d+)')
        gl = extract_field(data, r'GL\s+(\d+)')
        graph = extract_field(data, r'Graph\s+(\d+)')
        anon = extract_field(data, r'AnonPage other\s+(\d+)')
        filepage = extract_field(data, r'FilePage other\s+(\d+)')
        
        ttf = extract_field(data, r'\.ttf\s+(\d+)')
        hap = extract_field(data, r'\.hap\s+(\d+)')
        db = extract_field(data, r'\.db\s+(\d+)')
        stack = extract_field(data, r'stack\s+(\d+)')
        arkweb_pa = extract_field(data, r'arkweb-pa heap\s+(\d+)')
        jsvm = extract_field(data, r'jsvm heap\s+(\d+)')
        musl = extract_field(data, r'musl heap:?\s+(\d+)')
        
        rows.append(f"{ts},{pss_total},{native_pss},{native_size},{native_alloc},{native_free},{arkts},{so_size},{gl},{graph},{anon},{filepage},{swap_total},{ttf},{hap},{db},{stack},{arkweb_pa},{jsvm},{musl}")
    
    with open(output_csv, 'w') as f:
        f.write(header + '\n')
        f.write('\n'.join(rows) + '\n')
    
    print(f"解析完成: {len(rows)} 个样本 -> {output_csv}")


def extract_field(text: str, pattern: str) -> str:
    match = re.search(pattern, text, re.MULTILINE)
    return match.group(1) if match else "0"


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("用法: python3 parse_hidumper_raw.py <raw_file> <output_csv>")
        sys.exit(1)
    
    parse_hidumper_raw(sys.argv[1], sys.argv[2])
