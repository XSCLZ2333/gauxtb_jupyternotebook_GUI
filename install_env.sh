#!/usr/bin/env bash
# ============================================================
# gauxtb GUI One-Click Environment Installer (Linux / macOS / WSL)
# Prerequisites: Anaconda/Miniconda installed, conda environment created & activated:
#   conda create -n gauxtb_env python=3.10 -y
#   conda activate gauxtb_env
# Then run: bash install_env.sh
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo "gauxtb GUI Environment Installation"
echo "============================================"

echo ""
echo "[1/4] Installing xtb (conda-forge)..."
conda install -c conda-forge xtb -y

echo ""
echo "[2/4] Installing Python dependencies (requirements.txt)..."
pip install -r requirements.txt

echo ""
echo "[3/4] Installing gauxtb (from GitHub)..."
pip install git+https://github.com/978142355/gauxtb.git

echo ""
echo "[4/4] Running self-check..."
xtb --version
python -c "import gauxtb, ase, ipywidgets, voila, matplotlib, numpy, fastapi, uvicorn; print('[OK] gauxtb / ase / ipywidgets / voila / matplotlib / numpy / fastapi / uvicorn imported successfully')"

echo ""
echo "============================================"
echo "Installation completed!"
echo "Next steps:"
echo "  1. If g16 is outside PATH, set its path in Studio Environment or in Cell 0 for the notebook"
echo "  2. Run ./web_run.sh for Liquid Glass Web Studio or ./voila_run.sh for Voila"
echo "============================================"
