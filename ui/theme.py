"""
翻译助手 — 主题调色板与视觉常量

深色「乌木」/ 浅色「宣纸」双主题，以及共用的颜色工具函数和排版常量。
"""

from PySide6.QtGui import QColor, QFont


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
