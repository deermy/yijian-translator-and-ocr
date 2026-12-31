import math
from typing import List, Optional
from PySide6.QtCore import QEvent, Qt, QPoint, QSize, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import APP_VERSION
from glossary import GlossaryEntry


EDITORIAL_POPUP_STYLE = """
QFrame#card {
    background-color: #faf6ee;
    border: 1px solid #d8ccb8;
    border-top: 3px solid #a61f16;
    border-radius: 3px;
}
QLabel#kicker {
    color: #a61f16;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
}
QLabel#sealBadge {
    background-color: #a61f16;
    color: #faf6ee;
    border: 1px solid #821610;
    border-radius: 2px;
    font-family: "SimSun", "Noto Serif SC", serif;
    font-size: 13px;
    font-weight: 700;
    min-width: 22px;
    max-width: 22px;
    min-height: 22px;
    max-height: 22px;
}
QLabel#title {
    color: #1e1c1a;
    font-family: "SimSun", "Noto Serif SC", "Georgia", serif;
    font-size: 19px;
    font-weight: 700;
    letter-spacing: 2px;
}
QLabel#engine {
    color: #6b6257;
    font-size: 10px;
    font-weight: 600;
    background-color: #f3ece0;
    border: 1px solid #d6c8b2;
    border-radius: 2px;
    padding: 2px 7px;
}
QFrame#mastheadRule {
    background-color: #1e1c1a;
    max-height: 1px;
    min-height: 1px;
}
QFrame#mastheadSubRule {
    background-color: #dfd3be;
    max-height: 1px;
    min-height: 1px;
}
QFrame#hairline {
    background-color: #e4d9c7;
    max-height: 1px;
    min-height: 1px;
}
QLabel#sectionTag {
    color: #8c7b65;
    font-family: "SimSun", "Microsoft YaHei UI", serif;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
}
QLabel#colophon {
    color: #a39786;
    font-size: 10px;
    letter-spacing: 0.4px;
}
QCheckBox#ocrAutoChk {
    color: #5c5349;
    font-size: 11px;
    font-weight: 600;
    spacing: 5px;
}
QPushButton#ocrTranslateBtn {
    background-color: #a61f16;
    border: 1px solid #821610;
    border-radius: 2px;
    color: #faf6ee;
    font-size: 11px;
    font-weight: 600;
    padding: 2px 10px;
}
QPushButton#ocrTranslateBtn:hover {
    background-color: #1e1c1a;
    border-color: #1e1c1a;
}
QLabel#note {
    color: #8a2618;
    font-size: 11px;
    background-color: #f4ead9;
    border-left: 3px solid #a61f16;
    border-top: 1px solid #e2d4be;
    border-right: 1px solid #e2d4be;
    border-bottom: 1px solid #e2d4be;
    border-radius: 1px;
    padding: 5px 9px;
}
QLabel#terms {
    color: #36302a;
    font-size: 11px;
    background-color: #f3ece0;
    border-left: 3px solid #8c7b65;
    border-top: 1px solid #e0d5c2;
    border-right: 1px solid #e0d5c2;
    border-bottom: 1px solid #e0d5c2;
    border-radius: 1px;
    padding: 5px 9px;
}
QTextEdit#srcBox {
    background-color: transparent;
    border: none;
    border-left: 2px solid #cbb9a1;
    color: #5c5349;
    font-family: "Microsoft YaHei UI", "Georgia", "Noto Serif SC", sans-serif;
    font-style: normal;
    font-size: 12px;
    padding: 2px 0 2px 9px;
}
QTextEdit#dstBox {
    background-color: #fffdf8;
    border: 1px solid #e2d7c5;
    border-radius: 2px;
    color: #1e1c1a;
    font-family: "Microsoft YaHei UI", "Noto Serif SC", sans-serif;
    font-size: 14px;
    padding: 9px 11px;
}
QPushButton#toolBtn {
    background-color: transparent;
    border: 1px solid #cfc2ad;
    border-radius: 2px;
    color: #2d2925;
    font-size: 11px;
    font-weight: 600;
    padding: 0px 8px;
    min-height: 22px;
    max-height: 22px;
}
QPushButton#toolBtn:hover {
    border-color: #a61f16;
    color: #a61f16;
    background-color: #f2eade;
}
QPushButton#toolBtn:checked {
    background-color: #1e1c1a;
    border-color: #1e1c1a;
    color: #faf6ee;
}
QPushButton#inlineCopyBtn {
    background-color: transparent;
    border: 1px solid #dcd1bf;
    border-radius: 2px;
    color: #6b6257;
    font-size: 10px;
    font-weight: 600;
    padding: 1px 6px;
}
QPushButton#inlineCopyBtn:hover {
    border-color: #a61f16;
    color: #a61f16;
    background-color: #f2eade;
}
QPushButton#closeBtn {
    background-color: transparent;
    border: 1px solid #cfc2ad;
    border-radius: 2px;
    color: #6b6257;
    font-size: 14px;
    font-weight: 400;
    min-width: 24px;
    max-width: 24px;
    min-height: 22px;
    max-height: 22px;
    padding: 0px 0px 1px 0px;
}
QPushButton#closeBtn:hover {
    background-color: #a61f16;
    border-color: #a61f16;
    color: #faf6ee;
}
QScrollBar:vertical {
    background: transparent;
    width: 5px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #d2c5b0;
    border-radius: 2px;
    min-height: 18px;
}
QScrollBar::handle:vertical:hover {
    background: #a61f16;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
"""


