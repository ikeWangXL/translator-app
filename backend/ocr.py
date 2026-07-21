"""
OCR 文字识别模块

主引擎：Windows 内置 OCR（Windows.Media.Ocr，Win10+ 系统自带，零配置）
可选引擎：Ollama 视觉模型（huihui_ai/qwen3-vl-abliterated:8b，需拉取模型）

通过 ocr_engine 配置切换（"windows" / "ollama"）。Ollama 不可用时自动降级到 Windows OCR。
"""

import asyncio
import base64
from pathlib import Path
from typing import Union

import requests

from config import Config
from utils import logger


class OCREngine:
    """OCR 引擎：Ollama 视觉模型为主，Windows 本地 OCR 兜底"""

    def __init__(self):
        self.config = Config()

    def _image_to_base64(self, image_path: Union[str, Path]) -> str:
        """将图片文件转为 base64 编码（Ollama API 需要）"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    # ── Ollama OCR（主引擎）──────────────────────────────────────

    def _ollama_ocr(self, image_path: Union[str, Path]) -> str:
        """通过 Ollama 视觉模型识别图片文字"""
        base_url = self.config.get("ollama_base_url") or "http://localhost:11434"
        model = self.config.get("ollama_ocr_model")
        image_b64 = self._image_to_base64(image_path)

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "请仔细阅读这张图片中的所有文字内容，"
                        "将其完整、准确地提取出来。"
                        "保持原文的换行和段落格式。"
                        "如果图片中没有文字，请回复'未检测到文字'。"
                    ),
                    "images": [image_b64],
                }
            ],
            "stream": False,
            "options": {"temperature": 0.1},
        }

        try:
            logger.info(f"[OCR] 开始识别图片: {image_path}")
            resp = requests.post(
                f"{base_url}/api/chat",
                json=payload,
                timeout=120,
            )
            resp.raise_for_status()
            result = resp.json()
            text = result["message"]["content"].strip()
            logger.info(f"[OCR] Ollama 识别完成: {len(text)} 字符")
            return text
        except requests.exceptions.HTTPError as e:
            body = ""
            try:
                body = e.response.text[:500]
            except Exception:
                pass
            logger.error(f"[OCR] HTTP {e.response.status_code}: {body}")
            raise RuntimeError(
                f"Ollama 返回错误 (HTTP {e.response.status_code})，请检查模型是否已拉取"
            )
        except requests.exceptions.ConnectionError:
            logger.error(f"[OCR] 无法连接到 {base_url}")
            raise ConnectionError(f"无法连接到 Ollama 服务 ({base_url})，请确认 Ollama 已启动")
        except requests.exceptions.Timeout:
            logger.error("[OCR] 请求超时")
            raise TimeoutError("OCR 请求超时，图片可能过大或模型正在加载")
        except requests.exceptions.RequestException as e:
            logger.error(f"[OCR] 请求失败: {e}")
            raise RuntimeError(f"OCR 识别失败: {e}")

    # ── Windows 本地 OCR（兜底引擎）─────────────────────────────

    def _windows_ocr(self, image_path: Union[str, Path]) -> str:
        """Windows 内置 OCR（Windows.Media.Ocr），无需外部模型

        Win10/11 系统自带 OCR 引擎，支持 25+ 语言，零额外安装。
        """
        try:
            import winrt.windows.media.ocr  # noqa: F401
        except ImportError:
            raise RuntimeError(
                "Windows 本地 OCR 需要安装 winrt 包，请运行:\n"
                "pip install winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging "
                "winrt-Windows.Storage.Streams"
            )

        logger.info(f"[OCR] 使用 Windows 本地 OCR 识别: {image_path}")
        return asyncio.run(self._windows_ocr_async(image_path))

    @staticmethod
    async def _windows_ocr_async(image_path: Union[str, Path]) -> str:
        """WinRT 异步管线：加载图片 → 解码 → OCR 识别 → 返回文字"""
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

        data = Path(image_path).read_bytes()

        # 将图片字节写入内存流
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(data)
        await writer.store_async()
        writer.detach_stream()
        stream.seek(0)

        # 解码图片为 SoftwareBitmap
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()

        # 获取 OCR 引擎（用户语言 → 系统第一可用语言）
        engine = OcrEngine.try_create_from_user_profile_languages()
        if not engine:
            langs = list(OcrEngine.available_recognizer_languages)
            if langs:
                engine = OcrEngine.try_create_from_language(langs[0])
        if not engine:
            raise RuntimeError("Windows OCR 引擎不可用，系统未安装任何 OCR 语言包")

        result = await engine.recognize_async(bitmap)
        text = result.text.strip() if result.text else ""
        logger.info(f"[OCR] Windows 本地 OCR 完成: {len(text)} 字符")
        return text

    # ── 统一识别入口 ────────────────────────────────────────────

    def recognize(self, image_path: Union[str, Path]) -> str:
        """识别图片文字：Windows OCR 为主（零配置），Ollama 视觉模型可选"""
        engine = self.config.get("ocr_engine", "windows")
        first_error = None

        if engine == "ollama":
            # Ollama 优先，Windows 兜底
            try:
                return self._ollama_ocr(image_path)
            except (ConnectionError, RuntimeError, TimeoutError) as e:
                first_error = e
                logger.info(
                    f"[OCR] Ollama 不可用 ({type(e).__name__}: {e})，降级到 Windows 本地 OCR..."
                )
        else:
            # Windows OCR 优先（默认），Ollama 兜底
            try:
                return self._windows_ocr(image_path)
            except Exception as e:
                first_error = e
                logger.info(
                    f"[OCR] Windows OCR 失败 ({type(e).__name__}: {e})，尝试 Ollama..."
                )

        # 兜底引擎
        try:
            if engine == "ollama":
                return self._windows_ocr(image_path)
            else:
                return self._ollama_ocr(image_path)
        except Exception as second_e:
            logger.error(f"[OCR] 兜底引擎也失败: {second_e}")
            raise RuntimeError(
                f"OCR 识别失败，所有引擎均不可用\n"
                f"  首选 ({engine}): {first_error}\n"
                f"  兜底: {second_e}"
            )

    def model_name(self) -> str:
        """返回当前使用的视觉模型名称"""
        return self.config.get("ollama_ocr_model")
