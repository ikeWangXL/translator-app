"""
前后端桥接模块（原生 Qt UI 版）

历史上本模块通过 QWebChannel 暴露给 JS 前端；WebEngine 移除后，
ui/native.py 的原生控件直接调用这些方法（@Slot 可直接当普通方法调用），
并通过 Signal 接收异步结果（翻译流式增量 / OCR / 文档解析等）。

异步模式说明：
- 同步方法（读剪贴板、获取配置等）直接返回结果
- 异步操作（翻译、OCR）在后台线程执行，完成后通过 Signal 通知 UI
"""

import json
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Slot, Signal
from PySide6.QtWidgets import QFileDialog, QApplication

from config import Config
from utils import logger
from backend.translator import create_translator, Translator
from backend.ocr import OCREngine
from backend.document_parser import DocumentParser
from backend.clipboard_monitor import ClipboardMonitor
from backend.history import HistoryStore
from backend.favorites import FavoritesStore


def _cjk_ratio(text: str) -> float:
    """文本中 CJK 汉字占比"""
    if not text:
        return 0.0
    cjk = sum(1 for ch in text if "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿")
    return cjk / len(text)


class Bridge(QObject):
    """
    Python 后端服务对象

    原生 UI（ui/native.py）直接调用其方法，并连接其信号接收异步结果。
    """

    # ---- 信号（从后端发往 UI） ----

    # OCR 识别完成：传递识别出的文字
    ocrResult = Signal(str)
    # OCR 图片来源回显：传递缩略图 data URI（截图/图片翻译时）
    ocrImageReady = Signal(str)
    # 翻译完成：传递翻译结果（完整文本，流式的最后一段）
    translationResult = Signal(str)
    # 流式翻译增量：逐段传递新增文本
    translationChunk = Signal(str)
    # 剪贴板内容变化：传递新文本
    clipboardChanged = Signal(str)
    # 文档解析完成：传递提取的文本
    documentParsed = Signal(str)
    # 错误信息
    errorOccurred = Signal(str)
    # 配置已更新
    configUpdated = Signal()
    # 历史记录已更新
    historyUpdated = Signal()
    # 收藏已变更
    favoritesChanged = Signal()
    # 当前翻译是否已收藏（用于 UI 星标初始状态）
    favStatusReady = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = Config()
        self._translator: Optional[Translator] = None
        self._ocr_engine = OCREngine()
        self._clipboard_monitor = ClipboardMonitor(self._on_clipboard_change)
        self._history = HistoryStore()
        self._favorites = FavoritesStore()

        # 最近一次翻译结果（防止复制结果触发剪贴板监听后循环翻译）
        self._last_translation: str = ""

        # 划词翻译还原剪贴板时的抑制文本（防止还原动作被监听器误判为新复制）
        self._suppress_clipboard: str = ""

        # 并发保护：翻译互斥锁 + 取消事件
        self._cancel_event: Optional[threading.Event] = None
        self._translating: bool = False

        # 最近一次 OCR 的文本与图片路径（用于历史记录附带截图）
        self._last_ocr: dict = {"text": "", "image": ""}

        # 初始化翻译引擎
        self._init_translator()

        # 截图回调引用（由主窗口设置）
        self._screenshot_callback = None

        # 父窗口引用（用于文件对话框等）
        self._parent_widget = None

        # 启动时恢复剪贴板自动监听
        if self.config.get("clipboard_auto", False):
            self._clipboard_monitor.start(auto_translate=True)

    def _init_translator(self):
        """初始化/刷新翻译引擎"""
        engine = self.config.get("translation_engine", "deepseek")
        try:
            self._translator = create_translator(engine)
            logger.info(f"[Bridge] 翻译引擎初始化: {self._translator.name()}")
        except Exception as e:
            logger.error(f"[Bridge] 翻译引擎初始化失败: {e}")
            self._translator = None

    # ---- @Slot 方法（可被 JS 调用） ----

    @Slot(str, str, str)
    def requestTranslate(self, text: str, source_lang: str, target_lang: str):
        """
        JS 调用：翻译文本（异步）
        翻译完成后通过 translationResult 信号返回结果
        """
        if not text or not text.strip():
            self.translationResult.emit("")
            return

        logger.info(f"[Bridge] 收到翻译请求: {text[:50]}...")

        # 后台线程执行 HTTP 请求，不阻塞 UI
        threading.Thread(target=self._do_translate, args=(text, source_lang, target_lang), daemon=True).start()

    def _cancel_current_translation(self):
        """取消正在进行的翻译（如果存在），线程安全"""
        if self._cancel_event is not None:
            self._cancel_event.set()
            logger.info("[Bridge] 已发送取消信号给当前翻译")

    def _do_translate(self, text: str, source_lang: str, target_lang: str):
        """后台执行流式翻译（并发安全：新请求自动取消旧请求）"""
        # 取消上一个正在进行的翻译
        self._cancel_current_translation()

        # 创建新的取消事件
        cancel = threading.Event()
        self._cancel_event = cancel
        self._translating = True

        try:
            if not self._translator:
                self._init_translator()
            if not self._translator:
                self.translationResult.emit("错误：翻译引擎未初始化，请在设置中配置")
                return

            target_lang = self._resolve_smart_target(text, source_lang, target_lang)

            parts = []
            for delta in self._translator.translate_stream(text, source_lang, target_lang,
                                                           cancel_event=cancel):
                if cancel.is_set():
                    logger.info("[Bridge] 翻译已被取消（新请求到达）")
                    self.translationChunk.emit("[已取消]")
                    return
                parts.append(delta)
                self.translationChunk.emit(delta)

            if cancel.is_set():
                return  # 在拼结果前就被取消了

            result = "".join(parts).strip()
            self._last_translation = result
            self.translationResult.emit(result)
            self._save_history(text, result, source_lang, target_lang)

        except Exception as e:
            if cancel.is_set():
                return  # 取消失败静默忽略
            error_msg = str(e)
            logger.error(f"[Bridge] 翻译失败: {error_msg}")
            self.errorOccurred.emit(error_msg)
            self.translationResult.emit(f"翻译失败: {error_msg}")
        finally:
            self._translating = False

    def _resolve_smart_target(self, text: str, source_lang: str, target_lang: str) -> str:
        """
        智能目标语言：源文已是目标语言时自动改用备用语言，避免「中译中」。
        启发式规则：
        - 显式指定了相同的源/目标语言 → 备用语言
        - 目标是中文且文本 CJK 占比 > 20% → 备用语言
        - 目标是英文且文本几乎无 CJK 且含拉丁字母 → 中文（备用语言为中文时用备用）
        """
        if not self.config.get("smart_target", True):
            return target_lang
        fallback = self.config.get("fallback_target_lang", "en")
        # 备用语言可用（与目标不同）时才允许切向备用
        fallback_ok = bool(fallback) and fallback != target_lang

        if source_lang != "auto" and source_lang == target_lang:
            if fallback_ok:
                logger.info(f"[Bridge] 智能目标：源/目标同为 {target_lang}，改用 {fallback}")
                return fallback
            return target_lang

        ratio = _cjk_ratio(text)
        tl = target_lang.lower()
        if tl.startswith("zh") and ratio > 0.2 and fallback_ok:
            logger.info(f"[Bridge] 智能目标：文本已是中文（CJK {ratio:.0%}），改用 {fallback}")
            return fallback
        if tl == "en" and ratio < 0.02 and any("a" <= ch.lower() <= "z" for ch in text):
            zh_fallback = fallback if fallback.lower().startswith("zh") else "zh-CN"
            if zh_fallback != target_lang:
                logger.info(f"[Bridge] 智能目标：文本已是英文，改用 {zh_fallback}")
                return zh_fallback
        return target_lang

    def _save_history(self, source: str, target: str, source_lang: str, target_lang: str):
        """保存历史记录（OCR 触发的翻译自动附带截图缩略图）"""
        try:
            if not source.strip() or not target.strip() or target.startswith("翻译失败"):
                return
            image = None
            if self._last_ocr["text"] and source.strip() == self._last_ocr["text"].strip():
                image = self._last_ocr["image"] or None
                self._last_ocr = {"text": "", "image": ""}
            self._history.add(source, target, source_lang, target_lang, image)
            self.historyUpdated.emit()
        except Exception as e:
            logger.error(f"[Bridge] 保存历史失败: {e}")

    @Slot(result=str)
    def translateClipboard(self) -> str:
        """
        JS 调用：读取并翻译剪贴板内容
        :return: 剪贴板文本内容（供前端展示）
        """
        try:
            import pyperclip
            text = pyperclip.paste()
            if not text:
                return ""
            logger.info(f"[Bridge] 读取剪贴板: {len(text)} 字符")
            return text
        except Exception as e:
            logger.error(f"[Bridge] 读取剪贴板失败: {e}")
            self.errorOccurred.emit(f"读取剪贴板失败: {e}")
            return ""

    @Slot()
    def startCapture(self):
        """
        JS 调用：启动截图
        截图完成后通过 ocrResult 信号返回识别文字
        """
        # 这个方法的实际逻辑在主窗口，因为需要创建 ScreenshotOverlay
        # 这里发送信号，由主窗口处理
        logger.info("[Bridge] JS 请求截图")
        self.captureRequested.emit()

    @Slot(result=str)
    def openFileDialog(self) -> str:
        """
        JS 调用：打开文件选择对话框
        :return: 选中文件的路径，用户取消则返回空字符串
        """
        # 需要父窗口，由主窗口设置
        if self._parent_widget:
            file_path, _ = QFileDialog.getOpenFileName(
                self._parent_widget,
                "选择要翻译的文档",
                "",
                "文档文件 (*.txt *.docx *.pdf);;所有文件 (*.*)",
            )
            if file_path:
                logger.info(f"[Bridge] 用户选择文件: {file_path}")
                return file_path
        return ""

    @Slot(result=str)
    def openImageFileDialog(self) -> str:
        """
        JS 调用：打开图片文件选择对话框
        :return: 选中图片的路径，用户取消则返回空字符串
        """
        if self._parent_widget:
            file_path, _ = QFileDialog.getOpenFileName(
                self._parent_widget,
                "选择要识别的图片",
                "",
                "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif);;所有文件 (*.*)",
            )
            if file_path:
                logger.info(f"[Bridge] 用户选择图片: {file_path}")
                return file_path
        return ""

    @Slot(result=str)
    def pasteClipboardImage(self) -> str:
        """
        JS 调用：读取系统剪贴板中的图片，保存为临时文件
        :return: 临时图片路径，剪贴板中无图片则返回空字符串
        """
        try:
            from PySide6.QtGui import QClipboard
            clipboard = QApplication.instance().clipboard()
            if clipboard is None:
                logger.error("[Bridge] 无法获取剪贴板")
                return ""

            pixmap = clipboard.pixmap()
            if pixmap.isNull():
                logger.info("[Bridge] 剪贴板中无图片")
                return ""

            import tempfile
            import time
            temp_dir = Path(tempfile.gettempdir()) / "translator-app"
            temp_dir.mkdir(parents=True, exist_ok=True)
            temp_file = temp_dir / f"clipboard_image_{int(time.time() * 1000)}.png"
            pixmap.save(str(temp_file), "PNG")
            logger.info(f"[Bridge] 剪贴板图片已保存: {temp_file}")
            return str(temp_file)
        except Exception as e:
            logger.error(f"[Bridge] 读取剪贴板图片失败: {e}")
            return ""

    @Slot(str)
    def startOCR(self, image_path: str):
        """
        JS 调用：对指定图片执行 OCR 识别
        完成后通过 ocrResult 信号返回识别文字
        """
        logger.info(f"[Bridge] 收到 OCR 请求: {image_path}")
        import threading
        threading.Thread(target=self._do_ocr, args=(image_path,), daemon=True).start()

    @Slot(str)
    def pasteImageBase64(self, base64_data: str):
        """
        JS 调用：粘贴图片的 base64 数据，存为临时文件后执行 OCR
        完成后通过 ocrResult 信号返回识别文字
        """
        try:
            import base64
            import tempfile
            # 解析 data URL: "data:image/png;base64,iVBOR..."
            if "," in base64_data:
                base64_data = base64_data.split(",", 1)[1]
            img_bytes = base64.b64decode(base64_data)
            import time
            temp_dir = Path(tempfile.gettempdir()) / "translator-app"
            temp_dir.mkdir(parents=True, exist_ok=True)
            temp_file = temp_dir / f"pasted_image_{int(time.time() * 1000)}.png"
            with open(temp_file, "wb") as f:
                f.write(img_bytes)
            logger.info(f"[Bridge] 粘贴图片已保存: {temp_file}")
            import threading
            threading.Thread(target=self._do_ocr, args=(str(temp_file),), daemon=True).start()
        except Exception as e:
            logger.error(f"[Bridge] 粘贴图片处理失败: {e}")
            self.errorOccurred.emit(f"图片处理失败: {e}")

    def _do_ocr(self, image_path: str):
        """后台执行 OCR"""
        try:
            text = self._ocr_engine.recognize(image_path)
            # 记录 OCR 文本与图片来源，供历史记录附带截图
            self._last_ocr = {"text": text, "image": str(image_path)}
            self.ocrResult.emit(text)
            # 回显截图缩略图（在 ocrResult 之后，前端先展示结果区再显示图片）
            self.ocrImageReady.emit(self._image_to_data_uri(str(image_path)))
        except Exception as e:
            error_msg = str(e)
            logger.error(f"[Bridge] OCR 失败: {error_msg}")
            self.errorOccurred.emit(f"OCR 识别失败: {error_msg}")

    def _image_to_data_uri(self, image_path: str, max_width: int = 1200, quality: int = 78) -> str:
        """将图片文件编码为 JPEG 缩略图 data URI（供前端回显与放大查看）"""
        try:
            import base64
            from PySide6.QtCore import Qt, QBuffer, QIODevice
            from PySide6.QtGui import QImage

            img = QImage(image_path)
            if img.isNull():
                return ""
            if img.width() > max_width:
                img = img.scaledToWidth(max_width, Qt.TransformationMode.SmoothTransformation)
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.ReadWrite)
            img.save(buf, "JPG", quality)
            data = bytes(buf.data())
            return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
        except Exception as e:
            logger.error(f"[Bridge] 图片回显编码失败: {e}")
            return ""

    @Slot(str)
    def parseDocument(self, file_path: str):
        """
        JS 调用：解析文档，提取文字（异步）
        完成后通过 documentParsed 信号返回提取的文字
        """
        import threading
        threading.Thread(target=self._do_parse_document, args=(file_path,), daemon=True).start()

    def _do_parse_document(self, file_path: str):
        """后台执行文档解析"""
        try:
            text = DocumentParser.extract_text(file_path)
            logger.info(f"[Bridge] 文档解析完成: {len(text)} 字符")
            self.documentParsed.emit(text)
        except Exception as e:
            logger.error(f"[Bridge] 文档解析失败: {e}")
            self.errorOccurred.emit(f"文档解析失败: {e}")
            self.documentParsed.emit(f"错误: {e}")

    @Slot(result=str)
    def getHistory(self) -> str:
        """
        JS 调用：获取翻译历史（JSON 字符串，新→旧）
        """
        try:
            # 图片不随列表传输，用 getHistoryImage 按需取
            records = [{k: v for k, v in r.items() if k != "image"} | {"has_image": bool(r.get("image"))}
                       for r in self._history.list()]
            return json.dumps(records, ensure_ascii=False)
        except Exception as e:
            logger.error(f"[Bridge] 读取历史失败: {e}")
            return "[]"

    @Slot(str, result=str)
    def getHistoryImage(self, record_id: str) -> str:
        """
        JS 调用：获取某条记录的截图缩略图（data URI），无图返回空字符串
        """
        return self._history.get_image_data(record_id)

    @Slot()
    def clearHistory(self):
        """清空全部历史记录"""
        self._history.clear()
        self.historyUpdated.emit()

    # ---- 收藏 ----

    @Slot(str, str, str, str, str)
    def addFavorite(self, source: str, target: str, source_lang: str, target_lang: str, image_path: str):
        """添加收藏（image_path 为空字符串表示无图片）"""
        try:
            self._favorites.add(source, target, source_lang, target_lang,
                               image_path if image_path else None)
            self.favoritesChanged.emit()
            self.favStatusReady.emit(True)
            logger.info("[Bridge] 已添加收藏")
        except Exception as e:
            logger.error(f"[Bridge] 添加收藏失败: {e}")

    @Slot(str, str)
    def checkFavStatus(self, source: str, target: str):
        """检查当前翻译是否已收藏，通过 favStatusReady 信号异步返回"""
        try:
            status = self._favorites.is_favorited(source, target)
            self.favStatusReady.emit(status)
        except Exception as e:
            logger.error(f"[Bridge] 检查收藏状态失败: {e}")

    @Slot(str, str, result=bool)
    def isFavorited(self, source: str, target: str) -> bool:
        """同步检查是否已收藏"""
        try:
            return self._favorites.is_favorited(source, target)
        except Exception:
            return False

    @Slot(str)
    def removeFavorite(self, record_id: str):
        """删除收藏（按 ID）"""
        try:
            self._favorites.remove(record_id)
            self.favoritesChanged.emit()
            logger.info(f"[Bridge] 已删除收藏 {record_id}")
        except Exception as e:
            logger.error(f"[Bridge] 删除收藏失败: {e}")

    @Slot(str, str)
    def removeFavoriteByContent(self, source: str, target: str):
        """删除收藏（按原文+译文匹配）"""
        try:
            for r in self._favorites.list():
                if r.get("source") == source and r.get("target") == target:
                    self._favorites.remove(r["id"])
                    break
            self.favoritesChanged.emit()
        except Exception as e:
            logger.error(f"[Bridge] 删除收藏失败: {e}")

    @Slot(result=str)
    def getFavorites(self) -> str:
        """获取全部收藏（JSON）"""
        try:
            records = [{k: v for k, v in r.items() if k != "image"}
                       | {"has_image": bool(r.get("image"))}
                       for r in self._favorites.list()]
            return json.dumps(records, ensure_ascii=False)
        except Exception as e:
            logger.error(f"[Bridge] 读取收藏失败: {e}")
            return "[]"

    @Slot(str, result=str)
    def searchFavorites(self, query: str) -> str:
        """搜索收藏（JSON）"""
        try:
            q = (query or "").strip()
            results = self._favorites.search(q) if q else self._favorites.list()
            records = [{k: v for k, v in r.items() if k != "image"}
                       | {"has_image": bool(r.get("image"))}
                       for r in results]
            return json.dumps(records, ensure_ascii=False)
        except Exception as e:
            logger.error(f"[Bridge] 搜索收藏失败: {e}")
            return "[]"

    @Slot(str, result=str)
    def getFavoriteImage(self, record_id: str) -> str:
        """获取收藏缩略图 data URI"""
        return self._favorites.get_image_data(record_id)

    @Slot(str, result=str)
    def exportFavoritesMd(self, path: str) -> str:
        """导出收藏为 Markdown，返回结果描述"""
        try:
            n = self._favorites.export_markdown(path)
            return f"已导出 {n} 条收藏到 Markdown"
        except Exception as e:
            return f"导出失败: {e}"

    @Slot(str, result=str)
    def exportFavoritesCsv(self, path: str) -> str:
        """导出收藏为 CSV，返回结果描述"""
        try:
            n = self._favorites.export_csv(path)
            return f"已导出 {n} 条收藏到 CSV"
        except Exception as e:
            return f"导出失败: {e}"

    @Slot(result=str)
    def getConfig(self) -> str:
        """
        JS 调用：获取配置（返回 JSON 字符串）
        """
        return json.dumps(self.config.get_all(), ensure_ascii=False)

    @Slot(str)
    def saveConfig(self, config_json: str):
        """
        JS 调用：保存配置
        :param config_json: JSON 字符串格式的配置
        """
        try:
            data = json.loads(config_json)
            # 过滤空字符串，防止覆写默认配置
            clean = {k: v for k, v in data.items() if v != ""}
            self.config.set_multi(**clean)

            # 如果翻译引擎变更了，重新初始化
            if "translation_engine" in data:
                self._init_translator()

            logger.info(f"[Bridge] 配置已保存: {clean}")
            self.configUpdated.emit()
        except Exception as e:
            logger.error(f"[Bridge] 保存配置失败: {e}")
            self.errorOccurred.emit(f"保存配置失败: {e}")

    @Slot(str)
    def setEngine(self, engine: str):
        """
        JS 调用：切换翻译引擎
        :param engine: "deepseek" / "openai" / "ollama"
        """
        if engine not in ("deepseek", "ollama"):
            self.errorOccurred.emit(f"未知的翻译引擎: {engine}")
            return
        self.config.set("translation_engine", engine)
        self._init_translator()

    @Slot(bool)
    def setClipboardAutoMode(self, enabled: bool):
        """
        JS 调用：启用/禁用剪贴板自动监听
        :param enabled: 是否启用
        """
        self.config.set("clipboard_auto", enabled)
        if enabled:
            self._clipboard_monitor.start(auto_translate=True)
        else:
            self._clipboard_monitor.stop()

    # ---- 悬浮窗控制（供原生 UI 调用） ----

    @Slot(bool)
    def setAlwaysOnTop(self, on_top: bool):
        """切换窗口置顶"""
        if self._parent_widget:
            from PySide6.QtCore import Qt
            w = self._parent_widget
            w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
            w.show()
        self.config.set("always_on_top", on_top)

    @Slot()
    def hideToTray(self):
        """隐藏窗口到系统托盘"""
        if self._parent_widget:
            self._parent_widget.hide()

    def _on_clipboard_change(self, text: str):
        """剪贴板变化回调：通知前端（跳过应用自己写入的内容，避免循环）"""
        stripped = text.strip()
        # 划词翻译还原旧剪贴板时设置的抑制文本：跳过并消耗（仅一次）
        if self._suppress_clipboard and stripped == self._suppress_clipboard.strip():
            logger.info("[Bridge] 剪贴板为划词还原内容，跳过")
            self._suppress_clipboard = ""
            return
        if stripped and stripped == self._last_translation.strip():
            logger.info("[Bridge] 剪贴板内容为上次翻译结果，跳过")
            return
        self.clipboardChanged.emit(text)

    # ---- 信号（供主窗口连接） ----
    captureRequested = Signal()

    def set_parent_widget(self, widget):
        """设置父窗口引用"""
        self._parent_widget = widget
