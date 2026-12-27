"""Pure-Python Gaussian geometry parsing and IRC data export."""

import csv
import io
import re
from collections.abc import Iterable
from pathlib import Path

from .chemistry import ATOMIC_SYMBOLS, Atom, _POINT_MARKER, _OrientationParser, _gaussian_float, _is_separator, atoms_to_xyz
from .gjf import _charge_mult_index

HARTREE_TO_KCAL = 627.509474
_SUMMARY_MARKER = "Summary of reaction path following"
_ELEMENT_LABEL = re.compile(r"^([a-z]{1,2})(?:\d+|[-(].*)?$", re.IGNORECASE)
_SYMBOLS = set(ATOMIC_SYMBOLS.values())
_SummaryRow = tuple[int, float, float]


def _summary_rows(lines: Iterable[str]) -> list[_SummaryRow]:
    rows = []
    for line in lines:
        stripped = line.strip()
        if "Total number" in stripped or (rows and _is_separator(stripped)):
            break
        fields = stripped.split()
        if len(fields) >= 3:
            try:
                rows.append((int(fields[0]), _gaussian_float(fields[1]), _gaussian_float(fields[2])))
            except ValueError:
                continue
    return rows


def _read_irc_summary(out_path: str) -> list[_SummaryRow]:
    with Path(out_path).open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if _SUMMARY_MARKER in line:
                rows = _summary_rows(stream)
                if rows:
                    return rows
                raise ValueError("No data rows found in IRC Summary table")
    raise ValueError("IRC Summary table not found")


def _ts_index(rows: list[_SummaryRow]) -> int:
    zero_coordinate = zero_energy = None
    for index, (_, energy, coordinate) in enumerate(rows):
        energy_zero, coordinate_zero = abs(energy) < 1e-6, abs(coordinate) < 1e-6
        if energy_zero and coordinate_zero:
            return index
        if coordinate_zero and zero_coordinate is None:
            zero_coordinate = index
        if energy_zero and zero_energy is None:
            zero_energy = index
    if zero_coordinate is not None:
        return zero_coordinate
    if zero_energy is not None:
        return zero_energy
    raise ValueError("TS row (RxCoord=0 / Energy=0) not found in IRC Summary table")


def parse_irc_table(out_path: str) -> tuple[list[float], list[float]]:
    """Return (relative energies in Hartree, reaction coordinates)."""
    try:
        rows = _read_irc_summary(out_path)
    except (OSError, ValueError):
        return [], []
    return [energy for _, energy, _ in rows], [coordinate for _, _, coordinate in rows]


