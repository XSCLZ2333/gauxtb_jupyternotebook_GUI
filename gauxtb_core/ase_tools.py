"""ASE-backed Gaussian conversion, with ASE loaded only for conversions."""

import re
from pathlib import Path

from .chemistry import _GAUSSIAN_NUMBER
from .gjf import _parse_int_charge_mult as _parse_int_charge_mult
from .gjf import modify_single_gjf, read_gjf_header
from .irc import _read_irc_summary, _ts_index

IRC_ROUTE = "#p IRC(maxpoint=25,lqa,calcall) external='python runxtb.py'"


def _original_header(gjf_path: str) -> dict:
    if not gjf_path:
        return {}
    try:
        return read_gjf_header(gjf_path)
    except OSError:
        return {}


def extract_charge_mult_from_gjf(gjf_path: str) -> tuple[int, int]:
    """Read Gaussian input charge and multiplicity, defaulting to a neutral singlet."""
    header = _original_header(gjf_path)
    charge, mult = header.get("charge"), header.get("mult")
    return (charge, mult) if charge is not None and mult is not None else (0, 1)


def out_to_gjf(
    out_path: str,
    output_dir: str = "",
    method: str = "B3LYP",
    basis: str = "def2svp",
    mem: str = "30GB",
    nproc: str = "20",
    route_override: str = "",
    original_gjf: str = "",
    suffix: str = "_IRC",
) -> tuple[bool, str, str]:
    """Convert the final output geometry to an IRC input."""
    path = Path(out_path)
    if not path.is_file():
        return False, f"[ERROR] .out file not found: {out_path}", ""
    try:
        import ase.io
    except ImportError:
        return False, "[ERROR] ASE is not installed! Run: pip install ase", ""

    try:
        # Gaussian logs can include text in the platform's local encoding.
        with path.open(encoding="utf-8", errors="replace") as stream:
            atoms = ase.io.read(stream, index=-1, format="gaussian-out")
        header = _original_header(original_gjf)
        charge = header.get("charge")
        charge = 0 if charge is None else charge
        mult = header.get("mult") or 1
        # Preserve the original Gaussian input settings when using the defaults.
        if mem == "30GB":
            mem = header.get("mem") or mem
        if nproc == "20":
            nproc = header.get("nproc") or nproc

        target = Path(output_dir) if output_dir else path.parent
        target.mkdir(parents=True, exist_ok=True)
        gjf = target / f"{path.stem}{suffix}.gjf"
        ase.io.write(str(gjf), atoms, format="gaussian-in", method=method, basis=basis, charge=charge, mult=mult)

        route = route_override or IRC_ROUTE
        ok, message, _ = modify_single_gjf(gjf, mem, nproc, route, backup=False)
        if not ok:
            return True, f"[WARN] ASE conversion succeeded but header update failed: {message}\n   File: {gjf}", str(gjf)
        return True, f"[OK] Converted: {path.name} -> {gjf.name}\n   charge={charge} mult={mult} route={route}", str(gjf)
    except Exception as exc:
        return False, f"[ERROR] ASE conversion failed: {exc}", ""


def find_ts_output(out_path: str) -> str | None:
    """Locate the matching _TS.out, falling back to the supplied output."""
    path = Path(out_path)
    if not path.is_file():
        return None
    if "_TS" in path.stem:
        return str(path)
    candidate = path.with_stem(path.stem + "_TS")
    if candidate.is_file():
        return str(candidate)
    return str(path) if path.suffix.lower() == ".out" else None


def parse_irc_summary(out_file: str) -> tuple[int, int, int, int]:
    """Return the 1-based TS row, reverse and forward counts, and total rows."""
    rows = _read_irc_summary(out_file)
    ts_index = _ts_index(rows)
    return ts_index + 1, ts_index, len(rows) - ts_index - 1, len(rows)


def extract_ts_energy(irc_out_path: str) -> str:
    pattern = re.compile(rf"Energies reported relative to the TS energy of\s+({_GAUSSIAN_NUMBER})")
    try:
        with Path(irc_out_path).open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if match := pattern.search(line):
                    return match[1]
    except OSError:
        pass
    return "unknown"


def extract_irc_ts_to_gjf(
    irc_out_path: str,
    output_dir: str = "",
    original_gjf: str = "",
    method: str = "B3LYP",
    basis: str = "def2svp",
    mem: str = "30GB",
    nproc: str = "20",
) -> tuple[bool, str, str]:
    """Use the initial Gaussian IRC geometry to write a DFT TS input."""
    path = Path(irc_out_path)
    if not path.is_file():
        return False, f"[ERROR] File not found: {irc_out_path}", ""
    try:
        import ase.io
    except ImportError:
        return False, "[ERROR] ASE is not installed! Run: pip install ase", ""

    try:
        ts_row, n_reverse, n_forward, total = parse_irc_summary(irc_out_path)
        with path.open(encoding="utf-8", errors="replace") as stream:
            trajectory = ase.io.read(stream, index=":", format="gaussian-out")
        # Gaussian prints the TS before following either IRC branch.
        atoms = trajectory[0] if isinstance(trajectory, list) else trajectory
        charge, mult = extract_charge_mult_from_gjf(original_gjf)
        target = Path(output_dir) if output_dir else path.parent
        target.mkdir(parents=True, exist_ok=True)
        gjf = target / f"{path.stem}_TS.gjf"
        ase.io.write(str(gjf), atoms, format="gaussian-in", method=method, basis=basis, charge=charge, mult=mult)

        route = f"#p {method.lower()} {basis} opt=(ts,calcfc,noeigen) freq em=gd3bj scf=xqc"
        ok, message, _ = modify_single_gjf(gjf, mem, nproc, route, backup=False)
        if not ok:
            return False, f"[ERROR] Failed to write IRC TS header: {message}", str(gjf)

        ts_energy = extract_ts_energy(irc_out_path)
        message = (
            f"[OK] IRC TS geometry saved: {gjf.name}\n"
            f"   Summary: {total} points total, REVERSE {n_reverse} -> TS row {ts_row} <- FORWARD {n_forward}\n"
            f"   TS Energy = {ts_energy} Hartree, charge={charge} mult={mult}"
        )
        return True, message, str(gjf)
    except Exception as exc:
        return False, f"[ERROR] IRC TS extraction failed: {exc}", ""
