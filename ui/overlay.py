"""
截图选区覆盖层

全屏透明窗口，支持鼠标拖拽绘制矩形选区。
选取后截取屏幕区域，保存为临时图片供 OCR 识别。

用法：
    overlay = ScreenshotOverlay()
    overlay.capture(callback)  # callback(image_path) 在选区完成后调用
"""

import tempfile
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, QRect, Signal, QObject
from PySide6.QtGui import (
    QGuiApplication,
    QPainter,
    QPen,
    QBrush,
    QColor,
    QPixmap,
)
from PySide6.QtWidgets import QWidget, QApplication

from utils import logger


class ScreenshotOverlay(QWidget):
    """
    截图选区覆盖层
    全屏半透明遮罩，鼠标拖拽选择区域，释放后截取并回调。
    """

    # 截图完成信号：传递临时图片路径
    screenshot_taken = Signal(str)
    # 截图取消/失败信号（用于恢复主窗口）
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._setup_window()

        # 选区状态
        self._start_point = None  # 拖拽起点
        self._end_point = None  # 拖拽终点
        self._is_dragging = False

        # 截图回调
        self._callback: Optional[Callable[[str], None]] = None

    def _setup_window(self):
        """设置窗口属性：全屏、透明、无边框、置顶"""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)

        # 覆盖主屏幕
        screen = QGuiApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())
        else:
            self.setGeometry(0, 0, 1920, 1080)

    def capture(self, callback: Optional[Callable[[str], None]] = None):
        """
        启动截图
        :param callback: 截图完成后的回调，参数为临时图片路径
        """
        # 断开之前的连接，防止重复触发
        try:
            self.screenshot_taken.disconnect()
        except Exception:
            pass
        self._callback = callback
        if self._callback:
            self.screenshot_taken.connect(self._callback)
        self.show()
        logger.info("[Screenshot] 截图覆盖层已显示")

    def paintEvent(self, event):
        """绘制覆盖层：半透明背景 + 选区矩形"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 半透明遮罩
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        if self._start_point and self._end_point and self._is_dragging:
            rect = self._get_normalized_rect()

            # 清除选区内的遮罩（露出原屏幕）
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, QColor(0, 0, 0, 0))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

            # 绘制选区边框（动感蓝）
            pen = QPen(QColor(0, 120, 255), 2)
            painter.setPen(pen)
            painter.setBrush(QBrush(QColor(0, 0, 0, 0)))
            painter.drawRect(rect)

            # 在选区角落显示尺寸信息
            size_text = f"{rect.width()} × {rect.height()}"
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(rect.x() + 6, rect.y() - 8, size_text)

        painter.end()

    def mousePressEvent(self, event):
        """鼠标按下：记录起点"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_point = event.position().toPoint()
            self._end_point = self._start_point
            self._is_dragging = True
            self.update()

    def mouseMoveEvent(self, event):
        """鼠标移动：更新终点并重绘"""
        if self._is_dragging:
            self._end_point = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        """鼠标释放：结束选区并截图"""
        if event.button() == Qt.MouseButton.LeftButton and self._is_dragging:
            self._is_dragging = False
            self._end_point = event.position().toPoint()
            self.update()

            rect = self._get_normalized_rect()

            # 选区至少 50px × 20px，否则可能 OCR 失败
            if rect.width() < 50 or rect.height() < 20:
                logger.info("[Screenshot] 选区太小，取消截图")
                self.screenshot_taken.emit("")  # 空路径 = 选区太小
                self._cancel()
                return

            # 延迟一下让覆盖层消失后再截图
            from PySide6.QtCore import QTimer

            self.hide()
            QTimer.singleShot(200, lambda: self._do_capture(rect))

    def keyPressEvent(self, event):
        """ESC 键取消截图"""
        if event.key() == Qt.Key.Key_Escape:
            logger.info("[Screenshot] 用户取消截图")
            self._cancel()

    def _get_normalized_rect(self) -> QRect:
        """获取标准化（左上→右下）的矩形"""
        x1 = min(self._start_point.x(), self._end_point.x())
        y1 = min(self._start_point.y(), self._end_point.y())
        x2 = max(self._start_point.x(), self._end_point.x())
        y2 = max(self._start_point.y(), self._end_point.y())
        return QRect(x1, y1, x2 - x1, y2 - y1)

    def _do_capture(self, rect: QRect):
        """执行截图并保存"""
        try:
            # 截取主屏幕
            screen = QGuiApplication.primaryScreen()
            if not screen:
                raise RuntimeError("无法获取屏幕")

            # grabWindow 全屏后按物理像素裁剪（选区是逻辑坐标，需乘 DPR）
            full_pixmap = screen.grabWindow(0)
            dpr = screen.devicePixelRatio()
            dp_rect = QRect(
                int(rect.x() * dpr),
                int(rect.y() * dpr),
                int(rect.width() * dpr),
                int(rect.height() * dpr),
            )
            cropped = full_pixmap.copy(dp_rect)

            # 保存到临时文件（时间戳命名，避免连续截图互相覆盖）
            import time
            temp_dir = Path(tempfile.gettempdir()) / "translator-app"
            temp_dir.mkdir(parents=True, exist_ok=True)
            temp_file = temp_dir / f"screenshot_{int(time.time() * 1000)}.png"

            cropped.save(str(temp_file), "PNG")
            logger.info(f"[Screenshot] 截图已保存: {temp_file} ({rect.width()}x{rect.height()})")

            # 触发信号（callback 已通过 capture() 连接到信号）
            self.screenshot_taken.emit(str(temp_file))

        except Exception as e:
            logger.error(f"[Screenshot] 截图失败: {e}")
            self.cancelled.emit()
        finally:
            self.close()

    def _cancel(self):
        """取消截图"""
        self.hide()
        self.close()
        self.cancelled.emit()
