# 可移植化改造 + 一键环境安装 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 gauxtb GUI 换电脑/换路径后「建环境 → 跑一键脚本 → 填一处高斯路径 → 直接用」，并新增一键环境安装脚本与 README 教程。

**Architecture:** notebook Cell 0 改造为路径配置中心（顶部 `GAUSSIAN_PATH` 用户常量 + 自动检测，结果写入共享命名空间变量 `G16_PATH/XTB_PATH/PYTHON_PATH/FORMCHK_PATH`）；Cell 4/12 从这些变量取路径；新增 `install_env.bat/.sh` 一键安装脚本；清理硬编码开发残留。依据已批准 spec：`docs/superpowers/specs/2026-08-15-portable-env-setup-design.md`。

**Tech Stack:** Jupyter notebook (JSON 直改 + NotebookEdit)、Python 3.12（本机）、pytest 7.4.4、bash、Windows batch。

## Global Constraints

- 不引入新 Python 依赖；route 中 `external='python runxtb.py'` 保持不变
- 路径配置只写在 notebook Cell 0（`GAUSSIAN_PATH`），**不落盘**、不新增配置文件、不新增独立 Python 模块
- Windows 优先、Linux/WSL 兼容；用户可见文案中文为主，沿用现有 ✅/❌/⚠️ 风格
- 工作区存在大量与本任务无关的未提交改动：**git add 只加本任务列出的文件**，禁止 `git add -A`
- 本机无 git 身份：提交一律用 `git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit ...`
- 改 notebook cell 用 NotebookEdit（先 Read）或补丁脚本；补丁脚本的每个 old 片段必须恰好出现 1 次（脚本内 assert）
- 测试命令统一：`python3 -m pytest tests/ -v`（在仓库根目录执行）

---

### Task 1: Cell 0 重构为路径配置中心 + 单元测试（TDD）

**Files:**
- Modify: `gauxtb_gui.ipynb`（cell 0 整体替换）
- Create: `tests/test_env_detect.py`
- Create: `tests/test_notebook_contract.py`（本任务只含 cell 0 契约测试）

**Interfaces:**
- Consumes: 现有 cell 0 源码（环境检测函数）
- Produces（供 Task 3/4 使用）:
  - `GAUSSIAN_PATH: str` — cell 0 顶部用户常量，高斯路径或 `""`
  - `resolve_gaussian_path(user_path: str) -> str | None`
  - `resolve_formchk_path(g16_path: str | None) -> str | None`
  - `collect_environment_info() -> dict` — 键：`paths` {g16, xtb, python, formchk}、`checks` {python, g16, xtb, formchk, ipywidgets, IPython, gauxtb_pkg, ase}（全 bool）、`critical_ok` bool（formchk 不参与）、`python_mismatch` str|None
  - `run_environment_check() -> dict` — 打印报告并返回同结构 dict
  - 全局变量：`G16_PATH, XTB_PATH, PYTHON_PATH, FORMCHK_PATH`（cell 0 末尾赋值）

- [ ] **Step 1: 写失败测试**

Create `tests/test_env_detect.py`（提取 cell 0 源码执行并测试检测逻辑）:

```python
"""
Cell 0 环境检测逻辑单元测试。
从 gauxtb_gui.ipynb 提取 cell 0 源码执行（跳过末尾执行块），
验证 resolve_gaussian_path / resolve_formchk_path / collect_environment_info。
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB_PATH = ROOT / 'gauxtb_gui.ipynb'

EXEC_MARKER = '# 执行检测，结果写入全局变量供后续 Cell 使用'


def load_cell0_namespace():
    """提取 cell 0 源码（去掉末尾执行块），exec 到独立命名空间并返回"""
    nb = json.loads(NB_PATH.read_text(encoding='utf-8'))
    src = ''.join(nb['cells'][0]['source'])
    marker_idx = src.find(EXEC_MARKER)
    assert marker_idx >= 0, 'cell 0 中未找到执行块标记'
    src = src[:marker_idx]
    ns = {'__name__': '__env_detect_test__'}
    exec(compile(src, '<cell0>', 'exec'), ns)
    return ns


NS = load_cell0_namespace()


def test_resolve_gaussian_path_configured_missing_returns_none():
    assert NS['resolve_gaussian_path']('Z:/no/such/g16.exe') is None


def test_resolve_gaussian_path_configured_existing_returns_path():
    with tempfile.TemporaryDirectory() as d:
        fake = Path(d) / 'g16.exe'
        fake.touch()
        assert NS['resolve_gaussian_path'](str(fake)) == str(fake)


def test_resolve_gaussian_path_empty_never_raises():
    # 空配置 → PATH 检测（本机可能找不到 g16，结果为 None 或字符串均可）
    result = NS['resolve_gaussian_path']('')
    assert result is None or isinstance(result, str)


def test_resolve_formchk_path_prefers_g16_dir():
    with tempfile.TemporaryDirectory() as d:
        g16_dir = Path(d) / 'g16dir'
        g16_dir.mkdir()
        g16 = g16_dir / 'g16.exe'
        g16.touch()
        formchk = g16_dir / 'formchk.exe'
        formchk.touch()
        assert NS['resolve_formchk_path'](str(g16)) == str(formchk)


def test_resolve_formchk_path_none_g16_returns_none_or_which():
    result = NS['resolve_formchk_path'](None)
    assert result is None or isinstance(result, str)


def test_collect_environment_info_shape():
    info = NS['collect_environment_info']()
    assert set(info['paths'].keys()) == {'g16', 'xtb', 'python', 'formchk'}
    assert info['paths']['python'] == sys.executable
    for k in ('python', 'g16', 'xtb', 'formchk', 'ipywidgets', 'IPython', 'gauxtb_pkg', 'ase'):
        assert k in info['checks']
        assert isinstance(info['checks'][k], bool)
    assert isinstance(info['critical_ok'], bool)
    assert info['python_mismatch'] is None or isinstance(info['python_mismatch'], str)
```

