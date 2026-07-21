# -*- coding: utf-8 -*-
"""
翻译助手 — 应用图标生成器

设计语言「翻译之桥」：
- 深乌木圆角方砖（微妙垂直渐变）
- 一道流畅的金色拱桥横贯画布——寓意「翻译即连接」
- 拱顶嵌一枚明亮菱形「拱心石」——翻译的精确与工艺
- 桥下暗金色倒影弧线——回声/对偶（源文与译文的呼应）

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
    QRadialGradient,
)

ASSETS = Path(__file__).parent.parent / "assets"

# 配色（与乌木主题 accent 色调一致）
TILE_HI = QColor("#302114")       # 方砖顶部
TILE_LO = QColor("#1e130a")       # 方砖底部
GOLD_BORDER = QColor(244, 203, 128, 45)   # 边框金线
GOLD_OUTER = QColor("#e4b460")    # 拱桥外缘（暖金）
GOLD_INNER = QColor("#f9daa0")    # 拱桥内缘（亮金）= 主题 accent_hi
GOLD_REFLECTION = QColor(244, 203, 128, 28)  # 桥下倒影
KEYSTONE_TOP = QColor("#fff8e7")   # 拱心石顶（近乎白）
KEYSTONE_MID = QColor("#f9daa0")   # 拱心石腰
KEYSTONE_BOT = QColor("#c8943a")   # 拱心石底
KEYSTONE_EDGE = QColor(255, 248, 231, 60)  # 拱心石描边
GLOW_CENTER = QColor(244, 203, 128, 20)     # 中心光晕
GLOW_EDGE = QColor(244, 203, 128, 0)


def draw_icon(size: int) -> QImage:
    """绘制指定尺寸的「翻译之桥」图标"""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    u = size / 512.0

    # ═══════════════════════════════════════════════
    # 方砖底板
    # ═══════════════════════════════════════════════
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(16 * u, 16 * u, 480 * u, 480 * u), 110 * u, 110 * u)

    # 垂直渐变：上浅下深
    bg_grad = QLinearGradient(16 * u, 16 * u, 16 * u, 496 * u)
    bg_grad.setColorAt(0, TILE_HI)
    bg_grad.setColorAt(1, TILE_LO)
    p.fillPath(tile, QBrush(bg_grad))

    # 中心光晕（拱桥后方柔光）
    glow = QRadialGradient(256 * u, 256 * u, 220 * u)
    glow.setColorAt(0, GLOW_CENTER)
    glow.setColorAt(1, GLOW_EDGE)
    p.fillPath(tile, QBrush(glow))

    # 极细金边
    border_pen = QPen(GOLD_BORDER)
    border_pen.setWidthF(2.5 * u)
    p.setPen(border_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(tile)

    # ═══════════════════════════════════════════════
    # 拱桥（主视觉元素）
    # ═══════════════════════════════════════════════
    # 三次贝塞尔：从两侧向上拱起，控制点决定弧度
    bridge = QPainterPath()
    bridge.moveTo(130 * u, 320 * u)                         # 左脚
    bridge.cubicTo(130 * u, 172 * u, 382 * u, 172 * u,      # 控制点
                   382 * u, 320 * u)                         # 右脚

    # 外缘（较深暖金，给桥体厚度感）
    bp_outer = QPen(GOLD_OUTER)
    bp_outer.setWidthF(24 * u)
    bp_outer.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(bp_outer)
    p.drawPath(bridge)

    # 内缘（亮金高光线，沿桥脊走）
    bp_inner = QPen(GOLD_INNER)
    bp_inner.setWidthF(6 * u)
    bp_inner.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(bp_inner)
    p.drawPath(bridge)

    # ═══════════════════════════════════════════════
    # 桥下倒影弧线（源文与译文的回声/对偶）
    # ═══════════════════════════════════════════════
    reflection = QPainterPath()
    reflection.moveTo(130 * u, 355 * u)
    reflection.cubicTo(130 * u, 285 * u, 382 * u, 285 * u,
                       382 * u, 355 * u)

    rp = QPen(GOLD_REFLECTION)
    rp.setWidthF(10 * u)
    rp.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(rp)
    p.drawPath(reflection)

    # ═══════════════════════════════════════════════
    # 拱心石（菱形，桥的最高点）
    # ═══════════════════════════════════════════════
    cx, cy = 256 * u, 207 * u        # 拱顶坐标
    r = 27 * u

    keystone = QPainterPath()
    keystone.moveTo(cx, cy - r)                  # 顶
    keystone.lineTo(cx + r * 0.75, cy)           # 右
    keystone.lineTo(cx, cy + r * 0.58)           # 底
    keystone.lineTo(cx - r * 0.75, cy)           # 左
    keystone.closeSubpath()

    # 菱形渐变：顶白 → 腰金 → 底深金
    kg = QLinearGradient(cx, cy - r, cx, cy + r * 0.58)
    kg.setColorAt(0.0, KEYSTONE_TOP)
    kg.setColorAt(0.5, KEYSTONE_MID)
    kg.setColorAt(1.0, KEYSTONE_BOT)
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(keystone, QBrush(kg))

    # 菱形极细描边
    ke = QPen(KEYSTONE_EDGE)
    ke.setWidthF(1.5 * u)
    p.setPen(ke)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(keystone)

    p.end()
    return img


def main():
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
