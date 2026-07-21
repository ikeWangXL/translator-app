"""
翻译助手 — 历史与收藏面板

Tab 栏切换「历史」「收藏」，支持：
- 收藏 / 取消收藏（星标按钮）
- 收藏搜索 + 导出 Markdown / CSV
- 图片缩略图 + LightBox 查看
"""

import json
import time

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QPainter, QColor, QPixmap, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QVBoxLayout, QHBoxLayout, QScrollArea,
    QLineEdit, QPushButton, QFileDialog,
)

from ui.theme import _qc, _mono_font, PALETTES, WINDOW_RADIUS, OVERLAY_ALPHA_ACRYLIC
from ui.icons import ICONS, render_icon, pixmap_from_data_uri
from ui.widgets import IconButton, ClickableLabel


def _fmt_time(ts: int) -> str:
    d = time.localtime(ts)
    now = time.localtime()
    hm = time.strftime("%H:%M", d)
    if (d.tm_year, d.tm_mon, d.tm_mday) == (now.tm_year, now.tm_mon, now.tm_mday):
        return hm
    return f"{d.tm_mon}-{d.tm_mday} {hm}"


# ============================================================
# 星标按钮
# ============================================================

class StarButton(QWidget):
    """可缩放星标按钮：空心 ☆ ↔ 实心 ★"""

    toggled = Signal(bool)  # True = 已收藏

    def __init__(self, favorited: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._favorited = bool(favorited)
        self._hover = False
        self._scale = 1.0
        self._normal_color = PALETTES["dark"]["t50"]
        self._active_color = PALETTES["dark"]["accent"]
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(14)
        self._anim_timer.timeout.connect(self._anim_step)
        self._anim_dir = 0

    def set_palette(self, palette):
        self._normal_color = palette["t50"]
        self._active_color = palette["accent"]
        self.update()

    def set_favorited(self, favorited: bool):
        if favorited != self._favorited:
            self._favorited = favorited
            self._anim_dir = 1  # 放大
            self._scale = 1.0
            self._anim_timer.start()
            self.update()

    def _anim_step(self):
        if self._anim_dir == 1:  # 放大
            self._scale += 0.08
            if self._scale >= 1.35:
                self._anim_dir = -1
        elif self._anim_dir == -1:  # 回弹
            self._scale -= 0.05
            if self._scale <= 1.0:
                self._scale = 1.0
                self._anim_dir = 0
                self._anim_timer.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(14, 14)
        p.scale(self._scale, self._scale)
        icon_svg = ICONS["star_fill" if self._favorited else "star"]
        color = self._active_color if self._favorited else (
            self._active_color if self._hover else self._normal_color)
        icon = render_icon(icon_svg, color, 16)
        # 手动渲染到当前 painter
        px = icon.pixmap(16, 16)
        p.drawPixmap(-8, -8, 16, 16, px)
        p.end()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._favorited = not self._favorited
            self._anim_dir = 1
            self._scale = 1.0
            self._anim_timer.start()
            self.toggled.emit(self._favorited)
            self.update()
        super().mouseReleaseEvent(event)


# ============================================================
# 列表项
# ============================================================

class _RecordItem(QFrame):
    """单条记录行：缩略图（可选）+ 译文 + 原文 + 元信息 + 星标"""

    recordClicked = Signal(dict)
    imageClicked = Signal(QPixmap)
    starToggled = Signal(dict, bool)  # (record, favorited)

    def __init__(self, rec: dict, thumb: QPixmap, favorited: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("hItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rec = rec
        self._thumb = thumb

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(10)

        # 缩略图
        if not thumb.isNull():
            img = ClickableLabel(self)
            img.setObjectName("hThumb")
            img.setFixedSize(56, 56)
            img.setToolTip("点击查看大图")
            scaled = thumb.scaled(56, 56,
                                  Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
            img.setPixmap(scaled)
            img.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img.clicked.connect(lambda: self.imageClicked.emit(self._thumb))
            lay.addWidget(img)

        # 文本
        texts = QVBoxLayout()
        texts.setSpacing(3)
        target = QLabel(rec.get("target", ""), self)
        target.setObjectName("hTarget")
        target.setWordWrap(True)
        fm = target.fontMetrics()
        target.setMaximumHeight(fm.lineSpacing() * 3)
        source = QLabel(rec.get("source", ""), self)
        source.setObjectName("hSource")
        meta_text = f"{_fmt_time(rec.get('ts', 0))} · {rec.get('source_lang', '')} → {rec.get('target_lang', '')}"
        meta = QLabel(meta_text, self)
        meta.setObjectName("hMeta")
        meta.setFont(_mono_font())
        texts.addWidget(target)
        texts.addWidget(source)
        texts.addWidget(meta)
        lay.addLayout(texts, 1)

        # 星标
        self.star = StarButton(favorited, self)
        self.star.toggled.connect(lambda f: self.starToggled.emit(self._rec, f))
        lay.addWidget(self.star, 0, Qt.AlignmentFlag.AlignTop)

    def mouseReleaseEvent(self, event):
        # 点星标时不触发条目点击
        if self.star.geometry().contains(event.position().toPoint()):
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.recordClicked.emit(self._rec)
        super().mouseReleaseEvent(event)


# ============================================================
# 面板主体
# ============================================================

class HistoryPanel(QWidget):
    """历史面板：覆盖全窗，Tab 栏切换「历史」「收藏」"""

    recordSelected = Signal(dict)
    imageSelected = Signal(QPixmap)
    favoriteAdded = Signal(dict)     # 从历史 Tab 收藏
    favoriteRemoved = Signal(str)    # record_id，从收藏 Tab 取消

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self.setObjectName("historyOverlay")
        self.setProperty("class", "overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.bridge = bridge
        self._palette = PALETTES["dark"]
        self._backdrop_active = False
        self._tab = "history"  # "history" | "favorites"
        self.hide()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 头部 ----
        head = QFrame(self)
        head.setObjectName("panelHead")
        head.setFixedHeight(40)
        head_lay = QHBoxLayout(head)
        head_lay.setContentsMargins(14, 0, 6, 0)
        head_lay.setSpacing(0)

        # Tab 栏
        self._build_tab_bar(head_lay, head)
        head_lay.addStretch(1)

        self.btn_close = IconButton("close", "", parent=head)
        btn_clear = IconButton("trash", "清空全部历史", size=0,
                               icon_px=13, kind="mini", text="清空", parent=head)
        btn_clear.setFixedHeight(24)
        btn_clear.clicked.connect(self.clear_all)
        head_lay.addWidget(btn_clear)
        head_lay.addWidget(self.btn_close)
        root.addWidget(head)

        # ---- 收藏搜索栏 ----
        self._search_bar = QWidget(self)
        search_lay = QHBoxLayout(self._search_bar)
        search_lay.setContentsMargins(12, 8, 12, 8)
        search_lay.setSpacing(6)
        self._search_icon = QLabel(self._search_bar)
        self._search_icon.setPixmap(render_icon(ICONS["search"],
                                   PALETTES["dark"]["t30"], 13).pixmap(13, 13))
        self._search_input = QLineEdit(self._search_bar)
        self._search_input.setProperty("class", "textInp")
        self._search_input.setFont(_mono_font())
        self._search_input.setPlaceholderText("搜索原文或译文…")
        self._search_input.setClearButtonEnabled(True)
        search_lay.addWidget(self._search_icon)
        search_lay.addWidget(self._search_input, 1)
        self._search_bar.hide()
        root.addWidget(self._search_bar)

        # ---- 内容区（可滚动） ----
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_container = QWidget()
        self.list_lay = QVBoxLayout(self.list_container)
        self.list_lay.setContentsMargins(6, 6, 6, 6)
        self.list_lay.setSpacing(0)
        self.list_lay.addStretch(1)
        self.scroll.setWidget(self.list_container)
        root.addWidget(self.scroll, 1)

        # ---- 收藏底部栏 ----
        self._fav_footer = QWidget(self)
        fav_foot_lay = QHBoxLayout(self._fav_footer)
        fav_foot_lay.setContentsMargins(12, 10, 12, 10)
        fav_foot_lay.setSpacing(7)
        self._fav_count = QLabel("共 0 条收藏", self._fav_footer)
        self._fav_count.setObjectName("hMeta")
        fav_foot_lay.addWidget(self._fav_count)
        fav_foot_lay.addStretch(1)
        btn_export_md = QPushButton("导出 MD", self._fav_footer)
        btn_export_md.setProperty("kind", "mini")
        btn_export_md.setFixedHeight(24)
        btn_export_md.setFont(_mono_font())
        btn_export_csv = QPushButton("导出 CSV", self._fav_footer)
        btn_export_csv.setProperty("kind", "mini")
        btn_export_csv.setFixedHeight(24)
        btn_export_csv.setFont(_mono_font())
        btn_export_md.clicked.connect(self._export_md)
        btn_export_csv.clicked.connect(self._export_csv)
        fav_foot_lay.addWidget(btn_export_md)
        fav_foot_lay.addWidget(btn_export_csv)
        self._fav_footer.hide()
        root.addWidget(self._fav_footer)

        # 搜索 debounce
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self._do_search)
        self._search_input.textChanged.connect(lambda: self._search_timer.start())

        self.btn_close.clicked.connect(self.hide)

    # ============================================================
    # Tab 栏
    # ============================================================

    def _build_tab_bar(self, parent_layout, parent_widget):
        """构建 Tab 栏容器 + 两个 Pill 按钮 + 底部指示器"""
        self._tab_container = QWidget(parent_widget)
        tc_lay = QHBoxLayout(self._tab_container)
        tc_lay.setContentsMargins(0, 0, 0, 0)
        tc_lay.setSpacing(2)

        self._tab_btn_hist = QPushButton("历史", self._tab_container)
        self._tab_btn_fav = QPushButton("收藏", self._tab_container)
        for btn in (self._tab_btn_hist, self._tab_btn_fav):
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFont(_mono_font())
            btn.setFixedHeight(26)
            btn.setMinimumWidth(50)
            btn.setStyleSheet("""
                QPushButton { border: none; border-radius: 6px; padding: 0 12px;
                              font-size: 11px; font-weight: bold; }
                QPushButton:checked { background: transparent; }
                QPushButton:!checked { color: transparent; background: transparent; }
            """)

        self._tab_btn_hist.setChecked(True)
        self._tab_btn_hist.clicked.connect(lambda: self._switch_tab("history"))
        self._tab_btn_fav.clicked.connect(lambda: self._switch_tab("favorites"))

        tc_lay.addWidget(self._tab_btn_hist)
        tc_lay.addWidget(self._tab_btn_fav)

        # 底部指示器（画在 tab_container 上）
        self._tab_indicator_x = 0
        self._tab_indicator_w = 0
        self._tab_indicator_target_x = 0
        self._tab_indicator_target_w = 0
        self._tab_indicator_alpha = 0.0
        self._tab_indicator_color = _qc(PALETTES["dark"]["accent"])

        self._tab_indicator_timer = QTimer(self)
        self._tab_indicator_timer.setInterval(14)
        self._tab_indicator_timer.timeout.connect(self._anim_indicator)

        parent_layout.addWidget(self._tab_container)

    def _switch_tab(self, tab: str):
        if tab == self._tab:
            return
        self._tab = tab
        self._tab_btn_hist.setChecked(tab == "history")
        self._tab_btn_fav.setChecked(tab == "favorites")
        self._search_bar.setVisible(tab == "favorites")
        self._fav_footer.setVisible(tab == "favorites")

        # 指示器动画
        btn = self._tab_btn_fav if tab == "favorites" else self._tab_btn_hist
        self._tab_indicator_target_x = btn.x() + self._tab_container.x()
        self._tab_indicator_target_w = btn.width()
        self._tab_indicator_alpha = 0.0
        self._tab_indicator_timer.start()

        self.reload()

    def _anim_indicator(self):
        speed = 0.25
        self._tab_indicator_x += (self._tab_indicator_target_x - self._tab_indicator_x) * speed
        self._tab_indicator_w += (self._tab_indicator_target_w - self._tab_indicator_w) * speed
        self._tab_indicator_alpha += (1.0 - self._tab_indicator_alpha) * speed
        self._tab_container.update()  # 重绘指示器

        if abs(self._tab_indicator_x - self._tab_indicator_target_x) < 0.5 and \
           abs(self._tab_indicator_w - self._tab_indicator_target_w) < 0.5 and \
           self._tab_indicator_alpha > 0.95:
            self._tab_indicator_x = float(self._tab_indicator_target_x)
            self._tab_indicator_w = float(self._tab_indicator_target_w)
            self._tab_indicator_alpha = 1.0
            self._tab_indicator_timer.stop()
            self._tab_container.update()

    # ============================================================
    # 覆盖层绘制
    # ============================================================

    def set_visual(self, palette, backdrop_active: bool):
        self._palette = palette
        self._backdrop_active = bool(backdrop_active)
        self._tab_indicator_color = _qc(palette["accent"])
        for sw in self.findChildren(StarButton):
            sw.set_palette(palette)
        si_color = palette["t30"] if palette is PALETTES["dark"] else palette["t50"]
        self._search_icon.setPixmap(
            render_icon(ICONS["search"], si_color, 13).pixmap(13, 13))
        self._tab_container.update()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, g, b, a = self._palette["overlay_bg"]
        if self._backdrop_active:
            a = OVERLAY_ALPHA_ACRYLIC
        rect = self.rect()
        path = QPainterPath()
        path.addRoundedRect(rect.x() + 0.5, rect.y() + 0.5,
                            rect.width() - 1.0, rect.height() - 1.0,
                            WINDOW_RADIUS, WINDOW_RADIUS)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillPath(path, QColor(r, g, b, a))

        # 底部指示器
        if hasattr(self, '_tab_indicator_alpha') and self._tab_indicator_alpha > 0:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            c = QColor(self._tab_indicator_color)
            c.setAlpha(int(c.alpha() * self._tab_indicator_alpha))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(
                self._tab_indicator_x, self._tab_container.y() + self._tab_container.height() - 2,
                self._tab_indicator_w, 2, 1, 1)

        p.end()

    # ============================================================
    # 数据加载
    # ============================================================

    def reload(self):
        while self.list_lay.count() > 1:
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if self._tab == "history":
            self._load_history()
        else:
            self._load_favorites("")

    def _load_history(self):
        try:
            records = json.loads(self.bridge.getHistory() or "[]")
        except Exception:
            records = []

        if not records:
            empty = QLabel("暂无翻译历史", self.list_container)
            empty.setObjectName("hEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_lay.insertWidget(0, empty)
            return

        for rec in records:
            thumb = QPixmap()
            if rec.get("has_image"):
                thumb = pixmap_from_data_uri(self.bridge.getHistoryImage(rec.get("id", "")))
            # 检查是否已收藏
            favorited = self.bridge.isFavorited(
                rec.get("source", ""), rec.get("target", ""))
            item = _RecordItem(rec, thumb, favorited, self.list_container)
            item.recordClicked.connect(self._on_record)
            item.imageClicked.connect(self.imageSelected.emit)
            item.starToggled.connect(self._on_star_toggled)
            self.list_lay.insertWidget(self.list_lay.count() - 1, item)

    def _load_favorites(self, query: str):
        try:
            records = json.loads(self.bridge.searchFavorites(query) or "[]")
        except Exception:
            records = []

        self._fav_count.setText(f"共 {len(records)} 条收藏")

        if not records:
            empty = QLabel("☆ 暂无收藏\n翻译后可点击星标收藏", self.list_container)
            empty.setObjectName("hEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_lay.insertWidget(0, empty)
            return

        for rec in records:
            thumb = QPixmap()
            if rec.get("has_image"):
                thumb = pixmap_from_data_uri(self.bridge.getFavoriteImage(rec.get("id", "")))
            item = _RecordItem(rec, thumb, True, self.list_container)
            item.recordClicked.connect(self._on_record)
            item.imageClicked.connect(self.imageSelected.emit)
            item.starToggled.connect(self._on_star_toggled)
            self.list_lay.insertWidget(self.list_lay.count() - 1, item)

    def _do_search(self):
        query = self._search_input.text()
        self._load_favorites(query)

    # ============================================================
    # 交互
    # ============================================================

    def _on_record(self, rec: dict):
        self.recordSelected.emit(rec)
        self.hide()

    def _on_star_toggled(self, rec: dict, favorited: bool):
        if favorited:
            # 收藏
            self.bridge.addFavorite(
                rec.get("source", ""),
                rec.get("target", ""),
                rec.get("source_lang", "auto"),
                rec.get("target_lang", "zh-CN"),
                ""  # 历史缩略图在 history_images，暂不跨目录复制
            )
            self.favoriteAdded.emit(rec)
        else:
            # 取消收藏
            rid = rec.get("id", "")
            self.bridge.removeFavorite(rid)
            self.favoriteRemoved.emit(rid)
            # 如果在收藏 Tab，刷新
            if self._tab == "favorites":
                self.reload()

    def _export_md(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出收藏为 Markdown", "favorites.md",
            "Markdown (*.md);;所有文件 (*.*)")
        if path:
            result = self.bridge.exportFavoritesMd(path)
            panel = self.parentWidget()
            if hasattr(panel, "show_toast"):
                panel.show_toast(result)

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "导出收藏为 CSV", "favorites.csv",
            "CSV (*.csv);;所有文件 (*.*)")
        if path:
            result = self.bridge.exportFavoritesCsv(path)
            panel = self.parentWidget()
            if hasattr(panel, "show_toast"):
                panel.show_toast(result)

    def clear_all(self):
        if self._tab == "history":
            self.bridge.clearHistory()
        self.reload()
        panel = self.parentWidget()
        if hasattr(panel, "show_toast"):
            panel.show_toast("历史已清空" if self._tab == "history" else "收藏已清空")

    def show_panel(self):
        self.reload()
        self.show()
        self.raise_()
