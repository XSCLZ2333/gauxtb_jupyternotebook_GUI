#!/usr/bin/env bash
# Launch Voila standalone web app (hide source cells, port 8866)
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Auto-activate gauxtb_env if conda is available and not already active
if [ "${CONDA_DEFAULT_ENV:-}" != "gauxtb_env" ] && command -v conda >/dev/null 2>&1; then
    CONDA_BASE="$(conda info --base)"
    if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        # shellcheck disable=SC1091
        source "$CONDA_BASE/etc/profile.d/conda.sh"
        conda activate gauxtb_env || true
    fi
fi

exec voila gauxtb_gui.ipynb --strip_sources=True --port=8866