Create `tests/test_notebook_contract.py`（本任务版本，只含 cell 0 契约）:

```python
"""
Notebook 调用链契约测试：验证 cell 4 / cell 12 使用 Cell 0 的路径变量。
（结构化断言，防止后续改动悄悄退回 PATH-only 查找）
Task 3 / Task 4 会向本文件追加断言。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB = json.loads((ROOT / 'gauxtb_gui.ipynb').read_text(encoding='utf-8'))
CELLS = {i: ''.join(c['source']) for i, c in enumerate(NB['cells']) if c['cell_type'] == 'code'}


def test_cell0_defines_config_and_resolvers():
    src = CELLS[0]
    assert 'GAUSSIAN_PATH' in src
    assert 'def resolve_gaussian_path' in src
    assert 'def resolve_formchk_path' in src
    assert 'def collect_environment_info' in src
    assert 'G16_PATH = env_results' in src
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 -m pytest tests/ -v`
Expected: FAIL/ERROR — `test_env_detect.py` 因 cell 0 无执行块标记报 AssertionError；`test_notebook_contract.py` 因 cell 0 无 `def resolve_gaussian_path` 断言失败。

- [ ] **Step 3: 用 NotebookEdit 整体替换 cell 0**

先 `Read` `gauxtb_gui.ipynb`，然后 `NotebookEdit`（`edit_mode="replace"`，cell id 为 cell 0 的 id），`new_source` 为以下完整内容：

