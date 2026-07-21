"""
翻译助手 — 主面板

标题栏 + 语言栏 + 输入区 + 操作按钮 + 状态行 + 结果区。
组装所有子面板并连接 Bridge 信号。
"""

import json

from PySide6.QtCore import (
    Qt, QTimer, QRect, QPropertyAnimation, QEasingCurve, Signal,
)
from PySide6.QtGui import (
    QPixmap, QPainter, QColor, QPainterPath, QPen, QFont,
    QGuiApplication, QPalette,
)
from PySide6.QtWidgets import (
    QWidget, QLabel, QComboBox, QPlainTextEdit, QLineEdit,
    QVBoxLayout, QHBoxLayout, QSizePolicy,
)

from config import LANGUAGES
from utils import logger

from ui.theme import (
    PALETTES, _qc, _qss, _serif_font, _mono_font,
    WINDOW_RADIUS, TINT_ALPHA, OVERLAY_ALPHA_ACRYLIC,
)
from ui.icons import ICONS, render_icon, pixmap_from_data_uri
from ui.styles import build_qss, _make_combo_arrow
from ui.widgets import (
    IconButton, DiamondLogo, StatusDot, Switch,
    ClickableLabel, Toast, InputEdit, InputWrap, ResizeGrip,
)
from ui.titlebar import TitleBar
from ui.lightbox import LightBox
from ui.history import HistoryPanel, StarButton
from ui.settings import SettingsPanel


