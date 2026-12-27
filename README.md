# gauxtb Jupyter Notebook GUI

Liquid Glass Web Studio and the **Jupyter Notebook + ipywidgets** GUI wrap **gauxtb** (a Gaussian-xtb interface) for molecular structure pre-optimization, transition-state (TS) search, and Intrinsic Reaction Coordinate (IRC) verification. The notebook also runs as a standalone **Voila** application.

[中文用户请点击这里](https://github.com/XSCLZ2333/gauxtb_jupyternotebook_GUI/tree/%E4%B8%AD%E6%96%87%E7%89%88)
---

## Upstream Projects

This repository provides a GUI wrapper around the following open-source projects:

| Project | Description | Link |
| --- | --- | --- |
| **gauxtb** | Gaussian-xtb interface for efficient pre-optimization and TS search | <https://github.com/978142355/gauxtb> |
| **xtb** | Extended tight-binding quantum chemistry program | <https://github.com/grimme-lab/xtb> |

> gauxtb Authors: **Jian Zhao** (Liaoning Normal University) & **Dong Yang**.

## Features

Liquid Glass Web Studio pairs an interactive IRC energy plot with **3D trajectory playback**. During a Gaussian run, the Studio reads the growing `.out` file to show progress in real time. On Windows, the runner sets `GAUSS_SCRDIR` to a scratch directory inside the job's working directory. Use **EN / 中文** in the toolbar to switch the interface language.

The notebook provides six modules:

| Module | Description |
| --- | --- |
| 1. GJF Header Editor | Edit `.gjf` Link 0 and route sections (`%mem` / `%nproc` / `%chk` / `#` route) while preserving title, charge/spin multiplicity, `%oldchk`, and coordinates; supports single-file and recursive batch folder updates. |
| 2. Gaussian Job Submission | Submit `g16 <input>.gjf <output>.out` jobs asynchronously with live log streaming, timeout enforcement, and `Normal termination` verification. |
| 3. Output File Management | Automatically organize `.out` / `.chk` / `.fchk` / `.log` files into structured folders and clean xtb/Gaussian scratch files via a strict whitelist. |
| 4. ASE Conversion (out -> gjf) | Convert `xxx_TS.out` to an IRC `.gjf` via ASE with automatic charge/spin detection from the original `.gjf`, and extract the IRC TS geometry (`RxCoord=0`, frame 0) into a DFT TS input (`opt=(ts,calcfc,noeigen) freq`). |
| 5. IRC Plotting | Parse the Gaussian IRC energy vs. reaction coordinate summary table, export CSV data, and plot the IRC profile. |
| 6. Interactive GUI & 3D Preview | Combine all modules into one `ipywidgets` interface with offline-cached `3Dmol.js` (and `matplotlib` fallback) 3D molecular visualization. |

## Requirements

### External Programs

| Program | Requirement |
| --- | --- |
| Gaussian | 09 / 16 (`g09` / `g16`, configured in `PATH` or Cell 0 `GAUSSIAN_PATH`) |
| xtb | >= 6.7.1 (available in `PATH`, see <https://github.com/grimme-lab/xtb>) |
| gauxtb | Python package, installed via the command below |

### Python Dependencies

> You can also run the one-click installer `install_env.bat` / `install_env.sh` (see Quick Start below).

```bash
pip install -r requirements.txt
pip install git+https://github.com/978142355/gauxtb.git
```

## Quick Start (5 Minutes on a New Machine)

> Run the steps below inside **Anaconda Prompt** (Windows) or an activated conda shell so that Liquid Glass Web Studio, Voila, `xtb`, and the Python interpreter called externally by Gaussian all point to the same virtual environment.

1. Install [Anaconda / Miniconda](https://www.anaconda.com/download).
2. Create and activate the virtual environment:

```bash
conda create -n gauxtb_env python=3.10 -y
conda activate gauxtb_env
```

3. Run the one-click installer (installs `xtb`, `gauxtb`, and all Python dependencies, then runs a self-check):

- Windows: `install_env.bat`
- Linux / macOS / WSL: `bash install_env.sh`

4. Launch **Liquid Glass Web Studio**. On Windows, double-click `web_run.bat` or run it from Anaconda Prompt. On Linux, macOS, or WSL, run `./web_run.sh`. The launcher opens `http://127.0.0.1:8868` in your browser.
5. If Gaussian is outside your system `PATH`, open **Environment**, enter the full path to the Gaussian executable, and select **Save & Re-detect**. For the notebook or Voila, set `GAUSSIAN_PATH` at the top of **Cell 0** instead.

> Tip: In Voila mode, source cells are hidden. If `g16` is not in `PATH`, either edit Cell 0 in Jupyter beforehand or enter a **session-only override path** inside the collapsible **Environment Info** panel after launch.

## Manual Installation (Alternative)

```bash
git clone https://github.com/XSCLZ2333/gauxtb_jupyternotebook_GUI.git
cd gauxtb_jupyternotebook_GUI
pip install -r requirements.txt
conda install -c conda-forge xtb -y
pip install git+https://github.com/978142355/gauxtb.git
```

## Usage

### Method 1: Liquid Glass Web Studio (Recommended)

Run `web_run.bat` on Windows or `./web_run.sh` on Linux, macOS, or WSL. To start the same local server manually from the activated environment, run:

```bash
python -m web_app.server --port 8868 --open
```

Select **Standard** for a single calculation or **gauxtb (TS → IRC)** for the workflow. Open a Gaussian IRC output to play the trajectory alongside its energy profile.

### Method 2: Jupyter Notebook

```bash
jupyter notebook gauxtb_gui.ipynb
```

Run the cells of each module in order in your browser.

> First-time setup: if `g16` is not in your system `PATH`, set `GAUSSIAN_PATH` at the top of **Cell 0** (see Quick Start).

### Method 3: Voila Standalone Web App

```bash
voila gauxtb_gui.ipynb --strip_sources=True
```

Or use the one-click launchers:

- Windows: double-click `voila_run.bat`
- Linux / macOS: `./voila_run.sh`

## Repository Structure

```
gauxtb_jupyternotebook_GUI/
├── gauxtb_gui.ipynb                 # Main GUI notebook (configure GAUSSIAN_PATH in Cell 0)
├── gauxtb_core/                     # Shared Gaussian, GJF, ASE, and IRC functions
├── web_app/                         # Local FastAPI server and Studio frontend
├── web_run.bat                      # Windows Studio launcher
├── web_run.sh                       # Linux/macOS Studio launcher
├── runxtb.py                        # Gaussian external entry script
├── batch_modify_gjf_header.py       # Standalone recursive batch GJF header modifier
├── convert_out_to_gjf_ASE_step2.py  # Standalone ASE converter (IRC .out -> TS .gjf)
├── install_env.bat                  # Windows one-click environment installer
├── install_env.sh                   # Linux/macOS one-click environment installer
├── requirements.txt
├── voila_run.bat                    # Windows one-click Voila launcher
├── voila_run.sh                     # Linux/macOS one-click Voila launcher
├── tests/                           # Unit & contract test suite
├── tools/
│   ├── extract_irc_to_csv.py        # Extract IRC data from .out to CSV
│   ├── plot_irc_debug.py            # IRC debug extraction & plotting utility
│   └── plot_irc_from_csv.py         # Plot IRC curve from CSV
└── test/
    └── DA/outputs/                  # Diels-Alder benchmark example
```

## License

This project is licensed under **GPL-3.0** (same as upstream `gauxtb`). See [LICENSE](LICENSE).

## Acknowledgments

Thanks to the authors of **gauxtb** (Jian Zhao & Dong Yang) and **xtb** for their open-source contributions.