def plot_irc_curve(out_path: str, title: str = "") -> tuple[bytes | None, str]:
    path = Path(out_path)
    if not path.is_file():
        return None, f"[WARN] File not found: {out_path}"
    try:
        rows = _read_irc_summary(out_path)
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure

        energies = [energy for _, energy, _ in rows]
        coordinates = [coordinate for _, _, coordinate in rows]
        figure = Figure(figsize=(8, 5), dpi=300)
        canvas = FigureCanvasAgg(figure)
        axes = figure.subplots()
        axes.plot(coordinates, energies, "b-o", markersize=4, linewidth=1.5, label="IRC path")
        axes.axhline(y=0, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
        axes.axvline(x=0, color="gray", linestyle="--", linewidth=0.8, alpha=0.7)
        try:
            ts_index = _ts_index(rows)
        except ValueError:
            pass
        else:
            axes.plot(coordinates[ts_index], energies[ts_index], "r*", markersize=12, label="TS")
        axes.set_xlabel("RxCoord (amu^1/2 Bohr)")
        axes.set_ylabel("Relative Energy (Hartree)")
        axes.set_title(title or f"IRC: {path.stem}")
        axes.legend()
        axes.grid(True, alpha=0.3)
        figure.tight_layout()
        buffer = io.BytesIO()
        canvas.print_png(buffer)
        return buffer.getvalue(), f"IRC curve plotted: {len(rows)} points"
    except Exception as exc:
        return None, f"[WARN] Plotting failed: {exc}"


def _gjf_atoms(path: Path) -> list[Atom]:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    charge_index = _charge_mult_index(lines)
    if charge_index is None:
        return []
    atoms = []
    for line in lines[charge_index + 1:]:
        if not line.strip() or line.strip().lower() == "--link1--":
            break
        fields = line.replace(",", " ").split()
        label = fields[0]
        if label.isdecimal():
            symbol = "X" if label == "0" else ATOMIC_SYMBOLS.get(int(label))
        else:
            match = _ELEMENT_LABEL.fullmatch(label)
            symbol = match[1].capitalize() if match else None
        if symbol == "Bq":
            symbol = "X"
        if symbol not in _SYMBOLS and symbol != "X":
            raise ValueError(f"Unknown atom label in {path.name}: {label}")
        start = 1
        if len(fields) >= 5 and fields[1] in {"-1", "0", "+0", "1", "+1"}:
            start = 2
        try:
            x, y, z = map(_gaussian_float, fields[start:start + 3])
        except ValueError as exc:
            raise ValueError(f"Expected Cartesian coordinates in {path.name}: {line.strip()}") from exc
        atoms.append((symbol, x, y, z))
    return atoms


def parse_molecule_xyz(file_path: str, frame_index: int = -1) -> dict:
    """Preview Cartesian Gaussian inputs and complete Gaussian output orientations."""
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".gjf":
        atoms = _gjf_atoms(path)
        frames = [atoms] if atoms else []
    elif suffix == ".out":
        parser = _OrientationParser()
        frames = []
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                orientation = parser.feed_line(line)
                if orientation:
                    frames.append(orientation[1])
    else:
        raise ValueError(f"Unsupported molecule file type: {path.suffix}")
    if not frames:
        raise ValueError(f"No Cartesian geometry found in {path.name}")
    if not -len(frames) <= frame_index < len(frames):
        raise IndexError(f"Frame index {frame_index} out of range for {len(frames)} frames")
    resolved_index = frame_index % len(frames)
    atoms = frames[resolved_index]
    return {
        "filename": path.name,
        "frame_count": len(frames),
        "frame_index": resolved_index,
        "atom_count": len(atoms),
        "xyz": atoms_to_xyz(atoms, path.name),
    }


def extract_irc_trajectory(out_path: str) -> dict:
    """Pair complete orientations with IRC markers and align them to Summary rows."""
    parser = _OrientationParser()
    bound = {}
    markers = set()
    pending = None
    rows = []
    with Path(out_path).open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if _SUMMARY_MARKER in line:
                rows = _summary_rows(stream)
                break
            orientation = parser.feed_line(line)
            if orientation:
                name, _ = orientation
                if pending is None or name == "Standard orientation:" or pending[0] != "Standard orientation:":
                    pending = orientation
            if match := _POINT_MARKER.search(line):
                key = (int(match[2]), int(match[1]))
                markers.add(key)
                if pending is not None:
                    bound[key] = pending[1]
                pending = None
                parser = _OrientationParser()

    if not rows:
        raise ValueError("IRC Summary table missing or empty")
    ts_index = _ts_index(rows)
    n_reverse, n_forward = ts_index, len(rows) - ts_index - 1
    reverse_path, forward_path = 2, 1
    # A single-branch calculation can number its only branch as path 1.
    branches = {path for path, point in markers if point > 0}
    if n_reverse and not n_forward and branches == {1}:
        reverse_path = 1
    elif n_forward and not n_reverse and branches == {2}:
        forward_path = 2

    ts_key = (2, 0) if (1, 0) not in bound and (2, 0) in markers else (1, 0)
    keys = (
        [(reverse_path, point) for point in range(n_reverse, 0, -1)]
        + [ts_key]
        + [(forward_path, point) for point in range(1, n_forward + 1)]
    )
    missing = sum(key not in bound for key in keys)
    extra = len(markers - set(keys) - {(1, 0), (2, 0)})
    warning = None
    if missing or extra:
        warning = (
            f"IRC point counts do not match the Summary table: {missing} missing geometries "
            f"and {extra} extra point markers."
        )
    frames = []
    for index, ((step, energy, coordinate), key) in enumerate(zip(rows, keys)):
        frames.append({
            "index": index,
            "step": step,
            "path": key[0],
            "point": key[1],
            "rxcoord": coordinate,
            "energy_ha": energy,
            "energy_kcal": energy * HARTREE_TO_KCAL,
            "is_ts": index == ts_index,
            "xyz": atoms_to_xyz(bound[key]) if key in bound else "",
        })
    return {
        "ts_index": ts_index,
        "total_points": len(rows),
        "n_reverse": n_reverse,
        "n_forward": n_forward,
        "warning": warning,
        "frames": frames,
    }


def export_irc_csv(frames: list[dict]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["Step", "RxCoord", "Energy_Ha", "Energy_kcal_mol"])
    for frame in frames:
        writer.writerow([frame["step"], frame["rxcoord"], frame["energy_ha"], frame["energy_kcal"]])
    return buffer.getvalue().encode("utf-8-sig")


def export_trajectory_xyz(frames: list[dict]) -> str:
    blocks = []
    for index, frame in enumerate(frames, start=1):
        if not frame["xyz"]:
            continue
        count, _, coordinates = frame["xyz"].split("\n", 2)
        comment = (
            f"IRC Frame {index}/{len(frames)} | RxCoord={frame['rxcoord']:.8f} "
            f"| E={frame['energy_ha']:.8f} Ha | Path={frame['path']} Point={frame['point']}"
        )
        if frame["is_ts"]:
            comment += " | TS"
        blocks.append(f"{count}\n{comment}\n{coordinates.rstrip()}\n")
    return "".join(blocks)
