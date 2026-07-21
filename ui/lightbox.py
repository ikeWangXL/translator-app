"""
翻译助手 — 图片查看器（LightBox）

覆盖全窗：滚轮缩放（上滚放大）、拖拽平移、点击切换适配/原大、ESC 关闭。
"""

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QPainter, QColor, QPixmap, QPainterPath, QCursor
from PySide6.QtWidgets import QWidget, QLabel

from ui.theme import _qc, PALETTES, WINDOW_RADIUS


class LightBox(QWidget):
    """覆盖全窗的图片查看器：点击空白关闭，点击图片切换适配/原大"""

    HINT_TEXT = "滚轮缩放 · 拖拽平移 · 点击图片切换适配 / 原大 · 空白处关闭"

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

        self.hint = QLabel(self.HINT_TEXT, self)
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
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, self._bg)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if not self._pix.isNull():
            p.setClipPath(path)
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
        self._zoom_at(event.position(), 1.0018 ** dy)  # 上滚放大（修复原版反向）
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
