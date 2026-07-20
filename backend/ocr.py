"""
OCR 文字识别模块

调用 Ollama 视觉模型（huihui_ai/qwen3-vl-abliterated:8b）
将图片中的文字提取出来，用于截屏翻译流程。
"""

import base64
from pathlib import Path
from typing import Union

import requests

from config import Config
from utils import logger


class OCREngine:
    """Ollama 视觉模型 OCR"""

    def __init__(self):
        self.config = Config()

    def _image_to_base64(self, image_path: Union[str, Path]) -> str:
        """将图片文件转为 base64 编码"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    def recognize(self, image_path: Union[str, Path]) -> str:
        """
        识别图片中的文字
        :param image_path: 图片文件路径
        :return: 识别出的文字内容
        """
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
            "options": {"temperature": 0.1},  # OCR 用更低的温度
        }

        try:
            logger.info(f"[OCR] 开始识别图片: {image_path}")
            resp = requests.post(
                f"{base_url}/api/chat",
                json=payload,
                timeout=120,  # 图片识别可能较慢
            )
            resp.raise_for_status()
            result = resp.json()
            text = result["message"]["content"].strip()
            logger.info(f"[OCR] 识别完成: 获取到 {len(text)} 字符")
            return text
        except requests.exceptions.HTTPError as e:
            body = ""
            try: body = e.response.text[:500]
            except: pass
            logger.error(f"[OCR] HTTP {e.response.status_code}: {body}")
            raise RuntimeError(f"Ollama 返回错误 (HTTP {e.response.status_code})，请检查模型是否已拉取: ollama pull <模型名>")
        except requests.exceptions.ConnectionError:
            logger.error(f"[OCR] 无法连接到 {base_url}")
            raise ConnectionError(f"无法连接到 Ollama 服务 ({base_url})，请确认 Ollama 已启动")
        except requests.exceptions.Timeout:
            logger.error("[OCR] 请求超时")
            raise TimeoutError("OCR 请求超时，图片可能过大或模型正在加载")
        except requests.exceptions.RequestException as e:
            logger.error(f"[OCR] 请求失败: {e}")
            raise RuntimeError(f"OCR 识别失败: {e}")

    def model_name(self) -> str:
        """返回当前使用的视觉模型名称"""
        return self.config.get("ollama_ocr_model")
