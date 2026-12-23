# Portable Environment Setup & One-Click Installer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `gauxtb_jupyternotebook_GUI` portable across machines via a simple workflow (create conda env -> run one-click installer -> optionally set `GAUSSIAN_PATH` in Cell 0 -> launch), accompanied by one-click install scripts and an updated README.

**Architecture:** Refactor notebook Cell 0 into a path configuration center (`GAUSSIAN_PATH` constant + auto-detection exporting `G16_PATH`, `XTB_PATH`, `PYTHON_PATH`, and `FORMCHK_PATH`), wire Cell 4 and Cell 12 to consume these variables, add `install_env.bat` / `install_env.sh`, and clean up legacy hardcoded scripts. Based on the approved design spec: `docs/superpowers/specs/2026-08-15-portable-env-setup-design.md`.

**Tech Stack:** Jupyter Notebook, Python 3.10+, pytest, bash, Windows Batch.

## Global Constraints

- Do not introduce unnecessary external Python dependencies; keep `external='python runxtb.py'` in routes.
- Keep user path configuration inside Cell 0 (`GAUSSIAN_PATH`) without persisting external config files.
- Support Windows as primary target with full Linux/macOS/WSL compatibility.
- Run unit tests via `python3 -m pytest tests/ -v` from the repository root.

---

### Task 1: Refactor Cell 0 into Path Configuration Center + Unit Tests

**Files:**
- Modify: `gauxtb_gui.ipynb` (Cell 0)
- Create: `tests/test_env_detect.py`
- Create: `tests/test_notebook_contract.py`

**Interfaces:**
- Produces:
  - `GAUSSIAN_PATH: str`
  - `resolve_gaussian_path(user_path: str) -> str | None`
  - `resolve_formchk_path(g16_path: str | None) -> str | None`
  - `collect_environment_info() -> dict`
  - `run_environment_check() -> dict`
  - Exported globals: `G16_PATH`, `XTB_PATH`, `PYTHON_PATH`, `FORMCHK_PATH`

- [x] **Step 1:** Write unit tests in `tests/test_env_detect.py` and contract assertions in `tests/test_notebook_contract.py`.
- [x] **Step 2:** Verify tests fail before implementation.
- [x] **Step 3:** Update Cell 0 with path resolvers, environment info collector, and mismatch warning.
- [x] **Step 4:** Re-run `python3 -m pytest tests/ -v` and confirm all tests pass.

---

### Task 2: Add One-Click Environment Installers (`install_env.bat` / `install_env.sh`)

**Files:**
- Create: `install_env.bat`
- Create: `install_env.sh`

- [x] **Step 1:** Create `install_env.sh` installing `xtb` from `conda-forge`, `requirements.txt`, and `gauxtb` from GitHub, followed by a self-check.
- [x] **Step 2:** Create Windows counterpart `install_env.bat` with UTF-8 codepage (`chcp 65001`), error handling, and self-check.
- [x] **Step 3:** Validate `install_env.sh` with `bash -n` and mark executable (`chmod +x`).

---

### Task 3: Wire Cell 4 Job Submission to `G16_PATH`

**Files:**
- Modify: `gauxtb_gui.ipynb` (Cell 4)
- Modify: `tests/test_notebook_contract.py`
- Create: `tests/test_cell4_behavior.py`

- [x] **Step 1:** Add contract and behavior tests verifying `find_g16()` uses `G16_PATH`, refuses PATH fallback when `GAUSSIAN_PATH` is explicitly configured but invalid, and passes `g16_path` through `submit_gaussian_async`.
- [x] **Step 2:** Update Cell 4 `find_g16()`, `submit_gaussian()`, and `submit_gaussian_async()`.
- [x] **Step 3:** Confirm all tests pass.

---

### Task 4: Add Cell 12 Environment Info Panel & `formchk` Path Resolution

**Files:**
- Modify: `gauxtb_gui.ipynb` (Cell 12)
- Modify: `tests/test_notebook_contract.py`

- [x] **Step 1:** Add contract tests checking `get_effective_g16_path`, `FORMCHK_PATH`, `env_panel`, submission snapshots, and thread-safe `_tlog`.
- [x] **Step 2:** Add collapsible `env_panel` Accordion with session override box and Re-detect button; pass `get_effective_g16_path()` to both `submit_gaussian_async` calls and resolve `formchk` from the effective `g16` directory.
- [x] **Step 3:** Compile-check all code cells and run `pytest`.

---

### Task 5: Update README & Remove Legacy Development Scripts

**Files:**
- Delete: `_fix_3dmol_v2.py`
- Delete: `convert_out_to_gjf_ASE_step1.py`
- Modify: `README.md`

- [x] **Step 1:** Remove obsolete hardcoded scripts.
- [x] **Step 2:** Update `README.md` with the 5-minute Quick Start guide and current repository tree.
- [x] **Step 3:** Verify no stale references remain and all tests pass.

---

## End-to-End Verification Checklist (Windows / Linux with Gaussian & xtb)

1. Create and activate `gauxtb_env`, run `install_env.bat` or `install_env.sh`, and confirm self-check passes.
2. Open `gauxtb_gui.ipynb` in Jupyter, confirm Cell 0 reports `g16`, `xtb`, `formchk`, and Python packages accurately.
3. Configure `GAUSSIAN_PATH` (if `g16` is not in `PATH`) and re-run Cell 0.
4. Launch via `voila_run.bat` / `./voila_run.sh` and verify the Environment Info panel displays status and honors session overrides.
5. Run the `test/DA` benchmark in `gauxtb` mode end-to-end (TS -> ASE -> IRC -> IRC plot -> TS extraction -> `formchk` -> whitelist cleanup -> 3D preview).
