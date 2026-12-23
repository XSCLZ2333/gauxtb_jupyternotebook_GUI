#!/usr/bin/env python3
"""
batch_modify_gjf_header.py
Recursively traverse a directory and update Link 0 and route headers of all .gjf files
while preserving title, charge/multiplicity, molecular coordinates, %oldchk, and --Link1-- sections.
Creates a .gjf.bak backup before modifying each file by default.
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
    Locate the starting index of the title block in the first Gaussian job step
    (supports multi-line routes, multi-line titles, and numeric titles).
    Only inspects content before the first --Link1-- separator.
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

    # Fallback: scan for first integer charge/multiplicity line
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
    """Update the header of a single .gjf file while preserving body and --Link1-- steps."""
    p = Path(file_path)
    original_content = p.read_text(encoding='utf-8', errors='replace')
    normalized = original_content.replace('\r\n', '\n').replace('\r', '\n')
    lines = normalized.split('\n')

    title_idx = find_title_line(lines)
    if title_idx is None:
        raise ValueError("Title/charge-multiplicity section not found; cannot safely replace header")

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
    """Recursively update all .gjf files under root_folder"""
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
                    print(f"[OK] Processed: {file_path}")
                    file_count += 1
                except Exception as e:
                    error_msg = f"[ERROR] Failed: {file_path} - {e}"
                    print(error_msg)
                    error_files.append(error_msg)

    print("\n" + "=" * 60)
    print("Batch processing completed!")
    print(f"Succeeded: {file_count}")

    if error_files:
        print(f"Failed: {len(error_files)}")
        print("\nFailed files:")
        for error in error_files:
            print(f"  {error}")
    else:
        print("All files processed successfully!")

    return file_count, error_files


def get_folder_from_user():
    """Resolve target directory from CLI arguments or interactive prompt"""
    args = [a for a in sys.argv[1:] if a not in ('-y', '--yes')]
    if args:
        folder_path = args[0]
    else:
        print("Gaussian Input (.gjf) Batch Header Modifier")
        print("=" * 60)
        print("All .gjf headers will be updated to:")
        print(f"  %mem={DEFAULT_MEM}")
        print(f"  %nproc={DEFAULT_NPROC}")
        print("  %chk=<filename>.chk (auto-matched to filename)")
        print(f"  {DEFAULT_ROUTE}")
        print("=" * 60)
        print("Note: Title, coordinates, and --Link1-- steps are preserved; .gjf.bak backups are created.")
        print("=" * 60)
        folder_path = input("Enter target directory path: ").strip()

    folder_path = folder_path.strip('"').strip("'")
    if not os.path.exists(folder_path):
        print(f"Error: Path '{folder_path}' does not exist!")
        return None
    if not os.path.isdir(folder_path):
        print(f"Error: '{folder_path}' is not a directory!")
        return None
    return folder_path


def main():
    auto_yes = any(a in ('-y', '--yes') for a in sys.argv[1:])
    folder_path = get_folder_from_user()
    if folder_path:
        print(f"\nTarget directory: {folder_path}")
        if auto_yes:
            modify_gjf_files(folder_path)
        else:
            confirm = input("\nProceed? (y/n): ").strip().lower()
            if confirm in ['y', 'yes']:
                print("\nProcessing...")
                print("-" * 60)
                modify_gjf_files(folder_path)
            else:
                print("Operation cancelled.")
    if not auto_yes:
        input("\nPress Enter to exit...")


if __name__ == "__main__":
    main()
