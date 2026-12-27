# Frontend-Backend Separation & Apple Liquid Glass Web UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Decouple quantum-chemistry workflow logic from `gauxtb_gui.ipynb` into a shared `gauxtb_core/` Python package, expose it via a local FastAPI + SSE backend (`web_app/server.py`), and deliver a zero-build, offline-capable Apple Liquid Glass HTML/CSS/JS workbench with real-time `.out` step/convergence streaming, synchronized IRC 3D trajectory playback, VMD `.xyz` export, Windows `GAUSS_SCRDIR` scratch isolation, and EN/中文 toggle—while keeping `gauxtb_gui.ipynb` and all existing tests 100% compatible.

**Architecture:** Extract core modules (`env`, `prefs`, `gjf`, `files`, `runner`, `ase_tools`, `irc`) into `gauxtb_core/` with zero UI dependencies. Build `web_app/server.py` (FastAPI + Uvicorn, bound to `127.0.0.1:8868`) with a single-active-job `JobManager`, incremental read-only `.out` tailing (`OutTailWatcher`), native OS file/folder/`g16` picker, and REST + SSE endpoints. Serve a pure native HTML/CSS/JS Apple Liquid Glass frontend (`web_app/static/`) with local `3Dmol-min.js` and zero-CDN interactive SVG IRC curve. Delegate `gauxtb_gui.ipynb` Cells 0/2/4/6/8/10 to `gauxtb_core/` without breaking any contract assertions.

**Tech Stack:** Python 3.10+, FastAPI, Uvicorn, Matplotlib, NumPy, ASE (optional for pure-Python XYZ/IRC viewing; required for `out_to_gjf`), vanilla HTML5 / CSS3 (Liquid Glass optics) / ES Modules JS, offline `3Dmol.js`, pytest + httpx (FastAPI `TestClient`), Bash / Windows Batch.

**Spec:** `docs/superpowers/specs/2026-12-27-web-liquid-glass-ui-design.md`

## Global Constraints

- **Python dependencies**: Add only `fastapi>=0.115` and `uvicorn>=0.30` to `requirements.txt` (`pytest` and `httpx` are test-only). Zero Node.js / npm / frontend bundler dependencies.
- **Offline-first**: Zero runtime CDN requirements; `3Dmol-min.js` loads via `web_app/static/vendor/3Dmol-min.js` -> `~/.cache/gauxtb_gui/3Dmol-min.js` -> one-time HTTPS download fallback; IRC chart is pure local SVG.
- **Local-only security**: Server binds to `127.0.0.1` by default (port `8868`, override via `--port` / `GAUXTB_WEB_PORT`). Local user preferences live in `~/.gauxtb_studio/prefs.json` outside the git repository.
- **Windows scratch isolation**: `g16` runs with `cwd == target_work_dir`, `GAUSS_SCRDIR=<target_work_dir>/.gauxtb_scratch`, and `GAUSS_EXEDIR=Path(g16_path).parent` (plus prepended to `PATH`). Never create scratch files or `runxtb.py` in the repository root during web runs.
- **Legacy compatibility**: All 4 existing test suites (`tests/test_env_detect.py`, `tests/test_cell4_behavior.py`, `tests/test_core_modules.py`, `tests/test_notebook_contract.py`) must pass unchanged with zero weakened assertions, and every code cell in `gauxtb_gui.ipynb` must have `"outputs": []`.
- **UI language**: Default English (`en`) with top-right one-click `EN / 中文` switcher persisted in `localStorage`.
- **Single-TS focus (YAGNI)**: No bulk folder `.gjf` batch editor in the Web UI; keep standalone `batch_modify_gjf_header.py` untouched.

---

### Task 1: Shared Core Package Foundation (`prefs.py`, `env.py`, `gjf.py`, `files.py`)

**Files:**
- Create: `gauxtb_core/__init__.py`
- Create: `gauxtb_core/prefs.py`
- Create: `gauxtb_core/env.py`
- Create: `gauxtb_core/gjf.py`
- Create: `gauxtb_core/files.py`
- Test: `tests/test_gauxtb_core.py`

**Interfaces:**
- Consumes: Python stdlib (`os`, `sys`, `json`, `shutil`, `importlib`, `pathlib`, `re`).
- Produces:
  - `gauxtb_core.prefs`:
    - `get_prefs_path() -> Path` (defaults to `~/.gauxtb_studio/prefs.json`, overridable via env `GAUXTB_PREFS_PATH` for tests)
    - `load_prefs() -> dict[str, str]` (`{"g16_path": "", "last_working_dir": ""}`)
    - `save_prefs(g16_path: str | None = None, last_working_dir: str | None = None) -> dict[str, str]`
    - `clear_g16_pref() -> dict[str, str]`
  - `gauxtb_core.env`:
    - `check_python() -> tuple[bool, str]`
    - `check_python_package(package_name: str, import_name: str | None = None) -> bool`
    - `resolve_gaussian_path(user_path: str) -> str | None`
    - `resolve_formchk_path(g16_path: str | None) -> str | None`
    - `collect_environment_info(gaussian_path: str = "") -> dict`
  - `gauxtb_core.gjf`:
    - `_is_charge_mult_line(line: str) -> bool`
    - `find_title_line(lines: list[str]) -> int | None`
    - `read_gjf_header(gjf_path: str) -> dict` (`{"mem", "nproc", "chk", "route", "charge", "mult", "title"}`)
    - `modify_single_gjf(gjf_path: str, mem: str = "30GB", nproc: str = "20", route_line: str = "...", chk_name: str = "", backup: bool = True) -> tuple[bool, str, str]`
    - `modify_gjf_batch(folder_path: str, mem: str = "30GB", nproc: str = "20", route_line: str = "...", backup: bool = True) -> tuple[int, list[str]]`
  - `gauxtb_core.files`:
    - `collect_output_files(source_dir: str, base_name: str) -> list[Path]`
    - `move_output_files(files: list[Path], output_dir: str, copy_mode: bool = False) -> tuple[int, list[str]]`
    - `auto_organize_outputs(source_dir: str, output_dir: str, base_name: str, copy_mode: bool = False) -> tuple[bool, str, list[str]]`
    - `list_output_folder(folder_path: str) -> list[dict]`
    - `_is_known_intermediate_file(path: Path) -> bool`
    - `cleanup_intermediate_files(work_dir: str, base_name: str = "") -> int`
    - `cleanup_scratch_dir(work_dir: str) -> bool` (removes `<work_dir>/.gauxtb_scratch`)
    - `ensure_runxtb(target_dir: str) -> Path` (creates `runxtb.py` inside `target_dir` if absent)

