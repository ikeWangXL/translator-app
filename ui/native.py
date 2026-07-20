"""
翻译助手 — 原生 Qt UI（Qt Widgets + QSS）

以原生控件复刻原 HTML UI（已随 WebEngine 一起移除）：
- 双主题「纸与墨」：深色「乌木」 / 浅色「宣纸」
- 翻译主页、历史面板、设置面板、图片查看器（Lightbox）、Toast
- 无边框窗口：自定义标题栏拖拽、折叠/展开、右下角缩放抓手

前端消失后，本模块直接调用 backend.bridge.Bridge 的方法，
并通过 Qt 信号槽接收异步结果（翻译流式增量 / OCR / 文档解析等）。
"""

import base64
import json
import tempfile
import time
from pathlib import Path
from string import Template

from PySide6.QtCore import (
    Qt, QTimer, Signal, QByteArray, QRect, QSize, QPoint,
    QPropertyAnimation, QEasingCurve,
)
from PySide6.QtGui import (
    QIcon, QPixmap, QPainter, QColor, QFont, QCursor, QPen, QKeySequence,
    QGuiApplication, QPalette, QPainterPath,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QComboBox, QPlainTextEdit,
    QLineEdit, QScrollArea, QVBoxLayout, QHBoxLayout, QSizePolicy,
    QButtonGroup,
)

from config import LANGUAGES
from utils import logger


# ============================================================
# 主题调色板
# ============================================================

def _c(r, g, b, a=255):
    return (r, g, b, a)


PALETTES = {
    "dark": {
        "bg": _c(0x27, 0x1A, 0x10),
        "bg_raised": _c(0x32, 0x22, 0x18),
        "overlay_bg": _c(39, 26, 16, 245),
        "line": _c(247, 241, 227, 23),
        "line_strong": _c(247, 241, 227, 43),
        "text": _c(247, 241, 227),
        "t70": _c(247, 241, 227, 178),
        "t50": _c(247, 241, 227, 128),
        "t30": _c(247, 241, 227, 82),
        "accent": _c(0xF4, 0xCB, 0x80),
        "accent_hi": _c(0xF9, 0xDA, 0xA0),
        "accent_soft": _c(244, 203, 128, 33),
        "accent_line": _c(244, 203, 128, 115),
        "accent_ink": _c(0x2A, 0x16, 0x0D),
        "danger": _c(0xE8, 0x84, 0x6E),
        "btn_face": _c(247, 241, 227, 13),
        "btn_face_hi": _c(247, 241, 227, 26),
        "btn_hairline": _c(247, 241, 227, 26),
        "toast_bg": _c(0x1C, 0x13, 0x0C),
        "toast_text": _c(247, 241, 227),
        "toast_line": _c(247, 241, 227, 41),
        "lightbox_bg": _c(12, 8, 5, 238),
        "lb_hint": _c(247, 241, 227, 115),
        "selection": _c(244, 203, 128, 77),
        "arrow_line": _c(247, 241, 227, 128),
    },
    "light": {
        "bg": _c(0xFA, 0xF9, 0xF5),
        "bg_raised": _c(0xF0, 0xEE, 0xE6),
        "overlay_bg": _c(250, 249, 245, 245),
        "line": _c(41, 38, 31, 26),
        "line_strong": _c(41, 38, 31, 51),
        "text": _c(0x29, 0x26, 0x1F),
        "t70": _c(41, 38, 31, 178),
        "t50": _c(41, 38, 31, 133),
        "t30": _c(41, 38, 31, 87),
        "accent": _c(0xD9, 0x77, 0x57),
        "accent_hi": _c(0xE0, 0x86, 0x63),
        "accent_soft": _c(217, 119, 87, 31),
        "accent_line": _c(217, 119, 87, 128),
        "accent_ink": _c(0xFA, 0xF9, 0xF5),
        "danger": _c(0xC1, 0x4A, 0x34),
        "btn_face": _c(41, 38, 31, 10),
        "btn_face_hi": _c(41, 38, 31, 20),
        "btn_hairline": _c(41, 38, 31, 31),
        "toast_bg": _c(0x29, 0x26, 0x1F),
        "toast_text": _c(247, 241, 227),
        "toast_line": _c(247, 241, 227, 41),
        "lightbox_bg": _c(12, 8, 5, 238),
        "lb_hint": _c(247, 241, 227, 115),
        "selection": _c(217, 119, 87, 66),
        "arrow_line": _c(41, 38, 31, 133),
    },
}

MONO_FAMILIES = ["Cascadia Mono", "JetBrains Mono", "Consolas", "Courier New"]
SERIF_FAMILIES = ["Georgia", "Times New Roman", "Songti SC", "SimSun", "serif"]

# 窗口圆角半径与毛玻璃透明度
WINDOW_RADIUS = 8  # 与 Win11 DWM 圆角偏好（8px@100%）一致，Acrylic 裁剪与描边对齐
# 单层毛玻璃模型（同网页 backdrop-filter + 一层半透明背景）：
# Acrylic 激活时 Qt 不画窗口底色，颜色+模糊全由 DWM Acrylic tint 一层提供。
# tint alpha 即染色浓度：0x80 ≈ 50% 染色 / 50% 透出。
TINT_ALPHA = {"dark": 0x80, "light": 0x80}    # DWM Acrylic tint alpha
# 覆盖面板（历史/设置）底色 alpha
OVERLAY_ALPHA_ACRYLIC = 240


