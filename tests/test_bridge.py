"""测试 backend/bridge.py 的纯逻辑函数（无需 Qt）"""

import pytest

from backend.bridge import _cjk_ratio


class TestCjkRatio:
    def test_empty(self):
        assert _cjk_ratio("") == 0.0

    def test_pure_cjk(self):
        assert _cjk_ratio("你好世界") == 1.0

    def test_pure_english(self):
        assert _cjk_ratio("Hello World") == 0.0

    def test_mixed(self):
        r = _cjk_ratio("Hello 你好 World")
        # 2个CJK / 14个字符 ≈ 0.143
        assert 0.1 < r < 0.4

    def test_cjk_range_edges(self):
        """一 (U+4E00) 和 鿿 (U+9FFF) 是 CJK 统一汉字区间的两端"""
        assert _cjk_ratio("一") == 1.0
        assert _cjk_ratio("鿿") == 1.0
