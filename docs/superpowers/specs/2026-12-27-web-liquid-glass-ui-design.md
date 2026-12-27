# Frontend-Backend Separation & Apple Liquid Glass Web UI Design

Date: 2026-12-27
Status: Draft (Awaiting User Spec Review)

## 1. Context & Goals

`gauxtb_gui.ipynb` currently couples all quantum-chemistry workflow logic and the `ipywidgets` UI inside a single Jupyter Notebook deployed via Voila. While functional, `ipywidgets` restricts visual polish, forces long vertical scrolling, lacks real-time `.out` optimization/IRC progress tracking, and cannot provide smooth interactive IRC trajectory playback synchronized with the energy curve.

### Goals

1. **Clean Frontend-Backend Separation**: Extract core chemistry logic from `gauxtb_gui.ipynb` into a shared pure-Python package (`gauxtb_core/`). Expose it via a lightweight local **FastAPI + Uvicorn** backend (`web_app/server.py`) serving a zero-build native **HTML/CSS/JS** frontend (`web_app/static/`).
2. **Preserve Legacy Notebook Compatibility**: Keep `gauxtb_gui.ipynb` and `voila_run.bat/.sh` fully functional by having the notebook delegate to `gauxtb_core/`, keeping a single source of truth and 100% pass rate on all existing contract/unit tests.
3. **Apple Liquid Glass Scientific Workbench UI**: Deliver a refined, publication-ready desktop-first web workbench inspired by Apple's **Liquid Glass** aesthetic—translucent frosted glass panels, specular edge highlights, pill segmented controls, spring transitions—while keeping the 3D molecular viewport and IRC curve razor-sharp and distortion-free.
4. **Real-Time `.out` Step-by-Step Progress Tracking**: Incrementally tail Gaussian `.out` files during execution to stream optimization step numbers, energies, 4-criterion convergence status (`Max Force`, `RMS Force`, `Max Disp`, `RMS Disp`), IRC `Path / Point` milestones, and optional live 3D geometry updates.
5. **Interactive IRC 3D Trajectory Animation & Exports**: Automatically reorder Gaussian IRC frames into smooth `Reverse -> TS -> Forward` reaction-coordinate order, synchronize every frame 1-to-1 with an interactive SVG IRC energy curve (click curve point -> jump 3D frame), and provide one-click exports for high-DPI PNG, CSV, and ordered multi-frame `IRC_trajectory.xyz` (for VMD / GaussView).
6. **Bilingual UI (Default English + One-Click Chinese)**: Default to English (aligned with `englishi_edition` and paper screenshots) with an instant `EN / 中文` switcher in the header.
7. **Zero Node.js / Offline-First Installation**: Require only `fastapi` and `uvicorn` on top of existing Python dependencies. No Node.js, npm, or frontend build step; bundle/cache `3Dmol-min.js` locally so the app works completely offline.

### Explicit Non-Goals (YAGNI)

- No bulk multi-folder `.gjf` batch header editor UI (single-TS workflow focused; standalone `batch_modify_gjf_header.py` remains untouched).
- No database, user authentication, or multi-user job queue (local single-researcher tool running on Windows or WSL, with manual path fallback for occasional `frp`/remote access).
- No React/Vue/Webpack build pipeline.

---

## 2. Architecture Overview & Directory Layout

