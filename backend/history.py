"""
翻译历史记录模块

- 保存最近 50 条记录（原文 + 译文 + 语言 + 时间戳）
- 截图 / 图片翻译自动附带缩略图（JPEG，宽 360px）
- 超出 50 条自动清理最旧记录及其图片文件
- 存储位置：%APPDATA%/TranslatorApp/history.json + history_images/
"""

import base64
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from config import CONFIG_DIR
from utils import logger

HISTORY_FILE = CONFIG_DIR / "history.json"
IMAGE_DIR = CONFIG_DIR / "history_images"
MAX_RECORDS = 50
# 单条记录原文/译文的最大存储长度（防止大文档撑爆历史文件）
MAX_TEXT_LEN = 8000
# 缩略图宽度（放大查看需要足够清晰度）
THUMB_WIDTH = 1200
THUMB_QUALITY = 78


class HistoryStore:
    """翻译历史存储（单例，线程安全）"""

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
        self._lock = threading.Lock()
        self._records: list = []
        self._load()

    # ---- 持久化 ----

    def _load(self):
        try:
            if HISTORY_FILE.exists():
                with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                    self._records = json.load(f)
                if not isinstance(self._records, list):
                    self._records = []
        except Exception as e:
            logger.error(f"[History] 加载历史失败: {e}")
            self._records = []

    def _save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            tmp = HISTORY_FILE.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._records, f, ensure_ascii=False)
            tmp.replace(HISTORY_FILE)
        except Exception as e:
            logger.error(f"[History] 保存历史失败: {e}")

    # ---- 记录操作 ----

    def add(self, source: str, target: str,
            source_lang: str = "auto", target_lang: str = "zh-CN",
            image_path: Optional[str] = None) -> dict:
        """
        添加一条历史记录，返回记录 dict
        :param image_path: 可选，原始截图/图片路径（将生成缩略图保存）
        """
        source = (source or "")[:MAX_TEXT_LEN]
        target = (target or "")[:MAX_TEXT_LEN]
        if not source.strip() or not target.strip():
            return {}

        rid = uuid.uuid4().hex[:12]
        thumb = self._make_thumb(image_path, rid) if image_path else None

        record = {
            "id": rid,
            "ts": int(time.time()),
            "source": source,
            "target": target,
            "source_lang": source_lang,
            "target_lang": target_lang,
            "image": thumb,  # 缩略图文件名，无则 None
        }

        with self._lock:
            self._records.insert(0, record)
            self._enforce_cap()
            self._save()

        logger.info(f"[History] 新增记录 {rid}（图片: {'有' if thumb else '无'}），共 {len(self._records)} 条")
        return record

    def list(self) -> list:
        """返回全部记录（新→旧），不含大字段的副本引用即可"""
        with self._lock:
            return [dict(r) for r in self._records]

    def get_image_data(self, record_id: str) -> str:
        """读取记录缩略图，返回 data URI；无图片返回空字符串"""
        with self._lock:
            rec = next((r for r in self._records if r.get("id") == record_id), None)
        if not rec or not rec.get("image"):
            return ""
        img_file = IMAGE_DIR / rec["image"]
        if not img_file.exists():
            return ""
        try:
            data = base64.b64encode(img_file.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{data}"
        except Exception as e:
            logger.error(f"[History] 读取缩略图失败: {e}")
            return ""

    def clear(self):
        """清空全部历史记录及图片"""
        with self._lock:
            self._records = []
            self._save()
        try:
            if IMAGE_DIR.exists():
                for f in IMAGE_DIR.iterdir():
                    f.unlink(missing_ok=True)
        except Exception as e:
            logger.error(f"[History] 清理图片失败: {e}")
        logger.info("[History] 历史已清空")

    def count(self) -> int:
        with self._lock:
            return len(self._records)

    # ---- 内部 ----

    def _enforce_cap(self):
        """超出上限时删除最旧记录及其图片（须在锁内调用）"""
        while len(self._records) > MAX_RECORDS:
            old = self._records.pop()
            if old.get("image"):
                try:
                    (IMAGE_DIR / old["image"]).unlink(missing_ok=True)
                except Exception:
                    pass
            logger.info(f"[History] 清理最旧记录 {old.get('id')}")

    def _make_thumb(self, image_path: str, rid: str) -> Optional[str]:
        """生成缩略图，返回文件名；失败返回 None"""
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QImage

            img = QImage(str(image_path))
            if img.isNull():
                return None
            if img.width() > THUMB_WIDTH:
                img = img.scaledToWidth(THUMB_WIDTH, Qt.TransformationMode.SmoothTransformation)
            IMAGE_DIR.mkdir(parents=True, exist_ok=True)
            filename = f"{rid}.jpg"
            img.save(str(IMAGE_DIR / filename), "JPG", THUMB_QUALITY)
            return filename
        except Exception as e:
            logger.error(f"[History] 生成缩略图失败: {e}")
            return None