def _qss(c):
    r, g, b, a = c
    if a >= 255:
        return f"#{r:02x}{g:02x}{b:02x}"
    return f"rgba({r},{g},{b},{a})"


def _qc(c):
    return QColor(c[0], c[1], c[2], c[3])


def _mono_font(size_px=None):
    f = QFont()
    f.setFamilies(MONO_FAMILIES)
    return f


def _serif_font():
    f = QFont()
    f.setFamilies(SERIF_FAMILIES)
    return f


# ============================================================
# SVG 图标（沿用原 HTML UI 的 path 数据）
# ============================================================

ICONS = {
    "pin": '<path d="M9.5 2.5 13.5 6.5 12 8 11 7 8.5 9.5 9 13 8 14 6 11 3.5 13.5 2.5 12.5 5 10 2 8 3 7 6.5 7.5 9 5 8 4Z" fill="currentColor"/>',
    "theme": '<circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M8 2.5a5.5 5.5 0 0 1 0 11Z" fill="currentColor"/>',
    "history": '<g fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.5 1.8"/></g>',
    "settings": '<g fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="8" cy="8" r="2.2"/><path d="M8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M12.4 3.6l-1.2 1.2M4.8 11.2l-1.2 1.2"/></g>',
    "chevron_down": '<path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    "chevron_up": '<path d="M4 10l4-4 4 4" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    "close": '<path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    "swap": '<path d="M4.5 6.5h8M10 4l2.5 2.5L10 9M11.5 9.5h-8M6 7 3.5 9.5 6 12" fill="none" stroke="currentColor" stroke-width="1.5"/>',
    "shot": '<g fill="none" stroke="currentColor" stroke-width="1.4"><path d="M5 2H3a1 1 0 0 0-1 1v2M11 2h2a1 1 0 0 1 1 1v2M5 14H3a1 1 0 0 1-1-1v-2M11 14h2a1 1 0 0 0 1-1v-2"/><circle cx="8" cy="8" r="2.4"/></g>',
    "image": '<g fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="2.5" width="12" height="11" rx="1.5"/><circle cx="5.5" cy="6" r="1.2"/><path d="M2 11.5 6 8l3 2.5L11.5 8 14 10.5"/></g>',
    "doc": '<g fill="none" stroke="currentColor" stroke-width="1.4"><path d="M4 1.5h5.5L12 4v10.5H4Z"/><path d="M9.5 1.5V4H12M6 7h4M6 9.5h4M6 12h2.5"/></g>',
    "arrow": '<path d="M2.5 8h10M9 4.5 12.5 8 9 11.5" fill="none" stroke="currentColor" stroke-width="1.6"/>',
    "copy": '<g fill="none" stroke="currentColor" stroke-width="1.4"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 3.5v-1h-8v8h1"/></g>',
    "trash": '<path d="M2.5 4h11M6.5 4V2.5h3V4M4 4l.7 9.5h6.6L12 4M6.8 6.5v4M9.2 6.5v4" fill="none" stroke="currentColor" stroke-width="1.4"/>',
    "eye": '<g fill="none" stroke="currentColor" stroke-width="1.4"><path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z"/><circle cx="8" cy="8" r="1.8"/></g>',
    "grip": '<path d="M12 4v8H4M12 8v4H8" fill="none" stroke="currentColor" stroke-width="1.4"/>',
}


def render_icon(svg_inner: str, color, px: int = 15) -> QIcon:
    """将内联 SVG（含 currentColor）渲染为 QIcon

    注意：QtSvg 不支持 stroke="rgba(...)"（fill 支持，stroke 会渲染为空），
    因此先用不透明白色渲染，再用 CompositionMode_SourceIn 整体着色，
    这样填充/描边图标都能正确带透明度着色。
    """
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        + svg_inner.replace("currentColor", "#ffffff")
        + "</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2
    pix = QPixmap(px * dpr, px * dpr)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    # 用目标颜色（含 alpha）给已渲染的白色图形着色
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pix.rect(), _qc(color))
    painter.end()
    pix.setDevicePixelRatio(dpr)
    return QIcon(pix)


def pixmap_from_data_uri(uri: str) -> QPixmap:
    """data URI → QPixmap（用于 OCR 回显图与历史缩略图）"""
    if not uri or "," not in uri:
        return QPixmap()
    try:
        data = base64.b64decode(uri.split(",", 1)[1])
        pix = QPixmap()
        pix.loadFromData(data)
        return pix
    except Exception:
        return QPixmap()


# ============================================================
# QSS
# ============================================================

