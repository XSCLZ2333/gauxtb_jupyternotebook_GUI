#!/usr/bin/env python3
"""
extract_irc_to_csv.py
Extract IRC energy vs. reaction coordinate data from a Gaussian IRC .out file to CSV.

Usage:
    python extract_irc_to_csv.py <irc_out_file> [output_csv]

Examples:
    python extract_irc_to_csv.py DA_TS_IRC.out
    python extract_irc_to_csv.py DA_TS_IRC.out irc_data.csv
"""

import sys
import csv
from pathlib import Path


def parse_irc_table(out_path: str):
    """
    Parse the energy and reaction coordinate table from an IRC .out file.
    Marker: "Summary of reaction path following"
    Columns: (index) Energy RxCoord
    Returns: (energies: list[float], rxcoords: list[float])
    """
    out_p = Path(out_path)
    if not out_p.is_file():
        print(f"[ERROR] File not found: {out_path}", file=sys.stderr)
        return [], []

    try:
        content = out_p.read_text(encoding='utf-8', errors='replace')
    except Exception as e:
        print(f"[ERROR] Failed to read file: {e}", file=sys.stderr)
        return [], []

    marker = "Summary of reaction path following"
    idx = content.find(marker)
    if idx < 0:
        print(f"[ERROR] IRC table marker not found: '{marker}'", file=sys.stderr)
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
            except (ValueError, IndexError):
                continue

    return energies, rxcoords


def extract_to_csv(out_path: str, csv_path: str = ""):
    """
    Extract IRC data to a CSV file.
    CSV columns: index, energy, rxcoord
    """
    energies, rxcoords = parse_irc_table(out_path)

    if not energies:
        print(f"[ERROR] Failed to extract IRC data from {out_path}", file=sys.stderr)
        return 1

    if csv_path:
        csv_file = Path(csv_path)
    else:
        out_stem = Path(out_path).stem
        out_dir = Path(out_path).parent
        csv_file = out_dir / f"{out_stem}_irc.csv"

    csv_file.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['index', 'energy', 'rxcoord'])
        for i, (e, r) in enumerate(zip(energies, rxcoords), start=1):
            writer.writerow([i, e, r])

    print(f"[OK] Extracted {len(energies)} IRC data points")
    print(f"     CSV file: {csv_file}")
    print(f"     Energy range: {min(energies):.6f} ~ {max(energies):.6f}")
    print(f"     RxCoord range: {min(rxcoords):.4f} ~ {max(rxcoords):.4f}")

    return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    out_file = sys.argv[1]
    csv_file = sys.argv[2] if len(sys.argv) > 2 else ""
    sys.exit(extract_to_csv(out_file, csv_file))
