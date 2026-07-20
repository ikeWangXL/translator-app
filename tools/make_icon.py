# -*- coding: utf-8 -*-
"""
翻译助手 — 应用图标生成器

设计语言「纸与墨」的图标化：
- 深乌木圆角方砖（微妙垂直渐变）
- 一条横贯的淡金发丝线（呼应结果区的分隔线工艺）
- 中央一枚切面菱形宝石（上浅下深双色调，呼应标题栏菱形标记）

用法：
    python tools/make_icon.py        # 生成 assets/icon.png + 各尺寸 PNG
然后用 Pillow 合成 ICO（见 __main__ 末尾提示或 tools/make_ico.py）。
"""

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

ASSETS = Path(__file__).parent.parent / "assets"

# 配色（与 style.css 乌木主题一致）
UMBER_HI = "#302114"
UMBER_LO = "#22160c"
GOLD_HI = "#f9daa0"
GOLD_LO = "#eec27a"
GOLD_LINE = QColor(244, 203, 128, 96)
GOLD_EDGE = QColor(244, 203, 128, 40)


def draw_icon(size: int) -> QImage:
    """绘制指定尺寸的图标"""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    u = size / 512.0  # 以 512 为基准的缩放因子

    # ---- 乌木方砖 ----
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(16 * u, 16 * u, 480 * u, 480 * u), 110 * u, 110 * u)
    grad = QLinearGradient(0, 16 * u, 0, 496 * u)
    grad.setColorAt(0, QColor(UMBER_HI))
    grad.setColorAt(1, QColor(UMBER_LO))
    p.fillPath(tile, QBrush(grad))

    # 边缘一圈极细的金色描边（精致感）
    edge_pen = QPen(GOLD_EDGE)
    edge_pen.setWidthF(3 * u)
    p.setPen(edge_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(tile)

    # ---- 横贯发丝线 ----
    line_pen = QPen(GOLD_LINE)
    line_pen.setWidthF(6 * u)
    line_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(line_pen)
    p.drawLine(QPointF(88 * u, 256 * u), QPointF(424 * u, 256 * u))

    # ---- 切面菱形（上浅下深） ----
    cx, cy, r = 256 * u, 256 * u, 118 * u

    upper = QPainterPath()
    upper.moveTo(QPointF(cx, cy - r))
    upper.lineTo(QPointF(cx + r, cy))
    upper.lineTo(QPointF(cx - r, cy))
    upper.closeSubpath()
    p.fillPath(upper, QBrush(QColor(GOLD_HI)))

    lower = QPainterPath()
    lower.moveTo(QPointF(cx - r, cy))
    lower.lineTo(QPointF(cx + r, cy))
    lower.lineTo(QPointF(cx, cy + r))
    lower.closeSubpath()
    p.fillPath(lower, QBrush(QColor(GOLD_LO)))

    p.end()
    return img


def main():
    # QImage 绘制需要 GuiApplication 上下文
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication(sys.argv)

    ASSETS.mkdir(parents=True, exist_ok=True)

    # 主图 512
    draw_icon(512).save(str(ASSETS / "icon_512.png"), "PNG")
    # 运行时窗口/托盘用 256
    draw_icon(256).save(str(ASSETS / "icon.png"), "PNG")
    # ICO 合成用各尺寸
    for s in (16, 24, 32, 48, 64, 128):
        draw_icon(s).save(str(ASSETS / f"icon_{s}.png"), "PNG")

    print(f"PNG 已生成到 {ASSETS}")
    print("接下来用 Pillow 合成 ICO：")
    print("  python tools/make_ico.py")


if __name__ == "__main__":
    main()
