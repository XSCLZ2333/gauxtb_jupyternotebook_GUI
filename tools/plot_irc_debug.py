#!/usr/bin/env python3
"""
plot_irc_debug.py
Debug utility: extract IRC data from a Gaussian IRC .out file -> CSV -> PNG plot.
Supports three invocation modes:
  1. python plot_irc_debug.py <outfile> <outpng>          # One-step: extract + plot
  2. python plot_irc_debug.py --csv <outfile> [csvpath]   # Extract CSV only
  3. python plot_irc_debug.py --plot <csvfile> [pngpath]  # Plot from CSV only
"""

import sys
import csv
from pathlib import Path


def parse_irc_table(out_path: str):
    """Parse energy and reaction coordinate table from an IRC .out file"""
    p = Path(out_path)
    if not p.is_file():
        print(f"[ERROR] File not found: {out_path}", file=sys.stderr)
        return [], []
    try:
        content = p.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return [], []
    marker = "Summary of reaction path following"
    idx = content.find(marker)
    if idx < 0:
        print("[ERROR] IRC table marker not found", file=sys.stderr)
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
    """Extract IRC data to CSV"""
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
    print(f"[OK] CSV saved: {csv_file} ({len(energies)} points)")
    return 0


def plot_from_csv(csv_path: str, png_path: str = "", title: str = ""):
    """Read IRC data from CSV (supports UTF-8 BOM and case-insensitive headers) and plot PNG"""
    csv_p = Path(csv_path)
    if not csv_p.is_file():
        print(f"[ERROR] CSV file not found: {csv_path}", file=sys.stderr)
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
        print(f"[ERROR] Failed to read CSV: {e}", file=sys.stderr)
        return 2
    if not energies:
        print("[ERROR] CSV contains no data", file=sys.stderr)
        return 2
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('[ERROR] matplotlib is not installed', file=sys.stderr)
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
    print(f"[OK] PNG saved: {png_path} ({len(energies)} points)")
    return 0


def plot_irc_curve(out_path: str, out_png: str):
    """One-step pipeline: extract IRC data -> CSV -> PNG"""
    energies, rxcoords = parse_irc_table(out_path)
    if not energies:
        print(f"[ERROR] No IRC data found in {out_path}", file=sys.stderr)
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
