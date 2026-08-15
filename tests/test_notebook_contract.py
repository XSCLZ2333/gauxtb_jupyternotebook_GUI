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


def test_cell4_find_g16_uses_cell0_variable():
    src = CELLS[4]
    assert "globals().get('G16_PATH')" in src
    assert "('g16', 'g16.exe', 'g09')" in src


def test_cell4_async_accepts_g16_path():
    src = CELLS[4]
    assert 'def submit_gaussian_async(gjf_path, output_dir="", on_done=None, g16_path=None):' in src
    assert 'result = submit_gaussian(gjf_path, output_dir, g16_path=g16_path)' in src


def test_cell12_effective_path_and_formchk():
    src = CELLS[12]
    assert 'def get_effective_g16_path' in src
    assert "globals().get('FORMCHK_PATH')" in src
    assert src.count('g16_path=get_effective_g16_path()') == 2


def test_cell12_env_panel_in_layout():
    src = CELLS[12]
    assert 'env_panel = widgets.Accordion' in src
    assert '    env_panel,\n' in src