_QSS_TEMPLATE = Template(r"""
/* ---------- 基础 ---------- */
/* appRoot / 标题栏 / 覆盖面板的底色由各自 paintEvent 以圆角路径绘制，
   QSS 背景保持透明，避免直角色块露出圆角外 */
QWidget#appRoot { background: transparent; }
QWidget { color: $text; }
QLabel { background: transparent; border: none; }
QToolTip { background: $toast_bg; color: $toast_text; border: 1px solid $line_strong; padding: 4px 8px; }

/* 细滑滚动条 */
QScrollBar:vertical { width: 5px; background: transparent; margin: 0; }
QScrollBar:horizontal { height: 5px; background: transparent; margin: 0; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: $t30; border-radius: 2px; min-height: 20px; min-width: 20px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: $t50; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ---------- 标题栏 ---------- */
QWidget#titlebar {
    background: transparent;
    border-bottom: 1px solid $line;
}
/* 折叠时窗口只剩标题栏高度，底边线会戳出圆角外，需隐藏 */
QWidget#titlebar[collapsed="true"] { border-bottom: none; }
QLabel#appName {
    font-size: 10px; font-weight: bold; color: $t50;
}
QFrame#engineChip {
    border: 1px solid $line; border-radius: 12px; background: $btn_face;
}
QLabel#engineName { font-size: 11px; color: $t70; }

QPushButton[kind="tb"] {
    border: none; border-radius: 6px; background: transparent; color: $t50;
    padding: 0;
}
QPushButton[kind="tb"]:hover { background: $btn_face_hi; color: $text; }
QPushButton[kind="tb"]:checked { color: $accent; }

/* ---------- 语言栏 ---------- */
QComboBox#langSelect {
    min-height: 34px; max-height: 34px;
    padding: 0 26px 0 11px;
    border: 1px solid $line; border-radius: 6px;
    background: $btn_face; color: $text; font-size: 13px;
}
QComboBox#langSelect:hover, QComboBox#langSelect:focus {
    border-color: $line_strong; background: $btn_face_hi;
}
QComboBox#langSelect::drop-down { border: none; width: 24px; }
QComboBox#langSelect::down-arrow { image: url($arrow_img); width: 7px; height: 7px; }
QComboBox QAbstractItemView {
    background: $bg_raised; color: $text;
    border: 1px solid $line_strong;
    selection-background-color: $accent_soft; selection-color: $text;
    outline: none; padding: 4px;
}
QPushButton#swapBtn {
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
    border: 1px solid $line; border-radius: 6px; background: transparent; color: $t50;
}
QPushButton#swapBtn:hover { background: $btn_face_hi; color: $text; }

/* ---------- 输入区 ---------- */
QFrame#inputWrap {
    border: 1px solid $line; border-radius: 6px; background: $btn_face;
}
QFrame#inputWrap[focus="true"] { border-color: $accent_line; }
QPlainTextEdit#mainInput {
    border: none; background: transparent; color: $text; font-size: 14px;
    selection-background-color: $selection;
}
QLabel#inputCount { font-size: 11px; color: $t30; }

/* ---------- 操作按钮 ---------- */
QPushButton[kind="btn"] {
    min-height: 36px; max-height: 36px;
    border: 1px solid $btn_hairline; border-radius: 6px;
    background: $btn_face; color: $t70; font-size: 13px; padding: 0 8px;
}
QPushButton[kind="btn"]:hover {
    background: $btn_face_hi; color: $text; border-color: $line_strong;
}
QPushButton[kind="primary"] {
    min-height: 36px; max-height: 36px;
    border: none; border-radius: 6px;
    background: $accent; color: $accent_ink; font-size: 13px; font-weight: bold;
    padding: 0 8px;
}
QPushButton[kind="primary"]:hover { background: $accent_hi; }

/* ---------- 状态行 ---------- */
QLabel#statusText { font-size: 12px; color: $t50; }
QLabel#hotkeyHints { font-size: 10px; color: $t30; }

/* ---------- 结果区 ---------- */
QLabel[class="microLabel"] { font-size: 11px; font-weight: bold; color: $t50; }
QLabel#resultCount { font-size: 11px; color: $t30; }
QPushButton[kind="mini"] {
    min-height: 24px; max-height: 24px; padding: 0 9px;
    border: 1px solid $line; border-radius: 6px;
    background: transparent; color: $t50; font-size: 11px;
}
QPushButton[kind="mini"]:hover {
    background: $btn_face_hi; color: $text; border-color: $line_strong;
}
QPushButton[kind="mini"][done="true"] { color: $accent; border-color: $accent_line; }
QPlainTextEdit#resultText {
    border: none; background: transparent; color: $text; font-size: 16px;
    selection-background-color: $selection;
}
QPlainTextEdit#resultText[pending="true"] { color: $t50; }
QLabel#resultImage {
    border: 1px solid $line; border-radius: 6px; background: transparent;
}

/* ---------- 面板（历史 / 设置） ---------- */
#historyOverlay, #settingsOverlay { background: transparent; }
QFrame#panelHead { border-bottom: 1px solid $line; background: transparent; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QFrame#panelFoot { border-top: 1px solid $line; background: transparent; }
QPushButton[kind="panelBtn"] {
    min-height: 32px; max-height: 32px;
    border: 1px solid $btn_hairline; border-radius: 6px;
    background: $btn_face; color: $t70; font-size: 13px; padding: 0 8px;
}
QPushButton[kind="panelBtn"]:hover {
    background: $btn_face_hi; color: $text; border-color: $line_strong;
}
QPushButton[kind="panelPrimary"] {
    min-height: 32px; max-height: 32px;
    border: none; border-radius: 6px;
    background: $accent; color: $accent_ink; font-size: 13px; font-weight: bold;
    padding: 0 8px;
}
QPushButton[kind="panelPrimary"]:hover { background: $accent_hi; }

/* ---------- 设置 ---------- */
QLabel[class="groupLabel"] { font-size: 11px; font-weight: bold; color: $t50; }
QFrame#engCard {
    border: 1px solid $line; border-radius: 6px; background: $btn_face;
}
QFrame#engCard:hover { border-color: $line_strong; }
QFrame#engCard[selected="true"] { border-color: $accent_line; background: $accent_soft; }
QLabel#engName { font-size: 13px; font-weight: bold; color: $text; }
QLabel#engDesc { font-size: 11px; color: $t30; }
QLineEdit[class="textInp"] {
    min-height: 34px; max-height: 34px; padding: 0 11px;
    border: 1px solid $line; border-radius: 6px;
    background: $btn_face; color: $text; font-size: 13px;
    selection-background-color: $selection;
}
QLineEdit[class="textInp"]:focus { border-color: $accent_line; }
QLabel[class="fieldName"] { font-size: 13px; color: $t70; }
QLabel[class="fieldHint"] { font-size: 11px; color: $t50; }

/* ---------- 历史 ---------- */
QLabel#hEmpty { font-size: 13px; color: $t30; }
QFrame#hItem { border-bottom: 1px solid $line; border-radius: 6px; }
QFrame#hItem:hover { background: $btn_face; }
QLabel#hThumb { border: 1px solid $line; border-radius: 5px; }
QLabel#hTarget { font-size: 14px; color: $text; }
QLabel#hSource { font-size: 12px; color: $t50; }
QLabel#hMeta { font-size: 10px; color: $t30; }

/* ---------- Toast ---------- */
QLabel#toast {
    background: $toast_bg; color: $toast_text;
    border: 1px solid $toast_line; border-radius: 6px;
    padding: 8px 14px; font-size: 13px;
}
QLabel#toast[error="true"] { border-color: $danger; color: $danger; }

/* ---------- 图片查看器 ---------- */
QLabel#lbHint { font-size: 11px; color: $lb_hint; background: transparent; }
""")