- [ ] **Step 1: Write failing unit tests for `prefs`, `env`, `gjf`, and `files`**

Create `tests/test_gauxtb_core.py`:
```python
from pathlib import Path
import tempfile

from gauxtb_core.env import (
    collect_environment_info,
    resolve_formchk_path,
    resolve_gaussian_path,
)
from gauxtb_core.files import (
    cleanup_intermediate_files,
    cleanup_scratch_dir,
    ensure_runxtb,
)
from gauxtb_core.gjf import modify_single_gjf, read_gjf_header
from gauxtb_core.prefs import clear_g16_pref, load_prefs, save_prefs


def test_prefs_roundtrip_and_clear(monkeypatch, tmp_path):
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(tmp_path / "prefs.json"))
    assert load_prefs() == {"g16_path": "", "last_working_dir": ""}
    saved = save_prefs(g16_path="/opt/g16/g16", last_working_dir="/work/ts1")
    assert saved == {"g16_path": "/opt/g16/g16", "last_working_dir": "/work/ts1"}
    assert load_prefs()["g16_path"] == "/opt/g16/g16"
    cleared = clear_g16_pref()
    assert cleared["g16_path"] == ""
    assert cleared["last_working_dir"] == "/work/ts1"


def test_env_rejects_directory_and_resolves_sibling_formchk(tmp_path):
    assert resolve_gaussian_path(str(tmp_path)) is None
    g16 = tmp_path / "g16.exe"
    formchk = tmp_path / "formchk.exe"
    g16.touch()
    formchk.touch()
    assert resolve_gaussian_path(str(g16)) == str(g16)
    assert resolve_formchk_path(str(g16)) == str(formchk)
    info = collect_environment_info(gaussian_path=str(g16))
    assert info["paths"]["g16"] == str(g16)
    assert info["paths"]["formchk"] == str(formchk)


def test_gjf_read_and_modify_preserves_oldchk_and_link1(tmp_path):
    gjf = tmp_path / "ts.gjf"
    gjf.write_text(
        "%mem=8GB\n%nproc=4\n%oldchk=prev.chk\n%chk=ts.chk\n"
        "#p b3lyp/def2svp\n   opt=(ts,calcfc)\n\n"
        "2026 TS\n\n-1 2\nH 0.0 0.0 0.0\n\n--Link1--\n%chk=ts.chk\n#p freq geom=allcheck\n",
        encoding="utf-8",
    )
    hdr = read_gjf_header(str(gjf))
    assert hdr["mem"] == "8GB"
    assert hdr["nproc"] == "4"
    assert hdr["chk"] == "ts.chk"
    assert "opt=(ts,calcfc)" in hdr["route"]
    assert (hdr["charge"], hdr["mult"]) == (-1, 2)

    ok, msg, _ = modify_single_gjf(
        str(gjf), mem="16GB", nproc="12", route_line="#p m062x/def2tzvp freq", backup=True
    )
    assert ok, msg
    assert (tmp_path / "ts.gjf.bak").is_file()
    updated = gjf.read_text(encoding="utf-8")
    assert "%oldchk=prev.chk" in updated
    assert "--Link1--" in updated
    assert "2026 TS\n\n-1 2" in updated


def test_files_scratch_and_runxtb_isolation(tmp_path):
    scratch = tmp_path / ".gauxtb_scratch"
    scratch.mkdir()
    (scratch / "Gau-1001.rwf").write_text("x", encoding="utf-8")
    (tmp_path / "xtbrestart").write_text("x", encoding="utf-8")
    (tmp_path / "keep.gjf").write_text("keep", encoding="utf-8")

    runxtb = ensure_runxtb(str(tmp_path))
    assert runxtb.is_file() and "GauXTB" in runxtb.read_text(encoding="utf-8")
    assert cleanup_intermediate_files(str(tmp_path), "keep") == 1
    assert cleanup_scratch_dir(str(tmp_path)) is True
    assert not scratch.exists()
    assert (tmp_path / "keep.gjf").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'gauxtb_core'`.

- [ ] **Step 3: Implement `gauxtb_core/{__init__,prefs,env,gjf,files}.py`**

