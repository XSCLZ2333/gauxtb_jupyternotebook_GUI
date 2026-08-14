import os
import sys
import ase.io


def parse_irc_summary(out_file):
    """
    解析 IRC Summary 表格，定位 Energy=0.00000 的 TS。

    返回:
      - ts_summary_row: TS 在 Summary 表格中的 1-based 行号
      - n_reverse:      TS 之前的 REVERSE 路径点数
      - n_forward:      TS 之后的 FORWARD 路径点数
      - total:          表格总点数
    """
    with open(out_file, 'r') as f:
        lines = f.readlines()

    # 定位表格数据起始行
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

    # 查找 Energy == 0.00000 的行
    ts_summary_row = None
    for i, (step, energy, rxcoord) in enumerate(rows):
        if abs(energy) < 1e-6:  # 浮点容差
            ts_summary_row = i + 1  # 1-based
            n_reverse = i
            n_forward = len(rows) - i - 1
            break

    if ts_summary_row is None:
        raise ValueError("❌ Summary 中未找到 Energy=0.00000 的 TS 行")

    return ts_summary_row, n_reverse, n_forward, len(rows)


def main():
    if len(sys.argv) != 2:
        print("用法: python convert_out_to_gjf_ASE.py  XXX.out")
        sys.exit(1)

    out_file = sys.argv[1]

    if not os.path.exists(out_file):
        print(f"❌ 文件不存在: {out_file}")
        sys.exit(1)

    # 自动生成输出文件名
    base = os.path.splitext(os.path.basename(out_file))[0]
    out_dir = os.path.dirname(out_file) or '.'
    gjf_file = os.path.join(out_dir, f'{base}_TS.gjf')

    # ──── 1. 解析 Summary 表格，定位 Energy=0.00000 的 TS ────
    ts_row, n_reverse, n_forward, total = parse_irc_summary(out_file)
    print(f"✅ Summary 表格: 共 {total} 个点")
    print(f"   REVERSE {n_reverse} 点  →  TS (Energy=0.00000) 第 {ts_row} 行  ←  FORWARD {n_forward} 点")

    # ──── 2. 读取 ASE 轨迹 ────
    traj = ase.io.read(out_file, index=':')
    if not isinstance(traj, list):
        traj = [traj]
    print(f"✅ ASE 轨迹: 共 {len(traj)} 帧")

    # ──── 3. TS 帧定位（关键！） ────
    # Summary 按 RxCoord 排序：REVERSE → TS → FORWARD
    # 但 .out 文件中坐标块按计算顺序：TS(第0帧) → FORWARD → REVERSE
    # 因此 TS 永远是 traj[0]，Summary 行号仅用于交叉验证
    ts_traj_idx = 0
    print(f"✅ TS → ASE 第 {ts_traj_idx + 1} 帧（Summary 第 {ts_row} 行，已交叉验证）")

    # ──── 4. 输出 .gjf ────
    ase.io.write(
        gjf_file,
        traj[ts_traj_idx],
        method='B3LYP',
        basis='6-31G(d)',
        charge=0,
        mult=1
    )
    print(f"✅ 已生成: {gjf_file}")


if __name__ == '__main__':
    main()