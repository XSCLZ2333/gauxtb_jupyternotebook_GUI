# gauxtb Jupyter Notebook GUI

[中文] 一个基于 **Jupyter Notebook + ipywidgets** 的图形化界面，用于包装 **gauxtb**（Gaussian–xtb 接口），实现结构预优化与过渡态搜索的快速、低算力工作流；可通过 **Voilà** 部署为独立网页应用。

[EN] A **Jupyter Notebook + ipywidgets** based GUI that wraps **gauxtb** (a Gaussian–xtb interface) for fast, low-cost structure pre-optimization and transition-state searches. It can be deployed as a standalone web app via **Voilà**.

---

## 上游项目 / Upstream Projects

本仓库是以下开源项目的图形界面封装 / This repository is a GUI wrapper around the following open-source projects:

| 项目 Project | 说明 Description | 链接 Link |
| --- | --- | --- |
| **gauxtb** | Gaussian–xtb 接口，用于高效预优化与过渡态搜索 / Gaussian–xtb interface for efficient pre-optimization and TS search | <https://github.com/978142355/gauxtb> |
| **xtb** | 扩展紧束缚量子化学程序 / Extended tight-binding quantum chemistry program | <https://github.com/grimme-lab/xtb> |

> gauxtb 作者 / Authors：**Jian Zhao**（赵健，辽宁师范大学 / Liaoning Normal University）& **Dong Yang**（杨东）。

## 功能 / Features

GUI 内整合了 6 个模块 / The GUI integrates 6 modules:

| 模块 Module | 功能 Description |
| --- | --- |
| 1. GJF 文件修改 | 修改 `.gjf` 计算指令行（`%mem` / `%nproc` / `%chk` / `#` 路由行），保留标题、电荷/自旋多重度与坐标不变；支持单文件与批量文件夹遍历。<br>Edit the route section of `.gjf` files while keeping title, charge/spin multiplicity and coordinates; supports single-file and batch folder traversal. |
| 2. 高斯任务提交 | 执行 `g16 xxx.gjf xxx.out` 提交计算任务，支持实时输出监控。<br>Submit `g16` jobs with live output monitoring. |
| 3. 输出文件管理 | 将 `.out` / `.chk` / `.log` 等自动归类到指定文件夹。<br>Auto-organize `.out` / `.chk` / `.log` files into folders. |
| 4. ASE 转换（out → gjf） | 用 ASE 将 `xxx_TS.out` 转为 `.gjf`，自动设置 IRC 路由指令，并从原始 `.gjf` 识别电荷/自旋多重度。<br>Convert `.out` to `.gjf` via ASE, auto-set IRC route and detect charge/spin multiplicity. |
| 5. IRC 绘图 | 从 `_TS_IRC.out` 解析 IRC 能量–反应坐标表格，绘制 IRC 曲线。<br>Parse the IRC energy–reaction-coordinate table and plot the IRC curve. |
| 6. 图形界面整合 | 用 ipywidgets 将以上模块整合到一个交互界面。<br>Bind all modules into one interactive ipywidgets interface. |

## 依赖 / Requirements

### 外部程序 / External programs

| 程序 Program | 要求 Requirement |
| --- | --- |
| Gaussian | 09 / 16（`g09` / `g16`，需正确配置环境变量） |
| xtb | ≥ 6.7.1（需在 `PATH` 中，见 <https://github.com/grimme-lab/xtb>） |
| gauxtb | Python 包，见下方安装命令 |

### Python 依赖 / Python dependencies

> 也可直接运行一键安装脚本 `install_env.bat` / `install_env.sh`（见下方快速上手），自动完成全部安装。

```bash
pip install -r requirements.txt
pip install git+https://github.com/978142355/gauxtb.git
```

## 🚀 新电脑快速上手（5 分钟）/ Quick Start

> ⚠️ 以下步骤请在 **Anaconda Prompt**（Windows）或已激活的 conda 环境终端中执行——这样 Voilà、xtb 以及 Gaussian 外部调用的 python 都指向同一个虚拟环境。

