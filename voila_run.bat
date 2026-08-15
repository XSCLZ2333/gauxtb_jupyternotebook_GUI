@echo off
REM 启动 Voila 网页应用（隐藏代码单元格，端口 8866）
REM Launch Voila web app (hide source cells, port 8866)
call conda activate gauxtb_env
if errorlevel 1 (
    echo ⚠️ 未找到 conda 环境 gauxtb_env，请先按 README 快速上手创建并运行 install_env.bat
    pause
    exit /b 1
)
voila gauxtb_gui.ipynb --strip_sources=True --port=8866
