"""Local preferences shared by the GauXTB frontends."""

import json
import os
import tempfile
import threading
from pathlib import Path

_DEFAULTS = {"g16_path": "", "last_working_dir": ""}
_WRITE_LOCK = threading.Lock()


def get_prefs_path() -> Path:
    override = os.environ.get("GAUXTB_PREFS_PATH")
    return Path(override).expanduser() if override else Path.home() / ".gauxtb_studio" / "prefs.json"


def _read_prefs(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _DEFAULTS.copy()
    if not isinstance(data, dict):
        return _DEFAULTS.copy()
    return {key: data[key] if isinstance(data.get(key), str) else default
            for key, default in _DEFAULTS.items()}


def load_prefs() -> dict[str, str]:
    return _read_prefs(get_prefs_path())


def save_prefs(g16_path: str | None = None, last_working_dir: str | None = None) -> dict[str, str]:
    """Merge supplied values and atomically replace the preferences file."""
    path = get_prefs_path()
    with _WRITE_LOCK:
        prefs = _read_prefs(path)
        if g16_path is not None:
            prefs["g16_path"] = str(g16_path)
        if last_working_dir is not None:
            prefs["last_working_dir"] = str(last_working_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as stream:
                temp_path = Path(stream.name)
                json.dump(prefs, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            temp_path.replace(path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
    return prefs


def clear_g16_pref() -> dict[str, str]:
    return save_prefs(g16_path="")
