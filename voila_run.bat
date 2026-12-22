@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
REM 启动 Voila 网页应用（隐藏代码单元格，端口 8866）
REM Launch Voila web app (hide source cells, port 8866)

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
    echo ❌ 未找到 conda，请先安装 Anaconda/Miniconda，或在 Anaconda Prompt 中运行本脚本。
    pause
    exit /b 1
)

call "%CONDA_BAT%" activate gauxtb_env
if errorlevel 1 (
    echo ⚠️ 未找到 conda 环境 gauxtb_env，请先按 README 快速上手创建并运行 install_env.bat
    pause
    exit /b 1
)

voila gauxtb_gui.ipynb --strip_sources=True --port=8866