```text
gauxtb_jupyternotebook_GUI/
├── gauxtb_core/                    # Pure-Python shared chemistry engine (no UI imports)
│   ├── __init__.py                 # Public package exports
│   ├── env.py                      # Environment checks & g16/formchk/xtb/python resolution
│   ├── gjf.py                      # Safe GJF route parsing & header editing (.bak preserved)
│   ├── runner.py                   # Gaussian execution, stop/cancel, & incremental .out tail watcher
│   ├── files.py                    # Output archiving, whitelist cleanup, runxtb.py generation
│   ├── ase_tools.py                # TS.out -> IRC.gjf & IRC.out TS -> DFT TS.gjf
│   └── irc.py                      # IRC summary parser, matplotlib PNG, ordered trajectory & XYZ export
│
├── web_app/                        # Decoupled Web backend & static Liquid Glass frontend
│   ├── __init__.py
│   ├── server.py                   # FastAPI app, REST endpoints, SSE stream, JobManager, tk picker
│   └── static/
│       ├── index.html              # Single-screen workbench markup
│       ├── styles.css              # Apple Liquid Glass optical styling & responsive layout
│       ├── app.js                  # State management, API/SSE client, 3Dmol player, SVG IRC chart
│       ├── i18n.js                 # EN / zh-CN dictionary & DOM translator
│       └── vendor/
│           └── 3Dmol-min.js        # Local offline 3Dmol.js bundle (auto-cached fallback if absent)
│
├── web_run.bat                     # Windows one-click launcher (conda activate -> uvicorn -> browser)
├── web_run.sh                      # Linux/WSL/macOS one-click launcher
├── gauxtb_gui.ipynb                # Retained Notebook UI delegating core logic to gauxtb_core
├── voila_run.bat / voila_run.sh    # Retained Voila launchers
├── install_env.bat / install_env.sh# Updated to include fastapi + uvicorn in self-check
├── requirements.txt                # Adds fastapi>=0.115, uvicorn>=0.30
└── tests/
    ├── test_env_detect.py          # Existing (must remain green)
    ├── test_cell4_behavior.py      # Existing (must remain green)
    ├── test_core_modules.py        # Existing (must remain green)
    ├── test_notebook_contract.py   # Existing (must remain green)
    ├── test_gauxtb_core.py         # New unit tests for gauxtb_core (incl. DA_TS_IRC 46-frame ordering & .out tailing)
    └── test_web_api.py             # New FastAPI endpoint, SSE, & stop-job tests
```

---

## 3. Shared Backend Package (`gauxtb_core/`) & Notebook Compatibility

### Module Responsibilities & Key Interfaces

| Module | Key Public Functions | Notes |
| --- | --- | --- |
| `env.py` | `check_python()`, `check_python_package()`, `resolve_gaussian_path(user_path)`, `resolve_formchk_path(g16_path)`, `collect_environment_info(gaussian_path="")` | Rejects directories as executables; never falls back to `PATH` when explicit `gaussian_path` is invalid. |
| `gjf.py` | `_is_charge_mult_line(line)`, `find_title_line(lines)`, `read_gjf_header(gjf_path)`, `modify_single_gjf(gjf_path, mem, nproc, route_line, chk_name="", backup=True)`, `modify_gjf_batch(...)` | Preserves title (including numeric/multi-line), charge/multiplicity, `%oldchk`, and `--Link1--` steps. |
| `runner.py` | `find_g16(g16_path=None, gaussian_path="")`, `_check_gaussian_termination(out_path)`, `_build_gaussian_env(g16_path=None, scratch_dir=None)`, `OutProgressParser`, `OutTailWatcher`, `submit_gaussian(...)` | Sets `GAUSS_EXEDIR` from `g16_path`, isolates `GAUSS_SCRDIR` to `<working_dir>/.gauxtb_scratch`, locks `cwd` strictly to the target working directory, adds `cancel_event`, and feeds `OutTailWatcher` events. |
| `files.py` | `collect_output_files()`, `move_output_files()`, `auto_organize_outputs()`, `list_output_folder()`, `_is_known_intermediate_file()`, `cleanup_intermediate_files()`, `cleanup_scratch_dir(work_dir)`, `ensure_runxtb(target_dir)` | Strict whitelist cleanup plus cleaning `.gauxtb_scratch/`; auto-generates `runxtb.py` inside the target working directory (never repo root) in `gauxtb` mode. |
| `ase_tools.py` | `extract_charge_mult_from_gjf()`, `out_to_gjf()`, `find_ts_output()`, `parse_irc_summary()`, `extract_ts_energy()`, `extract_irc_ts_to_gjf()` | Preserves exact DFT TS route (`opt=(ts,calcfc,noeigen) freq em=gd3bj scf=xqc`). |
| `irc.py` | `parse_irc_table(out_path)`, `plot_irc_curve(out_path, title="")`, `extract_irc_trajectory(out_path)`, `parse_molecule_xyz(file_path, frame_index=-1)`, `export_trajectory_xyz(frames)` | Pure-Python Gaussian orientation + `Point Number / Path Number` parser with periodic-table mapping; zero fragile dependency on ASE frame-counting quirks. |

### Notebook Compatibility Guarantee

