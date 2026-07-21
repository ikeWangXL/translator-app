"""测试 history.py 和 favorites.py 的 CRUD（临时目录隔离）"""

import json
import tempfile
from pathlib import Path

import pytest

import backend.history as hist_mod
import backend.favorites as fav_mod


class TestHistoryStore:
    def test_add_and_list(self, tmp_path):
        old_dir = hist_mod.CONFIG_DIR
        old_file = hist_mod.HISTORY_FILE
        old_img = hist_mod.IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            hist_mod.CONFIG_DIR = d
            hist_mod.HISTORY_FILE = d / "history.json"
            hist_mod.IMAGE_DIR = d / "history_images"
            hist_mod.HistoryStore._instance = None

            h = hist_mod.HistoryStore()
            h.add("hello", "你好", "en", "zh-CN")
            records = h.list()
            assert len(records) == 1
            assert records[0]["source"] == "hello"
            assert records[0]["target"] == "你好"
        finally:
            hist_mod.CONFIG_DIR = old_dir
            hist_mod.HISTORY_FILE = old_file
            hist_mod.IMAGE_DIR = old_img
            hist_mod.HistoryStore._instance = None

    def test_cap_enforcement(self, tmp_path):
        """确认超出上限时最旧记录被清理"""
        old_dir = hist_mod.CONFIG_DIR
        old_file = hist_mod.HISTORY_FILE
        old_img = hist_mod.IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            hist_mod.CONFIG_DIR = d
            hist_mod.HISTORY_FILE = d / "history.json"
            hist_mod.IMAGE_DIR = d / "history_images"
            hist_mod.HistoryStore._instance = None
            # 临时改小上限
            old_max = hist_mod.MAX_RECORDS
            hist_mod.MAX_RECORDS = 3

            h = hist_mod.HistoryStore()
            for i in range(5):
                h.add(f"src{i}", f"tgt{i}")
            records = h.list()
            assert len(records) == 3
            # 最新的在前
            assert records[0]["source"] == "src4"
        finally:
            hist_mod.CONFIG_DIR = old_dir
            hist_mod.HISTORY_FILE = old_file
            hist_mod.IMAGE_DIR = old_img
            hist_mod.MAX_RECORDS = old_max
            hist_mod.HistoryStore._instance = None

    def test_clear(self, tmp_path):
        old_dir = hist_mod.CONFIG_DIR
        old_file = hist_mod.HISTORY_FILE
        old_img = hist_mod.IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            hist_mod.CONFIG_DIR = d
            hist_mod.HISTORY_FILE = d / "history.json"
            hist_mod.IMAGE_DIR = d / "history_images"
            hist_mod.HistoryStore._instance = None

            h = hist_mod.HistoryStore()
            h.add("a", "b")
            assert h.count() == 1
            h.clear()
            assert h.count() == 0
        finally:
            hist_mod.CONFIG_DIR = old_dir
            hist_mod.HISTORY_FILE = old_file
            hist_mod.IMAGE_DIR = old_img
            hist_mod.HistoryStore._instance = None


class TestFavoritesStore:
    def test_add_remove(self, tmp_path):
        old_file = fav_mod.FAVORITES_FILE
        old_img = fav_mod.FAV_IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            fav_mod.FAVORITES_FILE = d / "favorites.json"
            fav_mod.FAV_IMAGE_DIR = d / "fav_images"
            fav_mod.FavoritesStore._instance = None

            f = fav_mod.FavoritesStore()
            rec = f.add("hello", "你好", "en", "zh-CN")
            assert f.count() == 1
            assert f.is_favorited("hello", "你好")

            f.remove(rec["id"])
            assert f.count() == 0
            assert not f.is_favorited("hello", "你好")
        finally:
            fav_mod.FAVORITES_FILE = old_file
            fav_mod.FAV_IMAGE_DIR = old_img
            fav_mod.FavoritesStore._instance = None

    def test_deduplicate(self, tmp_path):
        """相同原文+译文不重复收藏"""
        old_file = fav_mod.FAVORITES_FILE
        old_img = fav_mod.FAV_IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            fav_mod.FAVORITES_FILE = d / "favorites.json"
            fav_mod.FAV_IMAGE_DIR = d / "fav_images"
            fav_mod.FavoritesStore._instance = None

            f = fav_mod.FavoritesStore()
            f.add("hello", "你好")
            f.add("hello", "你好")
            assert f.count() == 1
        finally:
            fav_mod.FAVORITES_FILE = old_file
            fav_mod.FAV_IMAGE_DIR = old_img
            fav_mod.FavoritesStore._instance = None

    def test_search(self, tmp_path):
        old_file = fav_mod.FAVORITES_FILE
        old_img = fav_mod.FAV_IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            fav_mod.FAVORITES_FILE = d / "favorites.json"
            fav_mod.FAV_IMAGE_DIR = d / "fav_images"
            fav_mod.FavoritesStore._instance = None

            f = fav_mod.FavoritesStore()
            f.add("Hello World", "你好世界")
            f.add("Goodbye", "再见")

            assert len(f.search("hello")) == 1
            assert len(f.search("世界")) == 1
            assert len(f.search("nonexistent")) == 0
            assert len(f.search("")) == 2  # 空查询返回全部
        finally:
            fav_mod.FAVORITES_FILE = old_file
            fav_mod.FAV_IMAGE_DIR = old_img
            fav_mod.FavoritesStore._instance = None

    def test_export_markdown(self, tmp_path):
        old_file = fav_mod.FAVORITES_FILE
        old_img = fav_mod.FAV_IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            fav_mod.FAVORITES_FILE = d / "favorites.json"
            fav_mod.FAV_IMAGE_DIR = d / "fav_images"
            fav_mod.FavoritesStore._instance = None

            f = fav_mod.FavoritesStore()
            f.add("hello", "你好", "en", "zh-CN")
            md_path = tmp_path / "export.md"
            n = f.export_markdown(str(md_path))
            assert n == 1
            content = md_path.read_text(encoding="utf-8")
            assert "hello" in content
            assert "你好" in content
        finally:
            fav_mod.FAVORITES_FILE = old_file
            fav_mod.FAV_IMAGE_DIR = old_img
            fav_mod.FavoritesStore._instance = None

    def test_export_csv(self, tmp_path):
        old_file = fav_mod.FAVORITES_FILE
        old_img = fav_mod.FAV_IMAGE_DIR
        try:
            d = tmp_path / "TranslatorApp"
            fav_mod.FAVORITES_FILE = d / "favorites.json"
            fav_mod.FAV_IMAGE_DIR = d / "fav_images"
            fav_mod.FavoritesStore._instance = None

            f = fav_mod.FavoritesStore()
            f.add("hello", "你好")
            csv_path = tmp_path / "export.csv"
            n = f.export_csv(str(csv_path))
            assert n == 1
            content = csv_path.read_text(encoding="utf-8-sig")
            assert "hello" in content
        finally:
            fav_mod.FAVORITES_FILE = old_file
            fav_mod.FAV_IMAGE_DIR = old_img
            fav_mod.FavoritesStore._instance = None
