"""
工具函数模块

提供：
- 日志配置
- 全局快捷键注册
- 其他辅助函数
"""

import logging
import sys
from pathlib import Path

from config import CONFIG_DIR

# ---- 日志配置 ----

LOG_DIR = CONFIG_DIR / "logs"


def setup_logger(name: str = "TranslatorApp") -> logging.Logger:
    """配置并返回 Logger 实例"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 文件日志
    file_handler = logging.FileHandler(
        LOG_DIR / "app.log", encoding="utf-8", mode="a"
    )
    file_handler.setLevel(logging.DEBUG)
    file_fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_fmt)

    # 控制台日志
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_fmt = logging.Formatter("[%(levelname)s] %(message)s")
    console_handler.setFormatter(console_fmt)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# 全局 logger 实例
logger = setup_logger()


# ---- 快捷键辅助 ----

# pynput 的 Key 映射：将 "ctrl+shift+s" 这样的字符串转为 pynput 可用的组合
# 注意：全局快捷键在 Phase 7 用 pynput 注册，这里只定义映射

MODIFIER_MAP = {
    "ctrl": "<ctrl>",
    "shift": "<shift>",
    "alt": "<alt>",
    "win": "<cmd>",
}


def parse_hotkey(hotkey_str: str) -> tuple:
    """
    将 "ctrl+shift+s" 解析为 (modifiers, key)
    返回 (['<ctrl>','<shift>'], 's')
    """
    parts = hotkey_str.lower().split("+")
    modifiers = []
    key = None
    for p in parts:
        if p in MODIFIER_MAP:
            modifiers.append(MODIFIER_MAP[p])
        else:
            key = p
    return modifiers, key


# ---- 其他辅助函数 ----

def truncate_text(text: str, max_len: int = 200) -> str:
    """截断文本显示"""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."