```python
# ============================================================
# 🔍 环境检测模块（配置中心）
# 检查 Python、g16、xtb 及所需 Python 包是否可用
# ============================================================

import sys
import os
import subprocess
import importlib
import importlib.util
import shutil
from pathlib import Path

# ==================== 用户配置区（换电脑时改这里）====================
# 高斯可执行文件完整路径；留空 "" 则自动从系统 PATH 检测
GAUSSIAN_PATH = ""   # 例如 "D:/G16W/g16.exe" 或 "/opt/g16/g16"
# ==================================================================

def check_python():
    """检查 Python 版本"""
    version = sys.version_info
    print(f"✅ Python {version.major}.{version.minor}.{version.micro}  ({sys.executable})")
    if version < (3, 8):
        print("   ⚠️ 警告：建议使用 Python 3.8 或更高版本")
    return True

def check_python_package(package_name, import_name=None):
    """检查 Python 包是否可导入"""
    if import_name is None:
        import_name = package_name
    try:
        mod = importlib.import_module(import_name)
        version = getattr(mod, '__version__', '已安装')
        print(f"✅ {package_name} — {version}")
        return True
    except ImportError:
        print(f"❌ {package_name} — 未安装")
        return False

def resolve_gaussian_path(user_path: str):
    """
    解析高斯可执行文件路径。
    顺序：用户配置（校验存在）→ PATH 检测 g16/g16.exe/g09 → None
    """
    if user_path:
        p = Path(user_path)
        if p.exists():
            return str(p)
        return None  # 配置了但路径不存在
    for name in ('g16', 'g16.exe', 'g09'):
        found = shutil.which(name)
        if found:
            return found
    return None

def resolve_formchk_path(g16_path):
    """优先取 g16 同目录的 formchk(.exe)，其次 PATH 检测"""
    if g16_path:
        g16_dir = Path(g16_path).parent
        for name in ('formchk', 'formchk.exe'):
            cand = g16_dir / name
            if cand.is_file():
                return str(cand)
    for name in ('formchk', 'formchk.exe'):
        found = shutil.which(name)
        if found:
            return found
    return None

def collect_environment_info():
    """
    收集环境信息（不打印），返回 dict：
      paths:  {g16, xtb, python, formchk}  各程序解析出的路径（找不到为 None）
      checks: {python, g16, xtb, formchk, ipywidgets, IPython, gauxtb_pkg, ase}  布尔检测结果
      critical_ok: bool  关键项是否全部就绪（formchk 不参与关键判定）
      python_mismatch: str|None  PATH 中 python 与当前解释器不一致时的说明文字
    """
    info = {
        'paths': {
            'g16': resolve_gaussian_path(GAUSSIAN_PATH),
            'xtb': shutil.which('xtb'),
            'python': sys.executable,
            'formchk': None,  # 依赖 g16，下面回填
        },
        'checks': {},
        'python_mismatch': None,
    }
    info['paths']['formchk'] = resolve_formchk_path(info['paths']['g16'])

    info['checks']['python'] = sys.version_info >= (3, 8)
    info['checks']['g16'] = info['paths']['g16'] is not None
    info['checks']['xtb'] = info['paths']['xtb'] is not None
    info['checks']['formchk'] = info['paths']['formchk'] is not None
    info['checks']['ipywidgets'] = importlib.util.find_spec('ipywidgets') is not None
    info['checks']['IPython'] = importlib.util.find_spec('IPython') is not None
    info['checks']['gauxtb_pkg'] = importlib.util.find_spec('gauxtb') is not None
    info['checks']['ase'] = importlib.util.find_spec('ase') is not None

    which_py = shutil.which('python') or shutil.which('python3')
    if which_py:
        try:
            if Path(which_py).resolve() != Path(sys.executable).resolve():
                info['python_mismatch'] = (
                    f"PATH 中的 python ({which_py}) 与当前 Jupyter 的 python ({sys.executable}) 不一致，"
                    "Gaussian 外部调用 'python runxtb.py' 时可能找不到 gauxtb。"
                )
        except OSError:
            pass

    _critical_keys = [k for k in info['checks'] if k != 'formchk']
    info['critical_ok'] = all(info['checks'][k] for k in _critical_keys)
    return info

def run_environment_check():
    """运行完整环境检测：打印报告，返回 collect_environment_info() 的 dict"""
    print("=" * 60)
    print("🔍 gauxtb GUI 环境检测")
    print("=" * 60)

    info = collect_environment_info()
    paths = info['paths']
    checks = info['checks']

    print("\n📌 基础环境：")
    check_python()

    print("\n📌 量子化学软件：")
    if paths['g16']:
        print(f"✅ g16 — {paths['g16']}")
    elif GAUSSIAN_PATH:
        print(f"❌ g16 — 配置的路径不存在: {GAUSSIAN_PATH}")
        print("   请检查 Cell 0 顶部 GAUSSIAN_PATH 是否填写正确")
    else:
        print("❌ g16 — 未在系统 PATH 中找到")
        print("   请编辑 Cell 0 顶部 GAUSSIAN_PATH 填写高斯路径，或将其加入系统 PATH")

    if paths['xtb']:
        print(f"✅ xtb — {paths['xtb']}")
        try:
            r = subprocess.run(
                [paths['xtb'], '--version'],
                capture_output=True, text=True, timeout=10
            )
            first = (r.stdout + r.stderr).strip().split(chr(10))[0][:120]
            if first:
                print(f"   {first}")
        except Exception:
            pass
    else:
        print("❌ xtb — 未在 PATH 中找到")
        print("   请创建并激活 conda 虚拟环境后运行 install_env 脚本")

    if paths['formchk']:
        print(f"✅ formchk — {paths['formchk']}")
    else:
        print("⚠️ formchk — 未找到（.chk → .fchk 转换不可用）")

    print("\n📌 Python 依赖包：")
    checks['ipywidgets'] = check_python_package('ipywidgets')
    checks['IPython'] = check_python_package('IPython')
    checks['gauxtb_pkg'] = check_python_package('gauxtb', 'gauxtb')
    checks['ase'] = check_python_package('ase')

    if info['python_mismatch']:
        print(f"\n⚠️ {info['python_mismatch']}")
        print("   请从激活的 conda 环境（Anaconda Prompt）启动本界面。")

    _critical_keys = [k for k in checks if k != 'formchk']
    info['critical_ok'] = all(checks[k] for k in _critical_keys)

    print("\n" + "=" * 60)
    if info['critical_ok']:
        print("🎉 所有检测项通过！环境就绪。")
    else:
        missing = [k for k, v in checks.items() if not v]
        print(f"⚠️ 以下项目未通过检测：{', '.join(missing)}")
        print("   请按上述提示处理后重新运行本 Cell。")
    print("=" * 60)
    return info

# 执行检测，结果写入全局变量供后续 Cell 使用
env_results = run_environment_check()
G16_PATH = env_results['paths']['g16']
XTB_PATH = env_results['paths']['xtb']
PYTHON_PATH = env_results['paths']['python']
FORMCHK_PATH = env_results['paths']['formchk']
```

