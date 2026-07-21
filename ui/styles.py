"""
翻译助手 — QSS 样式表

ZEN 模板 + build_qss() 构造器 + 下拉箭头 PNG 生成。
"""

import tempfile
from pathlib import Path
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QPainter, QPen

from ui.theme import _qss, _qc, PALETTES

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
QFrame#inputGrip {
    background: transparent;
}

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