1. 安装 [Anaconda / Miniconda](https://www.anaconda.com/download)；
2. 创建并激活虚拟环境：

```bash
conda create -n gauxtb_env python=3.10 -y
conda activate gauxtb_env
```

3. 运行一键安装脚本（自动安装 xtb、gauxtb 及全部 Python 依赖并自检）：

- Windows：`install_env.bat`
- Linux / macOS / WSL：`bash install_env.sh`

4. 配置高斯路径：若 `g16` 已加入系统 PATH 可跳过；否则用 Jupyter 打开 `gauxtb_gui.ipynb`，编辑 **Cell 0** 顶部的 `GAUSSIAN_PATH = ""`，填入高斯可执行文件完整路径（如 `D:/G16W/g16.exe`）。
5. 启动界面：

- Windows：双击 `voila_run.bat`（脚本已内置激活 `gauxtb_env` 环境，可直接双击；或在 Anaconda Prompt 中运行）
- Linux / macOS：`./voila_run.sh`

> 提示：Voilà 模式下代码单元格被隐藏、无法编辑。若 g16 不在 PATH，请先在 Jupyter 中改好 Cell 0 再启动 Voilà；或启动后在界面「⚙️ 环境信息」折叠区填写**会话内覆盖路径**（仅当次有效，不保存）。

## 安装（手动，备选）/ Manual Installation (Alternative)

```bash
git clone git@github.com:XSCLZ2333/gauxtb_jupyternotebook_GUI.git
cd gauxtb_jupyternotebook_GUI
pip install -r requirements.txt
conda install -c conda-forge xtb -y
pip install git+https://github.com/978142355/gauxtb.git
```

## 使用 / Usage

### 方式一 / Method 1：Jupyter Notebook

```bash
jupyter notebook gauxtb_gui.ipynb
```

在浏览器中按顺序运行各模块的单元格即可 / Run the cells of each module in order in the browser.

> 首次使用：若 g16 不在系统 PATH，请先在 **Cell 0** 顶部填写 `GAUSSIAN_PATH`（见快速上手）。

### 方式二 / Method 2：Voilà 独立网页应用 / standalone web app

```bash
voila gauxtb_gui.ipynb --strip_sources=True
```

或直接运行一键启动脚本 / or run the one-click launcher：

- Windows：双击 `voila_run.bat` / double-click `voila_run.bat`
- Linux / macOS：`./voila_run.sh`

## 目录结构 / Repository Structure

```
gauxtb_jupyternotebook_GUI/
├── gauxtb_gui.ipynb                 # 主 GUI notebook（Cell 0 顶部配置高斯路径）/ main GUI notebook
├── runxtb.py                        # Gaussian external 入口 / Gaussian external entry
├── 修改gjf开头脚本.py                 # 批量修改 GJF 文件头 / batch GJF header modifier
├── convert_out_to_gjf_ASE_step1.py  # ASE: out→gjf（单文件）/ ASE out→gjf (single file)
├── convert_out_to_gjf_ASE_step2.py  # ASE: out→gjf（IRC/过渡态）/ ASE out→gjf (IRC/TS)
├── install_env.bat                  # Windows 一键安装 xtb/gauxtb/依赖 / one-click env install
├── install_env.sh                   # Linux/macOS 一键安装 / one-click env install
├── requirements.txt
├── voila_run.bat                    # Windows 一键启动 / one-click launch
├── voila_run.sh                     # Linux 一键启动 / one-click launch
├── tests/                           # 环境检测单元测试 / env-detection unit tests
├── tools/
│   ├── extract_irc_to_csv.py        # 提取 IRC 数据到 CSV / extract IRC data to CSV
│   ├── plot_irc_debug.py            # IRC 调试绘图 / IRC debug plotting
│   └── plot_irc_from_csv.py         # 从 CSV 绘制 IRC 曲线 / plot IRC from CSV
└── test/
    └── DA/outputs/                  # Diels-Alder 测试算例 / Diels-Alder example
```

## 许可证 / License

本项目采用 **GPL-3.0** 许可证（与上游 gauxtb 一致）。详见 [LICENSE](LICENSE)。

This project is licensed under **GPL-3.0** (same as upstream gauxtb). See [LICENSE](LICENSE).

## 致谢 / Acknowledgments

感谢 **gauxtb**（赵健、杨东）与 **xtb** 项目作者的开源工作。

Thanks to the authors of **gauxtb** (Jian Zhao & Dong Yang) and **xtb** for their open-source work.
