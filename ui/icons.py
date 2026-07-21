"""
翻译助手 — SVG 图标集

内联 SVG path 数据 + render_icon() 渲染函数，支持带透明度的描边图标着色。
"""

import base64

from PySide6.QtCore import Qt, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer

from ui.theme import _qc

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
    "star": '<path d="M8 1.5l1.8 4.5 4.8.4-3.6 3.2 1.2 4.7L8 12.2l-4.2 2.6 1.2-4.7-3.6-3.2 4.8-.4L8 1.5z" fill="none" stroke="currentColor" stroke-width="1.3"/>',
    "star_fill": '<path d="M8 1.5l1.8 4.5 4.8.4-3.6 3.2 1.2 4.7L8 12.2l-4.2 2.6 1.2-4.7-3.6-3.2 4.8-.4L8 1.5z" fill="currentColor" stroke="currentColor" stroke-width="1.3"/>',
    "search": '<g fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="6.5" cy="6.5" r="4.3"/><path d="M10 10l3.8 3.8"/></g>',
    "export": '<g fill="none" stroke="currentColor" stroke-width="1.4"><path d="M8 1.5v9M4.5 6 8 9.5 11.5 6"/><path d="M2 12.5h12"/></g>',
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
