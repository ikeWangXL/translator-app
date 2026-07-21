"""
翻译助手 — 入口文件

启动 PySide6 应用，包含：
- 原生 Qt 控件 UI（无边框悬浮窗，已移除 QWebEngine）
- 截图覆盖层
- 系统托盘
- 全局快捷键（读取配置，支持热重载）

冒烟测试：设置环境变量 TRANSLATOR_SMOKE_TEST=1 后启动，
窗口显示 3 秒后自动退出（用于无头验证启动无异常）。
"""

import os
import sys
import threading
from pathlib import Path

# PyInstaller 打包时资源路径
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).parent

ICON_FILE = BASE_DIR / "assets" / "icon.png"

from PySide6.QtCore import Qt, QTimer, Signal, QAbstractNativeEventFilter
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QSystemTrayIcon,
    QMenu,
)

from config import Config
from utils import logger
from backend.bridge import Bridge
from ui.overlay import ScreenshotOverlay
from ui.main_panel import MainPanel
from ui.theme import WINDOW_RADIUS, TINT_ALPHA

# 全局快捷键（通过 pynput 实现）
from pynput import keyboard as pynput_keyboard

# ============================================================
# Windows 毛玻璃（Acrylic）— DWM 私有接口
# SetWindowCompositionAttribute + ACCENT_ENABLE_ACRYLICBLURBEHIND
# 失败（老系统 / 接口不可用）时优雅降级为不透明圆角窗口
# ============================================================

import ctypes
import ctypes.wintypes

_ACCENT_DISABLED = 0
_ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
_WCA_ACCENT_POLICY = 19


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),  # ABGR
        ("AnimationId", ctypes.c_int),
    ]


class _WCA_DATA(ctypes.Structure):
    _fields_ = [
        ("Attrib", ctypes.c_int),
        ("pvData", ctypes.c_void_p),
        ("cbData", ctypes.c_size_t),
    ]


def _setup_dpi_awareness():
    """
    声明 Per-Monitor V2 DPI 感知。

    必须在创建任何窗口之前调用。缺少 DPI 感知声明时（如未内嵌
    manifest 的打包 exe），Windows 会对窗口做 DPI 虚拟化位图缩放，
    而 DPI 虚拟化下的透明/分层窗口会失去每像素透明 —— 表现为
    圆角消失、背景不透明、Acrylic 失效。
    """
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
        ok = ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        if ok:
            logger.info("[Main] DPI 感知已设置: PerMonitorV2 (context)")
            return
    except Exception:
        pass
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ok = ctypes.windll.shcore.SetProcessDpiAwareness(2)
        logger.info(f"[Main] DPI 感知已设置: PerMonitor (shcore, hr={ok})")
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetDPIAware()
        logger.info("[Main] DPI 感知已设置: system (SetDPIAware)")
    except Exception as e:
        logger.error(f"[Main] 设置 DPI 感知失败: {e}")


# 单实例：命名互斥体句柄（进程退出/被强杀时由系统自动释放，不会死锁）
_SINGLE_INSTANCE_MUTEX = None
# 第二实例 → 首实例的"请激活主窗口"广播消息（RegisterWindowMessage 同名同 ID）
_ACTIVATE_MSG_NAME = "TranslatorApp_Activate"
_ACTIVATE_MSG_ID = 0


class _ActivateFilter(QAbstractNativeEventFilter):
    """首实例监听第二实例的激活请求：自己 showNormal + 置前（已获前台授权）"""

    def __init__(self, window):
        super().__init__()
        self._window = window

    def nativeEventFilter(self, eventType, message):
        try:
            if _ACTIVATE_MSG_ID:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == _ACTIVATE_MSG_ID:
                    self._window._restore_window()
                    ctypes.windll.user32.SetForegroundWindow(int(self._window.winId()))
        except Exception:
            pass
        return False, 0


