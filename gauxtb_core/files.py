"""Gaussian output archiving and whitelist-based workspace cleanup."""

import shutil
from pathlib import Path

GAUSSIAN_OUTPUT_EXTENSIONS = {
    ".out", ".log", ".chk", ".fchk", ".fck", ".fch", ".wfn", ".rwf",
    ".int", ".d2e", ".scf", ".bcf", ".dat", ".ges",
}
INTERMEDIATE_EXACT_NAMES = {
    "xtb_std.out", "xtbrestart", "xtbhess.xyz", "xtbtopo.mol",
    "xtbopt.xyz", "xtbopt.log", "xtb.out", ".xtboptok", "not_converged",
    "gau_xtb.xyz", "gau_xtb.engrad", "gau_xtb.hessian",
    "energy", "gradient", "hessian", "charges", "wbo", "vibspectrum",
    "g98.out", "hessian.out", "molden.input", "pcgrad",
}
INTERMEDIATE_SCRATCH_EXTS = {".ein", ".eou", ".rwf", ".int", ".d2e", ".skr", ".scr"}
SCRATCH_DIR_NAME = ".gauxtb_scratch"

_RUNXTB_CODE = """from gauxtb.api import GauXTB
import sys


def main():
    if len(sys.argv) < 3:
        print("Usage: python runxtb.py <layer> <input_file> ...", file=sys.stderr)
        sys.exit(1)
    gauxtb = GauXTB(name=sys.argv[2])
    gauxtb.run()


if __name__ == "__main__":
    main()
"""


def collect_output_files(source_dir: str, base_name: str) -> list[Path]:
    """Collect files matching the given filename stem and an output extension."""
    source = Path(source_dir)
    if not source.is_dir():
        return []
    return sorted(
        path for path in source.iterdir()
        if path.stem == base_name and path.suffix.lower() in GAUSSIAN_OUTPUT_EXTENSIONS
        and path.is_file()
    )


def _transfer_files(
    files: list[Path], target: Path, copy_mode: bool
) -> tuple[list[Path], list[str]]:
    transferred, details = [], []
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return transferred, [f"[ERROR] {target}: {exc}"]

    for source in files:
        source = Path(source)
        dest = target / source.name
        try:
            if source.resolve() == dest.resolve():
                continue
            counter = 1
            while dest.exists() or dest.is_symlink():
                dest = target / f"{source.stem}_{counter}{source.suffix}"
                counter += 1

            if copy_mode:
                shutil.copy2(source, dest)
            else:
                shutil.move(source, dest)
            transferred.append(dest)
            verb = "COPY" if copy_mode else "MOVE"
            details.append(f"[{verb}] {source.name} -> {dest}")
        except OSError as exc:
            details.append(f"[ERROR] {source.name} - {exc}")
    return transferred, details


def move_output_files(
    files: list[Path], output_dir: str, copy_mode: bool = False
) -> tuple[int, list[str]]:
    if not files:
        return 0, ["[WARN] No output files found"]
    transferred, details = _transfer_files(files, Path(output_dir), copy_mode)
    return len(transferred), details


def auto_organize_outputs(
    source_dir: str, output_dir: str, base_name: str, copy_mode: bool = False
) -> tuple[bool, str, list[str]]:
    """Archive one job under output_dir/base_name and report transferred paths."""
    files = collect_output_files(source_dir, base_name)
    if not files:
        return False, f"[WARN] No output files found for {base_name}", []
    root = Path(output_dir) if output_dir else Path(source_dir) / "outputs"
    transferred, details = _transfer_files(files, root / base_name, copy_mode)
    ok = bool(transferred) and not any(item.startswith("[ERROR]") for item in details)
    message = "\n".join(details) or f"[WARN] Output files are already in {root / base_name}"
    return ok, message, [str(path) for path in transferred]


def list_output_folder(folder_path: str) -> list[dict]:
    folder = Path(folder_path)
    if not folder.is_dir():
        return []
    items = []
    for item in sorted(folder.rglob("*")):
        is_dir = item.is_dir()
        if is_dir or item.is_file():
            items.append({
                "name": str(item.relative_to(folder)),
                "path": str(item),
                "is_dir": is_dir,
                "size": None if is_dir else item.stat().st_size,
            })
    return items


def _is_known_intermediate_file(path: Path) -> bool:
    name = path.name.lower()
    suffix = path.suffix.lower()
    return (
        name in INTERMEDIATE_EXACT_NAMES
        or suffix in INTERMEDIATE_SCRATCH_EXTS
        or (name.startswith("gau-") and suffix in {".inp", ".out", ".msg", ".chk"})
    )


def cleanup_intermediate_files(work_dir: str, base_name: str = "") -> int:
    """Remove whitelisted files in work_dir, including shared xTB scratch names."""
    work = Path(work_dir)
    if not work.is_dir():
        return 0
    removed = 0
    for path in work.iterdir():
        if path.is_file() and _is_known_intermediate_file(path):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def cleanup_scratch_dir(work_dir: str) -> bool:
    """Return whether a real workspace scratch directory was removed."""
    scratch = Path(work_dir) / SCRATCH_DIR_NAME
    if scratch.is_symlink() or not scratch.is_dir():
        return False
    shutil.rmtree(scratch, ignore_errors=True)
    return not scratch.exists()


def ensure_runxtb(target_dir: str) -> Path:
    """Create the Gaussian external helper in target_dir if it is absent."""
    directory = Path(target_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "runxtb.py"
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(_RUNXTB_CODE)
    except FileExistsError:
        if not path.is_file():
            raise
    return path
