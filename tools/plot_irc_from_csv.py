#!/usr/bin/env python3
"""
plot_irc_from_csv.py
从 CSV 文件读取 IRC 数据并绘制 Energy vs RxCoord 曲线图。

用法:
    python plot_irc_from_csv.py <irc_csv_file> [output_png]

示例:
    python plot_irc_from_csv.py DA_TS_IRC_irc.csv
    python plot_irc_from_csv.py DA_TS_IRC_irc.csv irc_curve.png
"""

import sys
import csv
from pathlib import Path


def read_irc_csv(csv_path: str):
    """
    从 CSV 读取 IRC 数据。
    CSV 列: index, energy, rxcoord
    返回: (energies: list[float], rxcoords: list[float])
    """
    csv_p = Path(csv_path)
    if not csv_p.exists():
        print(f"[ERROR] CSV 文件不存在: {csv_path}", file=sys.stderr)
        return [], []

    energies = []
    rxcoords = []
    try:
        with open(csv_p, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                energies.append(float(row['energy']))
                rxcoords.append(float(row['rxcoord']))
    except Exception as e:
        print(f"[ERROR] 读取 CSV 失败: {e}", file=sys.stderr)
        return [], []

    return energies, rxcoords


def plot_from_csv(csv_path: str, png_path: str = "", title: str = ""):
    """
    从 CSV 文件读取数据并绘图保存为 PNG。
    返回: 0=成功, 非0=失败
    """
    energies, rxcoords = read_irc_csv(csv_path)
    if not energies:
        return 2

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print("[ERROR] matplotlib 未安装！请运行: pip install matplotlib", file=sys.stderr)
        return 3

    # 确定 PNG 输出路径
    if png_path:
        png_file = Path(png_path)
    else:
        csv_stem = Path(csv_path).stem
        out_dir = Path(csv_path).parent
        png_file = out_dir / f"{csv_stem.replace('_irc', '')}_irc_curve.png"

    # 绘图
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(rxcoords, energies, 'b-o', markersize=5, linewidth=2.0, label='IRC path')
    ax.axhline(y=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axvline(x=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.plot(0, 0, 'r*', markersize=14, label='TS (Transition State)')

    # 标注起点和终点
    ax.annotate('Forward', (rxcoords[0], energies[0]),
                textcoords="offset points", xytext=(-15, 10),
                fontsize=9, color='blue', arrowprops=dict(arrowstyle='->', color='blue'))
    ax.annotate('Reverse', (rxcoords[-1], energies[-1]),
                textcoords="offset points", xytext=(10, 10),
                fontsize=9, color='green', arrowprops=dict(arrowstyle='->', color='green'))

    ax.set_xlabel('Reaction Coordinate (amu$^{1/2}$·Bohr)', fontsize=13)
    ax.set_ylabel('Relative Energy (Hartree)', fontsize=13)
    ax.set_title(title or f'IRC: {Path(csv_path).stem}', fontsize=14)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(str(png_file), format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)

    print(f"[OK] IRC 曲线已保存: {png_file}")
    print(f"     数据点数: {len(energies)}")
    print(f"     能量范围: {min(energies):.6f} ~ {max(energies):.6f}")
    print(f"     反应坐标: {min(rxcoords):.4f} ~ {max(rxcoords):.4f}")

    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    csv_file = sys.argv[1]
    png_file = sys.argv[2] if len(sys.argv) > 2 else ""
    title = sys.argv[3] if len(sys.argv) > 3 else ""
    sys.exit(plot_from_csv(csv_file, png_file, title))
