"""
Unit tests for Cell 0 environment detection logic.
Extracts Cell 0 source from gauxtb_gui.ipynb (excluding the execution block)
and verifies resolve_gaussian_path, resolve_formchk_path, collect_environment_info,
and check_python_package.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB_PATH = ROOT / 'gauxtb_gui.ipynb'

EXEC_MARKER = '# Run environment check and export global path variables for subsequent cells'


def load_cell0_namespace():
    """Extract Cell 0 source up to EXEC_MARKER and execute it in an isolated namespace"""
    nb = json.loads(NB_PATH.read_text(encoding='utf-8'))
    src = ''.join(nb['cells'][0]['source'])
    marker_idx = src.find(EXEC_MARKER)
    assert marker_idx >= 0, 'Execution block marker not found in Cell 0'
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
    # Empty config -> PATH lookup (returns None or executable path string)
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
    # Non-ImportError import failures (e.g., DLL load errors) should return False without crashing Cell 0
    import importlib

    def boom(name):
        raise OSError('DLL load failed')

    monkeypatch.setattr(importlib, 'import_module', boom)
    assert NS['check_python_package']('badpkg') is False