- [ ] **Step 4: 运行测试，确认通过**

Run: `python3 -m pytest tests/ -v`
Expected: 全部 PASS（本机无 g16/xtb，走 None 分支但不崩）。

- [ ] **Step 5: Commit**

```bash
git add gauxtb_gui.ipynb tests/test_env_detect.py tests/test_notebook_contract.py
git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit -m "feat: cell 0 重构为路径配置中心（GAUSSIAN_PATH + 自动检测 + 单元测试）"
```

---

### Task 2: 一键安装脚本 install_env.bat / install_env.sh

**Files:**
- Create: `install_env.bat`
- Create: `install_env.sh`

**Interfaces:**
- Consumes: 无（前提：用户已创建并激活 conda 虚拟环境，见 README 快速上手）
- Produces: 用户可执行的一键安装脚本；Task 5 的 README 引用它们

- [ ] **Step 1: 创建 install_env.sh**

```bash
#!/usr/bin/env bash
# ============================================================
# gauxtb GUI 一键环境安装脚本（Linux / macOS / WSL）
# 前提：已安装 Anaconda/Miniconda，且已创建并激活虚拟环境：
#   conda create -n gauxtb_env python=3.10 -y
#   conda activate gauxtb_env
# 然后运行：bash install_env.sh
# ============================================================
set -e

echo "============================================"
echo "🧪 gauxtb GUI 环境安装"
echo "============================================"

echo ""
echo "[1/4] 安装 xtb（conda-forge）..."
conda install -c conda-forge xtb -y

echo ""
echo "[2/4] 安装 Python 依赖（ase / ipywidgets / voila / matplotlib / numpy）..."
pip install ase ipywidgets voila matplotlib numpy

echo ""
echo "[3/4] 安装 gauxtb（从 GitHub）..."
pip install git+https://github.com/978142355/gauxtb.git

echo ""
echo "[4/4] 自检..."
xtb --version
python -c "import gauxtb, ase, ipywidgets, voila; print('✅ gauxtb / ase / ipywidgets / voila 导入正常')"

echo ""
echo "============================================"
echo "🎉 安装完成！"
echo "下一步："
echo "  1. 如 g16 不在系统 PATH 中，请编辑 gauxtb_gui.ipynb Cell 0 顶部的 GAUSSIAN_PATH"
echo "  2. 启动界面：Windows 双击 voila_run.bat；Linux/macOS 运行 ./voila_run.sh"
echo "============================================"
```

- [ ] **Step 2: 创建 install_env.bat**

```bat
@echo off
chcp 65001 >nul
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
echo [2/4] 安装 Python 依赖（ase / ipywidgets / voila / matplotlib / numpy）...
pip install ase ipywidgets voila matplotlib numpy
if errorlevel 1 goto :fail

echo.
echo [3/4] 安装 gauxtb（从 GitHub）...
pip install git+https://github.com/978142355/gauxtb.git
if errorlevel 1 goto :fail

echo.
echo [4/4] 自检...
xtb --version
if errorlevel 1 goto :fail
python -c "import gauxtb, ase, ipywidgets, voila; print('gauxtb / ase / ipywidgets / voila 导入正常')"
if errorlevel 1 goto :fail

echo.
echo ============================================
echo  安装完成！
echo  下一步：
echo   1. 如 g16 不在系统 PATH 中，请编辑 gauxtb_gui.ipynb Cell 0 顶部的 GAUSSIAN_PATH
echo   2. 在 Anaconda Prompt 中双击/运行 voila_run.bat 启动界面
echo ============================================
goto :eof

:fail
echo.
echo 安装失败！请检查上方错误信息（常见原因：网络问题 / 未激活虚拟环境 / 未安装 git）。
pause
exit /b 1
```

- [ ] **Step 3: 语法检查 + 权限**

```bash
bash -n install_env.sh && echo "install_env.sh 语法 OK"
chmod +x install_env.sh
```

Expected: `install_env.sh 语法 OK`。`.bat` 本机无法执行，靠人工走查（重点：`chcp 65001` 在最前、`goto :eof` 在成功路径末尾、失败分支 `exit /b 1`）。