Port the exact battle-tested logic from `gauxtb_gui.ipynb` Cells 0, 2, and 6 (and `_ensure_runxtb` from Cell 12) into `gauxtb_core/env.py`, `gauxtb_core/gjf.py`, and `gauxtb_core/files.py`, adding:
- `gauxtb_core/prefs.py`: atomic JSON read/write to `Path(os.environ.get("GAUXTB_PREFS_PATH", Path.home() / ".gauxtb_studio" / "prefs.json"))`, creating parent dir on write, swallowing malformed JSON gracefully by returning empty defaults.
- `gauxtb_core/gjf.py`: add `read_gjf_header(gjf_path)` extracting `%mem`, `%nproc`/`%nprocshared`, `%chk`, multi-line `#` route, title, and `(charge, mult)`.
- `gauxtb_core/files.py`: add `cleanup_scratch_dir(work_dir)` deleting `<work_dir>/.gauxtb_scratch` safely via `shutil.rmtree(..., ignore_errors=True)` and `ensure_runxtb(target_dir)` writing `runxtb.py` only inside `target_dir`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add gauxtb_core/__init__.py gauxtb_core/prefs.py gauxtb_core/env.py gauxtb_core/gjf.py gauxtb_core/files.py tests/test_gauxtb_core.py
git commit -m "feat(core): add gauxtb_core prefs, env, gjf, and files modules"
```

---

### Task 2: Gaussian Runner, Windows Scratch Isolation & Live `.out` Progress Watcher (`gauxtb_core/runner.py`)

**Files:**
- Create: `gauxtb_core/runner.py`
- Modify: `gauxtb_core/__init__.py`
- Test: `tests/test_gauxtb_core.py`

**Interfaces:**
- Consumes: `gauxtb_core.env.resolve_gaussian_path`, `gauxtb_core.irc` (or shared atomic-symbol table for orientation -> XYZ).
- Produces:
  - `ATOMIC_SYMBOLS: dict[int, str]` (elements 1..118, can live in `gauxtb_core/runner.py` or a tiny `gauxtb_core/chemistry.py` imported by both `runner.py` and `irc.py` to avoid circular imports)
  - `find_g16(g16_path: str | None = None, gaussian_path: str = "") -> str | None`
  - `_check_gaussian_termination(out_path: Path) -> tuple[bool, str]`
  - `_build_gaussian_env(g16_path: str | None = None, scratch_dir: str | None = None) -> dict[str, str]`
  - `OutProgressParser`:
    - `feed_lines(lines: list[str]) -> list[dict]` (emits structured events: `{"type": "step", "kind": "opt", "step": int, "energy_ha": float | None, "convergence": {...}, "converged_count": int}`, `{"type": "step", "kind": "irc", "path": int, "point": int}`, `{"type": "structure", "xyz": str, "atom_count": int}`, `{"type": "log", "level": str, "message": str}`)
  - `OutTailWatcher(out_path: Path, event_callback, poll_interval: float = 1.0)`:
    - `start() -> None`, `stop() -> None` (performs one final drain before exiting)
  - `submit_gaussian(gjf_path: str, output_dir: str = "", g16_path: str | None = None, gaussian_path: str = "", timeout: int | None = None, working_dir: str | None = None, cancel_event: threading.Event | None = None, progress_callback=None, output_callback=None, progress_event_callback=None, poll_interval: float = 1.0) -> tuple[bool, str, str]`

- [ ] **Step 1: Add failing tests for `runner.py` (env isolation, `.out` incremental parser, live watcher, cancel stop)**

Append to `tests/test_gauxtb_core.py`:
```python
import os
import stat
import sys
import threading
import time
import pytest

from gauxtb_core.runner import (
    OutProgressParser,
    _build_gaussian_env,
    submit_gaussian,
)


def test_build_gaussian_env_sets_exedir_and_scrdir(tmp_path):
    g16 = tmp_path / "g16bin" / "g16.exe"
    g16.parent.mkdir()
    g16.touch()
    scratch = tmp_path / "work" / ".gauxtb_scratch"
    env = _build_gaussian_env(g16_path=str(g16), scratch_dir=str(scratch))
    assert env["GAUSS_EXEDIR"] == str(g16.parent)
    assert env["GAUSS_SCRDIR"] == str(scratch)
    assert str(g16.parent) in env["PATH"].split(os.pathsep)


def test_out_progress_parser_extracts_opt_convergence_irc_and_xyz():
    sample = """\
                          Input orientation:
 ---------------------------------------------------------------------
 Center     Atomic      Atomic             Coordinates (Angstroms)
 Number     Number       Type             X           Y           Z
 ---------------------------------------------------------------------
      1          6           0        0.000000    0.000000    0.000000
      2          1           0        0.000000    0.000000    1.089000
 ---------------------------------------------------------------------
 SCF Done:  E(RB3LYP) =  -40.5183892     A.U. after    7 cycles
         Item               Value     Threshold  Converged?
 Maximum Force            0.000120     0.000450     YES
 RMS     Force            0.000040     0.000300     YES
 Maximum Displacement     0.002100     0.001800     NO
 RMS     Displacement     0.000420     0.001200     YES
 Point Number:   3          Path Number:   1
""".splitlines()
    parser = OutProgressParser()
    events = parser.feed_lines(sample)
    structs = [e for e in events if e["type"] == "structure"]
    opt_steps = [e for e in events if e["type"] == "step" and e["kind"] == "opt"]
    irc_steps = [e for e in events if e["type"] == "step" and e["kind"] == "irc"]
    assert len(structs) == 1 and structs[0]["atom_count"] == 2 and "C " in structs[0]["xyz"]
    assert len(opt_steps) == 1
    assert opt_steps[0]["step"] == 1
    assert abs(opt_steps[0]["energy_ha"] - (-40.5183892)) < 1e-6
    assert opt_steps[0]["converged_count"] == 3
    assert opt_steps[0]["convergence"]["max_disp"]["ok"] is False
    assert irc_steps == [{"type": "step", "kind": "irc", "path": 1, "point": 3}]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell wrapper test")
