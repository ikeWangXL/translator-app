"""
翻译管线：编排"接收文本 → 智能语言 → 流式翻译 → 保存历史"的完整流程。

从 bridge.py 中提取出来的纯业务逻辑，与 Qt 信号解耦，可直接单元测试。
"""

import threading

from config import Config
from utils import logger


def cjk_ratio(text: str) -> float:
    """文本中 CJK 汉字占比"""
    if not text:
        return 0.0
    cjk = sum(1 for ch in text if "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿")
    return cjk / len(text)


def resolve_smart_target(text: str, source_lang: str, target_lang: str,
                         config: Config) -> str:
    """
    智能目标语言：源文已是目标语言时自动改用备用语言，避免「中译中」。

    启发式规则：
    - 显式指定了相同的源/目标语言 → 备用语言
    - 目标是中文且文本 CJK 占比 > 20% → 备用语言
    - 目标是英文且文本几乎无 CJK 且含拉丁字母 → 中文
    """
    if not config.get("smart_target", True):
        return target_lang
    fallback = config.get("fallback_target_lang", "en")
    fallback_ok = bool(fallback) and fallback != target_lang

    if source_lang != "auto" and source_lang == target_lang:
        if fallback_ok:
            logger.info(f"[Pipeline] 智能目标：源/目标同为 {target_lang}，改用 {fallback}")
            return fallback
        return target_lang

    ratio = cjk_ratio(text)
    tl = target_lang.lower()
    if tl.startswith("zh") and ratio > 0.2 and fallback_ok:
        logger.info(f"[Pipeline] 智能目标：文本已是中文（CJK {ratio:.0%}），改用 {fallback}")
        return fallback
    if tl == "en" and ratio < 0.02 and any("a" <= ch.lower() <= "z" for ch in text):
        zh_fallback = fallback if fallback.lower().startswith("zh") else "zh-CN"
        if zh_fallback != target_lang:
            logger.info(f"[Pipeline] 智能目标：文本已是英文，改用 {zh_fallback}")
            return zh_fallback
    return target_lang


class TranslationPipeline:
    """编排一次完整的翻译流程。

    持有 bridge 引用以访问共享状态（_last_ocr、_last_translation 等）
    和发射 Qt 信号。不创建自己的 translator/history 实例。
    """

    def __init__(self, bridge):
        self._bridge = bridge

    def execute(self, text: str, source_lang: str, target_lang: str):
        """完整翻译流程：取消旧任务 → 智能语言 → 流式翻译 → 保存历史。

        由 bridge._do_translate 在后台线程中调用。
        """
        bridge = self._bridge

        # 取消上一个正在进行的翻译
        bridge._cancel_current_translation()
        cancel = threading.Event()
        bridge._cancel_event = cancel
        bridge._translating = True

        try:
            translator = bridge._translator
            if not translator:
                bridge._init_translator()
                translator = bridge._translator
            if not translator:
                bridge.translationResult.emit("错误：翻译引擎未初始化，请在设置中配置")
                return

            target_lang = resolve_smart_target(text, source_lang, target_lang, bridge.config)

            parts = []
            for delta in translator.translate_stream(text, source_lang, target_lang,
                                                     cancel_event=cancel):
                if cancel.is_set():
                    logger.info("[Pipeline] 翻译已被取消")
                    bridge.translationChunk.emit("[已取消]")
                    return
                parts.append(delta)
                bridge.translationChunk.emit(delta)

            if cancel.is_set():
                return

            result = "".join(parts).strip()
            if not result:
                logger.warning("[Pipeline] 翻译返回空结果")
                bridge.translationResult.emit("错误：模型未返回翻译结果，请检查模型是否支持该语言对")
                return
            bridge._last_translation = result
            bridge.translationResult.emit(result)
            self._save_history(text, result, source_lang, target_lang)

        except Exception as e:
            if cancel.is_set():
                return
            error_msg = str(e)
            logger.error(f"[Pipeline] 翻译失败: {error_msg}")
            bridge.errorOccurred.emit(error_msg)
            bridge.translationResult.emit(f"翻译失败: {error_msg}")
        finally:
            bridge._translating = False

    def _save_history(self, source: str, target: str, source_lang: str, target_lang: str):
        """保存历史记录，OCR 触发的翻译自动附带截图缩略图"""
        bridge = self._bridge
        try:
            if not source.strip() or not target.strip() or target.startswith("翻译失败"):
                return
            image = None
            last_ocr = bridge._last_ocr
            if last_ocr["text"] and source.strip() == last_ocr["text"].strip():
                image = last_ocr["image"] or None
                bridge._last_ocr = {"text": "", "image": ""}
            bridge._history.add(source, target, source_lang, target_lang, image)
            bridge.historyUpdated.emit()
        except Exception as e:
            logger.error(f"[Pipeline] 保存历史失败: {e}")