def build_qss(palette: dict, arrow_img: str) -> str:
    mapping = {k: _qss(v) for k, v in palette.items()}
    mapping["arrow_img"] = arrow_img
    return _QSS_TEMPLATE.substitute(mapping)


def _make_combo_arrow(palette: dict) -> str:
    """生成下拉箭头 PNG（QSS image 需要文件路径），返回文件路径"""
    path = Path(tempfile.gettempdir()) / "translator-app"
    path.mkdir(parents=True, exist_ok=True)
    name = "combo_arrow_dark.png" if palette is PALETTES["dark"] else "combo_arrow_light.png"
    file = path / name
    if not file.exists():
        pix = QPixmap(28, 28)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(_qc(palette["arrow_line"]))
        pen.setWidthF(2.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(8, 11, 14, 17)
        painter.drawLine(14, 17, 20, 11)
        painter.end()
        pix.save(str(file), "PNG")
    return str(file).replace("\\", "/")


# ============================================================
# 基础小控件
# ============================================================

class IconButton(QPushButton):
    """SVG 图标按钮：悬停 / 选中时重绘图标颜色（模拟 currentColor）"""

    def __init__(self, icon_name: str, tooltip: str = "", size: int = 28,
                 icon_px: int = 15, checkable: bool = False,
                 kind: str = "tb", text: str = "", parent=None):
        super().__init__(text, parent)
        self._icon_name = icon_name
        self._icon_px = icon_px
        self._hover = False
        self._colors = {
            "normal": PALETTES["dark"]["t50"],
            "hover": PALETTES["dark"]["text"],
            "checked": PALETTES["dark"]["accent"],
        }
        self.setProperty("kind", kind)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)
        if size:
            self.setFixedSize(size, size)
        self.setCheckable(checkable)
        if text and icon_name:
            self.setIconSize(QSize(icon_px, icon_px))
        self.toggled.connect(self._refresh_icon)
        self._refresh_icon()

    def set_colors(self, normal, hover, checked=None):
        self._colors["normal"] = normal
        self._colors["hover"] = hover
        if checked is not None:
            self._colors["checked"] = checked
        self._refresh_icon()

    def set_icon_name(self, name: str):
        self._icon_name = name
        self._refresh_icon()

    def _refresh_icon(self):
        if not self._icon_name:
            return
        if self.isCheckable() and self.isChecked():
            color = self._colors["checked"]
        elif self._hover:
            color = self._colors["hover"]
        else:
            color = self._colors["normal"]
        self.setIcon(render_icon(ICONS[self._icon_name], color, self._icon_px))

    def enterEvent(self, event):
        self._hover = True
        self._refresh_icon()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self._refresh_icon()
        super().leaveEvent(event)