def test_submit_gaussian_isolates_scratch_streams_events_and_supports_cancel(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    gjf = work / "mol.gjf"
    gjf.write_text("#p hf/3-21g\n\ntitle\n\n0 1\nH 0 0 0\n", encoding="utf-8")

    # 1. Verify GAUSS_SCRDIR, GAUSS_EXEDIR, cwd, and incremental progress events
    fake_g16 = tmp_path / "fake_g16.sh"
    fake_g16.write_text(
        "#!/bin/sh\n"
        "printf 'PWD=%s SCR=%s EXE=%s\\n' \"$PWD\" \"$GAUSS_SCRDIR\" \"$GAUSS_EXEDIR\" > \"$PWD/env_dump.txt\"\n"
        "printf 'Entering Gaussian System\\nSCF Done: E(RHF) = -1.117000 A.U.\\n' > \"$2\"\n"
        "printf ' Maximum Force            0.000100     0.000450     YES\\n' >> \"$2\"\n"
        "printf ' RMS     Force            0.000050     0.000300     YES\\n' >> \"$2\"\n"
        "printf ' Maximum Displacement     0.000200     0.001800     YES\\n' >> \"$2\"\n"
        "printf ' RMS     Displacement     0.000100     0.001200     YES\\n' >> \"$2\"\n"
        "printf 'Normal termination of Gaussian 16\\n' >> \"$2\"\n",
        encoding="utf-8",
    )
    fake_g16.chmod(fake_g16.stat().st_mode | stat.S_IEXEC)
    seen = []
    ok, msg, out_p = submit_gaussian(
        str(gjf),
        g16_path=str(fake_g16),
        working_dir=str(work),
        progress_event_callback=seen.append,
        poll_interval=0.05,
    )
    assert ok, msg
    dump = (work / "env_dump.txt").read_text(encoding="utf-8")
    assert f"PWD={work}" in dump
    assert f"SCR={work / '.gauxtb_scratch'}" in dump
    assert f"EXE={tmp_path}" in dump
    assert any(e["type"] == "step" and e["kind"] == "opt" and e["converged_count"] == 4 for e in seen)

    # 2. Verify cancel_event stops a running job promptly
    sleeper = tmp_path / "sleep_g16.sh"
    sleeper.write_text("#!/bin/sh\nsleep 15\n", encoding="utf-8")
    sleeper.chmod(sleeper.stat().st_mode | stat.S_IEXEC)
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    t0 = time.monotonic()
    ok2, msg2, _ = submit_gaussian(
        str(gjf), g16_path=str(sleeper), working_dir=str(work), cancel_event=cancel, poll_interval=0.05
    )
    assert ok2 is False
    assert "cancelled" in msg2.lower()
    assert time.monotonic() - t0 < 5.0
```

- [ ] **Step 2: Run test to verify failure**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: FAIL (`ImportError: cannot import name 'OutProgressParser'`).

- [ ] **Step 3: Implement `gauxtb_core/chemistry.py` (atomic symbols + orientation block parser) and `gauxtb_core/runner.py`**

- Create `gauxtb_core/chemistry.py` containing `ATOMIC_SYMBOLS` (1..118) and `atoms_to_xyz(atoms: list[tuple[str, float, float, float]], comment: str = "") -> str` plus `parse_orientation_rows(lines)` so both `runner.py` and `irc.py` reuse one clean parser.
- Implement `gauxtb_core/runner.py`:
  - `_build_gaussian_env(g16_path=None, scratch_dir=None)` prepends Python bin dirs AND `g16_path.parent`, sets `GAUSS_EXEDIR` when `g16_path` is provided, creates & sets `GAUSS_SCRDIR` when `scratch_dir` is provided.
  - `OutProgressParser` tracks incomplete lines across chunks, parses `Input orientation:` / `Standard orientation:` blocks into XYZ, tracks `SCF Done:` and `Energy= <val>` (for `gauxtb` external runs), emits `opt` step events upon completing each 4-line convergence table, and emits `irc` step events on `Point Number: <pt> Path Number: <path>`.
  - `OutTailWatcher` opens `out_path` in `'rb'` mode on each tick, seeks to `self._offset`, reads newly appended bytes, decodes UTF-8 (`errors='replace'`), and feeds complete lines into `OutProgressParser`.
  - `submit_gaussian` sets `cwd = Path(working_dir)` (default `gjf.parent`), creates `scratch_dir = cwd / ".gauxtb_scratch"`, polls process with 0.1s slices checking both `timeout` and `cancel_event`, terminates gracefully (`terminate()` -> wait 3s -> `kill()`) on cancel/timeout, stops `OutTailWatcher` for a final drain, and verifies `_check_gaussian_termination(out_path)`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: PASS (all Task 1 & Task 2 tests green).

- [ ] **Step 5: Commit**

```bash
git add gauxtb_core/chemistry.py gauxtb_core/runner.py gauxtb_core/__init__.py tests/test_gauxtb_core.py
git commit -m "feat(core): add Gaussian runner with scratch isolation and live .out progress watcher"
```

---

### Task 3: ASE Conversion & IRC Ordered Trajectory / Export Engine (`gauxtb_core/ase_tools.py`, `gauxtb_core/irc.py`)

**Files:**
- Create: `gauxtb_core/ase_tools.py`
- Create: `gauxtb_core/irc.py`
- Modify: `gauxtb_core/__init__.py`
- Test: `tests/test_gauxtb_core.py`

**Interfaces:**
- Consumes: `gauxtb_core.chemistry`, `gauxtb_core.gjf.modify_single_gjf`.
- Produces:
  - `gauxtb_core.ase_tools`:
    - `_parse_int_charge_mult(line: str) -> tuple[int, int] | None`
    - `extract_charge_mult_from_gjf(gjf_path: str) -> tuple[int, int]`
    - `out_to_gjf(out_path: str, output_dir: str = "", method: str = "B3LYP", basis: str = "def2svp", mem: str = "30GB", nproc: str = "20", route_override: str = "", original_gjf: str = "", suffix: str = "_IRC") -> tuple[bool, str, str]`
    - `find_ts_output(out_path: str) -> str`
    - `parse_irc_summary(out_file: str) -> tuple[int, int, int, int]`
    - `extract_ts_energy(irc_out_path: str) -> str`
    - `extract_irc_ts_to_gjf(irc_out_path: str, output_dir: str = "", original_gjf: str = "", method: str = "B3LYP", basis: str = "def2svp", mem: str = "30GB", nproc: str = "20") -> tuple[bool, str, str]`
  - `gauxtb_core.irc`:
    - `HARTREE_TO_KCAL = 627.509474`
    - `parse_irc_table(out_path: str) -> tuple[list[float], list[float]]`
    - `plot_irc_curve(out_path: str, title: str = "") -> tuple[bytes | None, str]`
    - `parse_molecule_xyz(file_path: str, frame_index: int = -1) -> dict` (`{"filename", "frame_count", "frame_index", "atom_count", "xyz"}` supporting `.gjf` and `.out` in pure Python without requiring ASE)
    - `extract_irc_trajectory(out_path: str) -> dict` (`{"ts_index": int, "total_points": int, "n_reverse": int, "n_forward": int, "warning": str | None, "frames": [{"index", "step", "path", "point", "rxcoord", "energy_ha", "energy_kcal", "is_ts", "xyz"}]}`)
    - `export_irc_csv(frames: list[dict]) -> bytes` (UTF-8 BOM `Step,RxCoord,Energy_Ha,Energy_kcal_mol`)
    - `export_trajectory_xyz(frames: list[dict]) -> str` (multi-frame XYZ ready for VMD/GaussView)

- [ ] **Step 1: Add failing tests against real `test/DA/outputs/DA_TS_IRC.out` & `DA.gjf`**

Append to `tests/test_gauxtb_core.py`:
```python
from gauxtb_core.irc import (
    HARTREE_TO_KCAL,
    export_irc_csv,
    export_trajectory_xyz,
    extract_irc_trajectory,
    parse_molecule_xyz,
    plot_irc_curve,
)

DA_DIR = Path(__file__).resolve().parent.parent / "test" / "DA" / "outputs"
DA_IRC_OUT = DA_DIR / "DA_TS_IRC.out"
DA_GJF = DA_DIR / "DA.gjf"


def test_parse_molecule_xyz_supports_gjf_and_out():
    res_gjf = parse_molecule_xyz(str(DA_GJF))
    assert res_gjf["atom_count"] > 0
    assert res_gjf["frame_count"] == 1
    res_out = parse_molecule_xyz(str(DA_IRC_OUT), frame_index=0)
    assert res_out["atom_count"] == res_gjf["atom_count"]
    assert res_out["frame_count"] >= 46


def test_extract_irc_trajectory_orders_46_da_frames_reverse_ts_forward():
    data = extract_irc_trajectory(str(DA_IRC_OUT))
    assert data["total_points"] == 46
    assert data["n_reverse"] == 24
    assert data["n_forward"] == 21
    assert data["ts_index"] == 24  # 0-based index of Summary row 25
    assert data["warning"] is None
    frames = data["frames"]
    assert len(frames) == 46
    # RxCoord strictly monotonic from negative (Reverse) through 0.0 (TS) to positive (Forward)
    rxcoords = [f["rxcoord"] for f in frames]
    assert rxcoords[0] < -6.8
    assert abs(rxcoords[24]) < 1e-6
    assert frames[24]["is_ts"] is True
    assert rxcoords[-1] > 6.0
    assert all(rxcoords[i] < rxcoords[i + 1] for i in range(len(rxcoords) - 1))
    assert abs(frames[0]["energy_kcal"] - frames[0]["energy_ha"] * HARTREE_TO_KCAL) < 1e-4

    xyz_text = export_trajectory_xyz(frames)
    assert xyz_text.count("IRC Frame ") == 46
    csv_bytes = export_irc_csv(frames)
    assert csv_bytes.startswith(b"\xef\xbb\xbfStep,RxCoord,Energy_Ha,Energy_kcal_mol")
    png, info = plot_irc_curve(str(DA_IRC_OUT), title="DA Benchmark")
    assert png is not None and png.startswith(b"\x89PNG")
```

- [ ] **Step 2: Run test to verify failure**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'gauxtb_core.irc'`).

