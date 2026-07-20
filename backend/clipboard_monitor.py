"""
剪贴板监听模块

后台线程监听系统剪贴板变化，检测到新文本后通知上层。
支持：
- 自动监听模式：每次剪贴板变化时自动翻译
- 手动模式：按快捷键触发翻译当前剪贴板内容
"""

import time
from threading import Thread, Event
from typing import Callable, Optional

import pyperclip

from utils import logger


class ClipboardMonitor:
    """
    剪贴板监听器
    后台线程轮询剪贴板内容，检测到变化时触发回调。
    """

    def __init__(self, callback: Optional[Callable[[str], None]] = None):
        """
        :param callback: 剪贴板变化时的回调函数，参数为文本内容
        """
        self._callback = callback
        self._running = False
        self._thread: Optional[Thread] = None
        self._stop_event = Event()
        self._last_text: Optional[str] = None

    def start(self, auto_translate: bool = False):
        """
        启动剪贴板监听
        :param auto_translate: 是否自动翻译（True=检测到变化就自动触发回调）
        """
        if self._running:
            logger.warning("[Clipboard] 监听器已在运行")
            return

        self._auto_translate = auto_translate
        self._running = True
        self._stop_event.clear()
        # 记录当前剪贴板内容作为基准
        try:
            self._last_text = pyperclip.paste()
        except Exception:
            self._last_text = ""

        self._thread = Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()
        logger.info("[Clipboard] 剪贴板监听已启动")

    def stop(self):
        """停止剪贴板监听"""
        self._running = False
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)
        logger.info("[Clipboard] 剪贴板监听已停止")

    def get_current_text(self) -> str:
        """获取当前剪贴板文本"""
        try:
            return pyperclip.paste()
        except Exception as e:
            logger.error(f"[Clipboard] 读取剪贴板失败: {e}")
            return ""

    def _monitor_loop(self):
        """后台轮询循环"""
        check_interval = 0.5  # 500ms 检查一次

        while not self._stop_event.is_set():
            try:
                current = pyperclip.paste()

                # 检测到变化且不是空文本
                if current and current != self._last_text:
                    self._last_text = current
                    logger.info(f"[Clipboard] 检测到新内容 ({len(current)} 字符)")

                    if self._auto_translate and self._callback:
                        self._callback(current)

            except Exception as e:
                # 剪贴板访问偶尔会出错，忽略并继续
                logger.debug(f"[Clipboard] 检查异常: {e}")

            time.sleep(check_interval)

    @property
    def is_running(self) -> bool:
        return self._running