def _single_instance_guard() -> bool:
    """
    单实例守卫（Windows 命名互斥体 + FindWindow 激活，纯 ctypes 零依赖，
    避免为 QLocalServer 加回 QtNetwork 增大 exe）。

    :return: True = 本进程是首个实例，继续启动；
             False = 已有实例在运行（已激活其主窗口），本进程应立即退出。
    """
    global _SINGLE_INSTANCE_MUTEX
    if os.environ.get("TRANSLATOR_SMOKE_TEST"):
        return True  # 冒烟测试豁免，不影响 CI
    try:
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        _SINGLE_INSTANCE_MUTEX = kernel32.CreateMutexW(
            None, False, "TranslatorApp_SingleInstance_Mutex")
        _ERROR_ALREADY_EXISTS = 183
        if ctypes.GetLastError() != _ERROR_ALREADY_EXISTS:
            return True  # 首个实例；互斥体随进程生命周期持有，退出自动释放

        # 已有实例：激活其主窗口（托盘隐藏/最小化也一并恢复）。
        # 可靠做法：给首实例进程授予前台权限（AllowSetForegroundWindow），
        # 再 PostMessage 让它自己激活自己——绕过 Windows 前台锁，
        # 比在第二进程里硬调 SetForegroundWindow 可靠得多。
        hwnd = user32.FindWindowW(None, "翻译助手")
        if hwnd:
            SW_RESTORE = 9
            user32.ShowWindow(hwnd, SW_RESTORE)
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value:
                user32.AllowSetForegroundWindow(pid.value)
            msg_id = user32.RegisterWindowMessageW(_ACTIVATE_MSG_NAME)
            if msg_id:
                user32.PostMessageW(hwnd, msg_id, 0, 0)
            logger.info(f"[Main] 已有实例在运行，已通知其激活主窗口 (hwnd={hwnd})")
        else:
            logger.info("[Main] 已有实例在运行（窗口暂未就绪），本实例退出")
        return False
    except Exception as e:
        # 守卫本身出错时宁可放行（多开一个实例好过起不来）
        logger.error(f"[Main] 单实例守卫异常，放行启动: {e}")
        return True


def _set_window_accent(hwnd: int, accent_state: int, gradient_color: int = 0) -> bool:
    """调用 SetWindowCompositionAttribute；任何失败都返回 False 而不抛异常"""
    try:
        policy = _ACCENT_POLICY(accent_state, 0, gradient_color, 0)
        data = _WCA_DATA(_WCA_ACCENT_POLICY,
                         ctypes.addressof(policy), ctypes.sizeof(policy))
        ok = ctypes.windll.user32.SetWindowCompositionAttribute(
            ctypes.c_void_p(hwnd), ctypes.byref(data))
        if accent_state == _ACCENT_ENABLE_ACRYLICBLURBEHIND:
            logger.info(f"[Main] Acrylic 设置{'成功' if ok else '失败'}"
                        f" (hwnd={hwnd}, tint=#{gradient_color:08X})")
        return bool(ok)
    except Exception as e:
        logger.error(f"[Main] 设置窗口合成属性失败: {e}")
        return False


_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_ROUND = 2


def _set_corner_preference(hwnd: int) -> bool:
    """
    Win11+：请求 DWM 以系统圆角裁剪窗口（含 Acrylic）。

    Win11 22H2 起 DWM 的 Acrylic accent 按窗口矩形整体填充，不遵守
    SetWindowRgn —— 只有 DWMWA_WINDOW_CORNER_PREFERENCE 能让 Acrylic
    随圆角裁剪。老系统（Win10）调用失败返回 False，调用方回退 SetWindowRgn。
    """
    try:
        val = ctypes.c_int(_DWMWCP_ROUND)
        hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), _DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(val), ctypes.sizeof(val))
        ok = hr == 0
        logger.info(f"[Main] DWM 圆角偏好设置{'成功' if ok else f'失败 (hr=0x{hr & 0xFFFFFFFF:08X})'}")
        return ok
    except Exception as e:
        logger.warning(f"[Main] DWM 圆角偏好不可用（Win10?）: {e}")
        return False


def _set_rounded_region(hwnd: int, width: int, height: int, radius: int) -> None:
    """
    用圆角 HRGN 裁剪窗口（物理像素）—— Win10 回退路径。

    Win11 22H2+ 的 DWM Acrylic 不遵守 window region，只有 Win10 上
    Acrylic 才能被 region 裁成圆角。radius <= 0 时清除裁剪。
    """
    try:
        if radius > 0:
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(
                0, 0, width + 1, height + 1, radius * 2, radius * 2)
        else:
            rgn = 0
        # SetWindowRgn 接管 rgn 所有权，不可再 DeleteObject
        ctypes.windll.user32.SetWindowRgn(ctypes.c_void_p(hwnd), rgn, True)
    except Exception as e:
        logger.error(f"[Main] 设置圆角裁剪区域失败: {e}")

