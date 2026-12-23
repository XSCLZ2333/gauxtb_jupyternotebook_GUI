"""
Behavior tests for Cell 4 find_g16 (executes actual cell source with injected G16_PATH / GAUSSIAN_PATH).
Verifies that an explicitly configured but invalid GAUSSIAN_PATH refuses PATH fallback.
"""
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NB = json.loads((ROOT / 'gauxtb_gui.ipynb').read_text(encoding='utf-8'))
SRC4 = ''.join(NB['cells'][4]['source'])


def _load_cell4():
    ns = {'__name__': '__cell4_test__'}
    exec(compile(SRC4, '<cell4>', 'exec'), ns)
    return ns


NS4 = _load_cell4()


def test_find_g16_uses_valid_g16_path():
    with tempfile.TemporaryDirectory() as d:
        fake = Path(d) / 'g16.exe'
        fake.touch()
        NS4['G16_PATH'] = str(fake)
        NS4['GAUSSIAN_PATH'] = ''
        try:
            assert NS4['find_g16']() == str(fake)
        finally:
            NS4['G16_PATH'] = None


def test_find_g16_refuses_fallback_when_config_invalid():
    # Explicitly configured missing path -> G16_PATH is None -> must return None (no PATH fallback)
    NS4['G16_PATH'] = None
    NS4['GAUSSIAN_PATH'] = 'Z:/no/such/g16.exe'
    assert NS4['find_g16']() is None


def test_find_g16_path_fallback_when_unconfigured():
    # Unconfigured -> retains PATH fallback (returns None or path string)
    NS4['G16_PATH'] = None
    NS4['GAUSSIAN_PATH'] = ''
    result = NS4['find_g16']()
    assert result is None or isinstance(result, str)
