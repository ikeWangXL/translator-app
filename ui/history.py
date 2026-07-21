"""
翻译助手 — 翻译历史面板

HistoryItem（单条记录）+ HistoryPanel（全窗覆盖列表）。
"""

import json
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QColor, QPixmap, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QScrollArea,
)

from ui.theme import _qc, _mono_font, PALETTES, WINDOW_RADIUS, OVERLAY_ALPHA_ACRYLIC
from ui.icons import pixmap_from_data_uri
from ui.widgets import IconButton, ClickableLabel


def _fmt_time(ts: int) -> str:
    d = time.localtime(ts)
    now = time.localtime()
    hm = time.strftime("%H:%M", d)
    if (d.tm_year, d.tm_mon, d.tm_mday) == (now.tm_year, now.tm_mon, now.tm_mday):
        return hm
    return f"{d.tm_mon}-{d.tm_mday} {hm}"


class HistoryItem(QFrame):
    """单条历史记录：缩略图（可选）+ 译文 + 原文 + 元信息"""

    recordClicked = Signal(dict)
    imageClicked = Signal(QPixmap)

    def __init__(self, rec: dict, thumb: QPixmap, parent=None):
        super().__init__(parent)
        self.setObjectName("hItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rec = rec
        self._thumb = thumb

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(10)

        if not thumb.isNull():
            img = ClickableLabel(self)
            img.setObjectName("hThumb")
            img.setFixedSize(56, 56)
            img.setToolTip("点击查看大图")
            scaled = thumb.scaled(56, 56,
                                  Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
            img.setPixmap(scaled)
            img.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img.clicked.connect(lambda: self.imageClicked.emit(self._thumb))
            lay.addWidget(img)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        target = QLabel(rec.get("target", ""), self)
        target.setObjectName("hTarget")
        target.setWordWrap(True)
        fm = target.fontMetrics()
        target.setMaximumHeight(fm.lineSpacing() * 3)
        source = QLabel(rec.get("source", ""), self)
        source.setObjectName("hSource")
        meta = QLabel(
            f"{_fmt_time(rec.get('ts', 0))} · {rec.get('source_lang', '')} → {rec.get('target_lang', '')}",
            self,
        )
        meta.setObjectName("hMeta")
        meta.setFont(_mono_font())
        texts.addWidget(target)
        texts.addWidget(source)
        texts.addWidget(meta)
        lay.addLayout(texts, 1)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.recordClicked.emit(self._rec)
        super().mouseReleaseEvent(event)


class HistoryPanel(QWidget):
    """历史面板：覆盖全窗"""

    recordSelected = Signal(dict)
    imageSelected = Signal(QPixmap)

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("historyOverlay")
        self.setProperty("class", "overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bridge = bridge
        self._palette = PALETTES["dark"]
        self._backdrop_active = False
        self.hide()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # 头部
        head = QFrame(self)
        head.setObjectName("panelHead")
        head.setFixedHeight(40)
        head_lay = QHBoxLayout(head)
        head_lay.setContentsMargins(14, 0, 6, 0)
        head_lay.setSpacing(6)
        title = QLabel("HISTORY", head)
        title.setProperty("class", "microLabel")
        head_lay.addWidget(title)
        head_lay.addStretch(1)
        self.btn_clear = IconButton("trash", "清空全部历史", size=0,
                                    icon_px=13, kind="mini", text="清空", parent=head)
        self.btn_clear.setFixedHeight(24)
        self.btn_close = IconButton("close", "", parent=head)
        head_lay.addWidget(self.btn_clear)
        head_lay.addWidget(self.btn_close)
        lay.addWidget(head)

        # 列表
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_container = QWidget()
        self.list_lay = QVBoxLayout(self.list_container)
        self.list_lay.setContentsMargins(6, 6, 6, 6)
        self.list_lay.setSpacing(0)
        self.list_lay.addStretch(1)
        self.scroll.setWidget(self.list_container)
        lay.addWidget(self.scroll, 1)

        self.btn_clear.clicked.connect(self.clear_all)
        self.btn_close.clicked.connect(self.hide)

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

    def reload(self):
        while self.list_lay.count() > 1:
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        try:
            records = json.loads(self.bridge.getHistory() or "[]")
        except Exception:
            records = []

        if not records:
            empty = QLabel("暂无翻译历史", self.list_container)
            empty.setObjectName("hEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_lay.insertWidget(0, empty)
            return

        for rec in records:
            thumb = QPixmap()
            if rec.get("has_image"):
                thumb = pixmap_from_data_uri(self.bridge.getHistoryImage(rec.get("id", "")))
            item = HistoryItem(rec, thumb, self.list_container)
            item.recordClicked.connect(self._on_record)
            item.imageClicked.connect(self.imageSelected.emit)
            self.list_lay.insertWidget(self.list_lay.count() - 1, item)

    def _on_record(self, rec: dict):
        self.recordSelected.emit(rec)
        self.hide()

    def clear_all(self):
        self.bridge.clearHistory()
        self.reload()
        panel = self.parentWidget()
        if hasattr(panel, "show_toast"):
            panel.show_toast("历史已清空")

    def show_panel(self):
        self.reload()
        self.show()
        self.raise_()