# 修饰键 → Windows 虚拟键码
_MOD_VK = {
    "ctrl": (162, 163),
    "shift": (160, 161),
    "alt": (164, 165),
    "win": (91, 92),
}


def _parse_hotkey(hotkey_str: str):
    """
    将 "ctrl+shift+s" 解析为 (修饰键集合, 触发字符)
    返回 ({"ctrl","shift"}, "s")；无触发字符时为 None
    """
    parts = [p.strip() for p in (hotkey_str or "").lower().split("+") if p.strip()]
    mods, key_char = set(), None
    for p in parts:
        if p in ("ctrl", "control"):
            mods.add("ctrl")
        elif p == "shift":
            mods.add("shift")
        elif p == "alt":
            mods.add("alt")
        elif p in ("win", "cmd", "meta"):
            mods.add("win")
        else:
            key_char = p
    return mods, key_char


def _vk_of_char(ch: str):
    """字母/数字字符 → 虚拟键码（避免 Ctrl 按下时 char 变成控制字符的问题）"""
    if ch and len(ch) == 1 and ch.isalnum():
        return ord(ch.upper())
    return None


def _vk_of(key):
    """
    从 pynput 按键对象取虚拟键码。
    普通按键是 KeyCode（有 .vk）；修饰键是 Key 枚举成员，.vk 在 .value 上。
    """
    vk = getattr(key, "vk", None)
    if vk is not None:
        return vk
    value = getattr(key, "value", None)  # Key 枚举成员
    return getattr(value, "vk", None)