class DiamondLogo(QWidget):
    """标题栏菱形标记"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._color = _qc(PALETTES["dark"]["accent"])

    def set_palette(self, palette):
        self._color = _qc(palette["accent"])
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(5, 5)
        p.rotate(45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawRoundedRect(-3, -3, 6, 6, 1, 1)
        p.end()


class StatusDot(QWidget):
    """状态圆点：忙碌时闪烁"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(6, 6)
        self._color = _qc(PALETTES["dark"]["accent"])
        self._dim = False
        self._timer = QTimer(self)
        self._timer.setInterval(550)
        self._timer.timeout.connect(self._blink)

    def set_palette(self, palette):
        self._color = _qc(palette["accent"])
        self.update()

    def set_busy(self, busy: bool):
        if busy:
            self._timer.start()
        else:
            self._timer.stop()
            self._dim = False
            self.update()

    def _blink(self):
        self._dim = not self._dim
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self._color)
        if self._dim:
            c.setAlpha(40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(0, 0, 6, 6)
        p.end()


class Switch(QWidget):
    """iOS 风格开关（自绘，模拟原 HTML .switch）"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(36, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._checked = bool(checked)
        self._track_on = PALETTES["dark"]["accent"]
        self._track_off = PALETTES["dark"]["line_strong"]
        self._knob_on = PALETTES["dark"]["accent_ink"]
        self._knob_off = PALETTES["dark"]["t70"]

    def set_palette(self, palette):
        self._track_on = palette["accent"]
        self._track_off = palette["line_strong"]
        self._knob_on = palette["accent_ink"]
        self._knob_off = palette["t70"]
        self.update()

    def isChecked(self):
        return self._checked

    def setChecked(self, checked: bool):
        checked = bool(checked)
        if checked != self._checked:
            self._checked = checked
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = _qc(self._track_on if self._checked else self._track_off)
        knob = _qc(self._knob_on if self._checked else self._knob_off)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(0, 0, 36, 20, 10, 10)
        p.setBrush(knob)
        x = 18 if self._checked else 2
        p.drawEllipse(x, 2, 16, 16)
        p.end()


class ClickableLabel(QLabel):
    """可点击的 QLabel（历史缩略图 / 结果回显图）"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class Toast(QLabel):
    """画签式 Toast：底部居中，2.5s 自动消失"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, error: bool = False):
        self.setProperty("error", bool(error))
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(text)
        parent = self.parentWidget()
        max_w = int(parent.width() * 0.86) if parent else 320
        self.setMaximumWidth(max_w)
        self.adjustSize()
        if self.width() > max_w:
            self.setFixedWidth(max_w)
            self.adjustSize()
        if parent:
            self.move((parent.width() - self.width()) // 2,
                      parent.height() - self.height() - 14)
        self.show()
        self.raise_()
        self._timer.start(2500)


class InputEdit(QPlainTextEdit):
    """主输入框：Ctrl+Enter 翻译；Ctrl+V 粘贴图片时触发 OCR"""

    translateRequested = Signal()
    imagePasteRequested = Signal()

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.translateRequested.emit()
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            md = QGuiApplication.clipboard().mimeData()
            if md is not None and md.hasImage():
                self.imagePasteRequested.emit()
                return
        super().keyPressEvent(event)


class InputWrap(QFrame):
    """输入区容器：右下角字数统计（覆盖在输入框上）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("inputWrap")
        self.edit = InputEdit(self)
        self.edit.setObjectName("mainInput")
        self.edit.setPlaceholderText("输入文本，或 Ctrl+V 粘贴文字 / 图片…")
        self.edit.setViewportMargins(10, 10, 11, 22)  # 底部留白给字数统计
        self.count = QLabel("0", self)
        self.count.setObjectName("inputCount")
        self.count.setFont(_mono_font())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.edit)
        self.edit.textChanged.connect(self._update_count)
        # 输入框聚焦时容器加高亮描边
        self.edit.installEventFilter(self)

    def _update_count(self):
        self.count.setText(str(len(self.edit.toPlainText())))
        self.count.adjustSize()

    def eventFilter(self, obj, event):
        if obj is self.edit:
            if event.type() == event.Type.FocusIn:
                self.setProperty("focus", True)
                self.style().unpolish(self)
                self.style().polish(self)
            elif event.type() == event.Type.FocusOut:
                self.setProperty("focus", False)
                self.style().unpolish(self)
                self.style().polish(self)
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.count.move(self.width() - self.count.width() - 10,
                        self.height() - self.count.height() - 7)
        self.count.raise_()