class MainPanel(QWidget):
    """
    主界面：标题栏 + 语言栏 + 输入区 + 操作按钮 + 状态行 + 结果区。
    直接调用 Bridge 方法并连接其信号，替代原 JS 前端。
    """

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("appRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bridge = bridge

        self.source_lang = "auto"
        self.target_lang = "zh-CN"
        self.theme = "dark"
        self._collapsed = False
        self._expanded_height = 460
        self._anim = None
        self._streaming = False
        self._stream_buf = ""
        self._ocr_pix = QPixmap()
        self._hk_shot = "ctrl+alt+2"
        self._hk_clip = "ctrl+alt+3"
        self._hk_sel = "ctrl+alt+1"
        self._acrylic_on = True
        self._backdrop_active = False
        # 当前翻译内容（用于收藏）
        self._last_source = ""
        self._last_target = ""
        self._last_image = ""

        self._build_ui()
        self._build_overlays()
        self._connect_bridge()
        self.load_config()

    # ---------- UI 构建 ----------

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 标题栏
        self.titlebar = TitleBar(self)
        root.addWidget(self.titlebar)

        # 主体
        self.body = QWidget(self)
        body_lay = QVBoxLayout(self.body)
        body_lay.setContentsMargins(12, 12, 12, 12)
        body_lay.setSpacing(10)

        # 语言栏
        langbar = QHBoxLayout()
        langbar.setSpacing(8)
        self.combo_source = QComboBox(self.body)
        self.combo_source.setObjectName("langSelect")
        self.combo_target = QComboBox(self.body)
        self.combo_target.setObjectName("langSelect")
        for code, name in LANGUAGES.items():
            self.combo_source.addItem(name, code)
            if code != "auto":
                self.combo_target.addItem(name, code)
        self.btn_swap = IconButton("swap", "交换语言", size=34, parent=self.body)
        self.btn_swap.setObjectName("swapBtn")
        langbar.addWidget(self.combo_source, 1)
        langbar.addWidget(self.btn_swap)
        langbar.addWidget(self.combo_target, 1)
        body_lay.addLayout(langbar)

        # 输入区（默认 104px，底部拖拽条可拉高到 400px）
        self.input_wrap = InputWrap(self.body)
        body_lay.addWidget(self.input_wrap)

        # 操作按钮
        actions = QHBoxLayout()
        actions.setSpacing(7)
        self.btn_shot = IconButton("shot", "截取屏幕区域识别翻译", size=0,
                                   kind="btn", text="截图", parent=self.body)
        self.btn_image = IconButton("image", "选择图片识别翻译", size=0,
                                    kind="btn", text="图片", parent=self.body)
        self.btn_doc = IconButton("doc", "选择文档提取翻译", size=0,
                                  kind="btn", text="文档", parent=self.body)
        self.btn_go = IconButton("arrow", "翻译（Ctrl+Enter）", size=0,
                                 kind="primary", text="翻译", parent=self.body)
        for b in (self.btn_shot, self.btn_image, self.btn_doc):
            b.setFixedHeight(36)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_go.setFixedHeight(36)
        self.btn_go.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_go.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        actions.addWidget(self.btn_shot, 10)
        actions.addWidget(self.btn_image, 10)
        actions.addWidget(self.btn_doc, 10)
        actions.addWidget(self.btn_go, 13)
        body_lay.addLayout(actions)

        # 状态行
        status_row = QHBoxLayout()
        status_row.setContentsMargins(2, 0, 2, 0)
        status_row.setSpacing(7)
        self.status_dot = StatusDot(self.body)
        self.status_text = QLabel("就绪", self.body)
        self.status_text.setObjectName("statusText")
        self.hotkey_hints = QLabel("", self.body)
        self.hotkey_hints.setObjectName("hotkeyHints")
        self.hotkey_hints.setFont(_mono_font())
        status_row.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        status_row.addWidget(self.status_text)
        status_row.addStretch(1)
        status_row.addWidget(self.hotkey_hints)
        body_lay.addLayout(status_row)

        # 结果区
        self.result_area = QWidget(self.body)
        self.result_area.hide()
        res_lay = QVBoxLayout(self.result_area)
        res_lay.setContentsMargins(0, 8, 0, 0)
        res_lay.setSpacing(6)

        res_head = QHBoxLayout()
        res_head.setSpacing(6)
        lb = QLabel("RESULT", self.result_area)
        lb.setProperty("class", "microLabel")
        self.result_count = QLabel("", self.result_area)
        self.result_count.setObjectName("resultCount")
        self.result_count.setFont(_mono_font())
        self.btn_fav = StarButton(False, self.result_area)
        self.btn_fav.setToolTip("收藏翻译结果")
        self.btn_copy = IconButton("copy", "复制结果", size=0, icon_px=13,
                                   kind="mini", text="复制", parent=self.result_area)
        self.btn_copy.setFixedHeight(24)
        self.btn_clear = IconButton("close", "清空", size=24, icon_px=12,
                                    kind="mini", parent=self.result_area)
        res_head.addWidget(lb)
        res_head.addWidget(self.result_count)
        res_head.addWidget(self.btn_fav)
        res_head.addStretch(1)
        res_head.addWidget(self.btn_copy)
        res_head.addWidget(self.btn_clear)
        res_lay.addLayout(res_head)

        self.result_image = ClickableLabel(self.result_area)
        self.result_image.setObjectName("resultImage")
        self.result_image.setToolTip("点击查看大图")
        self.result_image.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.result_image.hide()
        res_lay.addWidget(self.result_image, 0, Qt.AlignmentFlag.AlignLeft)

        self.result_text = QPlainTextEdit(self.result_area)
        self.result_text.setObjectName("resultText")
        self.result_text.setReadOnly(True)
        self.result_text.setFont(_serif_font())
        res_lay.addWidget(self.result_text, 1)

        body_lay.addWidget(self.result_area, 1)

        root.addWidget(self.body, 1)

        # 缩放抓手
        self.grip = ResizeGrip(self)
        self.grip.show()

        # ---- 事件 ----
        self.combo_source.currentIndexChanged.connect(self._on_lang_changed)
        self.combo_target.currentIndexChanged.connect(self._on_lang_changed)
        self.btn_swap.clicked.connect(self.swap_langs)
        self.btn_shot.clicked.connect(self.bridge.startCapture)
        self.btn_image.clicked.connect(self.select_image)
        self.btn_doc.clicked.connect(self.select_document)
        self.btn_go.clicked.connect(self.do_translate)
        self.btn_copy.clicked.connect(self.copy_result)
        self.btn_clear.clicked.connect(self.reset_all)
        self.input_wrap.edit.translateRequested.connect(self.do_translate)
        self.input_wrap.edit.imagePasteRequested.connect(self._on_paste_image)
        self.result_image.clicked.connect(self._open_result_image)
        self.btn_fav.toggled.connect(self._on_fav_toggled)

        tb = self.titlebar
        tb.btn_pin.clicked.connect(self.toggle_pin)
        tb.btn_theme.clicked.connect(self.toggle_theme)
        tb.btn_history.clicked.connect(lambda: self.history_panel.show_panel())
        tb.btn_settings.clicked.connect(lambda: self.settings_panel.show_panel())
        tb.btn_collapse.clicked.connect(self.toggle_collapse)
        tb.btn_hide.clicked.connect(self.bridge.hideToTray)
        tb.collapseToggled.connect(self.toggle_collapse)

    def _build_overlays(self):
        self.history_panel = HistoryPanel(self.bridge, self)
        self.history_panel.recordSelected.connect(self.apply_history_item)
        self.history_panel.imageSelected.connect(self.lightbox_open)

        self.settings_panel = SettingsPanel(self.bridge, self, self)
        self.settings_panel.saved.connect(self._on_settings_saved)

        self.lightbox = LightBox(self)
        self.lightbox.hide()

        self.toast = Toast(self)

    # ---------- 主题 ----------

    def refresh_backdrop(self):
        """窗口句柄就绪后由 MainWindow 调用：按当前主题应用 Acrylic 与圆角描边"""
        self.apply_theme(self.theme)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = PALETTES[self.theme]
        rect = self.rect()
        path = QPainterPath()
        path.addRoundedRect(rect.x() + 0.5, rect.y() + 0.5,
                            rect.width() - 1.0, rect.height() - 1.0,
                            WINDOW_RADIUS, WINDOW_RADIUS)
        if self._backdrop_active:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillPath(path, QColor(*pal["bg"][:3], 1))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        else:
            bg = QColor(*pal["bg"][:3], 255)
            p.fillPath(path, bg)
            raised = QColor(*pal["bg_raised"][:3], 255)
            p.setClipPath(path)
            p.fillRect(rect.x(), rect.y(), rect.width(), 40, raised)
            p.setClipping(False)
        pen = QPen(_qc(pal["line_strong"]))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()

    def apply_theme(self, theme: str):
        self.theme = "light" if theme == "light" else "dark"
        palette = PALETTES[self.theme]

        win = self.window()
        if win is not self and hasattr(win, "apply_backdrop"):
            self._backdrop_active = bool(win.apply_backdrop(self._acrylic_on, palette, self.theme))
        if win is not self and hasattr(win, "update_icon"):
            win.update_icon(self.theme)

        arrow = _make_combo_arrow(palette)
        self.setStyleSheet(build_qss(palette, arrow))

        self.history_panel.set_visual(palette, self._backdrop_active)
        self.settings_panel.set_visual(palette, self._backdrop_active)
        self.lightbox.set_palette(palette)

        normal, hover, checked = palette["t50"], palette["text"], palette["accent"]
        for btn in self.findChildren(IconButton):
            if btn.property("kind") == "primary":
                btn.set_colors(palette["accent_ink"], palette["accent_ink"])
            else:
                btn.set_colors(normal, hover, checked)
        self.titlebar.logo.set_palette(palette)
        self.titlebar.engine_dot.set_palette(palette)
        self.status_dot.set_palette(palette)
        self.grip.set_palette(palette)
        for sw in self.settings_panel.findChildren(Switch):
            sw.set_palette(palette)
        for sb in self.findChildren(StarButton):
            sb.set_palette(palette)

        ph = _qc(palette["t30"])
        text_widgets = [self.input_wrap.edit] + self.settings_panel.findChildren(QLineEdit)
        for w in text_widgets:
            pal = w.palette()
            pal.setColor(QPalette.ColorRole.PlaceholderText, ph)
            w.setPalette(pal)

        self.update()

    def toggle_theme(self):
        self.apply_theme("light" if self.theme == "dark" else "dark")
        self.bridge.saveConfig(json.dumps({"theme": self.theme}))
        self.show_toast("已切换到深色 · 乌木" if self.theme == "dark"
                        else "已切换到浅色 · 宣纸")

    # ---------- 配置 ----------

    def load_config(self):
        try:
            c = json.loads(self.bridge.getConfig() or "{}")
        except Exception:
            c = {}
        engine = c.get("translation_engine", "deepseek")
        self.source_lang = c.get("source_lang", "auto") or "auto"
        self.target_lang = c.get("target_lang", "zh-CN") or "zh-CN"
        self._hk_shot = c.get("hotkey_screenshot", "ctrl+alt+2") or "ctrl+alt+2"
        self._hk_clip = c.get("hotkey_clipboard", "ctrl+alt+3") or "ctrl+alt+3"
        self._hk_sel = c.get("hotkey_selection", "ctrl+alt+1") or "ctrl+alt+1"
        on_top = c.get("always_on_top", True)
        self._acrylic_on = bool(c.get("acrylic_effect", True))

        eng_name = {"deepseek": "OpenAI", "ollama": "Ollama"}.get(engine, engine)
        self.titlebar.engine_name.setText(eng_name)
        self.titlebar.btn_pin.blockSignals(True)
        self.titlebar.btn_pin.setChecked(bool(on_top))
        self.titlebar.btn_pin.blockSignals(False)

        self._set_combo(self.combo_source, self.source_lang)
        self._set_combo(self.combo_target, self.target_lang)
        self._update_hotkey_hints()
        self.settings_panel.load(c)
        self.apply_theme(c.get("theme", "dark"))

    @staticmethod
    def _set_combo(combo: QComboBox, code: str):
        idx = combo.findData(code)
        if idx >= 0:
            combo.blockSignals(True)
            combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def _on_lang_changed(self):
        self.source_lang = self.combo_source.currentData()
        self.target_lang = self.combo_target.currentData()

    def swap_langs(self):
        s, t = self.source_lang, self.target_lang
        if s == "auto":
            self._set_combo(self.combo_source, t)
            self._set_combo(self.combo_target, "zh-CN" if t == "en" else "en")
        else:
            self._set_combo(self.combo_source, t)
            self._set_combo(self.combo_target, s)
        self._on_lang_changed()

    def _update_hotkey_hints(self):
        items = [(self._hk_shot, "截图"), (self._hk_clip, "剪贴板"), (self._hk_sel, "划词")]
        prefixes = [hk.rsplit("+", 1)[0] if "+" in hk else "" for hk, _ in items]
        same = prefixes[0] and prefixes[0] == prefixes[1] == prefixes[2]
        if same:
            text = prefixes[0] + "+" + " · ".join(
                hk.rsplit("+", 1)[-1].upper() + " " + label for hk, label in items)
        else:
            text = " · ".join(f"{hk} {label}" for hk, label in items)
        self.hotkey_hints.setText(text)

    # ---------- 状态 / Toast ----------

    def set_status(self, msg: str, busy: bool = False):
        self.status_text.setText(msg)
        self.status_dot.set_busy(busy)

    def show_loading(self, msg: str):
        self.set_status(msg, True)

    def hide_loading(self):
        self.set_status("就绪", False)

    def show_toast(self, msg: str, error: bool = False):
        self.toast.show_message(msg, error)

    # ---------- 翻译 ----------

    def do_translate(self):
        text = self.input_wrap.edit.toPlainText().strip()
        if not text:
            self.show_toast("请先输入文本或粘贴内容", error=True)
            return
        self._show_result_area()
        self._begin_stream()
        self.show_loading("正在翻译…")
        self.bridge.requestTranslate(text, self.source_lang, self.target_lang)

    def _begin_stream(self):
        self._streaming = True
        self._stream_buf = ""
        self._set_pending(True)

    def _set_pending(self, pending: bool):
        self.result_text.setProperty("pending", pending)
        self.result_text.style().unpolish(self.result_text)
        self.result_text.style().polish(self.result_text)
        if pending:
            self.result_text.setPlainText("翻译中…")
            f = QFont()
            f.setFamilies([])
            self.result_text.setFont(f)
        else:
            self.result_text.setFont(_serif_font())

    def _on_chunk(self, delta: str):
        if not self._streaming:
            return
        if delta == "[已取消]":
            self._streaming = False
            self._set_pending(False)
            self.hide_loading()
            return
        if self.result_text.property("pending"):
            self._set_pending(False)
            self.result_text.clear()
        self._stream_buf += delta
        cursor = self.result_text.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(delta)
        self.result_text.setTextCursor(cursor)
        sb = self.result_text.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_result(self, text: str):
        self._streaming = False
        self.hide_loading()
        self._set_pending(False)
        self.result_text.setPlainText(text)
        self.result_count.setText(f"{len(text)} 字")
        # 追踪当前翻译内容
        self._last_source = self.input_wrap.edit.toPlainText().strip()
        self._last_target = text.strip()
        # 检查收藏状态
        if self._last_source and self._last_target:
            self.bridge.checkFavStatus(self._last_source, self._last_target)

    def _show_result_area(self):
        self.result_area.show()
        self._hide_result_image()
        self.result_count.setText("")
        self._expand_for_result()

    def _expand_for_result(self):
        win = self.window()
        if not self._collapsed and win.height() < 520:
            win.resize(win.width(), 580)

    # ---------- OCR / 文档 ----------

    def select_image(self):
        path = self.bridge.openImageFileDialog()
        if path:
            self.show_loading("正在识别图片文字…")
            self.bridge.startOCR(path)

    def select_document(self):
        path = self.bridge.openFileDialog()
        if path:
            self.show_loading("正在读取文档…")
            self.bridge.parseDocument(path)

    def _on_paste_image(self):
        path = self.bridge.pasteClipboardImage()
        if path:
            self.show_loading("正在识别图片文字…")
            self.bridge.startOCR(path)

    def _on_ocr(self, text: str):
        self.hide_loading()
        if not text or "OCR 识别失败" in text or "错误" in text:
            self.show_toast(text or "识别失败", error=True)
            return
        if "未检测到文字" in text:
            self.show_toast("图片中未检测到文字", error=True)
            return
        self._last_image = ""  # OCR 文本追踪完成，清空旧引用
        self.input_wrap.edit.setPlainText(text)
        self._show_result_area()
        self._begin_stream()
        self.show_loading("正在翻译…")
        self.bridge.requestTranslate(text, self.source_lang, self.target_lang)

    def _on_ocr_image(self, uri: str):
        pix = pixmap_from_data_uri(uri)
        if pix.isNull():
            return
        self._ocr_pix = pix
        thumb = pix.scaledToHeight(120, Qt.TransformationMode.SmoothTransformation)
        max_w = max(100, self.result_area.width() - 4)
        if thumb.width() > max_w:
            thumb = thumb.scaledToWidth(max_w, Qt.TransformationMode.SmoothTransformation)
        self.result_image.setPixmap(thumb)
        self.result_image.setFixedSize(thumb.size())
        self.result_image.show()

    def _hide_result_image(self):
        self.result_image.hide()
        self.result_image.clear()
        self._ocr_pix = QPixmap()

    def _open_result_image(self):
        if not self._ocr_pix.isNull():
            self.lightbox_open(self._ocr_pix)

    def _on_doc_parsed(self, text: str):
        self.hide_loading()
        if not text or text.startswith("错误:"):
            self.show_toast(text or "文档解析失败", error=True)
            return
        self.input_wrap.edit.setPlainText(text)
        self._show_result_area()
        self._begin_stream()
        self.show_loading("正在翻译…")
        self.bridge.requestTranslate(text, self.source_lang, self.target_lang)

    # ---------- 结果操作 ----------

    def copy_result(self):
        text = self.result_text.toPlainText()
        if not text or text == "翻译中…":
            self.show_toast("暂无结果可复制", error=True)
            return
        QGuiApplication.clipboard().setText(text)
        self.btn_copy.setText("已复制")
        self.btn_copy.setProperty("done", True)
        self.btn_copy.style().unpolish(self.btn_copy)
        self.btn_copy.style().polish(self.btn_copy)
        QTimer.singleShot(1400, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.btn_copy.setText("复制")
        self.btn_copy.setProperty("done", False)
        self.btn_copy.style().unpolish(self.btn_copy)
        self.btn_copy.style().polish(self.btn_copy)

    # ---------- 收藏 ----------

    def _on_fav_toggled(self, favorited: bool):
        if not self._last_source or not self._last_target:
            return
        if favorited:
            self.bridge.addFavorite(
                self._last_source, self._last_target,
                self.source_lang, self.target_lang,
                self._last_image,
            )
            self.show_toast("已收藏 ★")
        else:
            self.bridge.removeFavoriteByContent(self._last_source, self._last_target)
            self.show_toast("已取消收藏")

    def reset_all(self):
        self._streaming = False
        self._stream_buf = ""
        self._last_source = ""
        self._last_target = ""
        self._last_image = ""
        self.result_area.hide()
        self._hide_result_image()
        self._set_pending(False)
        self.result_text.clear()
        self.result_count.setText("")
        self.btn_fav.set_favorited(False)
        self.hide_loading()

    # ---------- 历史 ----------

    def apply_history_item(self, rec: dict):
        self.input_wrap.edit.setPlainText(rec.get("source", ""))
        self._show_result_area()
        if rec.get("has_image"):
            self._on_ocr_image(self.bridge.getHistoryImage(rec.get("id", "")))
        self._set_pending(False)
        target = rec.get("target", "")
        self.result_text.setPlainText(target)
        self.result_count.setText(f"{len(target)} 字")

    def lightbox_open(self, pix: QPixmap):
        self.lightbox.open_pixmap(pix)

    # ---------- 窗口控制 ----------

    def toggle_pin(self):
        on_top = self.titlebar.btn_pin.isChecked()
        self.bridge.setAlwaysOnTop(on_top)
        self.show_toast("窗口已置顶" if on_top else "已取消置顶")

    def toggle_collapse(self):
        win = self.window()
        self._collapsed = not self._collapsed
        btn = self.titlebar.btn_collapse
        self.titlebar.setProperty("collapsed", self._collapsed)
        self.titlebar.style().unpolish(self.titlebar)
        self.titlebar.style().polish(self.titlebar)
        if self._collapsed:
            self._expanded_height = win.height()
            self.body.hide()
            self.grip.hide()
            btn.set_icon_name("chevron_up")
            win.setMinimumHeight(40)
            self._animate_height(40, on_finished=lambda: win.setFixedHeight(40))
        else:
            win.setMinimumHeight(40)
            win.setMaximumHeight(16777215)
            self.body.show()
            self.grip.show()
            btn.set_icon_name("chevron_down")
            target = self._expanded_height or 460
            self._animate_height(
                target,
                on_finished=lambda: (win.setMinimumHeight(340),
                                     win.setMaximumHeight(16777215)))

    def _animate_height(self, target_h, on_finished=None):
        win = self.window()
        geo = win.geometry()
        anim = QPropertyAnimation(win, b"geometry", self)
        anim.setDuration(220)
        anim.setStartValue(geo)
        anim.setEndValue(QRect(geo.x(), geo.y(), geo.width(), target_h))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if on_finished:
            anim.finished.connect(on_finished)
        anim.start()
        self._anim = anim

    # ---------- 设置 ----------

    def _on_settings_saved(self):
        self.show_toast("设置已保存")

    # ---------- Bridge 信号 ----------

    def _connect_bridge(self):
        b = self.bridge
        b.translationChunk.connect(self._on_chunk)
        b.translationResult.connect(self._on_result)
        b.ocrResult.connect(self._on_ocr)
        b.ocrImageReady.connect(self._on_ocr_image)
        b.documentParsed.connect(self._on_doc_parsed)
        b.clipboardChanged.connect(self._on_clipboard)
        b.errorOccurred.connect(self._on_error)
        b.configUpdated.connect(self.load_config)
        b.historyUpdated.connect(self._on_history_updated)
        b.favoritesChanged.connect(self._on_favorites_changed)
        b.favStatusReady.connect(self._on_fav_status)

    def _on_clipboard(self, text: str):
        self.input_wrap.edit.setPlainText(text)
        self.do_translate()

    def _on_error(self, msg: str):
        self.hide_loading()
        self.show_toast(msg, error=True)

    def _on_history_updated(self):
        if self.history_panel.isVisible():
            self.history_panel.reload()

    def _on_favorites_changed(self):
        if self.history_panel.isVisible():
            self.history_panel.reload()

    def _on_fav_status(self, favorited: bool):
        self.btn_fav.set_favorited(favorited)

    # ---------- 布局 ----------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        r = self.rect()
        # 覆盖面板不遮挡标题栏，保留拖拽移动能力
        body_rect = r.translated(0, 40)
        body_rect.setHeight(r.height() - 40)
        self.history_panel.setGeometry(body_rect)
        self.settings_panel.setGeometry(body_rect)
        # LightBox 全屏覆盖（图片查看器需要）
        self.lightbox.setGeometry(r)
        self.grip.move(self.width() - self.grip.width() - 6,
                       self.height() - self.grip.height() - 6)
        self.grip.raise_()
        self.toast.raise_()
        self.titlebar.app_name.setVisible(self.width() >= 380)
        self.titlebar.engine_name.setVisible(self.width() >= 330)