`gauxtb_gui.ipynb` Cells 0, 2, 4, 6, 8, and 10 keep their public function names, module-level `GAUSSIAN_PATH` / `G16_PATH` / `FORMCHK_PATH` conventions, and contract markers, delegating core computation to `gauxtb_core/` (ensuring the repository root is on `sys.path` before importing `gauxtb_core`) so that:
- Opening `gauxtb_gui.ipynb` in Jupyter or launching `voila_run.bat/.sh` works identically to before while sharing fixes in `gauxtb_core/`;
- All 4 existing test files (`test_env_detect.py`, `test_cell4_behavior.py`, `test_core_modules.py`, `test_notebook_contract.py`) pass without weakening assertions.

---

## 4. Incremental `.out` Progress Watcher & Job Pipeline

### 4.1 Real-Time `.out` Step-by-Step Tracking (`OutTailWatcher`)

Because `g16 <input>.gjf <output>.out` writes calculation progress into `.out` rather than `stdout`, `submit_gaussian()` spawns a lightweight read-only `OutTailWatcher` thread alongside the Gaussian subprocess:

- Polls `out_path` every `1.0s` (opening read-only and seeking to the last byte offset so Gaussian's writes are never blocked on Windows or Linux).
- Feeds newly appended lines into a stateful `OutProgressParser`:
  - **Optimization / TS Step**:
    - Tracks `SCF Done:` or external energy lines (`Energy= ...`).
    - Detects convergence table blocks (`Maximum Force`, `RMS Force`, `Maximum Displacement`, `RMS Displacement`) and emits a structured `step` event:
      ```json
      {
        "type": "step",
        "kind": "opt",
        "step": 4,
        "energy_ha": -232.145821,
        "convergence": {
          "max_force": {"value": 0.00012, "threshold": 0.00045, "ok": true},
          "rms_force": {"value": 0.00004, "threshold": 0.00030, "ok": true},
          "max_disp":  {"value": 0.00110, "threshold": 0.00180, "ok": true},
          "rms_disp":  {"value": 0.00042, "threshold": 0.00120, "ok": true}
        },
        "converged_count": 4
      }
      ```
  - **IRC Point Milestone**:
    - Detects `Point Number: <pt> Path Number: <path>` and emits:
      ```json
      {"type": "step", "kind": "irc", "path": 1, "point": 7}
      ```
  - **Latest 3D Frame (Live Follow)**:
    - Whenever a complete `Input orientation:` or `Standard orientation:` block finishes, caches its XYZ string and emits a throttled `structure` event (at most once per completed step / 1.5s) so the frontend 3D viewer can optionally follow the molecule live as it optimizes.
  - **Termination Signals**:
    - Immediately flags `Normal termination` or `Error termination` lines.

### 4.2 Single-Active-Job Manager & Clean Stop

`JobManager` in `web_app/server.py` enforces at most one active calculation at a time:
- **Standard Mode**: runs `submit_gaussian()` -> checks `Normal termination` -> emits latest 3D geometry.
- **gauxtb Mode (4-Stage Automated Pipeline)**:
  1. `stage: "ts"` — `ensure_runxtb(work_dir)` -> `submit_gaussian(gjf_path)` (TS search with live `.out` progress);
  2. `stage: "irc"` — `out_to_gjf(ts_out)` -> `submit_gaussian(irc_gjf)` (IRC with live path/point progress);
  3. `stage: "organize"` — `formchk` (best-effort) -> `auto_organize_outputs()` -> `cleanup_intermediate_files()` (whitelist-safe);
  4. `stage: "dft_ts"` — `extract_irc_ts_to_gjf()` -> `extract_irc_trajectory()` -> emit `irc` payload so the frontend immediately opens the interactive IRC curve + 3D trajectory player.
- **Stop / Cancel (`POST /api/jobs/stop`)**:
  - Sets `cancel_event`, terminates the running `g16` subprocess tree cleanly (`terminate()` -> 3s grace -> `kill()`), stops downstream stages in `gauxtb` mode, marks job status `cancelled`, and unlocks the UI.

### 4.3 Gaussian Path Selection & Strict Workspace/Scratch Isolation (Windows-Safe)

Windows Gaussian (`G16W` / `g16.exe`) notoriously litters `.rwf`, `.int`, `.d2e`, `.skr`, `Gau-*`, and `xtb` scratch files across `C:\G16W\Scratch`, `%TEMP%`, or the GUI launcher directory if environment variables and working directories are left to defaults. To eliminate scratch litter and manual path editing:

1. **Direct GUI Selection of Gaussian Executable & Target Workspace**:
   - **Gaussian Executable Picker (`Browse g16`)**: Available both in the Environment popover and in an inline prompt banner whenever `g16` is not yet detected. Users pick `g16.exe` / `g16` / `g09` directly via the native OS file dialog (or paste a path); backend automatically derives sibling `formchk(.exe)` and `GAUSS_EXEDIR`.
   - **Target Working Directory First**: Positioned at the top of the left control column with a prominent `Browse` folder picker. All job execution, `.out`/`.chk` creation, and `runxtb.py` helper placement happen strictly inside this target workspace—never inside the `gauxtb_jupyternotebook_GUI` repository directory.
   - **Local Machine Preferences (Outside Git Repo)**: Selected `g16_path` and `last_working_dir` are remembered in `~/.gauxtb_studio/prefs.json` (in the user's home directory, completely outside the repository so `git status` stays clean and sharing the repo never leaks personal paths). A one-click **Reset to Auto-Detect** button clears the saved override.
2. **Process Environment Isolation (`_build_gaussian_env`)**:
   - Sets `cwd` of the `g16` subprocess strictly to `target_work_dir` (the selected working directory or the directory holding the target `.gjf` inside it).
   - Creates `<target_work_dir>/.gauxtb_scratch` and sets `GAUSS_SCRDIR=<target_work_dir>/.gauxtb_scratch` (so all `.rwf`/`.int`/`.d2e`/`.skr` scratch files stay contained inside the user's chosen workspace instead of scattering across Windows drives).
   - Sets `GAUSS_EXEDIR` (and prepends `Path(g16_path).parent` to `PATH`) to the selected Gaussian installation directory so Windows `g16.exe` reliably locates `l1.exe`..`l9999.exe` even when Gaussian is not registered in global system `PATH`.
   - When `Organize Files` runs (manually or at the end of `gauxtb` mode), `.gauxtb_scratch` is safely purged alongside whitelisted `xtb`/Gaussian scratch files.

---

## 5. IRC Trajectory Ordering & Export Engine (`gauxtb_core/irc.py`)

Verified against `test/DA/outputs/DA_TS_IRC.out` (46 IRC points: 24 reverse, TS at Summary row 25, 21 forward; 47 orientation blocks where the 47th is a trailing recap block):

1. **Sequential Orientation-to-Point Pairing**:
   - Scan `.out` top-to-bottom tracking the latest parsed orientation block (`Standard orientation:` preferred when both appear before the same marker, otherwise `Input orientation:` or `Z-Matrix orientation:`).
   - Each time `Point Number: <pt> Path Number: <path>` appears, bind that `(path, pt)` to the latest preceding orientation block. Ignore trailing orientation blocks that are not followed by a `Point Number` marker.
2. **Summary Table Alignment (`Reverse -> TS -> Forward`)**:
   - Parse `Summary of reaction path following` rows: `(step, energy_ha, rxcoord)`.
   - Identify TS index (`RxCoord == 0` preferred, matching existing `parse_irc_summary` priority), `n_reverse = ts_idx`, `n_forward = total - ts_idx - 1`.
   - Order bound frames to match Summary rows 1-to-1:
     - Reverse branch: Path 2 points in descending order (`n_reverse` down to `1`) -> Summary rows `0 .. ts_idx - 1` (`RxCoord < 0`);
     - TS frame: `(path=1, pt=0)` (fallback `(path=2, pt=0)`) -> Summary row `ts_idx` (`RxCoord == 0`);
     - Forward branch: Path 1 points in ascending order (`1` up to `n_forward`) -> Summary rows `ts_idx + 1 .. total - 1` (`RxCoord > 0`).
   - Validate branch orientation: if a forward-only (`n_reverse == 0`) or reverse-only (`n_forward == 0`) IRC occurs, map only the present branch cleanly; if counts mismatch, fall back gracefully with an explicit warning rather than crashing.
3. **Structured Frame Payload & Exports**:
   - Each frame contains: `index`, `step`, `path`, `point`, `rxcoord`, `energy_ha`, `energy_kcal` (`energy_ha * 627.509474`), `is_ts`, `xyz`.
   - Exports:
     - **High-DPI PNG**: reuses `plot_irc_curve()` (`300 DPI` matplotlib figure);
     - **CSV**: `Step,RxCoord,Energy_Ha,Energy_kcal_mol` (UTF-8 BOM compatible with Excel & `tools/plot_irc_from_csv.py`);
     - **Ordered Multi-Frame `.xyz`**: standard concatenated XYZ blocks with comment line `IRC Frame i/N | RxCoord=... | E=... Ha | ...` ready to drop directly into VMD or GaussView.

---

## 6. FastAPI REST + SSE API Contract (`web_app/server.py`)

Bound exclusively to `127.0.0.1` by default (default port `8868`, configurable via `--port` / `GAUXTB_WEB_PORT`, optional `--host` only when explicitly passed).

| Method & Path | Purpose | Request / Response Highlights |
| --- | --- | --- |
| `GET /` | Serve `static/index.html` | Static workbench UI |
| `GET /api/env` | Return environment diagnostics | `{paths, checks, critical_ok, python_mismatch, override_g16}` |
| `POST /api/env/detect` | Re-detect with optional `g16` override (persisted locally if requested) | Body: `{g16_override?: string, persist?: boolean, clear_saved?: boolean}` -> updated env payload |
| `GET /api/prefs` | Load local machine preferences (`~/.gauxtb_studio/prefs.json`) | Returns `{g16_path, last_working_dir}` |
| `POST /api/dialog/browse` | Open native OS file/folder dialog (tkinter on main/helper thread) | Body: `{kind: "dir"|"gjf"|"out"|"g16", initial_dir?: string}` -> `{path, cancelled, unsupported?}` |
| `GET /api/workspace/scan` | List `.gjf` and `.out` files in a directory | Query: `dir=...` -> `{dir, gjf_files[], out_files[]}` |
| `POST /api/gjf/read` | Parse route, `%mem`, `%nproc`, `%chk`, charge/mult | Body: `{gjf_path}` -> `{mem, nproc, chk, route, charge, mult}` |
| `POST /api/gjf/edit` | Safely update `.gjf` header (with `.bak`) | Body: `{gjf_path, mem, nproc, chk, route, backup: true}` -> `{ok, message, backup_path}` |
| `POST /api/jobs/submit` | Launch Standard or gauxtb pipeline asynchronously | Body: `{mode: "normal"|"gauxtb", working_dir, gjf_path, output_dir?, mem, nproc, chk, route, g16_override?}` -> `{job_id, status}` (`409` if job already running) |
| `POST /api/jobs/stop` | Safely terminate active calculation | Returns `{ok, status: "cancelled"|"idle"}` |
| `GET /api/jobs/status` | Snapshot of current/last job state & stage | `{running, job_id, mode, stage, stages{}, out_path, irc_out_path, dft_ts_gjf}` |
| `GET /api/jobs/stream` | Server-Sent Events (SSE) live stream | Events: `log`, `step`, `stage`, `structure`, `irc`, `done`, `error`, `ping` |
| `POST /api/files/organize` | Organize outputs + run `formchk` + whitelist cleanup | Body: `{working_dir, output_dir, base_name, g16_override?}` -> `{ok, moved[], cleaned_count, fchk_created}` |
| `POST /api/convert/out-to-gjf` | Convert `TS.out -> IRC.gjf` or `IRC.out -> DFT TS.gjf` | Body: `{out_path, original_gjf?, output_dir?, target: "auto"|"irc"|"dft_ts", mem?, nproc?, method?, basis?}` -> `{ok, gjf_path, message}` |
| `GET /api/preview/molecule` | Parse `.gjf` or `.out` into XYZ for 3Dmol.js | Query: `path=...&frame=-1` -> `{filename, frame_count, frame_index, atom_count, xyz}` |
| `GET /api/irc/load` | Parse `IRC.out` summary + ordered 3D trajectory | Query: `path=...` -> `{ts_index, total_points, n_reverse, n_forward, frames[], warning?}` |
| `GET /api/irc/export/{fmt}` | Download `png`, `csv`, or `xyz` | Query: `path=...` -> binary/text attachment (`Content-Disposition: attachment`) |

---

## 7. Apple Liquid Glass Frontend Design (`web_app/static/`)

### 7.1 Visual System: Authentic Apple Liquid Glass

Designed to look unmistakably like Apple's **Liquid Glass** language while preserving laboratory-grade precision for quantum chemistry data:

- **Ambient Luminous Canvas**: Soft multi-stop radial ambient light field (`#EEF4FA` -> `#F6F8FC` -> subtle `#E3F0F8` / `#F7EFEA` luminous accents) that gives frosted glass panels real light depth to refract—calm and airy, never noisy or neon.
- **Liquid Glass Surface Recipe**:
  - Primary glass cards: `background: rgba(255, 255, 255, 0.58)`, `backdrop-filter: blur(22px) saturate(185%) brightness(1.03)`, `border: 1px solid rgba(255, 255, 255, 0.72)`, inner specular top rim `inset 0 1px 0.5px rgba(255, 255, 255, 0.90)` and subtle bottom depth `0 12px 32px -12px rgba(15, 35, 65, 0.12)`.
  - Floating glass pills (segmented mode switcher, language toggle, 3D playback capsule): capsule radius (`999px`), sliding specular active pill with spring easing `cubic-bezier(0.32, 0.72, 0, 1)`.
  - Subtle pointer-light sheen on hover for primary glass cards/buttons; crisp tactile press scale (`scale(0.985)`).
  - Graceful fallback when `backdrop-filter` is unsupported or `prefers-reduced-motion` is enabled.
- **Color & Typography**:
  - Ink hierarchy: deep slate `#0F172A` (primary), `#475569` (secondary), `#64748B` (muted).
  - Semantic accents: Ocean/Quantum Blue `#0A66C2` / `#0E7490` (primary actions), Emerald `#059669` (converged / normal termination), Amber `#D97706` (TS peak marker & running highlight), Crimson `#DC2626` (stop / error).
  - Fonts: Apple/system UI stack (`-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif`) for interface copy, and crisp monospace (`"SF Mono", "JetBrains Mono", "Cascadia Code", Consolas, monospace`) with `tabular-nums` for routes, coordinates, and energies.
- **Data Clarity Guarantee**: Inside the frosted glass shells, the **3Dmol.js molecular canvas** and **SVG IRC chart** sit in clean, opaque/high-clarity inner viewports (with a White / Dark canvas switcher on the 3D stage) so screenshots for manuscripts and Supporting Information are sharp and artifact-free.

### 7.2 Single-Screen Two-Column Workbench Layout

- **Top Floating Glass Header**:
  - Brand badge (`gauxtb Studio`)
  - Segmented glass pill: `Standard` | `gauxtb (TS → IRC)`
  - Compact **Environment Health Pill** (green/amber dot; opens a frosted glass popover showing `g16 / formchk / xtb / gauxtb / python`, `g16` path input with **`Browse g16`** native file picker, `Save & Re-detect`, and `Reset to Auto-Detect`; if `g16` is missing on startup, shows a subtle one-click setup banner)
  - Right-side **Language Pill**: `EN | 中文` (defaults to `EN`, stored in `localStorage`)
- **Left Column (~38% width) — Workflow & Controls**:
  1. **Target Workspace & Input Card**: Prominent **Target Working Directory** input + `Browse` (all calculations and `.gauxtb_scratch` stay strictly inside this folder; last used directory remembered locally), auto-scanned `.gjf` / `.out` dropdown + `Browse` + quick `Preview 3D` / `Load IRC` buttons, Output directory (auto-synced unless customized).
  2. **Route & Resources Card**: `%mem`, `%nproc`, `%chk` inputs + monospace `#` Route Line editor + `Read Route` / `Save GJF` buttons (shows subtle backup confirmation badge).
  3. **Execution & Pipeline Card**: Primary `Submit Job` + conditional `Stop` button; secondary `Organize Files` and `out → gjf` actions; 4-step visual pipeline progress bar (`TS Search -> IRC -> Organize -> DFT TS`) active in `gauxtb` mode.
- **Right Column (~62% width) — Visual Analysis & Live Telemetry**:
  1. **3D Molecular Viewer Card (offline `3Dmol.js`)**:
     - Toolbar pills: Style (`Ball & Stick` / `Stick` / `Spacefill`), Stage BG (`White` / `Dark`), `Reset View`, `Live Follow` toggle.
     - Floating Liquid Glass **IRC Trajectory Player** (shown whenever an IRC trajectory is loaded): `Prev` / `Play-Pause` / `Next`, speed (`0.5x` / `1x` / `2x`), range scrubber with amber `TS` tick mark, live readout (`Frame 25/46 · RxCoord 0.000 · ΔE 0.00 kcal/mol · TS`), and `Export .xyz (VMD)`.
  2. **Interactive IRC Profile Card (Zero-CDN SVG Chart)**:
     - Smooth reaction-coordinate curve with amber `TS` peak badge and active-frame highlight ring.
     - Unit pill toggle: `kcal/mol` | `Hartree`.
     - Hover tooltip showing exact step, `RxCoord`, and ΔE; **clicking any data point jumps the 3D viewer to that exact frame** (and moving the 3D scrubber moves the highlight dot along the curve in real time).
     - Action buttons: `Export PNG (300 DPI)` and `Export CSV`.
  3. **Live Calculation Console Card**:
     - Compact **Current Step Strip** (pinned at top of console while running): displays `Step N`, latest energy, and 4 animated glass pill badges (`Max F`, `RMS F`, `Max D`, `RMS D` turning green as each criterion hits `YES`).
     - Scrollable timestamped log stream with `Clear` and auto-scroll lock.

---

## 8. Error Handling & Edge Cases

| Scenario | Behavior |
| --- | --- |
| `g16` missing or invalid override | Environment pill turns amber; submit returns clear localized error pointing to the Environment popover without silent `PATH` fallback when an explicit override is invalid. |
| Second `Submit` while job running | Submit button disabled in UI; backend also enforces `409 Conflict`. |
| User clicks `Stop` mid-pipeline | Subprocess terminated cleanly; downstream `gauxtb` stages aborted; partial `.out` preserved for inspection. |
| Running headless / over `frp` (no Tk display) | `/api/dialog/browse` returns `{unsupported: true}`; UI shows friendly inline notice and focuses the path input + directory dropdown. |
| `.out` file incomplete or lacks IRC Summary | `/api/irc/load` returns descriptive `400` error; 3D viewer still allows previewing the last available geometry via `/api/preview/molecule`. |
| Offline machine (no internet) | `web_app/server.py` serves `3Dmol-min.js` with fallback chain: `web_app/static/vendor/3Dmol-min.js` -> `~/.cache/gauxtb_gui/3Dmol-min.js` -> one-time HTTPS fetch into cache -> clear offline notice (SVG IRC chart and all other features still work). |
| User closes browser tab mid-calculation | Background `g16` continues running; reopening the page reconnects to `/api/jobs/status` + `/api/jobs/stream` and restores current progress. |

---

## 9. Launchers, Dependencies & Verification Plan

### Launchers & Dependencies

- `requirements.txt`: add `fastapi>=0.115` and `uvicorn>=0.30`.
- `install_env.bat` / `install_env.sh`: install via `requirements.txt` and add `fastapi, uvicorn` to the final Python import self-check.
- `web_run.bat` / `web_run.sh`: auto-activate `gauxtb_env` (matching `voila_run.bat/.sh`), start `python -m web_app.server --open` on `127.0.0.1:8868` (auto-opening the default browser once healthy).

### Verification Strategy

1. **Zero Regression on Legacy Notebook**: Run all 4 existing test suites (`test_env_detect.py`, `test_cell4_behavior.py`, `test_core_modules.py`, `test_notebook_contract.py`) -> 100% pass.
2. **Core Engine Unit Tests (`tests/test_gauxtb_core.py`)**:
   - Real benchmark verification against `test/DA/outputs/DA_TS_IRC.out`: verify `extract_irc_trajectory` produces exactly 46 ordered frames (`RxCoord` monotonically increasing from `-6.88985` through `0.00000` at index 24 to `+6.01701`), ignores the 47th trailing orientation block, and exports valid 46-frame XYZ.
   - `OutProgressParser` / `OutTailWatcher` tests on synthetic incremental writes: optimization step energies, 4-criterion YES/NO parsing, IRC path/point milestones, and live geometry emission.
   - Workspace & scratch isolation tests: verify `_build_gaussian_env(g16_path, scratch_dir)` sets `GAUSS_SCRDIR` to `<working_dir>/.gauxtb_scratch` and `GAUSS_EXEDIR` to `Path(g16_path).parent`, runs `g16` with `cwd == working_dir`, and `cleanup_scratch_dir()` removes `.gauxtb_scratch` cleanly.
3. **Web API & SSE Tests (`tests/test_web_api.py`)**:
   - Using FastAPI `TestClient`: verify `/api/env`, `/api/workspace/scan`, `/api/gjf/read`, `/api/gjf/edit`, `/api/preview/molecule`, `/api/irc/load`, `/api/irc/export/{png,csv,xyz}`, job submission with a fake `g16` wrapper script, live SSE events, `409` duplicate-submit guard, and `/api/jobs/stop` cancellation.
4. **Static & Shell Checks**: `python -m py_compile` across all Python files and notebook cells (`-W error::SyntaxWarning`), `bash -n` on `.sh` launchers, and real local server + browser smoke check.
