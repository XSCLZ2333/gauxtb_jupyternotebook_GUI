"""
Notebook call-chain contract tests: verify Cell 4 and Cell 12 consume Cell 0 path variables
and enforce thread safety and submission-time snapshots.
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
    # Explicitly configured invalid GAUSSIAN_PATH must not silently fall back to PATH
    src = CELLS[4]
    assert "globals().get('GAUSSIAN_PATH'" in src
    assert 'if user_cfg:' in src


def test_cell12_on_done_uses_submit_snapshot():
    # Background on_done callback must read submit-time snapshots rather than live widget values
    src = CELLS[12]
    assert 'current_mode = mode_toggle.value' in src
    assert 'original_gjf = gjf_path' in src
    assert 'if current_mode == MODE_GAUXTB and success:' in src


def test_cell12_refresh_syncs_path_globals():
    # Re-detect button must sync updated path results back into global path variables
    src = CELLS[12]
    assert "globals()[f'{_key.upper()}_PATH']" in src


def test_cell12_background_threads_use_tlog():
    # Background callbacks must use thread-safe _tlog (append_stdout)
    src = CELLS[12]
    assert 'def _tlog(msg, level="info")' in src
    assert src.count('_tlog(') >= 8
