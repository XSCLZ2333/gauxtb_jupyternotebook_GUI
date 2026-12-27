"""Read and edit the first Gaussian input section while preserving its body."""

import shutil
from pathlib import Path

_DEFAULT_ROUTE = "#p b3lyp def2svp opt=gdiis freq em=gd3bj scf=xqc"


def _parse_int_charge_mult(line: str) -> tuple[int, int] | None:
    parts = line.split()
    if len(parts) == 2:
        try:
            charge, mult = map(int, parts)
        except ValueError:
            return None
        if mult >= 1:
            return charge, mult
    return None


def _is_charge_mult_line(line: str) -> bool:
    return _parse_int_charge_mult(line) is not None


def _first_section(lines: list[str]) -> list[str]:
    for index, line in enumerate(lines):
        if line.strip().lower() == "--link1--":
            return lines[:index]
    return lines


def _section_indices(lines: list[str]) -> tuple[int, int, int | None, int | None]:
    """Return route start/end, title start, and charge/multiplicity index."""
    size = len(lines)
    route_start = next((i for i, line in enumerate(lines) if line.lstrip().startswith("#")), size)
    route_end = route_start
    while route_end < size and lines[route_end].strip():
        route_end += 1

    if route_start < size:
        title = route_end
        while title < size and not lines[title].strip():
            title += 1
        charge = title
        while charge < size and lines[charge].strip():
            charge += 1
        while charge < size and not lines[charge].strip():
            charge += 1
        if charge < size and _is_charge_mult_line(lines[charge]):
            return route_start, route_end, title, charge

    # Fallback for snippets with no route or omitted section separators.
    search_start = route_start + 1 if route_start < size else 0
    for charge in range(search_start, size):
        if not _is_charge_mult_line(lines[charge]):
            continue
        title = charge - 1
        while title >= search_start and not lines[title].strip():
            title -= 1
        if title < search_start or lines[title].lstrip().startswith(("%", "#")):
            return route_start, min(route_end, charge), None, charge
        while title > search_start and lines[title - 1].strip() and not lines[title - 1].lstrip().startswith(("%", "#")):
            title -= 1
        return route_start, min(route_end, title), title, charge
    return route_start, route_end, None, None


def find_title_line(lines: list[str]) -> int | None:
    """Return the title index, or the charge index for a titleless snippet."""
    _, _, title, charge = _section_indices(_first_section(lines))
    return title if title is not None else charge


def _charge_mult_index(lines: list[str]) -> int | None:
    return _section_indices(_first_section(lines))[3]


def read_gjf_header(gjf_path: str) -> dict:
    lines = _first_section(Path(gjf_path).read_text(encoding="utf-8-sig", errors="replace").splitlines())
    route_start, route_end, title, charge_index = _section_indices(lines)
    header = {"mem": "", "nproc": "", "chk": ""}
    link0_end = route_start if route_start < len(lines) else next(
        (index for index in (title, charge_index) if index is not None), len(lines)
    )
    for line in lines[:link0_end]:
        key, _, value = line.strip().partition("=")
        key = key.removeprefix("%").strip().lower() if key.startswith("%") else ""
        if key == "nprocshared":
            key = "nproc"
        if key in header:
            header[key] = value.strip()
    charge, mult = (None, None)
    if charge_index is not None:
        charge, mult = _parse_int_charge_mult(lines[charge_index])
    return {
        **header,
        "route": " ".join(line.strip() for line in lines[route_start:route_end]),
        "charge": charge,
        "mult": mult,
        "title": "\n".join(lines[title:charge_index]).strip() if title is not None else "",
    }


def modify_single_gjf(
    gjf_path: str,
    mem: str = "30GB",
    nproc: str = "20",
    route_line: str = _DEFAULT_ROUTE,
    chk_name: str = "",
    backup: bool = True,
) -> tuple[bool, str, str]:
    """Replace the first Link 0 and route settings and return the original route."""
    path = Path(gjf_path)
    if not path.is_file():
        return False, f"File not found: {gjf_path}", ""
    if path.suffix.lower() != ".gjf":
        return False, f"Not a .gjf file: {gjf_path}", ""

    try:
        original = path.read_text(encoding="utf-8-sig", errors="replace")
        lines = original.split("\n")
        first = _first_section(lines)
        route_start, route_end, title, charge = _section_indices(first)
        body_start = title if title is not None else charge
        if body_start is None:
            return False, "Title line not found (ensure the .gjf file contains a charge/multiplicity line)", ""

        original_route = " ".join(line.strip() for line in first[route_start:route_end])
        preserved = []
        for line in first[:min(route_start, body_start)]:
            stripped = line.strip()
            key = stripped.partition("=")[0].strip().lower()
            if stripped.startswith("%") and key not in {"%mem", "%nproc", "%nprocshared", "%chk"}:
                preserved.append(stripped)

        chk = chk_name.strip().strip("\"'") or path.stem
        if not chk.lower().endswith(".chk"):
            chk += ".chk"
        header = [f"%mem={mem}", f"%nproc={nproc}", *preserved, f"%chk={chk}", route_line.rstrip(), ""]
        if backup:
            shutil.copy2(path, path.with_suffix(".gjf.bak"))
        path.write_text("\n".join(header + lines[body_start:]), encoding="utf-8", newline="\n")
        return True, f"[OK] Updated: {path.name}", original_route
    except OSError as exc:
        return False, f"[ERROR] Failed to update: {exc}", ""


def modify_gjf_batch(
    folder_path: str,
    mem: str = "30GB",
    nproc: str = "20",
    route_line: str = _DEFAULT_ROUTE,
    backup: bool = True,
    *,
    recursive: bool = True,
    progress_callback=None,
) -> tuple[int, list[str]]:
    folder = Path(folder_path)
    if not folder.is_dir():
        return 0, [f"Path is not a directory: {folder_path}"]
    candidates = folder.rglob("*") if recursive else folder.iterdir()
    files = sorted(path for path in candidates if path.suffix.lower() == ".gjf" and path.is_file())
    if not files:
        return 0, ["No .gjf files found"]

    success = 0
    details = []
    for path in files:
        ok, message, _ = modify_single_gjf(path, mem, nproc, route_line, backup=backup)
        success += ok
        details.append(message)
        if progress_callback:
            progress_callback(message)
    details.append(f"Summary: {success} succeeded / {len(files) - success} failed ({len(files)} total)")
    return success, details
