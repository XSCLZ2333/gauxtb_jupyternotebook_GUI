#!/usr/bin/env bash
# ============================================================
# gauxtb GUI 一键环境安装脚本（Linux / macOS / WSL）
# 前提：已安装 Anaconda/Miniconda，且已创建并激活虚拟环境：
#   conda create -n gauxtb_env python=3.10 -y
#   conda activate gauxtb_env
# 然后运行：bash install_env.sh
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo "🧪 gauxtb GUI 环境安装"
echo "============================================"

echo ""
echo "[1/4] 安装 xtb（conda-forge）..."
conda install -c conda-forge xtb -y

echo ""
echo "[2/4] 安装 Python 依赖（requirements.txt）..."
pip install -r requirements.txt

echo ""
echo "[3/4] 安装 gauxtb（从 GitHub）..."
pip install git+https://github.com/978142355/gauxtb.git

echo ""
echo "[4/4] 自检..."
xtb --version
python -c "import gauxtb, ase, ipywidgets, voila, matplotlib, numpy; print('✅ gauxtb / ase / ipywidgets / voila / matplotlib / numpy 导入正常')"

echo ""
echo "============================================"
echo "🎉 安装完成！"
echo "下一步："
echo "  1. 如 g16 不在系统 PATH 中，请编辑 gauxtb_gui.ipynb Cell 0 顶部的 GAUSSIAN_PATH"
echo "  2. 启动界面：Windows 双击 voila_run.bat；Linux/macOS 运行 ./voila_run.sh"
echo "============================================"