class ResizeGrip(QWidget):
    """右下角缩放抓手"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setToolTip("拖拽调整大小")
        self._start = None
        self._color = PALETTES["dark"]["t30"]
        self._hover_color = PALETTES["dark"]["t70"]
        self._hover = False

    def set_palette(self, palette):
        self._color = palette["t30"]
        self._hover_color = palette["t70"]
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = (event.globalPosition().toPoint(), self.window().size())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._start and event.buttons() & Qt.MouseButton.LeftButton:
            start_pos, start_size = self._start
            delta = event.globalPosition().toPoint() - start_pos
            win = self.window()
            w = max(win.minimumWidth(), start_size.width() + delta.x())
            h = max(win.minimumHeight(), start_size.height() + delta.y())
            win.resize(w, h)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._start = None
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(_qc(self._hover_color if self._hover else self._color))
        pen.setWidthF(1.4)
        p.setPen(pen)
        # 对应 SVG: M12 4v8H4  M12 8v4H8（viewBox 14）
        sx = self.width() / 14.0
        sy = self.height() / 14.0
        def pt(x, y):
            return QPoint(int(x * sx), int(y * sy))
        p.drawLine(pt(12, 4), pt(12, 12))
        p.drawLine(pt(12, 12), pt(4, 12))
        p.drawLine(pt(12, 8), pt(12, 12))
        p.drawLine(pt(12, 12), pt(8, 12))
        p.end()


# ============================================================
# 标题栏
# ============================================================

class TitleBar(QWidget):
    """自定义标题栏：拖拽移动窗口，双击折叠"""

    collapseToggled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setFixedHeight(40)
        # 普通 QWidget 默认不绘制样式表背景，必须打开此属性
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._drag_offset = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 6, 0)
        lay.setSpacing(4)

        self.logo = DiamondLogo(self)
        lay.addWidget(self.logo)
        lay.addSpacing(4)

        self.app_name = QLabel("TRANSLATOR", self)
        self.app_name.setObjectName("appName")
        lay.addWidget(self.app_name)
        lay.addStretch(1)

        # 引擎胶囊
        self.engine_chip = QFrame(self)
        self.engine_chip.setObjectName("engineChip")
        self.engine_chip.setFixedHeight(24)
        self.engine_chip.setToolTip("当前翻译引擎")
        chip_lay = QHBoxLayout(self.engine_chip)
        chip_lay.setContentsMargins(10, 0, 10, 0)
        chip_lay.setSpacing(5)
        self.engine_dot = StatusDot(self.engine_chip)
        self.engine_name = QLabel("—", self.engine_chip)
        self.engine_name.setObjectName("engineName")
        self.engine_name.setFont(_mono_font())
        chip_lay.addWidget(self.engine_dot)
        chip_lay.addWidget(self.engine_name)
        lay.addWidget(self.engine_chip)
        lay.addSpacing(2)

        self.btn_pin = IconButton("pin", "窗口置顶", checkable=True, parent=self)
        self.btn_theme = IconButton("theme", "切换深色 / 浅色主题", parent=self)
        self.btn_history = IconButton("history", "翻译历史", parent=self)
        self.btn_settings = IconButton("settings", "设置", parent=self)
        self.btn_collapse = IconButton("chevron_down", "折叠 / 展开", parent=self)
        self.btn_hide = IconButton("close", "隐藏到托盘", parent=self)
        for b in (self.btn_pin, self.btn_theme, self.btn_history,
                  self.btn_settings, self.btn_collapse, self.btn_hide):
            lay.addWidget(b)

    # ---- 拖拽移动 ----

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (event.globalPosition().toPoint()
                                 - self.window().frameGeometry().topLeft())
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._drag_offset is not None
                and event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.collapseToggled.emit()
        super().mouseDoubleClickEvent(event)


# ============================================================
# 图片查看器（滚轮缩放 + 拖拽平移）
# ============================================================

class LightBox(QWidget):
    """覆盖全窗的图片查看器：点击空白关闭，点击图片切换适配/原大"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hide()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._pix = QPixmap()
        self._scale = 1.0
        self._tx = 0.0
        self._ty = 0.0
        self._dragging = False
        self._moved = False
        self._sx = self._sy = 0.0
        self._stx = self._sty = 0.0
        self._bg = _qc(PALETTES["dark"]["lightbox_bg"])

        self.hint = QLabel("滚轮缩放 · 拖拽平移 · 点击图片切换适配 / 原大 · 空白处关闭", self)
        self.hint.setObjectName("lbHint")
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_palette(self, palette):
        self._bg = _qc(palette["lightbox_bg"])

    def open_pixmap(self, pix: QPixmap):
        if pix.isNull():
            return
        self._pix = pix
        self._reset_fit()
        self.show()
        self.raise_()
        self.setFocus()
        self.update()

    def close_viewer(self):
        self.hide()
        self._pix = QPixmap()

    def _fit_scale(self):
        if self._pix.isNull() or self.width() == 0 or self.height() == 0:
            return 1.0
        return min(self.width() / self._pix.width(),
                   self.height() / self._pix.height()) * 0.94

    def _reset_fit(self):
        self._scale = self._fit_scale()
        self._tx = self._ty = 0.0
        self.update()

    def _clamp(self):
        iw = self._pix.width() * self._scale
        ih = self._pix.height() * self._scale
        mx = max(0.0, (self.width() + iw) / 2 - 60)
        my = max(0.0, (self.height() + ih) / 2 - 60)
        self._tx = max(-mx, min(mx, self._tx))
        self._ty = max(-my, min(my, self._ty))

    def _zoom_at(self, pos, factor):
        cx = pos.x() - self.width() / 2
        cy = pos.y() - self.height() / 2
        new_scale = max(0.1, min(8.0, self._scale * factor))
        if self._scale > 0:
            self._tx = cx - (cx - self._tx) * (new_scale / self._scale)
            self._ty = cy - (cy - self._ty) * (new_scale / self._scale)
        self._scale = new_scale
        self._clamp()
        self.update()

    def _image_rect(self) -> QRect:
        iw = self._pix.width() * self._scale
        ih = self._pix.height() * self._scale
        cx = self.width() / 2 + self._tx
        cy = self.height() / 2 + self._ty
        return QRect(int(cx - iw / 2), int(cy - ih / 2), int(iw), int(ih))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        path = QPainterPath()
        path.addRoundedRect(rect.x() + 0.5, rect.y() + 0.5,
                            rect.width() - 1.0, rect.height() - 1.0,
                            WINDOW_RADIUS, WINDOW_RADIUS)
        # Source 模式替换下层像素，防止主页内容幽灵透出
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, self._bg)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if not self._pix.isNull():
            p.setClipPath(path)  # 平移时图片不超出圆角窗口
            p.translate(self.width() / 2 + self._tx, self.height() / 2 + self._ty)
            p.scale(self._scale, self._scale)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(-self._pix.width() / 2, -self._pix.height() / 2, self._pix)
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.hint.adjustSize()
        self.hint.move((self.width() - self.hint.width()) // 2,
                       self.height() - self.hint.height() - 10)

    def wheelEvent(self, event):
        dy = event.angleDelta().y()
        self._zoom_at(event.position(), 1.0018 ** (-dy))
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._moved = False
            self._sx, self._sy = event.position().x(), event.position().y()
            self._stx, self._sty = self._tx, self._ty
            event.accept()

    def mouseMoveEvent(self, event):
        if not self._dragging:
            return
        dx = event.position().x() - self._sx
        dy = event.position().y() - self._sy
        if not self._moved and abs(dx) + abs(dy) > 4:
            self._moved = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if self._moved:
            self._tx = self._stx + dx
            self._ty = self._sty + dy
            self._clamp()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        self.unsetCursor()
        if not self._moved:
            pos = event.position().toPoint()
            if self._image_rect().contains(pos):
                # 点击图片：适配 ↔ 原大
                fit = self._fit_scale()
                if abs(self._scale - fit) < 0.02 and fit < 1:
                    self._zoom_at(event.position(), 1.0 / self._scale)
                else:
                    self._reset_fit()
            else:
                self.close_viewer()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_viewer()
            return
        super().keyPressEvent(event)