- [ ] **Step 4: Commit**

```bash
git add install_env.bat install_env.sh
git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit -m "feat: 新增一键环境安装脚本 install_env.bat/.sh"
```

---

### Task 3: Cell 4 提交模块改用 G16_PATH

**Files:**
- Modify: `gauxtb_gui.ipynb`（cell 4，4 处精确替换）
- Modify: `tests/test_notebook_contract.py`（追加 2 个测试）

**Interfaces:**
- Consumes: Task 1 的全局变量 `G16_PATH`；cell 4 现有 `submit_gaussian` 的 `g16_path` 参数
- Produces: `submit_gaussian_async(gjf_path, output_dir="", on_done=None, g16_path=None)` 新签名（Task 4 传入 g16_path）

- [ ] **Step 1: 追加失败测试**

在 `tests/test_notebook_contract.py` 末尾追加：

```python
def test_cell4_find_g16_uses_cell0_variable():
    src = CELLS[4]
    assert "globals().get('G16_PATH')" in src
    assert "('g16', 'g16.exe', 'g09')" in src


def test_cell4_async_accepts_g16_path():
    src = CELLS[4]
    assert 'def submit_gaussian_async(gjf_path, output_dir="", on_done=None, g16_path=None):' in src
    assert 'result = submit_gaussian(gjf_path, output_dir, g16_path=g16_path)' in src
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 -m pytest tests/test_notebook_contract.py -v`
Expected: 2 个新测试 FAIL。

- [ ] **Step 3: 用补丁脚本改 cell 4**

```bash
python3 - <<'PYEOF'
import json

NB = 'gauxtb_gui.ipynb'
nb = json.load(open(NB, encoding='utf-8'))
src = ''.join(nb['cells'][4]['source'])

pairs = [
    # P4.1 补齐 shutil 导入（cell 4 独立运行时不再依赖 cell 0 的命名空间）
    ("import subprocess\nimport threading\n",
     "import shutil\nimport subprocess\nimport threading\n"),

    # P4.2 find_g16 优先读 Cell 0 检测结果
    ('''def find_g16():
    """查找 g16 可执行文件路径"""
    g16_path = shutil.which('g16')
    if not g16_path:
        g16_path = shutil.which('g16.exe')
    return g16_path
''',
     '''def find_g16():
    """查找 g16：优先 Cell 0 检测出的 G16_PATH，其次 PATH 检测"""
    g16_path = globals().get('G16_PATH')
    if g16_path and Path(g16_path).exists():
        return g16_path
    for name in ('g16', 'g16.exe', 'g09'):
        found = shutil.which(name)
        if found:
            return found
    return None
'''),

    # P4.3 错误提示改为指引 Cell 0
    ('return False, "❌ 找不到 g16！请确认已将 Gaussian 添加到系统 PATH。", ""',
     'return False, "❌ 找不到 g16！请编辑 Cell 0 顶部 GAUSSIAN_PATH 填写高斯路径，或将其加入系统 PATH。", ""'),

    # P4.4 submit_gaussian_async 增加 g16_path 透传参数
    ('''def submit_gaussian_async(gjf_path, output_dir="", on_done=None):
    """
    异步提交 Gaussian 任务（不阻塞 Notebook）
    
    参数:
        gjf_path   : .gjf 文件路径
        output_dir : 输出目录
        on_done    : 完成回调 on_done(success, message, out_path)
    """
    def _run():
        result = submit_gaussian(gjf_path, output_dir)
        if on_done:
            on_done(*result)
''',
     '''def submit_gaussian_async(gjf_path, output_dir="", on_done=None, g16_path=None):
    """
    异步提交 Gaussian 任务（不阻塞 Notebook）
    
    参数:
        gjf_path   : .gjf 文件路径
        output_dir : 输出目录
        on_done    : 完成回调 on_done(success, message, out_path)
        g16_path   : g16 可执行文件路径（None 则自动查找，见 find_g16）
    """
    def _run():
        result = submit_gaussian(gjf_path, output_dir, g16_path=g16_path)
        if on_done:
            on_done(*result)
'''),
]

for old, new in pairs:
    n = src.count(old)
    assert n == 1, f'old 片段出现 {n} 次（要求恰好 1 次）: {old[:60]!r}'
    src = src.replace(old, new)

nb['cells'][4]['source'] = src.splitlines(keepends=True)
json.dump(nb, open(NB, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('✅ cell 4 补丁完成：4 处替换')
PYEOF
```

Expected: `✅ cell 4 补丁完成：4 处替换`

