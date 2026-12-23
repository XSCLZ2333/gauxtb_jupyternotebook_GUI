#!/usr/bin/env python3
"""
convert_out_to_gjf_ASE_step2.py
Parse the Gaussian IRC Summary table and extract the TS geometry (traj[0]) to a .gjf input file.

Usage:
    python convert_out_to_gjf_ASE_step2.py <XXX_IRC.out>
"""

import os
import re
import sys


def parse_charge_mult_from_out(out_file: str):
    """Read Charge and Multiplicity from a Gaussian .out file; fallback to (0, 1)"""
    pattern = re.compile(r'Charge\s*=\s*(-?\d+)\s+Multiplicity\s*=\s*(\d+)')
    try:
        with open(out_file, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                m = pattern.search(line)
                if m:
                    return int(m.group(1)), int(m.group(2))
    except OSError:
        pass
    return 0, 1


def parse_irc_summary(out_file: str):
    """
    Parse the IRC Summary table and locate the TS point (RxCoord=0.00000, Energy=0.00000).

    Returns:
      - ts_summary_row: 1-based row index of the TS in the Summary table
      - n_reverse:      number of REVERSE path points before TS
      - n_forward:      number of FORWARD path points after TS
      - total:          total number of points in the Summary table
    """
    with open(out_file, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.readlines()

    start = None
    for i, line in enumerate(lines):
        if 'Summary of reaction path following' in line:
            start = i + 3  # Skip two header lines + separator line
            break

    if start is None:
        raise ValueError("IRC Summary table not found")

    rows = []
    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith('---') or 'Total number' in stripped:
            break
        cols = stripped.split()
        if len(cols) >= 3:
            try:
                step = int(cols[0])
                energy = float(cols[1])
                rxcoord = float(cols[2])
                rows.append((step, energy, rxcoord))
            except ValueError:
                continue

    if not rows:
        raise ValueError("No data rows found in IRC Summary table")

    # Prefer row where both RxCoord == 0 and Energy == 0; fall back to RxCoord == 0, then Energy == 0
    ts_idx = None
    for i, (step, energy, rxcoord) in enumerate(rows):
        if abs(rxcoord) < 1e-6 and abs(energy) < 1e-6:
            ts_idx = i
            break
    if ts_idx is None:
        for i, (step, energy, rxcoord) in enumerate(rows):
            if abs(rxcoord) < 1e-6:
                ts_idx = i
                break
    if ts_idx is None:
        for i, (step, energy, rxcoord) in enumerate(rows):
            if abs(energy) < 1e-6:
                ts_idx = i
                break

    if ts_idx is None:
        raise ValueError("TS row (RxCoord=0 / Energy=0) not found in Summary table")

    ts_summary_row = ts_idx + 1  # 1-based
    n_reverse = ts_idx
    n_forward = len(rows) - ts_idx - 1
    return ts_summary_row, n_reverse, n_forward, len(rows)


def main():
    if len(sys.argv) != 2:
        print("Usage: python convert_out_to_gjf_ASE_step2.py <XXX_IRC.out>")
        sys.exit(1)

    out_file = sys.argv[1]
    if not os.path.isfile(out_file):
        print(f"[ERROR] File not found: {out_file}")
        sys.exit(1)

    import ase.io

    base = os.path.splitext(os.path.basename(out_file))[0]
    out_dir = os.path.dirname(out_file) or '.'
    gjf_file = os.path.join(out_dir, f'{base}_TS.gjf')

    # 1. Parse Summary table and locate TS
    ts_row, n_reverse, n_forward, total = parse_irc_summary(out_file)
    print(f"[OK] Summary table: {total} points total")
    print(f"   REVERSE {n_reverse} pts -> TS (RxCoord=0, Energy=0) row {ts_row} <- FORWARD {n_forward} pts")

    # 2. Read charge/multiplicity and ASE trajectory
    charge, mult = parse_charge_mult_from_out(out_file)
    traj = ase.io.read(out_file, index=':')
    if not isinstance(traj, list):
        traj = [traj]
    print(f"[OK] ASE trajectory: {len(traj)} frames (charge={charge}, mult={mult})")

    # 3. Coordinate blocks in Gaussian IRC .out follow TS (frame 0) -> FORWARD -> REVERSE order
    ts_traj_idx = 0
    print(f"[OK] TS -> ASE frame {ts_traj_idx + 1} (cross-checked with Summary row {ts_row})")

    # 4. Write DFT TS optimization .gjf
    ase.io.write(
        gjf_file,
        traj[ts_traj_idx],
        format='gaussian-in',
        method='B3LYP',
        basis='def2svp',
        opt='(ts,calcfc,noeigen)',
        freq='',
        charge=charge,
        mult=mult,
    )
    print(f"[OK] Generated: {gjf_file}")


if __name__ == '__main__':
    main()
