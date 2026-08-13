#!/usr/bin/env python3
"""
Plot hidumper vs smaps PSS comparison chart
"""

import csv
import matplotlib.pyplot as plt
import sys
from pathlib import Path

KB_TO_MB = 1024.0
MS_TO_SEC = 1000.0

def read_hidumper_csv(csv_path):
    """Read hidumper CSV and return timestamps and PSS values"""
    timestamps = []
    pss_values = []
    
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                ts = int(row['timestamp'])
                pss = int(row['pss_total_kb'])
                timestamps.append(ts)
                pss_values.append(pss / KB_TO_MB)
            except (ValueError, KeyError) as e:
                print(f"Warning: skipping invalid row: {e}")
                continue
    
    return timestamps, pss_values

def read_smaps_csv(csv_path):
    """Read smaps CSV and return timestamps and PSS values"""
    timestamps = []
    pss_values = []
    
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                ts = int(row['timestamp'])
                pss = int(row['pss_kb'])
                timestamps.append(ts)
                pss_values.append(pss / KB_TO_MB)
            except (ValueError, KeyError) as e:
                print(f"Warning: skipping invalid row: {e}")
                continue
    
    return timestamps, pss_values

def plot_comparison(hidumper_csv, smaps_csv, output_path):
    """Plot PSS comparison chart"""
    print(f"Reading hidumper data from {hidumper_csv}...")
    hidumper_ts, hidumper_pss = read_hidumper_csv(hidumper_csv)
    print(f"  Samples: {len(hidumper_ts)}")
    
    print(f"Reading smaps data from {smaps_csv}...")
    smaps_ts, smaps_pss = read_smaps_csv(smaps_csv)
    print(f"  Samples: {len(smaps_ts)}")
    
    if not hidumper_ts or not smaps_ts:
        print("Error: No data to plot")
        return
    
    min_ts = min(min(hidumper_ts), min(smaps_ts))
    hidumper_rel = [(ts - min_ts) / MS_TO_SEC for ts in hidumper_ts]
    smaps_rel = [(ts - min_ts) / MS_TO_SEC for ts in smaps_ts]
    
    plt.figure(figsize=(14, 8))
    
    plt.plot(hidumper_rel, hidumper_pss, 'o-', label='hidumper (detailed)', 
             linewidth=2, markersize=6, color='#1f77b4')
    
    plt.plot(smaps_rel, smaps_pss, 's-', label='smaps (high-freq)', 
             linewidth=1.5, markersize=4, color='#ff7f0e', alpha=0.7)
    
    plt.xlabel('Time (seconds)', fontsize=12, fontweight='bold')
    plt.ylabel('PSS Memory (MB)', fontsize=12, fontweight='bold')
    plt.title('Memory PSS Comparison: hidumper vs smaps', fontsize=14, fontweight='bold')
    plt.legend(fontsize=11, loc='best')
    plt.grid(True, alpha=0.3, linestyle='--')
    
    hidumper_avg = sum(hidumper_pss) / len(hidumper_pss)
    smaps_avg = sum(smaps_pss) / len(smaps_pss)
    hidumper_max = max(hidumper_pss)
    smaps_max = max(smaps_pss)
    
    stats_text = f"""Statistics:
hidumper: avg={hidumper_avg:.1f} MB, max={hidumper_max:.1f} MB, samples={len(hidumper_ts)}
smaps: avg={smaps_avg:.1f} MB, max={smaps_max:.1f} MB, samples={len(smaps_ts)}
Diff: avg={abs(hidumper_avg-smaps_avg):.1f} MB, max={abs(hidumper_max-smaps_max):.1f} MB"""
    
    plt.text(0.02, 0.98, stats_text, transform=plt.gca().transAxes,
             fontsize=9, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    
    plt.tight_layout()
    
    plt.savefig(output_path, dpi=150, bbox_inches='tight')
    print(f"\nChart saved to: {output_path}")
    plt.close()

def main():
    if len(sys.argv) != 4:
        print("Usage: python3 plot_pss_comparison.py <hidumper_csv> <smaps_csv> <output_png>")
        sys.exit(1)
    
    hidumper_csv = sys.argv[1]
    smaps_csv = sys.argv[2]
    output_path = sys.argv[3]
    
    if not Path(hidumper_csv).exists():
        print(f"Error: {hidumper_csv} not found")
        sys.exit(1)
    
    if not Path(smaps_csv).exists():
        print(f"Error: {smaps_csv} not found")
        sys.exit(1)
    
    plot_comparison(hidumper_csv, smaps_csv, output_path)

if __name__ == '__main__':
    main()
