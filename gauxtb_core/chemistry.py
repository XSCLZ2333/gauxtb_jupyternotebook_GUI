"""Shared Gaussian orientation and XYZ formatting helpers."""

import re
from collections.abc import Iterable

ATOMIC_SYMBOLS = dict(enumerate((
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
    "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce "
    "Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn "
    "Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
).split(), start=1))

Atom = tuple[str, float, float, float]

_ORIENTATION_NAMES = {"Input orientation:", "Standard orientation:", "Z-Matrix orientation:"}
_POINT_MARKER = re.compile(r"Point Number:\s*(\d+)\s+Path Number:\s*(\d+)", re.IGNORECASE)
_GAUSSIAN_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[DEde][+-]?\d+)?"


def _gaussian_float(value: str) -> float:
    return float(value.replace("D", "E").replace("d", "e"))


def _is_separator(line: str) -> bool:
    return len(line) >= 3 and not line.strip("-")


def atoms_to_xyz(atoms: Iterable[Atom], comment: str = "") -> str:
    rows = [f"{symbol} {x:.8f} {y:.8f} {z:.8f}" for symbol, x, y, z in atoms]
    return "\n".join([str(len(rows)), comment, *rows]) + "\n"


def parse_orientation_block(lines: Iterable[str]) -> list[Atom]:
    """Parse a full Gaussian orientation table or its coordinate rows."""
    rows = [line.strip() for line in lines if line.strip()]
    separators = [i for i, line in enumerate(rows) if _is_separator(line)]
    if separators:
        if len(separators) != 3:
            return []
        rows = rows[separators[1] + 1:separators[2]]
    elif rows and rows[0] in _ORIENTATION_NAMES:
        return []

    atoms = []
    for row in rows:
        fields = row.split()
        if len(fields) != 6:
            return []
        try:
            int(fields[0])
            number = int(fields[1])
            int(fields[2])
            symbol = "X" if number in (-1, 0) else ATOMIC_SYMBOLS[number]
            x, y, z = map(_gaussian_float, fields[3:])
        except (ValueError, KeyError):
            return []
        atoms.append((symbol, x, y, z))
    return atoms


class _OrientationParser:
    """Collect complete orientation tables across successive lines."""

    def __init__(self):
        self._name = None
        self._rows: list[str] = []
        self._separators = 0

    def feed_line(self, line: str) -> tuple[str, list[Atom]] | None:
        line = line.strip()
        if line in _ORIENTATION_NAMES:
            self._name = line
            self._rows.clear()
            self._separators = 0
        elif self._name is not None:
            if _is_separator(line):
                self._separators += 1
                if self._separators == 3:
                    name, self._name = self._name, None
                    atoms = parse_orientation_block(self._rows)
                    self._rows.clear()
                    if atoms:
                        return name, atoms
            elif self._separators == 2:
                self._rows.append(line)
        return None
