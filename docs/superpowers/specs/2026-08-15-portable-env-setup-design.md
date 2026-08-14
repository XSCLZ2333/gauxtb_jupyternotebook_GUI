# 可移植化改造 + 一键环境安装设计

日期：2026-08-15
状态：已获用户批准（方案 A：Cell 0 即配置中心，不落盘；一键脚本装 xtb/gauxtb）

## Context（背景与目标）

当前 GUI 换电脑/换路径后不能直接用，原因：

1. `g16` / `xtb` 只通过系统 PATH 查找（`shutil.which`），未装进 PATH 就找不到；
2. xtb、gauxtb、ASE 等依赖需要用户手动安装，没有一键脚本；
3. gauxtb 模式的 route 为 `external='python runxtb.py'`，Gaussian 用**它自己环境的 python**，若 GUI 未从激活的 conda 环境启动则断链；
4. `_fix_3dmol_v2.py` 等开发残留脚本含硬编码个人路径。

目标：新电脑上「装 Anaconda → 读 README 建环境 → 跑一键脚本 → （如 g16 不在 PATH 则改 Cell 0 一处）→ 启动即用」。用户主要平台为 Windows（演示用），Linux/WSL 也要支持。

**已否决的方案**：`~/.gauxtb_gui_config.json` 配置文件、独立 `gui_config.py` 模块、环境变量覆盖。配置直接写在 notebook 第一个 cell，不落盘。

## 1. Cell 0 改造：环境检测 = 路径配置中心

第一个代码 cell 顶部加用户配置区：

```python
# ==================== 用户配置区（换电脑时改这里）====================
# 高斯可执行文件完整路径；留空 "" 则自动从 PATH 检测
GAUSSIAN_PATH = ""   # 例如 "D:/G16W/g16.exe" 或 "/opt/g16/g16"
# ==================================================================
```

检测逻辑（改造现有 `run_environment_check`）：

- `GAUSSIAN_PATH` 填了 → 校验文件存在，存在则用之，不存在打印 ❌ 明确提示；
- 留空 → 依次 `which('g16' / 'g16.exe' / 'g09')` → 找不到为 `None`；
- 解析结果存为 notebook 命名空间变量（cell 间共享，后续 cell 直接读）：

| 变量 | 来源 |
|---|---|
| `G16_PATH` | 用户配置 → PATH 检测 → `None` |
| `XTB_PATH` | `which('xtb')`（conda 环境激活后自然在 PATH） |
| `PYTHON_PATH` | `sys.executable`（装 gauxtb 的那个 conda python，自动检测） |
| `FORMCHK_PATH` | 优先 g16 同目录 `formchk(.exe)`，其次 `which` |

检测报告保持现有 ✅/❌ 风格；缺失项给出可操作提示（"请运行 install_env 脚本" / "请编辑 Cell 0 的 GAUSSIAN_PATH"）。新增警告：若 `which('python')` 与 `sys.executable` 不一致，提示 Gaussian 外部调用可能用错 python（需从激活环境启动）。

`run_environment_check()` 返回结果 dict，供 cell 12 复用。

## 2. GUI 新增「⚙️ 环境信息」区块（cell 12，Accordion）

- 只读展示：`G16_PATH` / `XTB_PATH` / `PYTHON_PATH` 及 gauxtb、ASE、ipywidgets 导入状态；
- 「重新检测」按钮：调用 cell 0 的检测函数，刷新展示并写入日志；
- 会话内覆盖输入框（高斯路径）：填了则以该值覆盖 `G16_PATH`（仅本次会话、不落盘），Voilà 模式下无需改 cell 也能临时指路径；留空则用 cell 0 的值；填了非法路径 → 警告并回退。

## 3. 调用点改造

- **Cell 4（提交计算）**：`shutil.which('g16'/'g16.exe')` 改为读 `G16_PATH`；为 `None` 时拒绝提交，日志明确指引（改 Cell 0 或会话内覆盖框）。
- **Cell 12（formchk 转换）**：改用 `FORMCHK_PATH`；找不到时跳过 .fchk 转换并警告（与现状行为一致，只是路径来源变了）。
- **Route 中的 python**：保持 `external='python runxtb.py'` 不变——前提是从激活的 conda 环境启动（README 强调）。不再做 wrapper 方案（YAGNI，现状在激活环境下已工作正常）。
- 不引入新 Python 依赖。