- [ ] **Step 3: Implement `gauxtb_core/ase_tools.py` and `gauxtb_core/irc.py`**

- Port `gauxtb_gui.ipynb` Cell 8 into `gauxtb_core/ase_tools.py` (keeping `ase` lazy-imported inside `out_to_gjf` and `extract_irc_ts_to_gjf` so pure-Python modules work even without ASE).
- Implement `gauxtb_core/irc.py`:
  - `parse_molecule_xyz(file_path, frame_index=-1)`: handles `.gjf` (locating charge/multiplicity line and reading atom symbol + x y z rows until blank line) and `.out` (collecting orientation blocks in pure Python, returning requested frame index).
  - `extract_irc_trajectory(out_path)`:
    1. Sequentially scan orientation blocks (`Standard orientation:` preferred when both appear before a marker, else `Input orientation:` / `Z-Matrix orientation:`) and bind the most recent orientation block to each `Point Number: <pt> Path Number: <path>` marker; ignore any trailing recap orientation block after the final marker.
    2. Parse `Summary of reaction path following` rows `(step, energy_ha, rxcoord)` and locate `ts_idx` (`abs(rxcoord) < 1e-6 and abs(energy) < 1e-6`, fallback `abs(rxcoord) < 1e-6`, then `abs(energy) < 1e-6`).
    3. Map Reverse branch (`Path 2` descending `n_reverse .. 1`), TS (`(1, 0)` or `(2, 0)`), and Forward branch (`Path 1` ascending `1 .. n_forward`) 1-to-1 onto Summary rows so `rxcoord` runs monotonically from negative to positive. Handle forward-only / reverse-only IRCs cleanly, and set `warning` only if point counts mismatch.
  - `plot_irc_curve`, `export_irc_csv`, `export_trajectory_xyz` (using `matplotlib` Agg backend with non-interactive PNG output at `300 DPI`).

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_gauxtb_core.py -v`
Expected: PASS (all core tests green including real 46-frame DA benchmark).

- [ ] **Step 5: Commit**

```bash
git add gauxtb_core/ase_tools.py gauxtb_core/irc.py gauxtb_core/__init__.py tests/test_gauxtb_core.py
git commit -m "feat(core): add ASE tools and ordered IRC 3D trajectory/export engine"
```

---

### Task 4: FastAPI Backend, JobManager, SSE Streaming & Local Picker (`web_app/server.py`)

**Files:**
- Create: `web_app/__init__.py`
- Create: `web_app/server.py`
- Test: `tests/test_web_api.py`

**Interfaces:**
- Consumes: all public functions from `gauxtb_core.{prefs,env,gjf,files,runner,ase_tools,irc}`.
- Produces:
  - `create_app() -> FastAPI` (factory for clean testing & production)
  - `app: FastAPI`
  - REST & SSE routes matching Section 6 of the spec:
    - `GET /`, `GET /vendor/3Dmol-min.js`
    - `GET /api/env`, `POST /api/env/detect`, `GET /api/prefs`
    - `POST /api/dialog/browse` (`kind: "dir"|"gjf"|"out"|"g16"`)
    - `GET /api/workspace/scan`
    - `POST /api/gjf/read`, `POST /api/gjf/edit`
    - `POST /api/jobs/submit`, `POST /api/jobs/stop`, `GET /api/jobs/status`, `GET /api/jobs/stream`
    - `POST /api/files/organize`, `POST /api/convert/out-to-gjf`
    - `GET /api/preview/molecule`, `GET /api/irc/load`, `GET /api/irc/export/{fmt}`
  - CLI entry `python -m web_app.server [--host 127.0.0.1] [--port 8868] [--open]`

- [ ] **Step 1: Write failing FastAPI endpoint & SSE tests**

Create `tests/test_web_api.py`:
```python
import stat
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from web_app.server import create_app

