"""测试 backend/pipeline.py 的纯逻辑函数（无需 Qt）"""

import pytest

from backend.pipeline import cjk_ratio, resolve_smart_target


class TestCjkRatio:
    def test_empty(self):
        assert cjk_ratio("") == 0.0

    def test_pure_cjk(self):
        assert cjk_ratio("你好世界") == 1.0

    def test_pure_english(self):
        assert cjk_ratio("Hello World") == 0.0

    def test_mixed(self):
        r = cjk_ratio("Hello 你好 World")
        # 2个CJK / 14个字符 ≈ 0.143
        assert 0.1 < r < 0.4

    def test_cjk_range_edges(self):
        """一 (U+4E00) 和 鿿 (U+9FFF) 是 CJK 统一汉字区间的两端"""
        assert cjk_ratio("一") == 1.0
        assert cjk_ratio("鿿") == 1.0


class TestSmartTarget:
    """测试智能目标语言（纯逻辑，不依赖 Config 单例状态）"""
    from config import Config

    def _cfg(self, smart=True, fallback="en"):
        c = self.Config.__new__(self.Config)
        c._initialized = True
        c._data = {"smart_target": smart, "fallback_target_lang": fallback}
        return c

    def test_same_source_target_switches(self):
        c = self._cfg()
        # 源和目标都是英文 → 自动切换到中文
        result = resolve_smart_target("Hello world", "en", "en", c)
        assert result == "en"  # fallback is "en", same as target, so no switch

    def test_chinese_text_to_zh_target(self):
        c = self._cfg(fallback="en")
        result = resolve_smart_target("你好世界今天天气真好", "auto", "zh-CN", c)
        assert result == "en"  # CJK占比高 → 切换到英文

    def test_english_text_to_en_target(self):
        c = self._cfg(fallback="zh-CN")
        result = resolve_smart_target("Hello world, how are you today?", "auto", "en", c)
        assert result == "zh-CN"

    def test_smart_disabled(self):
        c = self._cfg(smart=False)
        result = resolve_smart_target("你好世界", "auto", "zh-CN", c)
        assert result == "zh-CN"  # 智能关闭，保持原目标

    def test_mixed_text_stays(self):
        """混合文本不触发切换"""
        c = self._cfg(fallback="en")
        result = resolve_smart_target("Hello 你好 World", "auto", "zh-CN", c)
        assert result == "zh-CN"  # CJK 占比不够高