## 4. 一键安装脚本 `install_env.bat` / `install_env.sh`

**前提**（README 写清楚）：用户已装 Anaconda，并已创建、激活虚拟环境：

```bash
conda create -n gauxtb_env python=3.10 -y
conda activate gauxtb_env
```

脚本步骤（两个平台一致）：

1. `conda install -c conda-forge xtb -y`
2. `pip install ase ipywidgets voila matplotlib numpy`
3. `pip install git+https://github.com/978142355/gauxtb.git`
4. 自检并打印结果：`xtb --version`、`python -c "import gauxtb, ase, ipywidgets, voila"`
5. 提示下一步：如 g16 不在 PATH 则编辑 Cell 0 → 双击 `voila_run.bat` 启动

脚本**不**探测 conda 位置（环境已激活，直接调用 `conda`/`pip`），保持简单。失败时输出明确错误（如 pip 网络失败、git 未安装）。

## 5. README 改造

- 新增「🚀 新电脑 5 分钟上手」章节（中文为主）：① 装 Anaconda → ② 创建并激活虚拟环境 → ③ 运行 `install_env` → ④ 编辑 Cell 0 高斯路径（若 g16 不在 PATH）→ ⑤ 双击 `voila_run.bat`。
- 强调：必须从 **Anaconda Prompt / 激活的环境**启动 Voilà（保证 voila、xtb、python 在 PATH，Gaussian 外部调用 python 才能找到 gauxtb）。
- Voilà 模式说明：`--strip_sources` 下无法改 cell，改路径请在 Jupyter 里编辑 Cell 0，或用 GUI 会话内覆盖框。
- 更新目录结构（新增 `install_env.bat/.sh`，删除 `_fix_3dmol_v2.py`、`convert_out_to_gjf_ASE_step1.py`）。

## 6. 清理开发残留

- 删除 `_fix_3dmol_v2.py`：一次性开发脚本，硬编码 `d:/TEMP/ReBigCreative/gauxtb_gui.ipynb`。
- 删除 `convert_out_to_gjf_ASE_step1.py`：硬编码 `DA_TS.out`/`output.gjf` 的示例脚本，功能已被 GUI 与 step2 取代。
- `修改gjf开头脚本.py` 保留不动：独立批量工具，与本需求无关；其硬编码 %mem/%nproc 属业务默认值，不在本次范围。

## 7. 错误处理

| 场景 | 行为 |
|---|---|
| `GAUSSIAN_PATH` 填了但不存在 | Cell 0 报 ❌ + 明确路径提示；提交被拒 |
| `G16_PATH` 为 `None` | 提交按钮拒绝，日志指引改 Cell 0 / 会话覆盖框 |
| xtb / gauxtb 未安装 | 环境报告 ❌ + "请运行 install_env 脚本" |
| 会话覆盖框填非法路径 | 警告并回退到检测值 |
| formchk 找不到 | 跳过 .fchk 转换，日志警告 |
| `which('python')` ≠ `sys.executable` | 环境报告警告（Gaussian 外部调用可能用错 python） |

## 8. 验证

- **本机（WSL，无 g16/xtb）**：
  - 从 notebook 提取各 cell 源码做 `py_compile` 语法检查；
  - 独立运行 cell 0 检测逻辑：验证空配置 → PATH 检测 → None 分支不崩，报告格式正确；
  - 单元级覆盖：假路径 / 真路径（临时文件） / 空值三分支；
  - `bash -n install_env.sh` 语法检查；`.bat` 本机无法执行，靠走查 + 用户真机验证。
- **Windows 真机（用户执行）**：按 README 流程走通：建环境 → `install_env.bat` → 编辑 Cell 0 → Voilà 启动 → `test/DA` 算例跑通 TS→ASE→IRC 全链路。

## 范围外（本次不做）

- route 默认值 / %mem / %nproc / IRC maxpoint 可配置化（GUI 已有界面按文件改）；
- wrapper 脚本方案解决 python 路径（激活环境启动即可，README 已强调）；
- `修改gjf开头脚本.py` 参数化。
