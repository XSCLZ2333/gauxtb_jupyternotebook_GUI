@echo off
REM 启动 Voila 网页应用（隐藏代码单元格，端口 8866）
REM Launch Voila web app (hide source cells, port 8866)
voila gauxtb_gui.ipynb --strip_sources=True --port=8866