def _apply_paper_shadow(widget: QWidget, blur: int = 20, dx: int = 0, dy: int = 6, alpha: int = 70) -> None:
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setOffset(dx, dy)
    shadow.setColor(QColor(22, 22, 20, alpha))
    widget.setGraphicsEffect(shadow)


class _CompactTextEdit(QTextEdit):
    """QTextEdit with compact sizeHint instead of Qt's bloated 192px default."""

    def __init__(self, preferred_lines: float = 4, extra_px: int = 20, parent=None):
        super().__init__(parent)
        self._preferred_lines = float(preferred_lines)
        self._extra_px = extra_px
        self._custom_height: Optional[int] = None

    def height_for_lines(self, lines: float) -> int:
        return max(36, round(self.fontMetrics().lineSpacing() * lines + self._extra_px))

    def preferred_height(self) -> int:
        if self._custom_height is not None:
            return self._custom_height
        return self.height_for_lines(self._preferred_lines)

    def set_custom_height(self, height: Optional[int]) -> None:
        if self._custom_height != height:
            self._custom_height = height
            self.updateGeometry()

    def auto_height_for_text(self, text_width: int, min_lines: float, max_lines: float) -> int:
        min_h = self.height_for_lines(min_lines)
        max_h = self.height_for_lines(max_lines)
        if text_width <= 0:
            return min_h
        doc = self.document().clone(self)
        doc.setTextWidth(text_width)
        content_h = math.ceil(doc.size().height()) + max(6, self._extra_px - 6)
        return min(max(content_h, min_h), max_h)

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), self.preferred_height())