ROOT = Path(__file__).resolve().parent.parent
DA_DIR = ROOT / "test" / "DA" / "outputs"
DA_IRC_OUT = DA_DIR / "DA_TS_IRC.out"
DA_GJF = DA_DIR / "DA.gjf"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("GAUXTB_PREFS_PATH", str(tmp_path / "prefs.json"))
    return TestClient(create_app())


def test_env_and_prefs_endpoints(client, tmp_path):
    r = client.get("/api/env")
    assert r.status_code == 200
    body = r.json()
    assert "paths" in body and "checks" in body

    fake_g16 = tmp_path / "g16.exe"
    fake_g16.touch()
    r2 = client.post("/api/env/detect", json={"g16_override": str(fake_g16), "persist": True})
    assert r2.status_code == 200
    assert r2.json()["paths"]["g16"] == str(fake_g16)
    assert client.get("/api/prefs").json()["g16_path"] == str(fake_g16)

    r3 = client.post("/api/env/detect", json={"clear_saved": True})
    assert r3.status_code == 200
    assert client.get("/api/prefs").json()["g16_path"] == ""


def test_workspace_scan_gjf_preview_and_irc_exports(client, tmp_path):
    scan = client.get("/api/workspace/scan", params={"dir": str(DA_DIR)})
    assert scan.status_code == 200
    assert any(p.endswith("DA.gjf") for p in scan.json()["gjf_files"])
    assert any(p.endswith("DA_TS_IRC.out") for p in scan.json()["out_files"])

    mol = client.get("/api/preview/molecule", params={"path": str(DA_GJF)})
    assert mol.status_code == 200
    assert mol.json()["atom_count"] > 0

    irc = client.get("/api/irc/load", params={"path": str(DA_IRC_OUT)})
    assert irc.status_code == 200
    data = irc.json()
    assert data["total_points"] == 46 and data["ts_index"] == 24

    for fmt, prefix in (("png", b"\x89PNG"), ("csv", b"\xef\xbb\xbfStep"), ("xyz", b"")):
        exp = client.get(f"/api/irc/export/{fmt}", params={"path": str(DA_IRC_OUT)})
        assert exp.status_code == 200
        assert exp.content.startswith(prefix) and len(exp.content) > 100

    # Copy gjf into tmp_path and test read + edit
    copy_gjf = tmp_path / "test.gjf"
    copy_gjf.write_text(DA_GJF.read_text(encoding="utf-8"), encoding="utf-8")
    rd = client.post("/api/gjf/read", json={"gjf_path": str(copy_gjf)})
    assert rd.status_code == 200 and rd.json()["route"].startswith("#")
    ed = client.post(
        "/api/gjf/edit",
        json={
            "gjf_path": str(copy_gjf),
            "mem": "12GB",
            "nproc": "6",
            "chk": "custom.chk",
            "route": "#p b3lyp/def2svp freq",
            "backup": True,
        },
    )
    assert ed.status_code == 200 and ed.json()["ok"] is True
    assert (tmp_path / "test.gjf.bak").is_file()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell wrapper test")
def test_job_submit_conflict_guard_and_stop(client, tmp_path):
    work = tmp_path / "job_dir"
    work.mkdir()
    gjf = work / "demo.gjf"
    gjf.write_text("#p hf/3-21g\n\ntitle\n\n0 1\nH 0 0 0\n", encoding="utf-8")

    sleeper = tmp_path / "fake_g16.sh"
    sleeper.write_text("#!/bin/sh\nprintf 'Entering Gaussian System\\n' > \"$2\"\nsleep 10\n", encoding="utf-8")
    sleeper.chmod(sleeper.stat().st_mode | stat.S_IEXEC)

    r1 = client.post(
        "/api/jobs/submit",
        json={
            "mode": "normal",
            "working_dir": str(work),
            "gjf_path": str(gjf),
            "output_dir": str(work),
            "g16_override": str(sleeper),
        },
    )
    assert r1.status_code == 200
    # Second concurrent submit must fail with 409
    r2 = client.post(
        "/api/jobs/submit",
        json={
            "mode": "normal",
            "working_dir": str(work),
            "gjf_path": str(gjf),
            "output_dir": str(work),
            "g16_override": str(sleeper),
        },
    )
    assert r2.status_code == 409

    stop = client.post("/api/jobs/stop")
    assert stop.status_code == 200
    for _ in range(30):
        st = client.get("/api/jobs/status").json()
        if not st["running"]:
            break
        time.sleep(0.1)
    assert client.get("/api/jobs/status").json()["running"] is False
