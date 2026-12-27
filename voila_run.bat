@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
REM Launch Voila standalone web app (hide source cells, port 8866)

if /i "%CONDA_DEFAULT_ENV%"=="gauxtb_env" goto :run_app

set "CONDA_ACTIVATE="
if defined CONDA_BAT if exist "%CONDA_BAT%" set "CONDA_ACTIVATE=%CONDA_BAT%"

if not defined CONDA_ACTIVATE (
    for /f "delims=" %%I in ('where conda.bat 2^>nul') do (
        if not defined CONDA_ACTIVATE if exist "%%~I" set "CONDA_ACTIVATE=%%~I"
    )
)

if not defined CONDA_ACTIVATE if defined CONDA_EXE (
    for %%P in ("%CONDA_EXE%") do (
        if exist "%%~dpP..\condabin\conda.bat" set "CONDA_ACTIVATE=%%~dpP..\condabin\conda.bat"
    )
)

if not defined CONDA_ACTIVATE (
    for %%D in (
        "%USERPROFILE%\anaconda3"
        "%USERPROFILE%\miniconda3"
        "%USERPROFILE%\miniforge3"
        "%USERPROFILE%\Anaconda3"
        "%USERPROFILE%\Miniconda3"
        "%LOCALAPPDATA%\anaconda3"
        "%LOCALAPPDATA%\miniconda3"
        "C:\ProgramData\anaconda3"
        "C:\ProgramData\miniconda3"
        "D:\ProgramData\anaconda3"
        "D:\anaconda3"
        "D:\miniconda3"
        "D:\miniforge3"
    ) do (
        if not defined CONDA_ACTIVATE (
            if exist "%%~D\condabin\conda.bat" set "CONDA_ACTIVATE=%%~D\condabin\conda.bat"
        )
    )
)

if not defined CONDA_ACTIVATE (
    echo [ERROR] conda.bat not found. Install Anaconda/Miniconda or run from an activated gauxtb_env shell.
    pause
    exit /b 1
)

call "%CONDA_ACTIVATE%" activate gauxtb_env
if errorlevel 1 (
    echo [WARN] Conda environment 'gauxtb_env' not found. Follow the README Quick Start and run install_env.bat first.
    pause
    exit /b 1
)

:run_app
voila gauxtb_gui.ipynb --strip_sources=True --port=8866
if errorlevel 1 pause
