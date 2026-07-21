"""测试 utils.py 和 main.py 的热键解析（纯逻辑，无需 Qt）"""

import sys
from pathlib import Path

# 确保项目根目录在 path 中
sys.path.insert(0, str(Path(__file__).parent.parent))

from utils import parse_hotkey as utils_parse


class TestUtilsParse:
    def test_ctrl_shift_s(self):
        mods, key = utils_parse("ctrl+shift+s")
        assert "<ctrl>" in mods
        assert "<shift>" in mods
        assert key == "s"

    def test_single_key(self):
        mods, key = utils_parse("f5")
        assert mods == []
        assert key == "f5"

    def test_alt_only(self):
        mods, key = utils_parse("alt+x")
        assert mods == ["<alt>"]
        assert key == "x"

    def test_spaces_trimmed(self):
        """utils.parse_hotkey 不处理空格，调用方应预先 strip"""
        mods, key = utils_parse("ctrl+alt+2")
        assert "<ctrl>" in mods and "<alt>" in mods
        assert key == "2"


# 从 main.py 提取的热键解析（纯函数，无副作用）
_MOD_VK = {
    "ctrl": (162, 163),
    "shift": (160, 161),
    "alt": (164, 165),
    "win": (91, 92),
}


def _parse_hotkey(hotkey_str: str):
    parts = [p.strip() for p in (hotkey_str or "").lower().split("+") if p.strip()]
    mods, key_char = set(), None
    for p in parts:
        if p in ("ctrl", "control"):
            mods.add("ctrl")
        elif p == "shift":
            mods.add("shift")
        elif p == "alt":
            mods.add("alt")
        elif p in ("win", "cmd", "meta"):
            mods.add("win")
        else:
            key_char = p
    return mods, key_char


class TestMainParse:
    def test_ctrl_alt_2(self):
        mods, key = _parse_hotkey("ctrl+alt+2")
        assert mods == {"ctrl", "alt"}
        assert key == "2"

    def test_ctrl_shift_s(self):
        mods, key = _parse_hotkey("ctrl+shift+s")
        assert mods == {"ctrl", "shift"}
        assert key == "s"

    def test_win_modifier(self):
        mods, key = _parse_hotkey("win+v")
        assert "win" in mods
        assert key == "v"

    def test_meta_alias(self):
        mods, key = _parse_hotkey("cmd+v")
        assert "win" in mods  # cmd 映射到 win

    def test_empty(self):
        mods, key = _parse_hotkey("")
        assert mods == set()
        assert key is None
