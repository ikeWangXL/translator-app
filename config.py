"""
配置管理模块

使用 JSON 文件存储配置，包括：
- 翻译引擎选择（deepseek / ollama）
- DeepSeek API Key
- Ollama 服务地址和模型名
- OCR 视觉模型名
- 语言偏好（源语言、目标语言）
- 快捷键配置
"""

import json
import os
from pathlib import Path

# 配置文件路径（放在用户目录下，避免被打包影响）
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "TranslatorApp"
CONFIG_FILE = CONFIG_DIR / "config.json"

# 默认配置
DEFAULT_CONFIG = {
    # 翻译引擎: "deepseek" 或 "ollama"
    #   deepseek = OpenAI 兼容端点（通吃 DeepSeek / OpenAI / 通义 / 智谱 / Kimi / Groq …）
    "translation_engine": "deepseek",
    # 云端 API 配置（OpenAI 兼容协议，base_url + key + model 三要素）
    "deepseek_api_key": "",
    "deepseek_model": "deepseek-chat",
    "deepseek_base_url": "https://api.deepseek.com/v1",
    # Ollama 翻译配置
    "ollama_translate_model": "llama3.2",
    "ollama_base_url": "http://localhost:11434",
    # 思考模式：启用后模型会先输出推理链再翻译（某些模型更准但明显更慢），默认关闭
    "enable_thinking": False,
    # OCR 配置（视觉模型）
    "ollama_ocr_model": "huihui_ai/qwen3-vl-abliterated:8b",
    # 语言偏好
    "source_lang": "auto",
    "target_lang": "zh-CN",
    # 快捷键
    "hotkey_screenshot": "ctrl+alt+2",
    "hotkey_clipboard": "ctrl+alt+3",
    # 划词翻译快捷键（选中任意文本后按下，自动抓取并翻译）
    "hotkey_selection": "ctrl+alt+1",
    # 智能目标语言：源文已是目标语言时自动改用备用语言
    "smart_target": True,
    "fallback_target_lang": "en",
    # 历史记录上限
    "history_max_records": 50,
    # 窗口行为
    "minimize_to_tray": True,
    # 悬浮窗行为
    "always_on_top": True,
    # 主题: "dark"（乌木）或 "light"（宣纸）
    "theme": "dark",
    # 毛玻璃效果（Windows Acrylic；接口不可用时自动降级为不透明圆角）
    "acrylic_effect": True,
    # 剪贴板自动翻译
    "clipboard_auto": False,
    # 划词翻译开关（全局抓取选中文本）
    "selection_translate": True,
}

# 语言选项（供前端使用）
LANGUAGES = {
    "auto": "自动检测",
    "zh-CN": "中文（简体）",
    "zh-TW": "中文（繁体）",
    "en": "英语",
    "ja": "日语",
    "ko": "韩语",
    "fr": "法语",
    "de": "德语",
    "es": "西班牙语",
    "pt": "葡萄牙语",
    "ru": "俄语",
    "ar": "阿拉伯语",
    "th": "泰语",
    "vi": "越南语",
    "it": "意大利语",
}


class Config:
    """配置管理器（单例模式）"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._data = dict(DEFAULT_CONFIG)
        self._load()

    def _load(self):
        """从文件加载配置，合并到默认配置上"""
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                # 合并：保留所有默认键，用保存的值覆盖
                self._data = {**DEFAULT_CONFIG, **saved}
        except Exception as e:
            print(f"[Config] 加载配置失败，使用默认配置: {e}")

    def save(self):
        """保存当前配置到文件"""
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[Config] 保存配置失败: {e}")

    def get(self, key: str, default=None):
        """获取配置项"""
        return self._data.get(key, default)

    def set(self, key: str, value):
        """设置配置项并自动保存"""
        self._data[key] = value
        self.save()

    def set_multi(self, **kwargs):
        """批量设置配置项并保存"""
        self._data.update(kwargs)
        self.save()

    def get_all(self) -> dict:
        """获取全部配置（深拷贝）"""
        return dict(self._data)

    def reset_to_defaults(self):
        """重置为默认配置"""
        self._data = dict(DEFAULT_CONFIG)
        self.save()