- [ ] **Step 4: 运行测试，确认通过**

Run: `python3 -m pytest tests/ -v`
Expected: 全部 PASS。

- [ ] **Step 5: Commit**

```bash
git add gauxtb_gui.ipynb tests/test_notebook_contract.py
git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit -m "feat: cell 4 提交模块改用 Cell 0 的 G16_PATH 并支持 g16_path 透传"
```

---

### Task 4: Cell 12 环境信息区块 + formchk 路径 + 提交传参

**Files:**
- Modify: `gauxtb_gui.ipynb`（cell 12，5 处精确替换）
- Modify: `tests/test_notebook_contract.py`（追加 2 个测试）

**Interfaces:**
- Consumes: Task 1 的 `run_environment_check()`、`G16_PATH`、`FORMCHK_PATH`；Task 3 的 `submit_gaussian_async(..., g16_path=None)`
- Produces: cell 12 内 `get_effective_g16_path() -> str | None`、`env_panel`（Accordion，加入主 UI）

- [ ] **Step 1: 追加失败测试**

在 `tests/test_notebook_contract.py` 末尾追加：

```python
def test_cell12_effective_path_and_formchk():
    src = CELLS[12]
    assert 'def get_effective_g16_path' in src
    assert "globals().get('FORMCHK_PATH')" in src
    assert src.count('g16_path=get_effective_g16_path()') == 2


def test_cell12_env_panel_in_layout():
    src = CELLS[12]
    assert 'env_panel = widgets.Accordion' in src
    assert '    env_panel,\n' in src
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 -m pytest tests/test_notebook_contract.py -v`
Expected: 2 个新测试 FAIL。

- [ ] **Step 3: 用补丁脚本改 cell 12**

```bash
python3 - <<'PYEOF'
import json

NB = 'gauxtb_gui.ipynb'
nb = json.load(open(NB, encoding='utf-8'))
src = ''.join(nb['cells'][12]['source'])

ENV_BLOCK = '''
# ==================== 环境信息（g16 / xtb / python 检测）====================
def get_effective_g16_path():
    """会话内覆盖优先；否则用 Cell 0 检测出的 G16_PATH"""
    override = env_g16_override.value.strip()
    if override:
        if Path(override).exists():
            return override
        log(f"⚠️ 环境设置里的 g16 路径不存在: {override}，回退到检测值", "warn")
    return globals().get('G16_PATH')

env_g16_override = widgets.Text(
    value="", placeholder="例如 D:/G16W/g16.exe",
    layout={'width': '60%'},
    description="g16 路径（会话内覆盖，留空用 Cell 0 检测值）:"
)
env_refresh_btn = widgets.Button(description="🔄 重新检测", button_style='info')
env_status_output = widgets.Output(
    layout={'border': '1px solid #ddd', 'height': '160px', 'overflow_y': 'auto'}
)

def refresh_env_status():
    """重新运行环境检测并刷新展示"""
    env_status_output.clear_output()
    with env_status_output:
        info = run_environment_check()
        paths = info['paths']
        print(f"g16     : {paths['g16'] or '❌ 未找到（编辑 Cell 0 或上方输入框）'}")
        print(f"xtb     : {paths['xtb'] or '❌ 未找到（请运行 install_env 脚本）'}")
        print(f"python  : {paths['python']}")
        print(f"formchk : {paths['formchk'] or '⚠️ 未找到（.chk → .fchk 转换不可用）'}")
        if info['python_mismatch']:
            print(f"⚠️ {info['python_mismatch']}")
    log("🔄 环境信息已刷新", "info")

env_refresh_btn.on_click(lambda b: refresh_env_status())

env_panel = widgets.Accordion(
    children=[widgets.VBox([
        widgets.HBox([env_g16_override, env_refresh_btn]),
        env_status_output,
    ])],
    selected_index=None
)
env_panel.set_title(0, "⚙️ 环境信息（g16 / xtb / python 检测）")
'''

pairs = [
    # P12.1 在「事件处理」之前插入环境信息区块
    ("# ==================== 事件处理 ====================\n",
     ENV_BLOCK + "\n# ==================== 事件处理 ====================\n"),

    # P12.2 提交前检查 g16 是否可用
    ('''    gjf_path = gjf_input.value.strip()
    if not Path(gjf_path).exists():
        log(f"❌ File not found: {gjf_path}", "error")
        return
''',
     '''    gjf_path = gjf_input.value.strip()
    if not Path(gjf_path).exists():
        log(f"❌ File not found: {gjf_path}", "error")
        return
    
    if not get_effective_g16_path():
        log("❌ 找不到 g16！请编辑 Cell 0 顶部 GAUSSIAN_PATH，或在「环境信息」折叠区填写会话内覆盖路径。", "error")
        return
'''),

    # P12.3 formchk 优先用 Cell 0 检测结果
    ("_formchk_exe = _shutil_fc.which('formchk') or _shutil_fc.which('formchk.exe')",
     "_formchk_exe = globals().get('FORMCHK_PATH') or _shutil_fc.which('formchk') or _shutil_fc.which('formchk.exe')"),

    # P12.4 IRC 自动提交传入 g16 路径
    ('submit_gaussian_async(gjf_irc, "", on_done=on_irc_done)  # No output dir, stays in work dir',
     'submit_gaussian_async(gjf_irc, "", on_done=on_irc_done, g16_path=get_effective_g16_path())  # No output dir, stays in work dir'),

    # P12.5 主提交传入 g16 路径
    ('submit_gaussian_async(gjf_path, out_dir, on_done=on_done)',
     'submit_gaussian_async(gjf_path, out_dir, on_done=on_done, g16_path=get_effective_g16_path())'),

    # P12.6 环境信息面板加入主界面布局
    ('''    # 计算模式
    widgets.HBox([mode_label, mode_toggle]),
    gauxtb_panel,
''',
     '''    # 计算模式
    widgets.HBox([mode_label, mode_toggle]),
    gauxtb_panel,
    env_panel,
'''),
]

for old, new in pairs:
    n = src.count(old)
    assert n == 1, f'old 片段出现 {n} 次（要求恰好 1 次）: {old[:60]!r}'
    src = src.replace(old, new)

nb['cells'][12]['source'] = src.splitlines(keepends=True)
json.dump(nb, open(NB, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('✅ cell 12 补丁完成：6 处替换')
PYEOF
```

