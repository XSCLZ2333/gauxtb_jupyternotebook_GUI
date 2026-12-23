# Portable Environment Setup & One-Click Installer Design

Date: 2026-08-15
Status: Approved (Option A: Cell 0 as configuration center without persisting config files; one-click scripts install xtb/gauxtb)

## Context & Goals

Previously, moving the GUI to another machine or directory failed out of the box because:

1. `g16` / `xtb` were only discovered via system `PATH` (`shutil.which`);
2. `xtb`, `gauxtb`, and `ASE` required manual installation without one-click scripts;
3. The gauxtb route uses `external='python runxtb.py'`, which relies on Gaussian invoking Python from an activated conda environment;
4. Legacy development scripts such as `_fix_3dmol_v2.py` contained hardcoded personal paths.

Goal: Enable a clean workflow on any new machine: install Anaconda -> follow README to create environment -> run one-click installer -> optionally set `GAUSSIAN_PATH` in Cell 0 -> launch and run. Primary target is Windows, with full Linux/WSL compatibility.

**Rejected options**: `~/.gauxtb_gui_config.json`, standalone `gui_config.py`, or extra environment-variable layers. Configuration lives directly in Cell 0 with no disk persistence.

## 1. Cell 0 Refactor: Environment Diagnostics as Path Configuration Center

Top user configuration block in Cell 0:

```python
# ==================== User Configuration (Edit When Moving Machines) ====================
# Full path to the Gaussian executable; leave "" to auto-detect from system PATH
GAUSSIAN_PATH = ""   # e.g., "D:/G16W/g16.exe" or "/opt/g16/g16"
# ========================================================================================
```

Resolution logic:

- If `GAUSSIAN_PATH` is set -> verify the file exists (`is_file()`); if missing, print a clear error and refuse PATH fallback.
- If blank -> search `g16`, `g16.exe`, `g09` on `PATH` -> `None` if unavailable.
- Export shared namespace variables for downstream cells:

| Variable | Source |
| --- | --- |
| `G16_PATH` | User configuration -> PATH detection -> `None` |
| `XTB_PATH` | `shutil.which('xtb')` (automatically available inside activated conda env) |
| `PYTHON_PATH` | `sys.executable` |
| `FORMCHK_PATH` | Prefer `formchk(.exe)` in `g16` directory, then `shutil.which` |

Warn when `shutil.which('python')` resolves to a different executable than `sys.executable`, since Gaussian external calls may pick the wrong Python environment.

`run_environment_check()` returns a structured info dictionary reused by Cell 12.

## 2. GUI "Environment Info" Accordion Panel (Cell 12)

- Displays resolved `G16_PATH`, `XTB_PATH`, `PYTHON_PATH`, `FORMCHK_PATH`, and import status for `gauxtb`, `ase`, `ipywidgets`, `matplotlib`, and `numpy`.
- **Re-detect** button re-runs environment detection, updates shared path globals, and refreshes the panel.
- **Session override input** allows Voila users to temporarily set a Gaussian executable path for the current session without editing Cell 0; invalid paths trigger a warning and fall back to the detected path.

## 3. Call-Site Integration

- **Cell 4 (Job Submission)**: `find_g16()` reads `G16_PATH` and accepts `g16_path` pass-through in `submit_gaussian_async`.
- **Cell 12 (formchk conversion)**: Resolves `formchk` from the effective `g16` directory first, then `FORMCHK_PATH`, then `PATH`.
- **Route command**: Keeps `external='python runxtb.py'` unchanged and prepends the active conda Python directories to the Gaussian child process `PATH`.

## 4. One-Click Installers (`install_env.bat` / `install_env.sh`)

Prerequisites (documented in README):

```bash
conda create -n gauxtb_env python=3.10 -y
conda activate gauxtb_env
```

Steps:
1. `conda install -c conda-forge xtb -y`
2. `pip install -r requirements.txt`
3. `pip install git+https://github.com/978142355/gauxtb.git`
4. Self-check: `xtb --version` and importing `gauxtb, ase, ipywidgets, voila, matplotlib, numpy`
5. Print next-step instructions.

## 5. README & Cleanup

- Add a 5-minute Quick Start section emphasizing launching from an activated conda environment.
- Remove legacy hardcoded scripts (`_fix_3dmol_v2.py` and `convert_out_to_gjf_ASE_step1.py`).
- Keep `batch_modify_gjf_header.py` as a standalone batch header utility.

## 6. Error Handling Matrix

| Scenario | Behavior |
| --- | --- |
| `GAUSSIAN_PATH` configured but invalid | Cell 0 reports error; submission refuses PATH fallback |
| `G16_PATH` is `None` | Submit button blocks and guides user to Cell 0 / override input |
| `xtb` or `gauxtb` missing | Environment report flags missing dependency and suggests `install_env` |
| Invalid session override path | Logs warning and falls back to Cell 0 detected path |
| `formchk` missing | Logs warning and skips `.chk -> .fchk` conversion |
| `which('python')` != `sys.executable` | Displays mismatch warning |

## 7. Verification

- Automated pytest suite covering Cell 0, Cell 2, Cell 4, Cell 6, Cell 8, Cell 10, Cell 12, and standalone scripts.
- Syntax compilation checks across all notebook cells and Python files (`-W error::SyntaxWarning`), plus `bash -n` on shell scripts.
- End-to-end validation on Windows with Gaussian 16 and xtb using the `test/DA` Diels-Alder benchmark.
