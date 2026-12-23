#!/usr/bin/env python3
"""
plot_irc_from_csv.py
Read IRC data from a CSV file and plot the Energy vs. RxCoord profile.

Usage:
    python plot_irc_from_csv.py <irc_csv_file> [output_png] [title]

Examples:
    python plot_irc_from_csv.py DA_TS_IRC_irc.csv
    python plot_irc_from_csv.py irc_path_energy.csv irc_curve.png
"""

import sys
import csv
from pathlib import Path


def read_irc_csv(csv_path: str):
    """
    Read IRC data from CSV (supports UTF-8 BOM and case-insensitive column headers).
    Returns: (energies: list[float], rxcoords: list[float])
    """
    csv_p = Path(csv_path)
    if not csv_p.is_file():
        print(f"[ERROR] CSV file not found: {csv_path}", file=sys.stderr)
        return [], []

    energies = []
    rxcoords = []
    try:
        with open(csv_p, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                norm = {k.strip().lower(): v for k, v in row.items() if k is not None}
                energies.append(float(norm['energy']))
                rxcoords.append(float(norm['rxcoord']))
    except Exception as e:
        print(f"[ERROR] Failed to read CSV: {e}", file=sys.stderr)
        return [], []

    return energies, rxcoords


def plot_from_csv(csv_path: str, png_path: str = "", title: str = ""):
    """
    Read IRC data from CSV and save the plotted curve as a PNG image.
    Returns: 0 on success, non-zero on failure.
    """
    energies, rxcoords = read_irc_csv(csv_path)
    if not energies:
        return 2

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print("[ERROR] matplotlib is not installed! Run: pip install matplotlib", file=sys.stderr)
        return 3

    if png_path:
        png_file = Path(png_path)
    else:
        csv_stem = Path(csv_path).stem
        out_dir = Path(csv_path).parent
        png_file = out_dir / f"{csv_stem.replace('_irc', '')}_irc_curve.png"

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(rxcoords, energies, 'b-o', markersize=5, linewidth=2.0, label='IRC path')
    ax.axhline(y=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.axvline(x=0, color='gray', linestyle='--', linewidth=0.8, alpha=0.7)
    ax.plot(0, 0, 'r*', markersize=14, label='TS (Transition State)')

    # Label Reverse (RxCoord < 0) and Forward (RxCoord > 0) based on coordinate sign
    if rxcoords[0] <= rxcoords[-1]:
        rev_pt, fwd_pt = (rxcoords[0], energies[0]), (rxcoords[-1], energies[-1])
    else:
        fwd_pt, rev_pt = (rxcoords[0], energies[0]), (rxcoords[-1], energies[-1])

    ax.annotate('Reverse', rev_pt,
                textcoords="offset points", xytext=(10, 10),
                fontsize=9, color='green', arrowprops=dict(arrowstyle='->', color='green'))
    ax.annotate('Forward', fwd_pt,
                textcoords="offset points", xytext=(-45, 10),
                fontsize=9, color='blue', arrowprops=dict(arrowstyle='->', color='blue'))

    ax.set_xlabel('Reaction Coordinate (amu$^{1/2}$·Bohr)', fontsize=13)
    ax.set_ylabel('Relative Energy (Hartree)', fontsize=13)
    ax.set_title(title or f'IRC: {Path(csv_path).stem}', fontsize=14)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)

    png_file.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(str(png_file), format='png', dpi=150, bbox_inches='tight')
    plt.close(fig)

    print(f"[OK] IRC curve saved: {png_file}")
    print(f"     Data points: {len(energies)}")
    print(f"     Energy range: {min(energies):.6f} ~ {max(energies):.6f}")
    print(f"     RxCoord range: {min(rxcoords):.4f} ~ {max(rxcoords):.4f}")

    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    csv_file = sys.argv[1]
    png_file = sys.argv[2] if len(sys.argv) > 2 else ""
    title = sys.argv[3] if len(sys.argv) > 3 else ""
    sys.exit(plot_from_csv(csv_file, png_file, title))
