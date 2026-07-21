"""
翻译助手 — 基础小控件

IconButton / DiamondLogo / StatusDot / Switch / ClickableLabel /
Toast / InputEdit / InputWrap（可拖拽拉高）/ ResizeGrip
"""

from PySide6.QtCore import Qt, QTimer, Signal, QSize
from PySide6.QtGui import (
    QIcon, QPixmap, QPainter, QPainterPath, QColor, QFont, QCursor, QPen,
    QKeySequence, QGuiApplication, QPalette,
)
from PySide6.QtWidgets import QPushButton, QWidget, QLabel, QPlainTextEdit, QFrame, QVBoxLayout

from ui.theme import _c, _qc, _qss, _mono_font, PALETTES
from ui.icons import ICONS, render_icon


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
    """标题栏图标标记 — 微型「翻译之桥」（随主题变色）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self._accent = QColor(*PALETTES["dark"]["accent"][:3], 255)
        self._accent_hi = QColor(*PALETTES["dark"]["accent_hi"][:3], 255)

    def set_palette(self, palette):
        self._accent = QColor(*palette["accent"][:3], 255)
        self._accent_hi = QColor(*palette["accent_hi"][:3], 255)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # 桥拱（两条同色不同透明度弧线叠加，制造厚度感）
        dark = QColor(self._accent); dark.setAlpha(180)
        light = QColor(self._accent_hi)

        for (color, sw) in ((dark, 2.5), (light, 1.0)):
            pen = QPen(color)
            pen.setWidthF(sw)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            bx = w * 0.1
            by_base = h * 0.8
            by_mid = h * 0.28
            path = QPainterPath()
            path.moveTo(bx, by_base)
            path.cubicTo(bx, by_mid, w - bx, by_mid, w - bx, by_base)
            p.drawPath(path)

        # 拱心石菱形
        cx, cy = w / 2.0, h * 0.4
        r = w * 0.14
        dia = QPainterPath()
        dia.moveTo(cx, cy - r)
        dia.lineTo(cx + r * 0.7, cy)
        dia.lineTo(cx, cy + r * 0.55)
        dia.lineTo(cx - r * 0.7, cy)
        dia.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._accent_hi)
        p.drawPath(dia)

        p.end()


class StatusDot(QWidget):
    """状态圆点：忙碌时闪烁"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(6, 6)
        self._color = QColor(*PALETTES["dark"]["accent"][:3], 255)
        self._dim = False
        self._timer = QTimer(self)
        self._timer.setInterval(550)
        self._timer.timeout.connect(self._blink)

    def set_palette(self, palette):
        self._color = QColor(*palette["accent"][:3], 255)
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
    """输入区容器：右下角字数统计 + 底部拖拽拉高

    默认高度 104px，拖拽底部细条可在 60~400px 间调整。
    """

    MIN_HEIGHT = 60
    MAX_HEIGHT = 400
    DEFAULT_HEIGHT = 104

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("inputWrap")
        self.setMinimumHeight(self.MIN_HEIGHT)
        self.setFixedHeight(self.DEFAULT_HEIGHT)

        self.edit = InputEdit(self)
        self.edit.setObjectName("mainInput")
        self.edit.setPlaceholderText("输入文本，或 Ctrl+V 粘贴文字 / 图片…")
        self.edit.setViewportMargins(10, 10, 11, 22)  # 底部留白给字数统计

        self.count = QLabel("0", self)
        self.count.setObjectName("inputCount")
        self.count.setFont(_mono_font())

        # 底部拖拽条
        self._grip = QFrame(self)
        self._grip.setObjectName("inputGrip")
        self._grip.setFixedHeight(5)
        self._grip.setCursor(Qt.CursorShape.SizeVerCursor)
        self._grip.setToolTip("拖拽调整输入区高度")
        self._grip.installEventFilter(self)
        self._grip_dragging = False
        self._grip_start_y = 0
        self._grip_start_h = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self._grip)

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
        elif obj is self._grip:
            if event.type() == event.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._grip_dragging = True
                    self._grip_start_y = event.globalPosition().toPoint().y()
                    self._grip_start_h = self.height()
                    return True
            elif event.type() == event.Type.MouseMove:
                if self._grip_dragging:
                    dy = event.globalPosition().toPoint().y() - self._grip_start_y
                    new_h = max(self.MIN_HEIGHT, min(self.MAX_HEIGHT, self._grip_start_h + dy))
                    self.setFixedHeight(new_h)
                    return True
            elif event.type() == event.Type.MouseButtonRelease:
                self._grip_dragging = False
                return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.count.move(self.width() - self.count.width() - 10,
                        self.edit.height() - self.count.height() - 3)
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
        sx = self.width() / 14.0
        sy = self.height() / 14.0

        p.drawLine(int(12 * sx), int(4 * sy), int(12 * sx), int(12 * sy))
        p.drawLine(int(12 * sx), int(12 * sy), int(4 * sx), int(12 * sy))
        p.drawLine(int(12 * sx), int(8 * sy), int(12 * sx), int(12 * sy))
        p.drawLine(int(12 * sx), int(12 * sy), int(8 * sx), int(12 * sy))
        p.end()
