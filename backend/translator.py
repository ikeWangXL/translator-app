"""
翻译引擎模块

提供统一的翻译接口，支持两种后端：
- DeepSeek API（deepseek-v4-flash）
- Ollama 本地模型（可自由配置模型名）

策略模式：Translator 基类定义接口，子类分别实现。
"""

import json
import time
from abc import ABC, abstractmethod
from typing import Optional

import requests

from config import Config
from utils import logger

# 语言代码 → 中文名称（两个引擎共用）
LANG_NAMES = {
    "auto": "自动检测",
    "zh-CN": "简体中文",
    "zh-TW": "繁体中文",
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


def _lang_name(code: str) -> str:
    return LANG_NAMES.get(code, code)


class Translator(ABC):
    """翻译引擎抽象基类"""

    @abstractmethod
    def translate(self, text: str, source_lang: str = "auto", target_lang: str = "en") -> str:
        """
        翻译文本
        :param text: 待翻译文本
        :param source_lang: 源语言代码（如 'auto', 'en', 'zh-CN'）
        :param target_lang: 目标语言代码（如 'zh-CN', 'en'）
        :return: 翻译结果
        """
        ...

    @abstractmethod
    def name(self) -> str:
        """返回引擎名称，用于显示"""
        ...

    def translate_stream(self, text: str, source_lang: str = "auto", target_lang: str = "en"):
        """
        流式翻译：逐段 yield 增量文本（delta）
        默认实现：一次性返回完整结果（不支持流式的引擎用此回退）
        """
        yield self.translate(text, source_lang, target_lang)


class DeepSeekTranslator(Translator):
    """DeepSeek API 翻译引擎"""

    def __init__(self):
        self.config = Config()

    def _build_prompt(self, text: str, source_lang: str, target_lang: str) -> str:
        """构造翻译 prompt"""
        source_name = self._lang_name(source_lang)
        target_name = self._lang_name(target_lang)

        if source_lang == "auto":
            return (
                f"请将以下文本翻译成{target_name}。\n"
                f"直接返回翻译结果，不要添加任何解释、注释或额外内容。\n\n"
                f"{text}"
            )
        else:
            return (
                f"请将以下{source_name}文本翻译成{target_name}。\n"
                f"直接返回翻译结果，不要添加任何解释、注释或额外内容。\n\n"
                f"{text}"
            )

    def _lang_name(self, code: str) -> str:
        """语言代码转中文名称"""
        return _lang_name(code)

    def translate(self, text: str, source_lang: str = "auto", target_lang: str = "zh-CN") -> str:
        if not text.strip():
            return ""

        api_key = self.config.get("deepseek_api_key")
        if not api_key:
            raise ValueError("DeepSeek API Key 未配置，请在设置中填写")

        base_url = self.config.get("deepseek_base_url")
        model = self.config.get("deepseek_model")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        prompt = self._build_prompt(text, source_lang, target_lang)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "你是一个专业的翻译助手。请严格按照要求翻译，只返回翻译结果。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,  # 低温让翻译更准确
            "max_tokens": 4096,
        }

        try:
            logger.info(f"[DeepSeek] 翻译请求: {text[:50]}...")
            resp = requests.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30,
            )
            resp.raise_for_status()
            result = resp.json()
            translated = result["choices"][0]["message"]["content"].strip()
            logger.info(f"[DeepSeek] 翻译完成: {translated[:50]}...")
            return translated
        except requests.exceptions.Timeout:
            logger.error("[DeepSeek] 请求超时")
            raise TimeoutError("DeepSeek API 请求超时，请检查网络连接")
        except requests.exceptions.RequestException as e:
            logger.error(f"[DeepSeek] 请求失败: {e}")
            raise RuntimeError(f"DeepSeek API 请求失败: {e}")

    def translate_stream(self, text: str, source_lang: str = "auto", target_lang: str = "zh-CN"):
        """流式翻译：SSE 逐段返回增量文本"""
        if not text.strip():
            return

        api_key = self.config.get("deepseek_api_key")
        if not api_key:
            raise ValueError("DeepSeek API Key 未配置，请在设置中填写")

        base_url = self.config.get("deepseek_base_url")
        model = self.config.get("deepseek_model")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        prompt = self._build_prompt(text, source_lang, target_lang)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "你是一个专业的翻译助手。请严格按照要求翻译，只返回翻译结果。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 4096,
            "stream": True,
        }

        try:
            logger.info(f"[DeepSeek] 流式翻译请求: {text[:50]}...")
            with requests.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
                stream=True,
                timeout=(10, 60),
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        delta = chunk["choices"][0].get("delta", {}).get("content", "")
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
                    if delta:
                        yield delta
            logger.info("[DeepSeek] 流式翻译完成")
        except requests.exceptions.Timeout:
            logger.error("[DeepSeek] 请求超时")
            raise TimeoutError("DeepSeek API 请求超时，请检查网络连接")
        except requests.exceptions.RequestException as e:
            logger.error(f"[DeepSeek] 请求失败: {e}")
            raise RuntimeError(f"DeepSeek API 请求失败: {e}")

    def name(self) -> str:
        return f"DeepSeek ({self.config.get('deepseek_model')})"