```

- [ ] **Step 2: Run test to verify failure**

Run: `python3 -m pytest tests/test_web_api.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'web_app'`).

- [ ] **Step 3: Implement `web_app/__init__.py` and `web_app/server.py`**

Key implementation details:
- `JobManager`: thread-safe lock (`threading.Lock`), stores recent event ring buffer (last 500 events) + per-subscriber `queue.Queue` for SSE fan-out (`GET /api/jobs/stream`), tracks 4-stage status (`ts`, `irc`, `organize`, `dft_ts`), supports clean `stop()` via `cancel_event`, and replays recent logs + current status when a browser reconnects.
- `/api/env` & `/api/env/detect`: automatically loads persisted `g16_path` from `gauxtb_core.prefs.load_prefs()` when no session override is active; validates explicit override without silently falling back to `PATH`; saves `last_working_dir` on workspace scan / job submit.
- `/api/dialog/browse`: uses lazy `tkinter` dialog in a dedicated thread/subprocess guard so headless Linux or `frp` sessions return `{"path": "", "cancelled": False, "unsupported": True}` cleanly instead of crashing. Supports `kind == "g16"` with Windows `g16.exe`/`g09.exe` and executable file filters.
- `/vendor/3Dmol-min.js`: serves `web_app/static/vendor/3Dmol-min.js` -> `~/.cache/gauxtb_gui/3Dmol-min.js` -> one-time HTTPS fetch (`timeout=10`) -> `404` JSON notice if offline & uncached.
- CLI `main()`: `uvicorn.run(app, host=args.host, port=args.port)` with `--open` launching `webbrowser.open(f"http://{args.host}:{args.port}")` once the socket accepts connections.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest tests/test_web_api.py tests/test_gauxtb_core.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_app/__init__.py web_app/server.py tests/test_web_api.py
git commit -m "feat(web): add FastAPI backend, SSE job manager, and local file dialogs"
```

---

### Task 5: Apple Liquid Glass HTML/CSS/JS Frontend & Offline 3Dmol Bundle (`web_app/static/`)

**Files:**
- Create: `web_app/static/index.html`
- Create: `web_app/static/styles.css`
- Create: `web_app/static/i18n.js`
- Create: `web_app/static/app.js`
- Create: `web_app/static/vendor/3Dmol-min.js` (downloaded/vendored locally for 100% offline use; if network unavailable in sandbox, verify server fallback)
- Modify: `tests/test_web_api.py` (add static asset, DOM contract, and i18n key parity tests)

**Interfaces:**
- Consumes: All REST + SSE endpoints from `web_app/server.py` (Task 4).
- Produces: Complete single-page Apple Liquid Glass workbench served at `GET /`.

- [ ] **Step 1: Add failing frontend contract & i18n parity tests in `tests/test_web_api.py`**

Append to `tests/test_web_api.py`:
```python
def test_static_frontend_assets_and_liquid_glass_contracts(client):
    html = client.get("/")
    assert html.status_code == 200
    body = html.text
    for token in (
        'id="mode-switch"',
        'id="lang-switch"',
        'id="env-pill"',
        'id="browse-g16-btn"',
        'id="working-dir-input"',
        'id="viewer-3d"',
        'id="irc-chart-svg"',
        'id="irc-player"',
        'id="step-strip"',
        'id="console-log"',
    ):
        assert token in body, f"Missing UI element: {token}"

    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "backdrop-filter" in css.text
    assert "prefers-reduced-motion" in css.text

    for asset in ("/static/i18n.js", "/static/app.js"):
        res = client.get(asset)
        assert res.status_code == 200 and len(res.text) > 500
```

- [ ] **Step 2: Run test to verify failure**

Run: `python3 -m pytest tests/test_web_api.py::test_static_frontend_assets_and_liquid_glass_contracts -v`
Expected: FAIL (`404` on `/` or missing DOM ids).

- [ ] **Step 3: Build Apple Liquid Glass frontend (`index.html`, `styles.css`, `i18n.js`, `app.js`) & vendor `3Dmol-min.js`**

- **`web_app/static/index.html`**:
  - Floating glass top bar: `gauxtb Studio` brand mark, segmented glass mode pill (`Standard` / `gauxtb (TS → IRC)`), Environment Health pill + frosted popover (`g16` input + `Browse g16` + `Save & Re-detect` + `Reset to Auto-Detect` + dependency status badges), `EN / 中文` pill toggle.
  - Conditional inline glass banner when `g16` is not configured/found, offering one-click `Browse g16`.
  - Two-column desktop workbench (`38%` left / `62%` right, graceful single-column stack under `1024px`):
    - Left: (1) Target Workspace & Input card (Working dir + `Browse`, auto-scanned `.gjf`/`.out` dropdown + `Browse` + `3D` / `IRC` quick load, Output dir + `Browse`), (2) Route & Resources card (`%mem`, `%nproc`, `%chk`, monospace `#` route textarea, `Read Route`, `Save GJF`), (3) Execution & Pipeline card (`Submit Job`, `Stop`, `Organize Files`, `out → gjf`, 4-stage `gauxtb` progress tracker).
    - Right: (1) 3D Molecular Viewer card (`3Dmol.js` stage, Ball&Stick / Stick / Spacefill pill, White / Dark stage BG toggle, Reset View, Live Follow toggle, floating Liquid Glass IRC trajectory player with Prev / Play-Pause / Next / speed / range scrubber with TS marker / RxCoord & ΔE readout / `Export .xyz (VMD)`), (2) Interactive SVG IRC Profile card (`kcal/mol` | `Hartree` toggle, hover tooltip, click-point-to-jump-3D sync, `Export PNG (300 DPI)`, `Export CSV`), (3) Live Calculation Console card (pinned `Current Step Strip` with Step N, Energy, and 4 `YES/NO` convergence glass pills + scrollable timestamped log with Clear & Auto-scroll).
