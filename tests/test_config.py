"""测试 config.py（不碰真实 config.json）"""

import json
import tempfile
from pathlib import Path

import pytest

# 在导入 config 前劫持路径
import config as cfg_module


class TestDefaults:
    def test_all_keys_present(self):
        from config import DEFAULT_CONFIG
        required = [
            "translation_engine", "deepseek_api_key", "deepseek_model",
            "deepseek_base_url", "ollama_translate_model", "ollama_base_url",
            "enable_thinking", "ollama_ocr_model", "source_lang", "target_lang",
            "hotkey_screenshot", "hotkey_clipboard", "hotkey_selection",
            "smart_target", "fallback_target_lang", "history_max_records",
            "theme", "acrylic_effect", "clipboard_auto", "selection_translate",
        ]
        for k in required:
            assert k in DEFAULT_CONFIG, f"Missing default key: {k}"

    def test_enable_thinking_default_false(self):
        from config import DEFAULT_CONFIG
        assert DEFAULT_CONFIG["enable_thinking"] is False

    def test_history_max_default_50(self):
        from config import DEFAULT_CONFIG
        assert DEFAULT_CONFIG["history_max_records"] == 50

    def test_no_openai_keys(self):
        """确认 openai_* 配置键已移除（合并到 deepseek_*）"""
        from config import DEFAULT_CONFIG
        assert "openai_api_key" not in DEFAULT_CONFIG
        assert "openai_model" not in DEFAULT_CONFIG


class TestConfigLoadSave:
    def test_roundtrip_with_encryption(self, tmp_path):
        """模拟完整读写流程（使用临时目录绕过真实 config.json）"""
        # 劫持配置路径
        old_dir = cfg_module.CONFIG_DIR
        old_file = cfg_module.CONFIG_FILE
        try:
            d = tmp_path / "TranslatorApp"
            cfg_module.CONFIG_DIR = d
            cfg_module.CONFIG_FILE = d / "config.json"

            # 重置单例
            cfg_module.Config._instance = None
            c = cfg_module.Config()
            c._data["deepseek_api_key"] = "sk-test-123"
            c.save()

            # 确认文件中的值被加密
            with open(cfg_module.CONFIG_FILE) as f:
                raw = json.load(f)
            assert raw["deepseek_api_key"].startswith("dpapi:")

            # 重新加载解密
            cfg_module.Config._instance = None
            c2 = cfg_module.Config()
            assert c2.get("deepseek_api_key") == "sk-test-123"
        finally:
            cfg_module.CONFIG_DIR = old_dir
            cfg_module.CONFIG_FILE = old_file
            cfg_module.Config._instance = None  # 恢复原始单例
