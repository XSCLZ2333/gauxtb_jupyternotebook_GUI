#!/usr/bin/env python3
"""
修改gjf开头脚本.py
批量遍历文件夹及其子文件夹，统一修改所有 .gjf 文件的 Link 0 与路由段，
保留标题、电荷/自旋多重度、坐标以及后续 --Link1-- 段不变，并在修改前生成 .gjf.bak 备份。
"""

import os
import sys
from pathlib import Path


DEFAULT_MEM = "30GB"
DEFAULT_NPROC = "20"
DEFAULT_ROUTE = "#p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc"


def _is_charge_mult_line(line: str) -> bool:
    parts = line.strip().split()
    if len(parts) != 2:
        return False
    try:
        int(parts[0])
        mult = int(parts[1])
        return mult >= 1
    except ValueError:
        return False


def find_title_line(lines):
    """
    定位 .gjf 首个任务块中的标题起始行索引（支持多行路由、多行标题、纯数字标题）。
    仅处理首个 --Link1-- 之前的头部，不会破坏后续多步任务段。
    """
    n = len(lines)
    link1_idx = n
    for i, line in enumerate(lines):
        if line.strip().lower() == '--link1--':
            link1_idx = i
            break

    route_start = None
    for i in range(link1_idx):
        if lines[i].strip().startswith('#'):
            route_start = i
            break

    if route_start is not None:
        idx = route_start + 1
        while idx < link1_idx and lines[idx].strip() != '':
            idx += 1
        while idx < link1_idx and lines[idx].strip() == '':
            idx += 1
        title_start = idx
        if title_start < link1_idx:
            idx = title_start
            while idx < link1_idx and lines[idx].strip() != '':
                idx += 1
            while idx < link1_idx and lines[idx].strip() == '':
                idx += 1
            if idx < link1_idx and _is_charge_mult_line(lines[idx]):
                return title_start

    # 兜底：跳过 % / # 查找严格整数电荷自旋行
    start = route_start + 1 if route_start is not None else 0
    for i in range(start, link1_idx):
        stripped = lines[i].strip()
        if not stripped or stripped.startswith('%') or stripped.startswith('#'):
            continue
        if _is_charge_mult_line(stripped):
            j = i - 1
            while j >= start and lines[j].strip() == '':
                j -= 1
            if j < start or lines[j].strip().startswith(('%', '#')):
                return i
            title_start = j
            while (
                title_start - 1 >= start
                and lines[title_start - 1].strip() != ''
                and not lines[title_start - 1].strip().startswith(('%', '#'))
            ):
                title_start -= 1
            return title_start

    return None


def modify_gjf_file(
    file_path: str,
    mem: str = DEFAULT_MEM,
    nproc: str = DEFAULT_NPROC,
    route_line: str = DEFAULT_ROUTE,
    backup: bool = True,
):
    """修改单个 .gjf 文件头部，保留标题、坐标及 --Link1-- 后的全部内容。"""
    p = Path(file_path)
    original_content = p.read_text(encoding='utf-8', errors='replace')
    normalized = original_content.replace('\r\n', '\n').replace('\r', '\n')
    lines = normalized.split('\n')

    title_idx = find_title_line(lines)
    if title_idx is None:
        raise ValueError("未找到标题/电荷自旋行，无法安全替换头部")

    if backup:
        backup_path = p.with_suffix('.gjf.bak')
        backup_path.write_text(original_content, encoding='utf-8')

    preserved_link0 = [
        line.strip()
        for line in lines[:title_idx]
        if line.strip().lower().startswith('%oldchk=')
    ]

    base_name = p.stem
    new_header = [
        f"%mem={mem}",
        f"%nproc={nproc}",
        *preserved_link0,
        f"%chk={base_name}.chk",
        route_line,
        "",
    ]
    new_content = '\n'.join(new_header) + '\n' + '\n'.join(lines[title_idx:])
    p.write_text(new_content, encoding='utf-8')


def modify_gjf_files(
    root_folder,
    mem: str = DEFAULT_MEM,
    nproc: str = DEFAULT_NPROC,
    route_line: str = DEFAULT_ROUTE,
    backup: bool = True,
):
    """遍历文件夹及其子文件夹，修改所有 .gjf 文件的开头部分"""
    file_count = 0
    error_files = []

    for foldername, _subfolders, filenames in os.walk(root_folder):
        for filename in sorted(filenames):
            if filename.lower().endswith('.gjf'):
                file_path = os.path.join(foldername, filename)
                try:
                    modify_gjf_file(
                        file_path,
                        mem=mem,
                        nproc=nproc,
                        route_line=route_line,
                        backup=backup,
                    )
                    print(f"✓ 已处理: {file_path}")
                    file_count += 1
                except Exception as e:
                    error_msg = f"✗ 处理失败: {file_path} - 错误: {e}"
                    print(error_msg)
                    error_files.append(error_msg)

    print("\n" + "=" * 60)
    print("处理完成！")
    print(f"成功处理文件数: {file_count}")

    if error_files:
        print(f"处理失败文件数: {len(error_files)}")
        print("\n失败的文件列表:")
        for error in error_files:
            print(f"  {error}")
    else:
        print("所有文件处理成功！")

    return file_count, error_files


def get_folder_from_user():
    """获取用户输入的文件夹路径"""
    args = [a for a in sys.argv[1:] if a not in ('-y', '--yes')]
    if args:
        folder_path = args[0]
    else:
        print("高斯输入文件(.gjf)批量修改工具")
        print("=" * 60)
        print("将修改所有 .gjf 文件的开头为:")
        print(f"  %mem={DEFAULT_MEM}")
        print(f"  %nproc={DEFAULT_NPROC}")
        print("  %chk=文件名.chk（自动与文件名保持一致）")
        print(f"  {DEFAULT_ROUTE}")
        print("=" * 60)
        print("注意：将保留文件的标题、坐标及 --Link1-- 后续段，并自动生成 .gjf.bak 备份")
        print("=" * 60)
        folder_path = input("请输入要处理的文件夹路径: ").strip()

    folder_path = folder_path.strip('"').strip("'")
    if not os.path.exists(folder_path):
        print(f"错误: 路径 '{folder_path}' 不存在！")
        return None
    if not os.path.isdir(folder_path):
        print(f"错误: '{folder_path}' 不是文件夹！")
        return None
    return folder_path


def main():
    auto_yes = any(a in ('-y', '--yes') for a in sys.argv[1:])
    folder_path = get_folder_from_user()
    if folder_path:
        print(f"\n将开始处理文件夹: {folder_path}")
        if auto_yes:
            modify_gjf_files(folder_path)
        else:
            confirm = input("\n是否继续？(y/n): ").strip().lower()
            if confirm in ['y', 'yes', '是', '确认']:
                print("\n开始处理...")
                print("-" * 60)
                modify_gjf_files(folder_path)
            else:
                print("操作已取消。")
    if not auto_yes:
        input("\n按Enter键退出...")


if __name__ == "__main__":
    main()