- **`web_app/static/styles.css`**:
  - Authentic Apple Liquid Glass design tokens (`--glass-bg`, `--glass-bg-strong`, `--glass-border`, `--glass-rim`, `--glass-shadow`, `--spring-ease: cubic-bezier(0.32, 0.72, 0, 1)`).
  - Soft luminous pearl/ice-blue ambient canvas mesh backdrop (`radial-gradient` layers); multi-layer frosted surfaces (`backdrop-filter: blur(22px) saturate(185%) brightness(1.03)`); specular top rim (`inset 0 1px 0.5px rgba(255,255,255,0.9)`); pointer-tracked subtle sheen via CSS custom properties `--mx`/`--my`; distortion-free high-clarity inner stages for 3Dmol & SVG IRC plot; `@supports not (backdrop-filter: blur(1px))` & `@media (prefers-reduced-motion: reduce)` fallbacks.
- **`web_app/static/i18n.js`**:
  - Complete `en` (default) and `zh` translation tables covering every static label, placeholder, status message, and toast; `applyI18n(lang)` updating `[data-i18n]` / `[data-i18n-placeholder]` and saving to `localStorage`.
- **`web_app/static/app.js`**:
  - Clean ES module wiring all REST calls, EventSource SSE stream with auto-reconnect, pointer-sheen hover effect, `3Dmol.js` rendering & multi-frame playback loop, pure-SVG responsive IRC curve with interactive hover tooltip + click-to-jump + active dot sync with 3D scrubber, and live `.out` step/convergence badge updates.
- Vendor `web_app/static/vendor/3Dmol-min.js` (fetch once from official 3Dmol release CDN and commit locally so offline machines work immediately out of the box).

- [ ] **Step 4: Run tests & live HTTP verification**

Run: `python3 -m pytest tests/test_web_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web_app/static/ tests/test_web_api.py
git commit -m "feat(ui): build Apple Liquid Glass web workbench with 3D IRC player and i18n"
```

---

### Task 6: Notebook Delegation, One-Click Launchers, Dependencies & Full Verification

**Files:**
- Modify: `gauxtb_gui.ipynb` (Cells 0, 2, 4, 6, 8, 10 delegate to `gauxtb_core` while preserving all contract markers and keeping cell outputs empty `[]`)
- Create: `web_run.bat`
- Create: `web_run.sh` (`chmod +x`)
- Modify: `requirements.txt`
- Modify: `install_env.bat`
- Modify: `install_env.sh`
- Modify: `README.md`

**Interfaces:**
- Consumes: `gauxtb_core/*`, `web_app/server.py`.
- Produces: Working dual-entry repository (`web_run.bat/.sh` for Liquid Glass Web Studio + `voila_run.bat/.sh` & `gauxtb_gui.ipynb` for legacy Notebook users) with 100% green test suite.

- [ ] **Step 1: Update `gauxtb_gui.ipynb` Cells 0, 2, 4, 6, 8, 10 to delegate to `gauxtb_core`**

Ensure every cell adds `Path.cwd()` / repo root to `sys.path` if needed before importing `gauxtb_core`, keeps every public function name, `GAUSSIAN_PATH` / `G16_PATH` / `FORMCHK_PATH` global, and contract assertion string intact, and clears all cell `"outputs": []`.

- [ ] **Step 2: Run all 4 legacy test suites to confirm zero regression**

Run: `python3 -m pytest tests/test_env_detect.py tests/test_cell4_behavior.py tests/test_core_modules.py tests/test_notebook_contract.py -v`
Expected: 100% PASS without modifying a single assertion in those 4 files.

- [ ] **Step 3: Add `web_run.bat`, `web_run.sh`, update `requirements.txt`, `install_env.bat/.sh`, and `README.md`**

- `requirements.txt`: append `fastapi>=0.115` and `uvicorn>=0.30`.
- `install_env.bat` & `install_env.sh`: add `fastapi, uvicorn` to the self-check import line and mention `./web_run.sh` / `web_run.bat` alongside Voila in next steps.
- `web_run.sh` / `web_run.bat`: mirror `voila_run.sh` / `voila_run.bat` conda auto-activation (`gauxtb_env`), then launch `python -m web_app.server --port 8868 --open`. Mark `web_run.sh` executable (`chmod +x web_run.sh`).
- `README.md`: document **Method 1: Liquid Glass Web Studio (Recommended)** (`web_run.bat` / `./web_run.sh`), highlight IRC 3D trajectory playback, real-time `.out` progress tracking, Windows `GAUSS_SCRDIR` isolation, and EN/中文 toggle, while keeping Jupyter & Voila sections intact.

- [ ] **Step 4: Run complete verification suite**

Run:
```bash
python3 -m pytest tests/ -v
python3 -W error::SyntaxWarning -m py_compile gauxtb_core/*.py web_app/*.py runxtb.py batch_modify_gjf_header.py convert_out_to_gjf_ASE_step2.py tools/*.py
bash -n web_run.sh install_env.sh voila_run.sh
```
Expected: ALL tests pass, zero syntax warnings, all shell scripts valid, and live `python3 -m web_app.server --port 8868` serves `/` and `/api/irc/load` cleanly.

- [ ] **Step 5: Commit**

```bash
git add gauxtb_gui.ipynb web_run.bat web_run.sh requirements.txt install_env.bat install_env.sh README.md
git commit -m "feat: wire notebook to gauxtb_core, add web_run launchers, and update docs"
```
