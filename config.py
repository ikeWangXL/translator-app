"""
配置管理模块

使用 JSON 文件存储配置，包括：
- 翻译引擎选择（deepseek / ollama）
- OpenAI 兼容 API Key（Windows DPAPI 加密存储）
- Ollama 服务地址和模型名
- OCR 视觉模型名
- 语言偏好（源语言、目标语言）
- 快捷键配置
"""

import base64
import ctypes
import ctypes.wintypes
import json
import os
from pathlib import Path

# ============================================================
# Windows DPAPI 加解密（零外部依赖）
# CryptProtectData / CryptUnprotectData — 数据绑定当前用户账户
# ============================================================

_CRYPTPROTECT_UI_FORBIDDEN = 0x1

# 声明 API 签名
_ct = ctypes.windll.crypt32
_ct.CryptProtectData.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                  ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.wintypes.DWORD,
                                  ctypes.c_void_p]
_ct.CryptUnprotectData.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.wintypes.DWORD,
                                    ctypes.c_void_p]
_k32 = ctypes.windll.kernel32
_k32.LocalFree.argtypes = [ctypes.c_void_p]


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _protect_data(plaintext: str) -> str:
    """用当前用户凭证加密字符串，返回 'dpapi:<base64>'"""
    data_in = plaintext.encode("utf-8")
    buf = ctypes.create_string_buffer(data_in, len(data_in))
    blob_in = _DATA_BLOB(len(data_in), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    ok = _ct.CryptProtectData(
        ctypes.byref(blob_in), "TranslatorApp",
        None, None, None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError("CryptProtectData failed")
    raw = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    _k32.LocalFree(blob_out.pbData)
    return "dpapi:" + base64.b64encode(raw).decode("ascii")


def _unprotect_data(encoded: str) -> str:
    """解密 'dpapi:<base64>' 字符串，返回明文"""
    if not encoded.startswith("dpapi:"):
        return encoded
    raw = base64.b64decode(encoded[5:])
    buf = ctypes.create_string_buffer(raw, len(raw))
    blob_in = _DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = _DATA_BLOB()
    ok = _ct.CryptUnprotectData(
        ctypes.byref(blob_in), None,
        None, None, None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise OSError("CryptUnprotectData failed")
    plain = ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
    _k32.LocalFree(blob_out.pbData)
    return plain


# 需要加密存储的配置键
_SECRET_KEYS = {"deepseek_api_key"}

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
    # OCR 引擎: "windows"（默认，系统自带零配置）/ "ollama"（视觉模型，质量更高）
    "ocr_engine": "windows",
    # Ollama OCR 配置（仅 ocr_engine=ollama 时使用）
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
        """从文件加载配置，合并到默认配置上；自动解密敏感字段"""
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            if CONFIG_FILE.exists():
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                # 解密敏感字段（兼容旧明文格式）
                for k in _SECRET_KEYS:
                    if k in saved and saved[k]:
                        try:
                            saved[k] = _unprotect_data(saved[k])
                        except Exception:
                            pass  # 解密失败保留原值（可能是明文）
                self._data = {**DEFAULT_CONFIG, **saved}
        except Exception as e:
            print(f"[Config] 加载配置失败，使用默认配置: {e}")

    def save(self):
        """保存当前配置到文件；自动加密敏感字段"""
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            out = dict(self._data)
            for k in _SECRET_KEYS:
                if k in out and out[k]:
                    out[k] = _protect_data(out[k])
            tmp = CONFIG_FILE.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)
            tmp.replace(CONFIG_FILE)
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
