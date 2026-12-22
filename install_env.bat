@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM ============================================================
REM gauxtb GUI 一键环境安装脚本（Windows）
REM 前提：已安装 Anaconda/Miniconda，且已在 Anaconda Prompt 中创建并激活虚拟环境：
REM   conda create -n gauxtb_env python=3.10 -y
REM   conda activate gauxtb_env
REM 然后在 Anaconda Prompt 中运行：install_env.bat
REM ============================================================

echo ============================================
echo  gauxtb GUI 环境安装
echo ============================================

echo.
echo [1/4] 安装 xtb（conda-forge）...
conda install -c conda-forge xtb -y
if errorlevel 1 goto :fail

echo.
echo [2/4] 安装 Python 依赖（requirements.txt）...
pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo [3/4] 安装 gauxtb（从 GitHub）...
pip install git+https://github.com/978142355/gauxtb.git
if errorlevel 1 goto :fail

echo.
echo [4/4] 自检...
xtb --version
if errorlevel 1 goto :fail
python -c "import gauxtb, ase, ipywidgets, voila, matplotlib, numpy; print('gauxtb / ase / ipywidgets / voila / matplotlib / numpy 导入正常')"
if errorlevel 1 goto :fail

echo.
echo ============================================
echo  安装完成！
echo  下一步：
echo   1. 如 g16 不在系统 PATH 中，请编辑 gauxtb_gui.ipynb Cell 0 顶部的 GAUSSIAN_PATH
echo   2. 直接双击 voila_run.bat 启动界面（或在 Anaconda Prompt 中运行）
echo ============================================
pause
goto :eof

:fail
echo.
echo 安装失败！请检查上方错误信息（常见原因：网络问题 / 未激活虚拟环境 / 未安装 git）。
pause
exit /b 1