class TranslationPopup(QWidget):
    ocr_auto_translate_toggled = Signal(bool)
    ocr_translate_requested = Signal(str)
    winrt_lang_switch_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(412)
        self.setMaximumWidth(640)
        self._drag_pos: Optional[QPoint] = None
        self._pinned = False
        self._expanded = False
        self._user_resized = False
        self._stream_started = False
        self._stream_buffer: List[str] = []
        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setInterval(70)
        self._flush_timer.timeout.connect(self._flush_stream_buffer)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 14)

        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setStyleSheet(EDITORIAL_POPUP_STYLE)
        _apply_paper_shadow(self.card, blur=24, dx=0, dy=8, alpha=75)
        outer.addWidget(self.card)

        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(16, 10, 16, 11)
        layout.setSpacing(6)

        # Top kicker & controls row
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(4)
        self.lbl_kicker = QLabel("译 笺 · 随 记")
        self.lbl_kicker.setObjectName("kicker")

        self.btn_expand = QPushButton("展开")
        self.btn_expand.setObjectName("toolBtn")
        self.btn_expand.setCheckable(True)
        self.btn_expand.toggled.connect(self._on_expand_toggled)

        self.btn_pin = QPushButton("固定")
        self.btn_pin.setObjectName("toolBtn")
        self.btn_pin.setCheckable(True)
        self.btn_pin.toggled.connect(self._on_pin_toggled)

        self.btn_copy = QPushButton("复制")
        self.btn_copy.setObjectName("toolBtn")
        self.btn_copy.clicked.connect(self._copy_result)

        self.btn_settings = QPushButton("设置")
        self.btn_settings.setObjectName("toolBtn")

        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("closeBtn")
        self.btn_close.clicked.connect(self.hide)

        top_row.addWidget(self.lbl_kicker, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addStretch(1)
        top_row.addWidget(self.btn_expand, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(self.btn_pin, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(self.btn_copy, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(self.btn_settings, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top_row)

        # Serif masthead + vermilion seal + engine badge
        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.setSpacing(7)
        self.lbl_seal = QLabel("译")
        self.lbl_seal.setObjectName("sealBadge")
        self.lbl_seal.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title = QLabel("译笺")
        self.lbl_title.setObjectName("title")
        self.lbl_engine = QLabel("就绪")
        self.lbl_engine.setObjectName("engine")
        self.lbl_engine.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head_row.addWidget(self.lbl_seal, 0, Qt.AlignmentFlag.AlignVCenter)
        head_row.addWidget(self.lbl_title)
        head_row.addStretch(1)
        head_row.addWidget(self.lbl_engine, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(head_row)

        rule_box = QVBoxLayout()
        rule_box.setContentsMargins(0, 1, 0, 1)
        rule_box.setSpacing(2)
        rule = QFrame()
        rule.setObjectName("mastheadRule")
        sub_rule = QFrame()
        sub_rule.setObjectName("mastheadSubRule")
        rule_box.addWidget(rule)
        rule_box.addWidget(sub_rule)
        layout.addLayout(rule_box)

        # Source excerpt (upright reading style)
        src_head_row = QHBoxLayout()
        src_head_row.setContentsMargins(0, 0, 0, 0)
        self.lbl_src = QLabel("原 文")
        self.lbl_src.setObjectName("sectionTag")
        self.btn_copy_src = QPushButton("复制原文")
        self.btn_copy_src.setObjectName("inlineCopyBtn")
        self.btn_copy_src.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_src.clicked.connect(self._copy_source)
        src_head_row.addWidget(self.lbl_src)
        src_head_row.addStretch(1)
        src_head_row.addWidget(self.btn_copy_src)
        self.src_section = QWidget()
        src_sec_layout = QVBoxLayout(self.src_section)
        src_sec_layout.setContentsMargins(0, 0, 0, 0)
        src_sec_layout.setSpacing(6)
        src_sec_layout.addLayout(src_head_row)

        self.src_box = _CompactTextEdit(preferred_lines=2, extra_px=12)
        self.src_box.setObjectName("srcBox")
        self.src_box.setReadOnly(True)
        self.src_box.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._src_default_h = self.src_box.preferred_height()
        self.src_box.setMinimumHeight(self._src_default_h)
        src_sec_layout.addWidget(self.src_box)

        self.hairline = QFrame()
        self.hairline.setObjectName("hairline")
        src_sec_layout.addWidget(self.hairline)
        layout.addWidget(self.src_section)

        # Translation body
        dst_head_row = QHBoxLayout()
        dst_head_row.setContentsMargins(0, 0, 0, 0)
        dst_head_row.setSpacing(4)
        self.lbl_dst = QLabel("译 文")
        self.lbl_dst.setObjectName("sectionTag")
        self.btn_copy_both = QPushButton("复制对照")
        self.btn_copy_both.setObjectName("inlineCopyBtn")
        self.btn_copy_both.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_both.setToolTip("同时复制原文和译文")
        self.btn_copy_both.clicked.connect(self._copy_both)
        dst_head_row.addWidget(self.lbl_dst)
        dst_head_row.addStretch(1)
        dst_head_row.addWidget(self.btn_copy_both)
        layout.addLayout(dst_head_row)

        self.dst_box = _CompactTextEdit(preferred_lines=4.5, extra_px=29)
        self.dst_box.setObjectName("dstBox")
        self.dst_box.setReadOnly(True)
        self.dst_box.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._dst_default_h = self.dst_box.preferred_height()
        self.dst_box.setMinimumHeight(self._dst_default_h)
        layout.addWidget(self.dst_box, 1)

        # Contextual OCR action bar (only shown after OCR-only recognition)
        self.ocr_bar = QWidget()
        ocr_bar_layout = QHBoxLayout(self.ocr_bar)
        ocr_bar_layout.setContentsMargins(0, 2, 0, 0)
        ocr_bar_layout.setSpacing(8)
        self.chk_ocr_auto = QCheckBox("识别后自动翻译")
        self.chk_ocr_auto.setObjectName("ocrAutoChk")
        self.chk_ocr_auto.toggled.connect(self.ocr_auto_translate_toggled.emit)
        self.btn_winrt_lang = QPushButton("中英")
        self.btn_winrt_lang.setObjectName("inlineCopyBtn")
        self.btn_winrt_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_winrt_lang.setToolTip("切换系统 OCR 语言（中英混合 / 纯英文）并重新识别")
        self.btn_winrt_lang.clicked.connect(self._on_winrt_lang_toggle)
        self.btn_winrt_lang.hide()
        self.btn_ocr_translate = QPushButton("翻译此文本")
        self.btn_ocr_translate.setObjectName("ocrTranslateBtn")
        self.btn_ocr_translate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ocr_translate.clicked.connect(self._on_ocr_translate_click)
        ocr_bar_layout.addWidget(self.chk_ocr_auto)
        ocr_bar_layout.addWidget(self.btn_winrt_lang)
        ocr_bar_layout.addStretch(1)
        ocr_bar_layout.addWidget(self.btn_ocr_translate)
        self.ocr_bar.hide()
        layout.addWidget(self.ocr_bar)

        # Note (e.g. fallback warning)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("note")
        self.lbl_note.setWordWrap(True)
        self.lbl_note.hide()
        layout.addWidget(self.lbl_note)

        # Matched glossary terms
        self.lbl_terms = QLabel("")
        self.lbl_terms.setObjectName("terms")
        self.lbl_terms.setWordWrap(True)
        self.lbl_terms.hide()
        layout.addWidget(self.lbl_terms)

        # Quiet colophon footer + bottom-right resize grip
        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        lbl_colophon = QLabel(f"译笺 v{APP_VERSION} · Esc 收起 · 拖拽右下角调节大小")
        lbl_colophon.setObjectName("colophon")
        grip_row.addWidget(lbl_colophon)
        grip_row.addStretch(1)
        self.size_grip = QSizeGrip(self)
        self.size_grip.setFixedSize(12, 12)
        self.size_grip.setToolTip("拖拽调整窗口大小")
        self.size_grip.installEventFilter(self)
        grip_row.addWidget(self.size_grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(grip_row)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.hide)

    def _on_pin_toggled(self, checked: bool) -> None:
        self._pinned = checked

    def _on_expand_toggled(self, checked: bool) -> None:
        self._expanded = checked
        self.btn_expand.setText("收起" if checked else "展开")
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        if checked:
            self._user_resized = True
            target_w = min(584, geo.width() - 24)
            target_h = min(504, geo.height() - 24)
            self.resize(target_w, target_h)
        else:
            self._user_resized = False
            self._auto_fit_dst_height(resize_popup=False)
            self.resize(412, max(self.sizeHint().height(), 230))
        self._keep_inside_screen()

    def _sync_header_alignment(self) -> None:
        if not self.isVisible():
            return
        controls_w = self.btn_close.geometry().right() - self.btn_expand.geometry().left() + 1
        if controls_w > 0:
            self.lbl_engine.setMinimumWidth(controls_w)
            self.lbl_engine.updateGeometry()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_header_alignment)

    def _keep_inside_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = min(max(self.x(), geo.left() + 8), geo.right() - self.width() - 8)
        y = min(max(self.y(), geo.top() + 8), geo.bottom() - self.height() - 8)
        self.move(x, y)

    def _auto_fit_src_height(self, resize_popup: bool = True) -> None:
        if self._user_resized or self._expanded:
            return
        vp_w = self.src_box.viewport().width()
        if vp_w < 100:
            vp_w = max(self.width(), 412) - 68
        target_h = self.src_box.auto_height_for_text(vp_w, min_lines=2, max_lines=5)
        cur_h = self.src_box.height() if self.isVisible() and self.src_box.height() > 0 else self.src_box.preferred_height()
        self.src_box.set_custom_height(target_h)
        if resize_popup and self.src_section.isVisible() and target_h != cur_h:
            self.resize(self.width(), max(self.minimumSizeHint().height(), self.height() + (target_h - cur_h)))
            self._keep_inside_screen()

    def _auto_fit_dst_height(self, resize_popup: bool = True, max_lines: float = 10.5) -> None:
        if self._user_resized or self._expanded:
            return
        # Available width for text inside dst_box viewport:
        # outer margins (12+12=24) + card margins (16+16=32) + dstBox border+padding (24) = 80
        vp_w = self.dst_box.viewport().width()
        if vp_w < 100:
            vp_w = max(self.width(), 412) - 80
        target_h = self.dst_box.auto_height_for_text(vp_w, min_lines=4.5, max_lines=max_lines)
        cur_h = self.dst_box.height() if self.isVisible() and self.dst_box.height() > 0 else self.dst_box.preferred_height()
        self.dst_box.set_custom_height(target_h)
        if resize_popup and target_h != cur_h:
            self.resize(self.width(), max(self.minimumSizeHint().height(), self.height() + (target_h - cur_h)))
            self._keep_inside_screen()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.size_grip and event.type() == QEvent.Type.MouseButtonPress:
            self._user_resized = True
        return super().eventFilter(obj, event)

    def _flash_button(self, btn: QPushButton, temp_text: str, restore_text: str) -> None:
        btn.setText(temp_text)
        QTimer.singleShot(1200, lambda b=btn, t=restore_text: b.setText(t))

    def _copy_result(self) -> None:
        text = self.dst_box.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self._flash_button(self.btn_copy, "已复制", "复制")

    def _copy_source(self) -> None:
        text = self.src_box.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self._flash_button(self.btn_copy_src, "已复制", "复制原文")

    def _copy_both(self) -> None:
        src = self.src_box.toPlainText().strip()
        dst = self.dst_box.toPlainText().strip()
        if src and dst:
            QApplication.clipboard().setText(f"{src}\n\n{dst}")
            self._flash_button(self.btn_copy_both, "已复制", "复制对照")
        elif src or dst:
            QApplication.clipboard().setText(src or dst)
            self._flash_button(self.btn_copy_both, "已复制", "复制对照")

    def _on_winrt_lang_toggle(self) -> None:
        cur = getattr(self, "_winrt_lang", "zh-Hans-CN")
        nxt = "en-US" if cur != "en-US" else "zh-Hans-CN"
        self.set_winrt_lang_button(nxt)
        self.winrt_lang_switch_requested.emit(nxt)

    def set_winrt_lang_button(self, lang: str, visible: bool = True) -> None:
        self._winrt_lang = lang or "zh-Hans-CN"
        self.btn_winrt_lang.setText("纯英" if self._winrt_lang == "en-US" else "中英")
        self.btn_winrt_lang.setVisible(visible)

    def _on_ocr_translate_click(self) -> None:
        text = self.dst_box.toPlainText().strip()
        if text:
            self.ocr_translate_requested.emit(text)

    def show_loading(self, source_text: str, engine_label: str, preserve_position: bool = False) -> None:
        self._stream_started = False
        self._stream_buffer.clear()
        self._flush_timer.stop()
        self.src_section.show()
        self.lbl_dst.setText("译 文")
        self.btn_copy_both.show()
        self.ocr_bar.hide()
        if not self._pinned and not self._expanded:
            self._user_resized = False
        self.src_box.setPlainText(source_text)
        self.dst_box.setPlainText("正在排版翻译...")
        if not self._user_resized and not self._expanded:
            self._auto_fit_src_height(resize_popup=False)
            self.dst_box.set_custom_height(self.dst_box.height_for_lines(4.5))
        self.lbl_engine.setText(engine_label)
        self._sync_header_alignment()
        self.lbl_note.hide()
        self.lbl_terms.hide()
        if preserve_position and self.isVisible():
            self.adjustSize()
            self._keep_inside_screen()
        else:
            self._move_near_cursor()
        self.show()
        self.raise_()
        self.activateWindow()

    def append_stream_chunk(self, chunk: str) -> None:
        if not chunk:
            return
        self._stream_buffer.append(chunk)
        if not self._stream_started:
            # Flush very first chunk immediately for snappy TTFT feel
            self._flush_stream_buffer()
        elif not self._flush_timer.isActive():
            self._flush_timer.start()

    def _flush_stream_buffer(self) -> None:
        if not self._stream_buffer:
            return
        combined = "".join(self._stream_buffer)
        self._stream_buffer.clear()
        if not self._stream_started:
            self._stream_started = True
            self.dst_box.clear()
        cursor = self.dst_box.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(combined)
        self.dst_box.setTextCursor(cursor)
        if not self._user_resized and not self._expanded:
            self._auto_fit_dst_height(resize_popup=True)

    def show_ocr_loading(self, auto_translate: bool = False, engine_label: str = "离线 OCR") -> None:
        self._stream_started = False
        self._stream_buffer.clear()
        self._flush_timer.stop()
        self.src_section.hide()
        self.lbl_dst.setText("识别结果")
        self.btn_copy_both.hide()
        self.src_box.clear()
        self.dst_box.setPlainText("正在识别截图文字...")
        self.lbl_engine.setText(engine_label)
        self.lbl_note.hide()
        self.lbl_terms.hide()
        self.chk_ocr_auto.blockSignals(True)
        self.chk_ocr_auto.setChecked(bool(auto_translate))
        self.chk_ocr_auto.blockSignals(False)
        self.ocr_bar.show()
        if not self._pinned and not self._expanded:
            self._user_resized = False
            self.dst_box.set_custom_height(self.dst_box.height_for_lines(4.5))
        self._move_near_cursor()
        self._sync_header_alignment()
        self.show()
        self.raise_()
        self.activateWindow()

    def show_ocr_result(self, text: str, auto_translate: bool = False, engine_label: str = "离线 OCR（仅识别）") -> None:
        self._flush_timer.stop()
        self._stream_buffer.clear()
        self.src_section.hide()
        self.lbl_dst.setText("识别结果")
        self.btn_copy_both.hide()
        self.src_box.clear()
        self.dst_box.setPlainText(text)
        self.lbl_engine.setText(engine_label)
        self.lbl_note.hide()
        self.lbl_terms.hide()
        self.chk_ocr_auto.blockSignals(True)
        self.chk_ocr_auto.setChecked(bool(auto_translate))
        self.chk_ocr_auto.blockSignals(False)
        self.ocr_bar.show()
        self._sync_header_alignment()
        if not self._user_resized and not self._expanded:
            self._auto_fit_dst_height(resize_popup=True, max_lines=12.5)
            self._keep_inside_screen()

    def show_result(
        self,
        translated: str,
        engine_used: str,
        matched_terms: List[GlossaryEntry],
        note: str = "",
    ) -> None:
        self._flush_timer.stop()
        self._stream_buffer.clear()
        self.src_section.show()
        self.lbl_dst.setText("译 文")
        self.btn_copy_both.show()
        self.ocr_bar.hide()
        self.dst_box.setPlainText(translated)
        self.lbl_engine.setText(engine_used)
        self._sync_header_alignment()
        if note:
            self.lbl_note.setText(note)
            self.lbl_note.show()
        else:
            self.lbl_note.hide()

        if matched_terms:
            tags = []
            for e in matched_terms[:16]:
                if not e.translate:
                    tags.append(f"{e.source}(保留)")
                else:
                    tags.append(f"{e.source}→{e.target}")
            suffix = f" …共 {len(matched_terms)} 条" if len(matched_terms) > 16 else ""
            self.lbl_terms.setText("术语注记：" + " · ".join(tags) + suffix)
            self.lbl_terms.show()
        else:
            self.lbl_terms.hide()
        if not self._user_resized and not self._expanded:
            self._auto_fit_src_height(resize_popup=True)
            self._auto_fit_dst_height(resize_popup=True, max_lines=10.5)
            self._keep_inside_screen()

    def show_error(self, message: str) -> None:
        self._flush_timer.stop()
        self._stream_buffer.clear()
        self.src_section.show()
        self.lbl_dst.setText("译 文")
        self.btn_copy_both.show()
        self.ocr_bar.hide()
        self.dst_box.setPlainText(f"翻译失败：\n{message}")
        self.lbl_engine.setText("错误")
        self._sync_header_alignment()
        self.lbl_note.hide()
        self.lbl_terms.hide()

    def _move_near_cursor(self) -> None:
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        self.adjustSize()
        w = max(self.width(), 412)
        h = max(self.height(), 230)
        x = min(max(cursor.x() + 14, geo.left() + 8), geo.right() - w - 8)
        y = cursor.y() + 18
        if y + h > geo.bottom() - 8:
            y = max(geo.top() + 8, cursor.y() - h - 14)
        self.move(x, y)

    def changeEvent(self, event) -> None:
        if (
            event.type() == event.Type.ActivationChange
            and not self.isActiveWindow()
            and not self._pinned
        ):
            self.hide()
        super().changeEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None


class SelectionIcon(QWidget):
    """Editorial vermilion '译' stamp shown right after mouse text selection."""

    clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._pending_text = ""

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 8, 8)
        layout.setSpacing(4)
        self.btn = QPushButton("译")
        self.btn.setFixedSize(32, 32)
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setToolTip("点击翻译选中内容")
        self.btn.setStyleSheet(
            """
            QPushButton {
                background-color: #a61f16;
                color: #faf6ee;
                border: 1px solid #821610;
                border-radius: 3px;
                font-family: "SimSun", "Georgia", serif;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #1e1c1a;
                border-color: #1e1c1a;
                color: #faf6ee;
            }
            """
        )
        _apply_paper_shadow(self.btn, blur=10, dx=0, dy=3, alpha=75)
        self.btn.clicked.connect(self._on_click)
        layout.addWidget(self.btn)

        self.btn_copy = QPushButton("复")
        self.btn_copy.setFixedSize(32, 32)
        self.btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy.setToolTip("复制选中内容")
        self.btn_copy.setStyleSheet(
            """
            QPushButton {
                background-color: #fdfaf3;
                color: #1e1c1a;
                border: 1px solid #cbbca5;
                border-radius: 3px;
                font-family: "SimSun", "Georgia", serif;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background-color: #1e1c1a;
                border-color: #1e1c1a;
                color: #faf6ee;
            }
            """
        )
        _apply_paper_shadow(self.btn_copy, blur=10, dx=0, dy=3, alpha=80)
        self.btn_copy.clicked.connect(self._on_copy_click)
        layout.addWidget(self.btn_copy)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_for_text(self, text: str) -> None:
        self._pending_text = text
        self.btn_copy.setText("复")
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = min(max(cursor.x() + 10, geo.left() + 4), geo.right() - 88)
        y = max(geo.top() + 4, cursor.y() - 48)
        self.move(x, y)
        self.show()
        self.raise_()
        self._hide_timer.start(4000)

    def _on_click(self) -> None:
        text = self._pending_text
        self._hide_timer.stop()
        self.hide()
        if text:
            self.clicked.emit(text)

    def _on_copy_click(self) -> None:
        text = self._pending_text
        self._hide_timer.stop()
        if text:
            QApplication.clipboard().setText(text)
            self.btn_copy.setText("✓")
            self._hide_timer.start(450)
        else:
            self.hide()