# ============================================================
# 历史记录面板
# ============================================================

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
        # 普通 QWidget 默认不绘制样式表背景，必须打开此属性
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
        """主题/毛玻璃状态变化时更新圆角底色"""
        self._palette = palette
        self._backdrop_active = bool(backdrop_active)
        self.update()

    def paintEvent(self, event):
        """覆盖面板圆角底色（与窗口圆角一致，四角不露直角色块）"""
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
        # CompositionMode_Source：直接替换下层像素（擦除主页内容，防止幽灵
        # 透出），alpha=240 只给桌面留 ~6% 通透感
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, QColor(r, g, b, a))
        p.end()

    def reload(self):
        # 清空旧条目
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


# ============================================================
# 设置面板
# ============================================================

class EngCard(QFrame):
    """翻译引擎选择卡片（DeepSeek / Ollama）"""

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

    saved = Signal()  # 保存成功后通知主面板（toast / 刷新状态）

    def __init__(self, bridge, main_panel, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsOverlay")
        self.setProperty("class", "overlay")
        # 普通 QWidget 默认不绘制样式表背景，必须打开此属性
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
        self.card_deepseek = EngCard("DeepSeek", "cloud api", body)
        self.card_ollama = EngCard("Ollama", "local", body)
        self.card_deepseek.clicked.connect(lambda: self.select_engine("deepseek"))
        self.card_ollama.clicked.connect(lambda: self.select_engine("ollama"))
        cards.addWidget(self.card_deepseek, 1)
        cards.addWidget(self.card_ollama, 1)
        form.addLayout(cards)

        # DeepSeek 设置
        self.ds_group = QWidget(body)
        ds = QVBoxLayout(self.ds_group)
        ds.setContentsMargins(0, 0, 0, 0)
        ds.setSpacing(7)
        lb = QLabel("DEEPSEEK API KEY", self.ds_group)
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
            ("OCR 视觉模型", "inp_ol_ocr", "qwen3-vl…"),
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
        hint.setWordWrap(True)  # 长文本换行，避免把面板撑出横向滚动条
        hint.setIndent(102)
        form.addWidget(hint)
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
        """主题/毛玻璃状态变化时更新圆角底色"""
        self._palette = palette
        self._backdrop_active = bool(backdrop_active)
        self.update()

    def paintEvent(self, event):
        """覆盖面板圆角底色（与窗口圆角一致，四角不露直角色块）"""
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
        # CompositionMode_Source：直接替换下层像素（擦除主页内容，防止幽灵
        # 透出），alpha=240 只给桌面留 ~6% 通透感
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
        """从配置填充表单"""
        self.select_engine(c.get("translation_engine", "deepseek"))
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
        self.sw_clipboard.setChecked(bool(c.get("clipboard_auto", False)))
        self.sw_ontop.setChecked(c.get("always_on_top", True))
        self.sw_acrylic.setChecked(c.get("acrylic_effect", True))

    def save(self):
        """保存配置（行为与原 HTML 前端一致）"""
        c = {
            "translation_engine": self._engine,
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
            "acrylic_effect": self.sw_acrylic.isChecked(),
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


# ============================================================
# 主面板（翻译主页 + 全部交互）
# ============================================================

class MainPanel(QWidget):
    """
    主界面：标题栏 + 语言栏 + 输入区 + 操作按钮 + 状态行 + 结果区。
    直接调用 Bridge 方法并连接其信号，替代原 JS 前端。
    """

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("appRoot")
        # 普通 QWidget 默认不绘制样式表背景；没有它，浅色主题下背景不刷新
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
        # 毛玻璃：配置开关 + 实际激活状态（DWM 接口可用与否）
        self._acrylic_on = True
        self._backdrop_active = False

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

        # 输入区
        self.input_wrap = InputWrap(self.body)
        self.input_wrap.setFixedHeight(104)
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
        self.btn_copy = IconButton("copy", "复制结果", size=0, icon_px=13,
                                   kind="mini", text="复制", parent=self.result_area)
        self.btn_copy.setFixedHeight(24)
        self.btn_clear = IconButton("close", "清空", size=24, icon_px=12,
                                    kind="mini", parent=self.result_area)
        res_head.addWidget(lb)
        res_head.addWidget(self.result_count)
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
        """
        圆角窗口底色。单层模型：Acrylic 激活时 Qt 不画底色/标题栏条带，
        窗口体的颜色+模糊完全由 DWM Acrylic tint 一层提供（同网页
        backdrop-filter + 一层半透明背景）；仅保留 1px 发丝描边勾勒轮廓。
        Acrylic 关闭/不可用时回退 Qt 自绘不透明主题色。
        """
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = PALETTES[self.theme]
        rect = self.rect()
        path = QPainterPath()
        path.addRoundedRect(rect.x() + 0.5, rect.y() + 0.5,
                            rect.width() - 1.0, rect.height() - 1.0,
                            WINDOW_RADIUS, WINDOW_RADIUS)
        if self._backdrop_active:
            # 单层模型：颜色+模糊由 DWM Acrylic 一层提供，Qt 不画可见底色。
            # 但 alpha=0 的像素在 Windows 分层窗口里是点击穿透的 —— 必须用
            # alpha=1 的"假透明"填充（视觉等同全透明，但可命中）：
            # 标题栏空白拖拽、图标按钮整个 box 的点击都依赖这一层。
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillPath(path, QColor(*pal["bg"][:3], 1))
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        else:
            bg = QColor(*pal["bg"][:3], 255)
            p.fillPath(path, bg)
            # 标题栏条带（顶部圆角内）
            raised = QColor(*pal["bg_raised"][:3], 255)
            p.setClipPath(path)
            p.fillRect(rect.x(), rect.y(), rect.width(), 40, raised)
            p.setClipping(False)
        # 发丝描边（无边框透明窗口没有系统描边/阴影，用 1px 边线勾勒轮廓）
        pen = QPen(_qc(pal["line_strong"]))
        pen.setWidthF(1.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()

    def apply_theme(self, theme: str):
        self.theme = "light" if theme == "light" else "dark"
        palette = PALETTES[self.theme]

        # 毛玻璃：通知主窗口按主题底色更新 Acrylic 渐变着色，取回实际激活状态
        win = self.window()
        if win is not self and hasattr(win, "apply_backdrop"):
            self._backdrop_active = bool(win.apply_backdrop(self._acrylic_on, palette, self.theme))

        arrow = _make_combo_arrow(palette)
        # 始终设在 MainPanel 自身（整棵控件树都在其下），
        # 设到 window() 上会导致普通 QWidget 背景不随主题刷新
        self.setStyleSheet(build_qss(palette, arrow))

        # 覆盖面板 / 图片查看器同步圆角底色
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

        # QSS 无法设置占位符颜色，改用 QPalette（QPlainTextEdit / QLineEdit）
        ph = _qc(palette["t30"])
        text_widgets = [self.input_wrap.edit] + self.settings_panel.findChildren(QLineEdit)
        for w in text_widgets:
            pal = w.palette()
            pal.setColor(QPalette.ColorRole.PlaceholderText, ph)
            w.setPalette(pal)

        self.update()  # 强制整棵树重绘（含圆角底色 paintEvent）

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

        self.titlebar.engine_name.setText("DeepSeek" if engine == "deepseek" else "Ollama")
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

    def _show_result_area(self):
        self.result_area.show()
        self._hide_result_image()
        self.result_count.setText("")
        self._expand_for_result()

    def _expand_for_result(self):
        """窗口太矮时自动撑高，给结果区留足空间（对应原 showResultExpand）"""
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

    def reset_all(self):
        self._streaming = False
        self._stream_buf = ""
        self.result_area.hide()
        self._hide_result_image()
        self._set_pending(False)
        self.result_text.clear()
        self.result_count.setText("")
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
            win.setMinimumHeight(40)  # 先降低最小高度，动画才能收缩到标题栏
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
        self._anim = anim  # 保持引用防止被 GC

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

    def _on_clipboard(self, text: str):
        self.input_wrap.edit.setPlainText(text)
        self.do_translate()

    def _on_error(self, msg: str):
        self.hide_loading()
        self.show_toast(msg, error=True)

    def _on_history_updated(self):
        if self.history_panel.isVisible():
            self.history_panel.reload()

    # ---------- 布局 ----------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        r = self.rect()
        for overlay in (self.history_panel, self.settings_panel, self.lightbox):
            overlay.setGeometry(r)
        self.grip.move(self.width() - self.grip.width() - 6,
                       self.height() - self.grip.height() - 6)
        self.grip.raise_()
        self.toast.raise_()
        # 窄窗口响应式（对齐原版媒体查询）：先藏应用名，再收引擎胶囊文字
        self.titlebar.app_name.setVisible(self.width() >= 380)
        self.titlebar.engine_name.setVisible(self.width() >= 330)
