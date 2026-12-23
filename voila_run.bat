@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
REM Launch Voila standalone web app (hide source cells, port 8866)

set "CONDA_BAT="
where conda >nul 2>nul
if not errorlevel 1 (
    set "CONDA_BAT=conda"
) else (
    for %%D in (
        "%USERPROFILE%\anaconda3"
        "%USERPROFILE%\miniconda3"
        "%USERPROFILE%\Anaconda3"
        "%USERPROFILE%\Miniconda3"
        "%LOCALAPPDATA%\anaconda3"
        "%LOCALAPPDATA%\miniconda3"
        "C:\ProgramData\anaconda3"
        "C:\ProgramData\miniconda3"
        "D:\ProgramData\anaconda3"
        "D:\anaconda3"
        "D:\miniconda3"
    ) do (
        if not defined CONDA_BAT (
            if exist "%%~D\condabin\conda.bat" set "CONDA_BAT=%%~D\condabin\conda.bat"
        )
    )
)

if not defined CONDA_BAT (
    echo [ERROR] conda not found. Install Anaconda/Miniconda or run this script from Anaconda Prompt.
    pause
    exit /b 1
)

call "%CONDA_BAT%" activate gauxtb_env
if errorlevel 1 (
    echo [WARN] Conda environment 'gauxtb_env' not found. Follow the README Quick Start and run install_env.bat first.
    pause
    exit /b 1
)

voila gauxtb_gui.ipynb --strip_sources=True --port=8866
