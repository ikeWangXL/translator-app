"""
翻译助手 — 收藏存储模块

独立于 HistoryStore：
- JSON 持久化，无记录上限
- 支持关键词搜索（原文+译文）
- 支持导出 Markdown / CSV
- 收藏时复制缩略图到独立目录，不依赖历史记录生命周期
"""

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from config import CONFIG_DIR
from utils import logger

FAVORITES_FILE = CONFIG_DIR / "favorites.json"
FAV_IMAGE_DIR = CONFIG_DIR / "favorites_images"
MAX_TEXT_LEN = 8000
THUMB_WIDTH = 1200
THUMB_QUALITY = 78


class FavoritesStore:
    """收藏存储（单例，线程安全）"""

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
        # O(1) 已收藏 ID 集合
        self._ids: set = set()
        self._load()

    # ---- 持久化 ----

    def _load(self):
        try:
            if FAVORITES_FILE.exists():
                with open(FAVORITES_FILE, "r", encoding="utf-8") as f:
                    self._records = json.load(f)
                if not isinstance(self._records, list):
                    self._records = []
                self._rebuild_ids()
        except Exception as e:
            logger.error(f"[Favorites] 加载失败: {e}")
            self._records = []

    def _save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            tmp = FAVORITES_FILE.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._records, f, ensure_ascii=False)
            tmp.replace(FAVORITES_FILE)
        except Exception as e:
            logger.error(f"[Favorites] 保存失败: {e}")

    def _rebuild_ids(self):
        self._ids = {r.get("id", "") for r in self._records if r.get("id")}

    # ---- 操作 ----

    def add(self, source: str, target: str,
            source_lang: str = "auto", target_lang: str = "zh-CN",
            image_path: Optional[str] = None) -> dict:
        """添加收藏，返回记录 dict；已存在则跳过"""
        source = (source or "")[:MAX_TEXT_LEN]
        target = (target or "")[:MAX_TEXT_LEN]

        # 去重：相同的原文+译文不重复收藏
        with self._lock:
            for r in self._records:
                if r.get("source") == source and r.get("target") == target:
                    logger.info(f"[Favorites] 已存在，跳过: {source[:30]}...")
                    return r

            rid = uuid.uuid4().hex[:12]
            thumb = self._make_thumb(image_path, rid) if image_path else None

            record = {
                "id": rid,
                "ts": int(time.time()),
                "source": source,
                "target": target,
                "source_lang": source_lang,
                "target_lang": target_lang,
                "image": thumb,
            }
            self._records.insert(0, record)
            self._ids.add(rid)
            self._save()
            logger.info(f"[Favorites] 新增收藏 {rid}，共 {len(self._records)} 条")
            return record

    def remove(self, record_id: str):
        """删除收藏及其缩略图"""
        with self._lock:
            for i, r in enumerate(self._records):
                if r.get("id") == record_id:
                    del self._records[i]
                    self._ids.discard(record_id)
                    if r.get("image"):
                        try:
                            (FAV_IMAGE_DIR / r["image"]).unlink(missing_ok=True)
                        except Exception:
                            pass
                    self._save()
                    logger.info(f"[Favorites] 已删除收藏 {record_id}")
                    return

    def is_favorited(self, source: str, target: str) -> bool:
        """检查是否已收藏（按原文+译文匹配）"""
        with self._lock:
            for r in self._records:
                if r.get("source") == source and r.get("target") == target:
                    return True
            return False

    def list(self) -> list:
        """全量返回（新→旧）"""
        with self._lock:
            return [dict(r) for r in self._records]

    def search(self, query: str) -> list:
        """搜索原文+译文，返回匹配记录列表"""
        q = query.lower()
        with self._lock:
            return [
                dict(r) for r in self._records
                if q in r.get("source", "").lower() or q in r.get("target", "").lower()
            ]

    def get_image_data(self, record_id: str) -> str:
        """读取缩略图 data URI"""
        with self._lock:
            rec = next((r for r in self._records if r.get("id") == record_id), None)
        if not rec or not rec.get("image"):
            return ""
        img_file = FAV_IMAGE_DIR / rec["image"]
        if not img_file.exists():
            return ""
        try:
            import base64
            data = base64.b64encode(img_file.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{data}"
        except Exception as e:
            logger.error(f"[Favorites] 读取缩略图失败: {e}")
            return ""

    def export_markdown(self, path: str) -> int:
        """导出 Markdown，返回记录数"""
        with self._lock:
            records = [dict(r) for r in self._records]
        try:
            lines = ["# 翻译收藏 / Translation Favorites\n"]
            for r in records:
                ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(r.get("ts", 0)))
                lines.append(f"## {ts}  {r.get('source_lang','')} → {r.get('target_lang','')}\n")
                lines.append(f"**原文 / Source:**\n\n{r.get('source','')}\n")
                lines.append(f"**译文 / Translation:**\n\n{r.get('target','')}\n")
                lines.append("---\n")
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            logger.info(f"[Favorites] 已导出 Markdown ({len(records)} 条): {path}")
            return len(records)
        except Exception as e:
            logger.error(f"[Favorites] 导出 Markdown 失败: {e}")
            raise

    def export_csv(self, path: str) -> int:
        """导出 CSV，返回记录数"""
        import csv
        with self._lock:
            records = [dict(r) for r in self._records]
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["时间", "源语言", "目标语言", "原文", "译文",
                           "时间戳", "图片", "ID"])
                for r in records:
                    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(r.get("ts", 0)))
                    w.writerow([
                        ts,
                        r.get("source_lang", ""),
                        r.get("target_lang", ""),
                        r.get("source", ""),
                        r.get("target", ""),
                        r.get("ts", 0),
                        r.get("image", ""),
                        r.get("id", ""),
                    ])
            logger.info(f"[Favorites] 已导出 CSV ({len(records)} 条): {path}")
            return len(records)
        except Exception as e:
            logger.error(f"[Favorites] 导出 CSV 失败: {e}")
            raise

    def count(self) -> int:
        with self._lock:
            return len(self._records)

    # ---- 内部 ----

    def _make_thumb(self, image_path: str, rid: str) -> Optional[str]:
        """生成缩略图，返回文件名"""
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QImage

            img = QImage(str(image_path))
            if img.isNull():
                return None
            if img.width() > THUMB_WIDTH:
                img = img.scaledToWidth(THUMB_WIDTH, Qt.TransformationMode.SmoothTransformation)
            FAV_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
            filename = f"{rid}.jpg"
            img.save(str(FAV_IMAGE_DIR / filename), "JPG", THUMB_QUALITY)
            return filename
        except Exception as e:
            logger.error(f"[Favorites] 生成缩略图失败: {e}")
            return None
