@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM ============================================================
REM gauxtb GUI One-Click Environment Installer (Windows)
REM Prerequisites: Anaconda/Miniconda installed, conda environment created & activated in Anaconda Prompt:
REM   conda create -n gauxtb_env python=3.10 -y
REM   conda activate gauxtb_env
REM Then run in Anaconda Prompt: install_env.bat
REM ============================================================

echo ============================================
echo  gauxtb GUI Environment Installation
echo ============================================

echo.
echo [1/4] Installing xtb (conda-forge)...
conda install -c conda-forge xtb -y
if errorlevel 1 goto :fail

echo.
echo [2/4] Installing Python dependencies (requirements.txt)...
pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo [3/4] Installing gauxtb (from GitHub)...
pip install git+https://github.com/978142355/gauxtb.git
if errorlevel 1 goto :fail

echo.
echo [4/4] Running self-check...
xtb --version
if errorlevel 1 goto :fail
python -c "import gauxtb, ase, ipywidgets, voila, matplotlib, numpy, fastapi, uvicorn; print('[OK] gauxtb / ase / ipywidgets / voila / matplotlib / numpy / fastapi / uvicorn imported successfully')"
if errorlevel 1 goto :fail

echo.
echo ============================================
echo  Installation completed!
echo  Next steps:
echo   1. If g16 is outside PATH, set its path in Studio Environment or in Cell 0 for the notebook
echo   2. Double-click web_run.bat for Liquid Glass Web Studio or voila_run.bat for Voila
echo ============================================
pause
goto :eof

:fail
echo.
echo Installation failed! Check the error output above (common causes: network issue, inactive conda env, or missing git).
pause
exit /b 1
