"""
翻译助手 — 自定义标题栏

拖拽移动窗口、双击折叠、引擎胶囊信息、工具栏按钮。
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame

from ui.theme import _mono_font
from ui.widgets import DiamondLogo, StatusDot, IconButton


class TitleBar(QWidget):
    """自定义标题栏：拖拽移动窗口，双击折叠"""

    collapseToggled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("titlebar")
        self.setFixedHeight(40)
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
