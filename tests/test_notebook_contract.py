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


def test_cell4_find_g16_refuses_fallback_when_config_invalid():
    # 显式配置 GAUSSIAN_PATH 但校验失败时，find_g16 不得静默回退 PATH
    src = CELLS[4]
    assert "globals().get('GAUSSIAN_PATH'" in src
    assert 'if user_cfg:' in src


def test_cell12_on_done_uses_submit_snapshot():
    # on_done 后台回调读提交时快照，而非实时控件值（防止计算期间切换模式/输入框竞态）
    src = CELLS[12]
    assert 'current_mode = mode_toggle.value' in src
    assert 'original_gjf = gjf_path' in src
    assert 'if current_mode == MODE_GAUXTB and success:' in src


def test_cell12_refresh_syncs_path_globals():
    # 「重新检测」须把新检测结果写回共享路径变量，否则仅刷新展示而提交仍用旧值
    src = CELLS[12]
    assert "globals()[f'{_key.upper()}_PATH']" in src


def test_cell12_background_threads_use_tlog():
    # 后台回调须用线程安全的 _tlog（append_stdout），防止 ipywidgets 输出丢失
    src = CELLS[12]
    assert 'def _tlog(msg, level="info")' in src
    assert src.count('_tlog(') >= 8
