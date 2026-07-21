"""
翻译助手 — 设置面板

引擎选择（OpenAI 兼容 / Ollama）、API 配置、快捷键、行为开关。
"""

import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QColor, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QVBoxLayout, QHBoxLayout, QScrollArea,
)

from ui.theme import _qc, _mono_font, PALETTES, WINDOW_RADIUS, OVERLAY_ALPHA_ACRYLIC
from ui.widgets import IconButton, Switch


class EngCard(QFrame):
    """翻译引擎选择卡片"""

    clicked = Signal()

    def __init__(self, name: str, desc: str, parent=None):
        super().__init__(parent)
        self.setObjectName("engCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)
        n = QLabel(name, self)
        n.setObjectName("engName")
        d = QLabel(desc, self)
        d.setObjectName("engDesc")
        d.setFont(_mono_font())
        lay.addWidget(n)
        lay.addWidget(d)

    def set_selected(self, selected: bool):
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class SettingsPanel(QWidget):
    """设置面板：覆盖全窗"""

    saved = Signal()

    def __init__(self, bridge, main_panel, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsOverlay")
        self.setProperty("class", "overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bridge = bridge
        self.main_panel = main_panel
        self._engine = "deepseek"
        self._palette = PALETTES["dark"]
        self._backdrop_active = False
        self.hide()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 头部
        head = QFrame(self)
        head.setObjectName("panelHead")
        head.setFixedHeight(40)
        head_lay = QHBoxLayout(head)
        head_lay.setContentsMargins(14, 0, 6, 0)
        title = QLabel("SETTINGS", head)
        title.setProperty("class", "microLabel")
        head_lay.addWidget(title)
        head_lay.addStretch(1)
        btn_close = IconButton("close", "", parent=head)
        btn_close.clicked.connect(self.hide)
        head_lay.addWidget(btn_close)
        root.addWidget(head)

        # 表单（可滚动）
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        form = QVBoxLayout(body)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(7)

        def group_label(text):
            lb = QLabel(text, body)
            lb.setProperty("class", "groupLabel")
            form.addWidget(lb)
            return lb

        # 引擎卡片
        group_label("翻译引擎")
        cards = QHBoxLayout()
        cards.setSpacing(7)
        self.card_deepseek = EngCard("OpenAI 兼容", "云端 API", body)
        self.card_ollama = EngCard("Ollama", "本地", body)
        self.card_deepseek.clicked.connect(lambda: self.select_engine("deepseek"))
        self.card_ollama.clicked.connect(lambda: self.select_engine("ollama"))
        cards.addWidget(self.card_deepseek, 1)
        cards.addWidget(self.card_ollama, 1)
        form.addLayout(cards)

        # 云端 API 设置（OpenAI 兼容协议）
        self.ds_group = QWidget(body)
        ds = QVBoxLayout(self.ds_group)
        ds.setContentsMargins(0, 0, 0, 0)
        ds.setSpacing(7)
        # base_url
        lb = QLabel("接口地址", self.ds_group)
        lb.setProperty("class", "groupLabel")
        ds.addWidget(lb)
        self.inp_ds_url = QLineEdit(self.ds_group)
        self.inp_ds_url.setProperty("class", "textInp")
        self.inp_ds_url.setFont(_mono_font())
        self.inp_ds_url.setPlaceholderText("https://api.deepseek.com/v1")
        ds.addWidget(self.inp_ds_url)
        # API key
        lb = QLabel("API KEY", self.ds_group)
        lb.setProperty("class", "groupLabel")
        ds.addWidget(lb)
        key_row = QHBoxLayout()
        key_row.setSpacing(7)
        self.inp_api_key = QLineEdit(self.ds_group)
        self.inp_api_key.setProperty("class", "textInp")
        self.inp_api_key.setFont(_mono_font())
        self.inp_api_key.setPlaceholderText("sk-…")
        self.inp_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_toggle_key = IconButton("eye", "显示 / 隐藏", parent=self.ds_group)
        self.btn_toggle_key.clicked.connect(self._toggle_key_visible)
        key_row.addWidget(self.inp_api_key, 1)
        key_row.addWidget(self.btn_toggle_key)
        ds.addLayout(key_row)
        # model
        lb = QLabel("模型", self.ds_group)
        lb.setProperty("class", "groupLabel")
        ds.addWidget(lb)
        self.inp_ds_model = QLineEdit(self.ds_group)
        self.inp_ds_model.setProperty("class", "textInp")
        self.inp_ds_model.setFont(_mono_font())
        self.inp_ds_model.setPlaceholderText("deepseek-chat")
        ds.addWidget(self.inp_ds_model)
        form.addWidget(self.ds_group)

        # Ollama 设置
        self.ol_group = QWidget(body)
        ol = QVBoxLayout(self.ol_group)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(7)
        for label_text, attr, placeholder in (
            ("服务地址", "inp_ol_url", "http://localhost:11434"),
            ("翻译模型", "inp_ol_translate", "llama3.2"),
        ):
            lb = QLabel(label_text, self.ol_group)
            lb.setProperty("class", "groupLabel")
            ol.addWidget(lb)
            inp = QLineEdit(self.ol_group)
            inp.setProperty("class", "textInp")
            inp.setFont(_mono_font())
            inp.setPlaceholderText(placeholder)
            setattr(self, attr, inp)
            ol.addWidget(inp)
        # OCR 引擎开关（Windows 内置 OCR ↔ Ollama 视觉模型）
        self.sw_ocr_ollama = self._switch_row(ol, self.ol_group, "启用 Ollama OCR")
        hint_ocr = QLabel("关闭使用 Windows 自带 OCR（零配置）；开启使用 Ollama 视觉模型", self.ol_group)
        hint_ocr.setProperty("class", "fieldHint")
        hint_ocr.setWordWrap(True)
        hint_ocr.setIndent(102)
        ol.addWidget(hint_ocr)
        # Ollama OCR 模型（仅开关开启时显示）
        self.ocr_ol_wrap = QWidget(self.ol_group)
        ocr_wrap_lay = QVBoxLayout(self.ocr_ol_wrap)
        ocr_wrap_lay.setContentsMargins(0, 0, 0, 0)
        ocr_wrap_lay.setSpacing(7)
        lb = QLabel("OCR 视觉模型", self.ocr_ol_wrap)
        lb.setProperty("class", "groupLabel")
        ocr_wrap_lay.addWidget(lb)
        self.inp_ol_ocr = QLineEdit(self.ocr_ol_wrap)
        self.inp_ol_ocr.setProperty("class", "textInp")
        self.inp_ol_ocr.setFont(_mono_font())
        self.inp_ol_ocr.setPlaceholderText("qwen3-vl…")
        ocr_wrap_lay.addWidget(self.inp_ol_ocr)
        ol.addWidget(self.ocr_ol_wrap)
        self.ocr_ol_wrap.setVisible(False)
        self.sw_ocr_ollama.toggled.connect(self.ocr_ol_wrap.setVisible)
        form.addWidget(self.ol_group)

        # 快捷键
        lb = QLabel("全局快捷键", body)
        lb.setProperty("class", "groupLabel")
        form.addWidget(lb)
        self.inp_hk_shot = self._field_row(form, body, "截图翻译", "ctrl+alt+2")
        self.inp_hk_clip = self._field_row(form, body, "剪贴板翻译", "ctrl+alt+3")
        self.inp_hk_sel = self._field_row(form, body, "划词翻译", "ctrl+alt+1")

        # 行为开关
        lb = QLabel("行为", body)
        lb.setProperty("class", "groupLabel")
        form.addWidget(lb)
        self.sw_selection = self._switch_row(form, body, "划词翻译")
        self.sw_smart = self._switch_row(form, body, "智能目标语言")
        hint = QLabel("源文已是目标语言时，自动转译为备用语言（英 ⇄ 中）", body)
        hint.setProperty("class", "fieldHint")
        hint.setWordWrap(True)
        hint.setIndent(102)
        form.addWidget(hint)
        self.sw_thinking = self._switch_row(form, body, "思考模式")
        hint2 = QLabel("关闭可大幅加速翻译；启用后模型先推理再翻译，质量略高但明显更慢", body)
        hint2.setProperty("class", "fieldHint")
        hint2.setWordWrap(True)
        hint2.setIndent(102)
        form.addWidget(hint2)
        self.sw_clipboard = self._switch_row(form, body, "剪贴板自动翻译")
        self.sw_ontop = self._switch_row(form, body, "窗口置顶")
        self.sw_acrylic = self._switch_row(form, body, "毛玻璃效果")

        form.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # 底部按钮
        foot = QFrame(self)
        foot.setObjectName("panelFoot")
        foot_lay = QHBoxLayout(foot)
        foot_lay.setContentsMargins(14, 12, 14, 12)
        foot_lay.setSpacing(7)
        btn_cancel = QPushButton("取消", foot)
        btn_cancel.setProperty("kind", "panelBtn")
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save = QPushButton("保存", foot)
        btn_save.setProperty("kind", "panelPrimary")
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        foot_lay.addWidget(btn_cancel, 1)
        foot_lay.addWidget(btn_save, 1)
        root.addWidget(foot)

        btn_cancel.clicked.connect(self.hide)
        btn_save.clicked.connect(self.save)

    def set_visual(self, palette, backdrop_active: bool):
        self._palette = palette
        self._backdrop_active = bool(backdrop_active)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, g, b, a = self._palette["overlay_bg"]
        if self._backdrop_active:
            a = OVERLAY_ALPHA_ACRYLIC
        rect = self.rect()
        path = QPainterPath()
        path.addRoundedRect(rect.x() + 0.5, rect.y() + 0.5,
                            rect.width() - 1.0, rect.height() - 1.0,
                            WINDOW_RADIUS, WINDOW_RADIUS)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, QColor(r, g, b, a))
        p.end()

    def _field_row(self, form, body, name, placeholder):
        row = QHBoxLayout()
        row.setSpacing(10)
        lb = QLabel(name, body)
        lb.setProperty("class", "fieldName")
        lb.setFixedWidth(92)
        inp = QLineEdit(body)
        inp.setProperty("class", "textInp")
        inp.setFont(_mono_font())
        inp.setPlaceholderText(placeholder)
        row.addWidget(lb)
        row.addWidget(inp, 1)
        form.addLayout(row)
        return inp

    def _switch_row(self, form, body, name):
        row = QHBoxLayout()
        row.setSpacing(10)
        lb = QLabel(name, body)
        lb.setProperty("class", "fieldName")
        lb.setFixedWidth(92)
        sw = Switch(False, body)
        row.addWidget(lb)
        row.addWidget(sw)
        row.addStretch(1)
        form.addLayout(row)
        return sw

    def _toggle_key_visible(self):
        if self.inp_api_key.echoMode() == QLineEdit.EchoMode.Password:
            self.inp_api_key.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.inp_api_key.setEchoMode(QLineEdit.EchoMode.Password)

    def select_engine(self, engine: str):
        self._engine = engine
        self.card_deepseek.set_selected(engine == "deepseek")
        self.card_ollama.set_selected(engine == "ollama")
        self.ds_group.setVisible(engine == "deepseek")
        self.ol_group.setVisible(engine == "ollama")

    def load(self, c: dict):
        self.select_engine(c.get("translation_engine", "deepseek"))
        self.inp_ds_url.setText(c.get("deepseek_base_url", "https://api.deepseek.com/v1") or "")
        self.inp_api_key.setText(c.get("deepseek_api_key", "") or "")
        self.inp_ds_model.setText(c.get("deepseek_model", "deepseek-chat") or "")
        self.inp_ol_url.setText(c.get("ollama_base_url", "http://localhost:11434") or "")
        self.inp_ol_translate.setText(c.get("ollama_translate_model", "llama3.2") or "")
        self.inp_ol_ocr.setText(c.get("ollama_ocr_model", "") or "")
        self.inp_hk_shot.setText(c.get("hotkey_screenshot", "ctrl+alt+2") or "")
        self.inp_hk_clip.setText(c.get("hotkey_clipboard", "ctrl+alt+3") or "")
        self.inp_hk_sel.setText(c.get("hotkey_selection", "ctrl+alt+1") or "")
        self.sw_selection.setChecked(c.get("selection_translate", True))
        self.sw_smart.setChecked(c.get("smart_target", True))
        self.sw_thinking.setChecked(c.get("enable_thinking", False))
        self.sw_clipboard.setChecked(bool(c.get("clipboard_auto", False)))
        self.sw_ontop.setChecked(c.get("always_on_top", True))
        self.sw_acrylic.setChecked(c.get("acrylic_effect", True))
        # OCR 引擎开关
        ocr_ollama = c.get("ocr_engine", "windows") == "ollama"
        self.sw_ocr_ollama.setChecked(ocr_ollama)
        self.ocr_ol_wrap.setVisible(ocr_ollama)

    def save(self):
        c = {
            "translation_engine": self._engine,
            "deepseek_base_url": self.inp_ds_url.text(),
            "deepseek_api_key": self.inp_api_key.text(),
            "deepseek_model": self.inp_ds_model.text(),
            "ollama_base_url": self.inp_ol_url.text(),
            "ollama_translate_model": self.inp_ol_translate.text(),
            "ollama_ocr_model": self.inp_ol_ocr.text(),
            "hotkey_screenshot": self.inp_hk_shot.text(),
            "hotkey_clipboard": self.inp_hk_clip.text(),
            "hotkey_selection": self.inp_hk_sel.text(),
            "selection_translate": self.sw_selection.isChecked(),
            "smart_target": self.sw_smart.isChecked(),
            "enable_thinking": self.sw_thinking.isChecked(),
            "acrylic_effect": self.sw_acrylic.isChecked(),
            "ocr_engine": "ollama" if self.sw_ocr_ollama.isChecked() else "windows",
            "source_lang": self.main_panel.source_lang,
            "target_lang": self.main_panel.target_lang,
        }
        self.bridge.saveConfig(json.dumps(c, ensure_ascii=False))
        self.bridge.setClipboardAutoMode(self.sw_clipboard.isChecked())
        self.bridge.setAlwaysOnTop(self.sw_ontop.isChecked())
        self.hide()
        self.saved.emit()

    def show_panel(self):
        self.show()
        self.raise_()
