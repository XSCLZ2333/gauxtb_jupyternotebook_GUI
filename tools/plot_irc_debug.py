#!/usr/bin/env python3
"""
plot_irc_debug.py
调试工具：从 Gaussian IRC .out 文件中提取数据 → CSV → 画图。
支持三种调用方式:
  1. python plot_irc_debug.py <outfile> <outpng>     # 一键: 提取+画图
  2. python plot_irc_debug.py --csv <outfile> [csv]   # 仅提取 CSV
  3. python plot_irc_debug.py --plot <csvfile> [png]  # 仅从 CSV 画图
"""

import sys
import csv
from pathlib import Path


def parse_irc_table(out_path: str):
    """从 IRC .out 文件中解析能量和反应坐标表格"""
    p = Path(out_path)
    if not p.is_file():
        print(f"[ERROR] 文件不存在: {out_path}", file=sys.stderr)
        return [], []
    try:
        content = p.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return [], []
    marker = "Summary of reaction path following"
    idx = content.find(marker)
    if idx < 0:
        print("[ERROR] 未找到 IRC 表格标记", file=sys.stderr)
        return [], []
    tail = content[idx + len(marker):]
    energies = []
    rxcoords = []
    started = False
    for line in tail.split('\n'):
        line = line.strip()
        if not line:
            continue
        if 'Total number of points' in line:
            break
        if set(line) <= {'-'}:
            if started:
                break
            continue
        if 'Energy' in line and 'RxCoord' in line:
            continue
        parts = line.split()
        if len(parts) >= 3:
            try:
                int(parts[0])
                energy = float(parts[1])
                rxcoord = float(parts[2])
                energies.append(energy)
                rxcoords.append(rxcoord)
                started = True
            except ValueError:
                continue
    return energies, rxcoords


def extract_to_csv(out_path: str, csv_path: str = ""):
    """提取 IRC 数据到 CSV"""
    energies, rxcoords = parse_irc_table(out_path)
    if not energies:
        return 1
    if not csv_path:
        csv_path = str(Path(out_path).with_suffix('')) + '_irc.csv'
    csv_file = Path(csv_path)
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['index', 'energy', 'rxcoord'])
        for i, (e, r) in enumerate(zip(energies, rxcoords), start=1):
            writer.writerow([i, e, r])
    print(f"[OK] CSV 已保存: {csv_file} ({len(energies)} 个点)")
    return 0


def plot_from_csv(csv_path: str, png_path: str = "", title: str = ""):
    """从 CSV 文件读取数据并画图（兼容 UTF-8 BOM 及大小写列名）"""
    csv_p = Path(csv_path)
    if not csv_p.is_file():
        print(f"[ERROR] CSV 文件不存在: {csv_path}", file=sys.stderr)
        return 2
    energies, rxcoords = [], []
    try:
        with open(csv_p, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                norm = {k.strip().lower(): v for k, v in row.items() if k is not None}
                energies.append(float(norm['energy']))
                rxcoords.append(float(norm['rxcoord']))
    except Exception as e:
        print(f"[ERROR] 读取 CSV 失败: {e}", file=sys.stderr)
        return 2
    if not energies:
        print("[ERROR] CSV 中无数据", file=sys.stderr)
        return 2
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('[ERROR] matplotlib 未安装', file=sys.stderr)
        return 3
    if not png_path:
        png_path = str(csv_p.with_suffix('')) + '_curve.png'
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(rxcoords, energies, 'b-o', markersize=5, linewidth=2.0, label='IRC path')
    ax.axhline(y=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axvline(x=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.plot(0, 0, 'r*', markersize=14, label='TS')
    ax.set_xlabel('Reaction Coordinate (amu$^{1/2}$·Bohr)', fontsize=13)
    ax.set_ylabel('Relative Energy (Hartree)', fontsize=13)
    ax.set_title(title or csv_p.stem, fontsize=14)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)
    Path(png_path).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(png_path, format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)
    print(f"[OK] PNG 已保存: {png_path} ({len(energies)} 个点)")
    return 0


def plot_irc_curve(out_path: str, out_png: str):
    """一键: 提取 IRC 数据 → CSV → PNG"""
    energies, rxcoords = parse_irc_table(out_path)
    if not energies:
        print(f"[ERROR] NO DATA found in {out_path}", file=sys.stderr)
        return 2
    csv_path = str(Path(out_path).with_suffix('')) + '_irc.csv'
    extract_to_csv(out_path, csv_path)
    return plot_from_csv(csv_path, out_png, Path(out_path).stem)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    if sys.argv[1] == '--csv':
        if len(sys.argv) < 3:
            print('Usage: python plot_irc_debug.py --csv <outfile> [csvpath]')
            sys.exit(1)
        out_path = sys.argv[2]
        csv_path = sys.argv[3] if len(sys.argv) > 3 else ""
        sys.exit(extract_to_csv(out_path, csv_path))
    elif sys.argv[1] == '--plot':
        if len(sys.argv) < 3:
            print('Usage: python plot_irc_debug.py --plot <csvfile> [pngpath] [title]')
            sys.exit(1)
        csv_path = sys.argv[2]
        png_path = sys.argv[3] if len(sys.argv) > 3 else ""
        title = sys.argv[4] if len(sys.argv) > 4 else ""
        sys.exit(plot_from_csv(csv_path, png_path, title))
    else:
        if len(sys.argv) < 3:
            print('Usage: python plot_irc_debug.py <outfile> <outpng>')
            print('   or: python plot_irc_debug.py --csv <outfile> [csvpath]')
            print('   or: python plot_irc_debug.py --plot <csvfile> [pngpath] [title]')
            sys.exit(1)
        out_path = sys.argv[1]
        out_png = sys.argv[2]
        sys.exit(plot_irc_curve(out_path, out_png))
