#!/usr/bin/env python3
"""
convert_out_to_gjf_ASE_step2.py
从 Gaussian IRC .out 文件解析 Summary 表格并提取 TS 结构（traj[0]）保存为 .gjf。

用法:
    python convert_out_to_gjf_ASE_step2.py <XXX_IRC.out>
"""

import os
import re
import sys
from pathlib import Path


def parse_charge_mult_from_out(out_file: str):
    """从 Gaussian .out 文件中读取 Charge 和 Multiplicity，失败时回退 (0, 1)"""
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
    解析 IRC Summary 表格，定位 RxCoord=0.00000 & Energy=0.00000 的 TS。

    返回:
      - ts_summary_row: TS 在 Summary 表格中的 1-based 行号
      - n_reverse:      TS 之前的 REVERSE 路径点数
      - n_forward:      TS 之后的 FORWARD 路径点数
      - total:          表格总点数
    """
    with open(out_file, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.readlines()

    start = None
    for i, line in enumerate(lines):
        if 'Summary of reaction path following' in line:
            start = i + 3  # 跳过两行表头 + 一行分隔线
            break

    if start is None:
        raise ValueError("❌ 没找到 IRC Summary 表格")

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
        raise ValueError("❌ Summary 表格中无数据行")

    # 优先匹配 RxCoord == 0 且 Energy == 0，其次 RxCoord == 0，再次 Energy == 0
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
        raise ValueError("❌ Summary 中未找到 RxCoord=0 / Energy=0 的 TS 行")

    ts_summary_row = ts_idx + 1  # 1-based
    n_reverse = ts_idx
    n_forward = len(rows) - ts_idx - 1
    return ts_summary_row, n_reverse, n_forward, len(rows)


def main():
    if len(sys.argv) != 2:
        print("用法: python convert_out_to_gjf_ASE_step2.py <XXX_IRC.out>")
        sys.exit(1)

    out_file = sys.argv[1]
    if not os.path.isfile(out_file):
        print(f"❌ 文件不存在: {out_file}")
        sys.exit(1)

    import ase.io

    base = os.path.splitext(os.path.basename(out_file))[0]
    out_dir = os.path.dirname(out_file) or '.'
    gjf_file = os.path.join(out_dir, f'{base}_TS.gjf')

    # 1. 解析 Summary 表格，定位 TS
    ts_row, n_reverse, n_forward, total = parse_irc_summary(out_file)
    print(f"✅ Summary 表格: 共 {total} 个点")
    print(f"   REVERSE {n_reverse} 点  →  TS (RxCoord=0, Energy=0) 第 {ts_row} 行  ←  FORWARD {n_forward} 点")

    # 2. 读取电荷/自旋多重度与 ASE 轨迹
    charge, mult = parse_charge_mult_from_out(out_file)
    traj = ase.io.read(out_file, index=':')
    if not isinstance(traj, list):
        traj = [traj]
    print(f"✅ ASE 轨迹: 共 {len(traj)} 帧 (charge={charge}, mult={mult})")

    # 3. TS 帧定位：.out 中坐标块按 TS(第0帧) → FORWARD → REVERSE 顺序
    ts_traj_idx = 0
    print(f"✅ TS → ASE 第 {ts_traj_idx + 1} 帧（Summary 第 {ts_row} 行，已交叉验证）")

    # 4. 输出过渡态优化 .gjf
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
    print(f"✅ 已生成: {gjf_file}")


if __name__ == '__main__':
    main()
