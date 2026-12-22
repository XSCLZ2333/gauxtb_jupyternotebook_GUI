#!/usr/bin/env bash
# 启动 Voila 网页应用（隐藏代码单元格，端口 8866）
# Launch Voila web app (hide source cells, port 8866)
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 若已安装 conda 且当前不在 gauxtb_env 中，尝试自动激活
if [ "${CONDA_DEFAULT_ENV:-}" != "gauxtb_env" ] && command -v conda >/dev/null 2>&1; then
    CONDA_BASE="$(conda info --base)"
    if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        # shellcheck disable=SC1091
        source "$CONDA_BASE/etc/profile.d/conda.sh"
        conda activate gauxtb_env || true
    fi
fi

exec voila gauxtb_gui.ipynb --strip_sources=True --port=8866