Expected: `✅ cell 12 补丁完成：6 处替换`

- [ ] **Step 4: 运行测试 + 全 cell 语法检查**

```bash
python3 -m pytest tests/ -v
```

Expected: 全部 PASS。

```bash
python3 - <<'PYEOF'
import json, py_compile, tempfile
from pathlib import Path
nb = json.loads(Path('gauxtb_gui.ipynb').read_text(encoding='utf-8'))
for i, c in enumerate(nb['cells']):
    if c['cell_type'] != 'code':
        continue
    p = Path(tempfile.gettempdir()) / f'cell_{i}.py'
    p.write_text(''.join(c['source']), encoding='utf-8')
    py_compile.compile(str(p), doraise=True)
    print(f'cell {i}: 语法 OK')
PYEOF
```

Expected: 每个 code cell 输出 `语法 OK`（共 7 个 code cell）。

- [ ] **Step 5: Commit**

```bash
git add gauxtb_gui.ipynb tests/test_notebook_contract.py
git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit -m "feat: cell 12 新增环境信息区块（会话内覆盖 + 重新检测）并接入 g16/formchk 路径"
```

---

### Task 5: README 快速上手教程 + 清理开发残留

**Files:**
- Delete: `_fix_3dmol_v2.py`（硬编码 `d:/TEMP/ReBigCreative/...` 的一次性开发脚本）
- Delete: `convert_out_to_gjf_ASE_step1.py`（硬编码 `DA_TS.out` 示例，已被 GUI 与 step2 取代）
- Modify: `README.md`（4 处精确替换）

**Interfaces:**
- Consumes: Task 2 的脚本名 `install_env.bat/.sh`；Task 1 的 `GAUSSIAN_PATH`
- Produces: 面向用户的完整新机安装教程

- [ ] **Step 1: 删除残留脚本**

```bash
git rm -f _fix_3dmol_v2.py convert_out_to_gjf_ASE_step1.py
```

注意：两文件有未提交修改，`git rm` 必须加 `-f`。删除前确认无代码引用（已验证：仅 README 目录结构提到它们）。

- [ ] **Step 2: 用补丁脚本改 README**

