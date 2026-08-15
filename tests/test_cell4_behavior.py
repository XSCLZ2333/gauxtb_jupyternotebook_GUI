"""
Cell 4 find_g16 行为测试（真实执行源码，向命名空间注入 G16_PATH / GAUSSIAN_PATH）。
补充契约测试的结构断言：验证「显式配置但校验失败 → 拒绝提交，不回退 PATH」的实际行为。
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
    # 显式配置了不存在的路径 → G16_PATH 为 None → 必须返回 None（不得回退 PATH）
    NS4['G16_PATH'] = None
    NS4['GAUSSIAN_PATH'] = 'Z:/no/such/g16.exe'
    assert NS4['find_g16']() is None


def test_find_g16_path_fallback_when_unconfigured():
    # 未显式配置时保留 PATH 检测兜底（本机可能没有 g16，结果为 None 或路径均可）
    NS4['G16_PATH'] = None
    NS4['GAUSSIAN_PATH'] = ''
    result = NS4['find_g16']()
    assert result is None or isinstance(result, str)
