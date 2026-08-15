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


def test_check_python_package_returns_false_on_import_oserror(monkeypatch):
    # DLL 加载失败等非 ImportError 的导入期异常也应判为「不可用」，而非让 Cell 0 崩溃
    import importlib

    def boom(name):
        raise OSError('DLL load failed')

    monkeypatch.setattr(importlib, 'import_module', boom)
    assert NS['check_python_package']('badpkg') is False