```bash
python3 - <<'PYEOF'
# -*- coding: utf-8 -*-
import io

RD = 'README.md'
text = io.open(RD, encoding='utf-8').read()

pairs = [
    # R1 安装章节 → 快速上手 + 手动备选
    ('''## 安装 / Installation

```bash
git clone git@github.com:XSCLZ2333/gauxtb_jupyternotebook_GUI.git
cd gauxtb_jupyternotebook_GUI
pip install -r requirements.txt
pip install git+https://github.com/978142355/gauxtb.git
```
''',
     '''## 🚀 新电脑快速上手（5 分钟）/ Quick Start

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

- Windows：双击 `voila_run.bat`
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
'''),

    # R2 依赖章节提示一键脚本
    ('''### Python 依赖 / Python dependencies

```bash
pip install -r requirements.txt
pip install git+https://github.com/978142355/gauxtb.git
```
''',
     '''### Python 依赖 / Python dependencies

> 也可直接运行一键安装脚本 `install_env.bat` / `install_env.sh`（见下方快速上手），自动完成全部安装。

```bash
pip install -r requirements.txt
pip install git+https://github.com/978142355/gauxtb.git
```
'''),

    # R3 使用章节提示 Cell 0
    ('在浏览器中按顺序运行各模块的单元格即可 / Run the cells of each module in order in the browser.',
     '在浏览器中按顺序运行各模块的单元格即可 / Run the cells of each module in order in the browser.\n\n> 首次使用：若 g16 不在系统 PATH，请先在 **Cell 0** 顶部填写 `GAUSSIAN_PATH`（见快速上手）。'),

    # R4 目录结构更新
    ('''gauxtb_jupyternotebook_GUI/
├── gauxtb_gui.ipynb                 # 主 GUI notebook / main GUI notebook
├── runxtb.py                        # Gaussian external 入口 / Gaussian external entry
├── 修改gjf开头脚本.py                 # 批量修改 GJF 文件头 / batch GJF header modifier
├── convert_out_to_gjf_ASE_step1.py  # ASE: out→gjf（单文件）/ ASE out→gjf (single file)
├── convert_out_to_gjf_ASE_step2.py  # ASE: out→gjf（IRC/过渡态）/ ASE out→gjf (IRC/TS)
├── _fix_3dmol_v2.py                 # 3Dmol 渲染修复（开发用）/ 3Dmol render fix (dev)
├── requirements.txt
├── voila_run.bat                    # Windows 一键启动 / one-click launch
├── voila_run.sh                     # Linux 一键启动 / one-click launch
├── tools/
''',
     '''gauxtb_jupyternotebook_GUI/
├── gauxtb_gui.ipynb                 # 主 GUI notebook（Cell 0 顶部配置高斯路径）/ main GUI notebook
├── runxtb.py                        # Gaussian external 入口 / Gaussian external entry
├── 修改gjf开头脚本.py                 # 批量修改 GJF 文件头 / batch GJF header modifier
├── convert_out_to_gjf_ASE_step2.py  # ASE: out→gjf（IRC/过渡态）/ ASE out→gjf (IRC/TS)
├── install_env.bat                  # Windows 一键安装 xtb/gauxtb/依赖 / one-click env install
├── install_env.sh                   # Linux/macOS 一键安装 / one-click env install
├── requirements.txt
├── voila_run.bat                    # Windows 一键启动 / one-click launch
├── voila_run.sh                     # Linux 一键启动 / one-click launch
├── tests/                           # 环境检测单元测试 / env-detection unit tests
├── tools/
'''),
]

for old, new in pairs:
    n = text.count(old)
    assert n == 1, f'old 片段出现 {n} 次（要求恰好 1 次）: {old[:60]!r}'
    text = text.replace(old, new)

io.open(RD, 'w', encoding='utf-8').write(text)
print('✅ README 补丁完成：4 处替换')
PYEOF
```

Expected: `✅ README 补丁完成：4 处替换`

- [ ] **Step 3: 验证无残留引用**

```bash
grep -rn "fix_3dmol\|ASE_step1" . --exclude-dir=.git --exclude-dir=docs | grep -v Binary || echo "✅ 无代码/README 残留引用（docs/spec 中的历史记录除外）"
```

Expected: `✅ 无代码/README 残留引用...`

- [ ] **Step 4: Commit**

```bash
git add README.md _fix_3dmol_v2.py convert_out_to_gjf_ASE_step1.py
git -c user.name="XSCLZ2333" -c user.email="455036582@qq.com" commit -m "docs: README 新电脑快速上手教程 + 目录结构更新；chore: 删除开发残留脚本"
```

---

## 端到端验证（Windows 真机，用户执行）

按 README 快速上手流程：

1. 创建并激活 conda 环境 → 运行 `install_env.bat` → 自检全绿；
2. Jupyter 打开 notebook：Cell 0 报 g16/xtb/gauxtb 检测结果，缺项提示指向 install_env / GAUSSIAN_PATH；
3. 编辑 `GAUSSIAN_PATH` 为真实 g16 路径 → 重跑 Cell 0 → ✅；
4. 运行全部 cell → GUI 出现「⚙️ 环境信息」折叠区；清空覆盖框时用 Cell 0 值提交，填非法路径时告警回退；
5. 用 `test/DA` 算例跑通 gauxtb 模式 TS→ASE→IRC 全链路（formchk 转换、IRC 绘图、结果归类均正常）。