class MainWindow(QMainWindow):
    """主窗口 — 无边框悬浮工具窗，承载原生 UI 和系统功能"""

    # 全局快捷键信号（线程安全）
    hotkey_screenshot_signal = Signal()
    hotkey_clipboard_signal = Signal()
    hotkey_selection_signal = Signal()

    def __init__(self):
        super().__init__()
        self.config = Config()
        self.bridge = Bridge()
        self.bridge.set_parent_widget(self)

        # 截图覆盖层
        self._overlay = ScreenshotOverlay()

        # 全局快捷键监听器
        self._hotkey_listener = None
        self._hotkey_thread = None
        # 模拟复制进行中（防止模拟按键被监听器误判为快捷键）
        self._simulating_copy = False

        self._setup_ui()
        self._setup_tray()
        self._connect_signals()
        self._setup_hotkeys()

    def _setup_ui(self):
        """设置主窗口和原生 UI（无边框悬浮窗）"""
        self.setWindowTitle("翻译助手")

        # 无边框 + 按配置置顶 + 透明背景（圆角 / 毛玻璃的前提）
        flags = Qt.WindowType.FramelessWindowHint
        if self.config.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.setMinimumSize(300, 340)
        self.resize(340, 460)

        # 原生 Qt 控件 UI
        self._panel = MainPanel(self.bridge, self)
        self.setCentralWidget(self._panel)
        self._backdrop_active = False
        # 窗口句柄就绪后，让面板按当前主题应用 Acrylic / 圆角底色
        self.winId()
        self._panel.refresh_backdrop()
        logger.info("[Main] 原生 UI 已加载")

    def apply_backdrop(self, enabled: bool, palette: dict, theme: str = "dark") -> bool:
        """
        按主题应用/关闭 Acrylic 毛玻璃。
        :return: 实际是否激活（接口不可用时返回 False，面板据此改用不透明底色）
        """
        try:
            hwnd = int(self.winId())
            if enabled:
                r, g, b, _a = palette["bg"]
                # ABGR 渐变着色：与主题底色同色调，alpha 按主题（过浓会完全遮住模糊层）
                tint_a = TINT_ALPHA.get(theme, 0x80)
                gradient = (tint_a << 24) | (b << 16) | (g << 8) | r
                self._backdrop_active = _set_window_accent(
                    hwnd, _ACCENT_ENABLE_ACRYLICBLURBEHIND, gradient)
                if not self._backdrop_active:
                    _set_window_accent(hwnd, _ACCENT_DISABLED)
                    logger.warning("[Main] Acrylic 不可用，降级为不透明圆角窗口")
            else:
                _set_window_accent(hwnd, _ACCENT_DISABLED)
                self._backdrop_active = False
        except Exception as e:
            logger.error(f"[Main] 应用毛玻璃失败，降级为不透明: {e}")
            self._backdrop_active = False
        self._update_corners()
        return self._backdrop_active

    def _update_corners(self):
        """
        让 DWM 特效（Acrylic）随圆角裁剪。
        Win11 用 DWMWA_WINDOW_CORNER_PREFERENCE；Win10 回退 SetWindowRgn。
        无论 Acrylic 开关都设置，保证两种模式下圆角形态一致。
        """
        try:
            hwnd = int(self.winId())
            if _set_corner_preference(hwnd):
                # DWM 负责圆角；清掉可能残留的 region 回退
                self._corner_fallback = False
                _set_rounded_region(hwnd, 0, 0, 0)
            elif self._backdrop_active:
                self._corner_fallback = True
                dpr = self.devicePixelRatioF()
                _set_rounded_region(
                    hwnd,
                    int(round(self.width() * dpr)),
                    int(round(self.height() * dpr)),
                    int(round(WINDOW_RADIUS * dpr)),
                )
            else:
                self._corner_fallback = False
                _set_rounded_region(hwnd, 0, 0, 0)
        except Exception as e:
            logger.error(f"[Main] 更新圆角裁剪失败: {e}")

    def resizeEvent(self, event):
        """尺寸变化后重设圆角裁剪（仅 Win10 region 回退路径需要）"""
        super().resizeEvent(event)
        if getattr(self, "_corner_fallback", False):
            self._update_corners()

    def _connect_signals(self):
        """连接信号"""
        # Bridge 请求截图 → 启动覆盖层
        self.bridge.captureRequested.connect(self._start_screenshot)

        # 截图取消/失败 → 恢复主窗口
        self._overlay.cancelled.connect(self._restore_window)

        # 配置更新 → 重载全局快捷键
        self.bridge.configUpdated.connect(self._reload_hotkeys)

        # 全局快捷键信号（线程安全）
        self.hotkey_screenshot_signal.connect(self._start_screenshot)
        self.hotkey_clipboard_signal.connect(self._on_clipboard_hotkey)
        self.hotkey_selection_signal.connect(self._on_selection_hotkey)

    def _restore_window(self):
        """恢复主窗口显示"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def showEvent(self, event):
        """窗口显示后重设 Acrylic（窗口句柄在显示前后可能被 Qt/DWM 重建，accent 策略会丢失）"""
        super().showEvent(event)
        if hasattr(self, "_panel"):
            self._panel.refresh_backdrop()

    def _start_screenshot(self):
        """启动截图覆盖层"""
        logger.info("[Main] 启动截图覆盖层")
        # 最小化主窗口，避免遮挡
        self.showMinimized()
        QTimer.singleShot(300, lambda: self._overlay.capture(self._on_screenshot_done))

    def _on_screenshot_done(self, image_path: str):
        """截图完成回调：执行 OCR"""
        if not image_path:
            logger.info("[Main] 截图选区太小，已取消")
            self._restore_window()
            self.bridge.errorOccurred.emit("选区太小，请重新截取更大的区域（建议至少 50×20 像素）")
            return

        logger.info(f"[Main] 截图完成: {image_path}")
        self._restore_window()

        # 通知界面显示识别中
        self._panel.show_loading("正在识别图片文字")

        # 后台执行 OCR（经 Bridge，自动跟踪图片来源供历史记录使用）
        self.bridge.startOCR(image_path)

    # ---- 系统托盘 ----

    def _setup_tray(self):
        """设置系统托盘"""
        self._tray_icon = QSystemTrayIcon(self)

        # 托盘图标：优先使用应用图标文件，缺失时退回手绘方块
        if ICON_FILE.exists():
            self._tray_icon.setIcon(QIcon(str(ICON_FILE)))
        else:
            icon = QPixmap(32, 32)
            icon.fill(Qt.GlobalColor.transparent)
            from PySide6.QtGui import QPainter, QColor, QBrush
            painter = QPainter(icon)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QBrush(QColor("#F4CB80")))
            painter.drawRoundedRect(2, 2, 28, 28, 6, 6)
            painter.end()
            self._tray_icon.setIcon(QIcon(icon))

        # 托盘菜单
        tray_menu = QMenu()

        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self._show_window)
        tray_menu.addAction(show_action)

        capture_action = QAction("截屏翻译", self)
        capture_action.triggered.connect(self._start_screenshot)
        tray_menu.addAction(capture_action)

        tray_menu.addSeparator()

        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self._quit_app)
        tray_menu.addAction(quit_action)

        self._tray_icon.setContextMenu(tray_menu)

        # 左键双击显示窗口
        self._tray_icon.activated.connect(self._on_tray_activated)

        self._tray_icon.show()
        logger.info("[Main] 系统托盘已启动")

    def _on_tray_activated(self, reason):
        """托盘图标被激活"""
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._show_window()

    def _show_window(self):
        """显示主窗口"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        """关闭窗口时隐藏到托盘"""
        if self.config.get("minimize_to_tray", True):
            event.ignore()
            self.hide()
            self._tray_icon.showMessage(
                "翻译助手",
                "已最小化到系统托盘，点击托盘图标重新显示",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )
        else:
            self._quit_app()

    def _quit_app(self):
        """退出应用"""
        logger.info("[Main] 退出应用")
        self._cleanup_hotkeys()
        QApplication.quit()

    # ---- 全局快捷键 ----

    def _setup_hotkeys(self):
        """注册全局快捷键（读取配置）"""
        self._reload_hotkeys()

    def _reload_hotkeys(self):
        """按当前配置重启快捷键监听（配置保存后自动生效）"""
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:
                pass
            self._hotkey_listener = None
        self._hotkey_thread = threading.Thread(target=self._hotkey_loop, daemon=True)
        self._hotkey_thread.start()
        logger.info(
            f"[Main] 全局快捷键已加载: 截图={self.config.get('hotkey_screenshot')}, "
            f"剪贴板={self.config.get('hotkey_clipboard')}, "
            f"划词={self.config.get('hotkey_selection')}"
        )

    def _build_hotkey_handlers(self, bindings):
        """
        构造快捷键监听回调。bindings: [(修饰键集合, 触发字符, 信号), ...]
        返回 (on_press, on_release)。提取为独立方法以便单元测试。
        """
        pressed_mods = set()
        state = {"fired": False}  # 已触发且未松开，防止长按重复触发

        def on_press(key):
            try:
                vk = _vk_of(key)
                if vk is None:
                    return
                # 修饰键
                for name, vks in _MOD_VK.items():
                    if vk in vks:
                        pressed_mods.add(name)
                        return
                # 触发键：优先 vk 匹配（规避 Ctrl 组合下 char 变控制字符），char 兜底
                if state["fired"] or self._simulating_copy:
                    return
                ch = (getattr(key, "char", None) or "").lower() or None
                for mods, key_char, sig in bindings:
                    if not key_char or pressed_mods != mods:
                        continue
                    if vk == _vk_of_char(key_char) or (ch and ch == key_char):
                        state["fired"] = True
                        sig.emit()
                        break
            except Exception:
                pass

        def on_release(key):
            try:
                vk = _vk_of(key)
                if vk is None:
                    return
                for name, vks in _MOD_VK.items():
                    if vk in vks:
                        pressed_mods.discard(name)
                # 任意键松开后允许再次触发
                state["fired"] = False
            except Exception:
                pass

        return on_press, on_release

    def _hotkey_loop(self):
        """后台线程：监听全局快捷键"""
        try:
            shot_mods, shot_key = _parse_hotkey(self.config.get("hotkey_screenshot", "ctrl+alt+2"))
            clip_mods, clip_key = _parse_hotkey(self.config.get("hotkey_clipboard", "ctrl+alt+3"))
            sel_mods, sel_key = _parse_hotkey(self.config.get("hotkey_selection", "ctrl+alt+1"))
            if not self.config.get("selection_translate", True):
                sel_mods, sel_key = set(), None  # 划词翻译已关闭

            on_press, on_release = self._build_hotkey_handlers([
                (shot_mods, shot_key, self.hotkey_screenshot_signal),
                (clip_mods, clip_key, self.hotkey_clipboard_signal),
                (sel_mods, sel_key, self.hotkey_selection_signal),
            ])

            with pynput_keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
                self._hotkey_listener = listener
                listener.join()

        except Exception as e:
            logger.error(f"[Main] 全局快捷键监听失败: {e}")

    def _on_clipboard_hotkey(self):
        """剪贴板快捷键触发：显示窗口并把剪贴板文本送入翻译管线"""
        import pyperclip
        try:
            text = pyperclip.paste()
            if text and text.strip():
                self._show_window()
                self.bridge.clipboardChanged.emit(text)
        except Exception as e:
            logger.error(f"[Main] 剪贴板快捷键处理失败: {e}")

    # ---- 划词翻译 ----

    def _on_selection_hotkey(self):
        """
        划词翻译快捷键触发：模拟 Ctrl+C 抓取选中文本并翻译。

        与「剪贴板自动翻译」的冲突处理：
        1. 模拟复制会改变剪贴板 —— 若自动监听已开启，监听器会发现新文本并走既有管线，
           此处不再重复发射（避免双重翻译/双重历史）；仅在监听关闭时手动 emit。
        2. 抓完选区后延时还原用户原来的剪贴板内容，还原前设置抑制文本，
           防止监听器把「还原动作」误判为用户新复制。
        """
        import pyperclip
        try:
            old_text = pyperclip.paste() or ""
        except Exception:
            old_text = ""

        # 延迟模拟复制，等用户松开快捷键的修饰键，避免组合键泄漏到其他应用
        QTimer.singleShot(200, lambda: self._grab_selection(old_text))

    def _grab_selection(self, old_text: str):
        """模拟 Ctrl+C 并读取剪贴板，随后安排还原"""
        import pyperclip
        from pynput.keyboard import Controller as KBController, Key

        try:
            self._simulating_copy = True
            kb = KBController()
            kb.press(Key.ctrl)
            kb.press("c")
            kb.release("c")
            kb.release(Key.ctrl)
        except Exception as e:
            logger.error(f"[Main] 模拟复制失败: {e}")
        finally:
            self._simulating_copy = False

        # 给系统/目标应用留出写剪贴板的时间
        QTimer.singleShot(250, lambda: self._read_grabbed_selection(old_text))

    def _read_grabbed_selection(self, old_text: str):
        """读取抓到的选区文本，触发翻译，并安排剪贴板还原"""
        import pyperclip
        try:
            new_text = pyperclip.paste() or ""
        except Exception as e:
            logger.error(f"[Main] 读取剪贴板失败: {e}")
            return

        new_text = new_text.strip()
        if not new_text or new_text == old_text.strip():
            logger.info("[Main] 划词未获取到新文本（可能无选区）")
            return

        logger.info(f"[Main] 划词抓取成功: {len(new_text)} 字符")
        self._show_window()
        if not self.config.get("clipboard_auto", False):
            # 自动监听关闭时才手动发射；开启时由监听器走既有管线，避免重复翻译
            self.bridge.clipboardChanged.emit(new_text)

        # 延时还原旧剪贴板；仅当剪贴板仍是我们抓取的内容时才还原（用户可能又复制了别的）
        QTimer.singleShot(1500, lambda: self._restore_clipboard(old_text, new_text))

    def _restore_clipboard(self, old_text: str, grabbed_text: str):
        """还原旧剪贴板内容，并通过抑制文本防止监听器误触发"""
        import pyperclip
        try:
            if (pyperclip.paste() or "").strip() != grabbed_text.strip():
                return  # 用户在此期间复制了新内容，不覆盖
            self.bridge._suppress_clipboard = old_text
            pyperclip.copy(old_text)
            logger.info("[Main] 已还原划词前的剪贴板内容")
        except Exception as e:
            logger.error(f"[Main] 还原剪贴板失败: {e}")

    def _cleanup_hotkeys(self):
        """清理快捷键监听"""
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:
                pass
            self._hotkey_listener = None


def main():
    """应用入口"""
    # 单实例锁：已有实例则激活其主窗口并立即退出（冒烟测试豁免，不影响 CI）
    if not _single_instance_guard():
        sys.exit(0)

    # DPI 感知必须先于任何窗口创建（否则透明/圆角/Acrylic 全部失效）
    _setup_dpi_awareness()

    app = QApplication(sys.argv)
    app.setApplicationName("翻译助手")
    app.setOrganizationName("TranslatorApp")

    # 应用图标（任务栏 / 窗口）
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))

    window = MainWindow()
    window.show()

    # 单实例：注册激活消息并监听（第二实例 PostMessage 请求激活主窗口）
    global _ACTIVATE_MSG_ID
    _ACTIVATE_MSG_ID = ctypes.windll.user32.RegisterWindowMessageW(_ACTIVATE_MSG_NAME)
    app._activate_filter = _ActivateFilter(window)  # 保持引用，防 GC
    app.installNativeEventFilter(app._activate_filter)

    # 冒烟测试模式：3 秒后自动退出
    if os.environ.get("TRANSLATOR_SMOKE_TEST"):
        logger.info("[Main] 冒烟测试模式：3 秒后自动退出")
        QTimer.singleShot(3000, app.quit)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
