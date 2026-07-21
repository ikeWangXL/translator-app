# -*- coding: utf-8 -*-
"""
翻译助手 — 应用图标生成器

设计语言「翻译之桥」：
- 圆角方砖底板（暗色：乌木 / 亮色：宣纸）
- 一道流畅的拱桥横贯画布——寓意「翻译即连接」
- 拱顶嵌一枚明亮菱形「拱心石」——翻译的精确与工艺
- 桥下倒影弧线——回声/对偶（源文与译文的呼应）

用法：
    python tools/make_icon.py              # 暗色版 → icon.png + 各尺寸
    python tools/make_icon.py --light      # 亮色版 → icon_light.png
然后用 Pillow 合成 ICO：
    python tools/make_ico.py
"""

import argparse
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

# ── 暗色·乌木 配色 ──
DARK = {
    "tile_hi": QColor("#302114"),
    "tile_lo": QColor("#1e130a"),
    "border": QColor(244, 203, 128, 45),
    "bridge_outer": QColor("#e4b460"),
    "bridge_inner": QColor("#f9daa0"),
    "reflection": QColor(244, 203, 128, 28),
    "keystone_top": QColor("#fff8e7"),
    "keystone_mid": QColor("#f9daa0"),
    "keystone_bot": QColor("#c8943a"),
    "keystone_edge": QColor(255, 248, 231, 60),
    "glow_center": QColor(244, 203, 128, 20),
    "glow_edge": QColor(244, 203, 128, 0),
}

# ── 亮色·宣纸 配色 ──
LIGHT = {
    "tile_hi": QColor("#FAF9F5"),
    "tile_lo": QColor("#F0EEE6"),
    "border": QColor(217, 119, 87, 40),
    "bridge_outer": QColor("#D97757"),
    "bridge_inner": QColor("#E08663"),
    "reflection": QColor(217, 119, 87, 25),
    "keystone_top": QColor("#FFF8EE"),
    "keystone_mid": QColor("#E08663"),
    "keystone_bot": QColor("#B85D3A"),
    "keystone_edge": QColor(255, 248, 238, 50),
    "glow_center": QColor(217, 119, 87, 15),
    "glow_edge": QColor(217, 119, 87, 0),
}


def draw_icon(size: int, colors: dict = DARK) -> QImage:
    """绘制指定尺寸的「翻译之桥」图标"""
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    u = size / 512.0

    # ═══ 方砖底板 ═══
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(16 * u, 16 * u, 480 * u, 480 * u), 110 * u, 110 * u)

    bg_grad = QLinearGradient(16 * u, 16 * u, 16 * u, 496 * u)
    bg_grad.setColorAt(0, colors["tile_hi"])
    bg_grad.setColorAt(1, colors["tile_lo"])
    p.fillPath(tile, QBrush(bg_grad))

    # 中心光晕
    glow = QRadialGradient(256 * u, 256 * u, 220 * u)
    glow.setColorAt(0, colors["glow_center"])
    glow.setColorAt(1, colors["glow_edge"])
    p.fillPath(tile, QBrush(glow))

    # 边框
    border_pen = QPen(colors["border"])
    border_pen.setWidthF(2.5 * u)
    p.setPen(border_pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(tile)

    # ═══ 拱桥 ═══
    bridge = QPainterPath()
    bridge.moveTo(130 * u, 320 * u)
    bridge.cubicTo(130 * u, 172 * u, 382 * u, 172 * u,
                   382 * u, 320 * u)

    bp_outer = QPen(colors["bridge_outer"])
    bp_outer.setWidthF(24 * u)
    bp_outer.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(bp_outer)
    p.drawPath(bridge)

    bp_inner = QPen(colors["bridge_inner"])
    bp_inner.setWidthF(6 * u)
    bp_inner.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(bp_inner)
    p.drawPath(bridge)

    # ═══ 桥下倒影 ═══
    reflection = QPainterPath()
    reflection.moveTo(130 * u, 355 * u)
    reflection.cubicTo(130 * u, 285 * u, 382 * u, 285 * u,
                       382 * u, 355 * u)

    rp = QPen(colors["reflection"])
    rp.setWidthF(10 * u)
    rp.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(rp)
    p.drawPath(reflection)

    # ═══ 拱心石 ═══
    cx, cy = 256 * u, 207 * u
    r = 27 * u

    keystone = QPainterPath()
    keystone.moveTo(cx, cy - r)
    keystone.lineTo(cx + r * 0.75, cy)
    keystone.lineTo(cx, cy + r * 0.58)
    keystone.lineTo(cx - r * 0.75, cy)
    keystone.closeSubpath()

    kg = QLinearGradient(cx, cy - r, cx, cy + r * 0.58)
    kg.setColorAt(0.0, colors["keystone_top"])
    kg.setColorAt(0.5, colors["keystone_mid"])
    kg.setColorAt(1.0, colors["keystone_bot"])
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(keystone, QBrush(kg))

    ke = QPen(colors["keystone_edge"])
    ke.setWidthF(1.5 * u)
    p.setPen(ke)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(keystone)

    p.end()
    return img


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--light", action="store_true")
    args = parser.parse_args()

    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication(sys.argv)

    ASSETS.mkdir(parents=True, exist_ok=True)
    colors = LIGHT if args.light else DARK
    suffix = "_light" if args.light else ""

    # 主图 512
    draw_icon(512, colors).save(str(ASSETS / f"icon_512{suffix}.png"), "PNG")
    # 运行时 256
    draw_icon(256, colors).save(str(ASSETS / f"icon{suffix}.png"), "PNG")

    if not args.light:
        for s in (16, 24, 32, 48, 64, 128):
            draw_icon(s, colors).save(str(ASSETS / f"icon_{s}.png"), "PNG")
        print(f"暗色 PNG 已生成到 {ASSETS}")
        print("接下来用 Pillow 合成 ICO：python tools/make_ico.py")
    else:
        print(f"亮色 PNG 已生成到 {ASSETS}")


if __name__ == "__main__":
    main()