class OllamaTranslator(Translator):
    """Ollama 本地翻译引擎"""

    def __init__(self):
        self.config = Config()

    def translate(self, text: str, source_lang: str = "auto", target_lang: str = "zh-CN") -> str:
        if not text.strip():
            return ""

        base_url = self.config.get("ollama_base_url") or "http://localhost:11434"
        model = self.config.get("ollama_translate_model")

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"请将以下文本翻译成{_lang_name(target_lang)}。\n"
                        f"只返回翻译结果，不要添加任何解释或额外内容。\n\n"
                        f"{text}"
                    ),
                }
            ],
            "stream": False,
            "options": {"temperature": 0.3},
        }

        try:
            logger.info(f"[Ollama] 翻译请求 ({model}): {text[:50]}...")
            resp = requests.post(
                f"{base_url}/api/chat",
                json=payload,
                timeout=60,  # Ollama 本地可能较慢
            )
            resp.raise_for_status()
            result = resp.json()
            translated = result["message"]["content"].strip()
            logger.info(f"[Ollama] 翻译完成: {translated[:50]}...")
            return translated
        except requests.exceptions.ConnectionError:
            logger.error(f"[Ollama] 无法连接到 {base_url}")
            raise ConnectionError(f"无法连接到 Ollama 服务 ({base_url})，请确认 Ollama 已启动")
        except requests.exceptions.Timeout:
            logger.error("[Ollama] 请求超时")
            raise TimeoutError("Ollama 请求超时，模型可能正在加载")
        except requests.exceptions.RequestException as e:
            logger.error(f"[Ollama] 请求失败: {e}")
            raise RuntimeError(f"Ollama 翻译失败: {e}")

    def translate_stream(self, text: str, source_lang: str = "auto", target_lang: str = "zh-CN"):
        """流式翻译：NDJSON 逐段返回增量文本"""
        if not text.strip():
            return

        base_url = self.config.get("ollama_base_url") or "http://localhost:11434"
        model = self.config.get("ollama_translate_model")

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"请将以下文本翻译成{_lang_name(target_lang)}。\n"
                        f"只返回翻译结果，不要添加任何解释或额外内容。\n\n"
                        f"{text}"
                    ),
                }
            ],
            "stream": True,
            "options": {"temperature": 0.3},
        }

        try:
            logger.info(f"[Ollama] 流式翻译请求 ({model}): {text[:50]}...")
            with requests.post(
                f"{base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=(10, 120),
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    delta = obj.get("message", {}).get("content", "")
                    if delta:
                        yield delta
                    if obj.get("done"):
                        break
            logger.info("[Ollama] 流式翻译完成")
        except requests.exceptions.ConnectionError:
            logger.error(f"[Ollama] 无法连接到 {base_url}")
            raise ConnectionError(f"无法连接到 Ollama 服务 ({base_url})，请确认 Ollama 已启动")
        except requests.exceptions.Timeout:
            logger.error("[Ollama] 请求超时")
            raise TimeoutError("Ollama 请求超时，模型可能正在加载")
        except requests.exceptions.RequestException as e:
            logger.error(f"[Ollama] 请求失败: {e}")
            raise RuntimeError(f"Ollama 翻译失败: {e}")

    def name(self) -> str:
        return f"Ollama ({self.config.get('ollama_translate_model')})"


def create_translator(engine: Optional[str] = None) -> Translator:
    """
    工厂方法：根据配置创建翻译引擎实例
    :param engine: "deepseek" 或 "ollama"，None 则从配置读取
    """
    if engine is None:
        engine = Config().get("translation_engine", "deepseek")

    if engine == "deepseek":
        return DeepSeekTranslator()
    elif engine == "ollama":
        return OllamaTranslator()
    else:
        raise ValueError(f"未知的翻译引擎: {engine}")
