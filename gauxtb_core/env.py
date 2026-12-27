"""Environment diagnostics and Gaussian executable discovery."""

import importlib
import importlib.util
import shutil
import sys
from pathlib import Path


def check_python() -> tuple[bool, str]:
    version = sys.version_info
    ok = version >= (3, 8)
    message = f"Python {version.major}.{version.minor}.{version.micro} ({sys.executable})"
    if not ok:
        message += " - Python 3.8 or higher is recommended"
    return ok, message


def check_python_package(package_name: str, import_name: str | None = None) -> bool:
    try:
        importlib.import_module(import_name or package_name)
    except Exception:
        return False
    return True


def resolve_gaussian_path(user_path: str) -> str | None:
    """Use the explicit file if configured, otherwise look for Gaussian on PATH."""
    if user_path:
        path = Path(user_path).expanduser()
        return str(path) if path.is_file() else None
    for name in ("g16", "g16.exe", "g09"):
        found = shutil.which(name)
        if found and Path(found).is_file():
            return found
    return None


def resolve_formchk_path(g16_path: str | None) -> str | None:
    names = ("formchk", "formchk.exe")
    if g16_path:
        directory = Path(g16_path).expanduser().parent
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return str(candidate)
    for name in names:
        found = shutil.which(name)
        if found and Path(found).is_file():
            return found
    return None


def collect_environment_info(gaussian_path: str = "") -> dict:
    g16 = resolve_gaussian_path(gaussian_path)
    paths = {
        "g16": g16,
        "xtb": shutil.which("xtb"),
        "python": sys.executable,
        "formchk": resolve_formchk_path(g16),
    }
    checks = {name: bool(path) for name, path in paths.items()}
    checks["python"], _ = check_python()
    for name in ("ipywidgets", "IPython", "gauxtb", "ase", "matplotlib", "numpy"):
        key = "gauxtb_pkg" if name == "gauxtb" else name
        try:
            checks[key] = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            checks[key] = False

    python_mismatch = None
    path_python = shutil.which("python") or shutil.which("python3")
    if path_python:
        try:
            if Path(path_python).resolve() != Path(sys.executable).resolve():
                python_mismatch = (
                    f"PATH python ({path_python}) differs from the active Python ({sys.executable}). "
                    "Gaussian external calls ('python runxtb.py') may fail to find gauxtb."
                )
        except OSError:
            pass

    return {
        "paths": paths,
        "checks": checks,
        "critical_ok": all(ok for name, ok in checks.items() if name != "formchk"),
        "python_mismatch": python_mismatch,
    }
