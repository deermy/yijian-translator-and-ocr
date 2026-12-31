import ctypes
from ctypes import wintypes
import logging
from logging.handlers import RotatingFileHandler
import math
import sys
import time

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QThread, QTimer, Signal, Qt
from PySide6.QtGui import QAction, QColor, QCursor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from config import APP_DIR, APP_VERSION, get_default_glossary_path, load_config, save_config
from glossary import Glossary
from grabber import WM_HOTKEY, grab_selected_text, parse_hotkey
from ocr import (
    ScreenCaptureOverlay,
    recognize_pixmap,
    recognize_pixmap_api,
    recognize_pixmap_winrt,
    shutdown_ocr,
    warmup_ocr,
    warmup_winrt_ocr,
)
from translator import TranslationResult, clean_pdf_text, clear_translation_cache, translate_text
from ui_popup import SelectionIcon, TranslationPopup
from ui_settings import SettingsDialog

_LOG_FILE = APP_DIR / "yijian.log"


def configure_logging(enabled: bool) -> None:
    root = logging.getLogger("yijian")
    for h in list(root.handlers):
        root.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass
    if not enabled:
        root.setLevel(logging.CRITICAL + 1)
        root.addHandler(logging.NullHandler())
        return
    handler = RotatingFileHandler(
        str(_LOG_FILE),
        maxBytes=512 * 1024,
        backupCount=2,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.setLevel(logging.DEBUG)
    root.addHandler(handler)
    root.info("Debug logging enabled -> %s", _LOG_FILE)

VK_LBUTTON = 0x01
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SNAPSHOT = 0x2C
VK_LWIN = 0x5B
VK_RWIN = 0x5C

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_SCREENSHOT_EXES = (
    "screenclippinghost.exe",
    "snippingtool.exe",
    "snipaste.exe",
    "pixpin.exe",
    "sharex.exe",
    "greenshot.exe",
    "flameshot.exe",
    "fscapture.exe",
    "picpick.exe",
    "lightshot.exe",
    "screenpresso.exe",
    "snipper.exe",
    "screenrec.exe",
)
_SCREENSHOT_CLASSES = (
    "screenclipping",
    "snapshot",
    "screencapture",
    "screenshot",
    "txguidialog_capture",
    "snipper",
    "snipwindow",
    "capturewindow",
    "pixpin",
    "snipaste",
)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
HOTKEY_ID = 1001
HOTKEY_ID_ALT = 1002
OCR_HOTKEY_ID = 2001
OCR_HOTKEY_ID_ALT = 2002
ERROR_ALREADY_EXISTS = 183
FALLBACK_HOTKEYS = ["Alt+D", "Ctrl+Alt+D", "Alt+Q", "Ctrl+Shift+Q", "Ctrl+Alt+T", "F8"]
_SINGLE_INSTANCE_MUTEX = None
_SCREENSHOT_HWND_CACHE = {}  # hwnd -> (expires_at, is_screenshot)


def _is_modifier_down() -> bool:
    return any(
        user32.GetAsyncKeyState(vk) & 0x8000
        for vk in (VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)
    )


def _get_window_exe_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(handle)
    return ""


def _is_screenshot_window(hwnd: int) -> bool:
    if not hwnd:
        return False
    now = time.monotonic()
    cached = _SCREENSHOT_HWND_CACHE.get(hwnd)
    if cached is not None and cached[0] > now:
        return cached[1]
    result = False
    cls_buf = ctypes.create_unicode_buffer(128)
    if user32.GetClassNameW(hwnd, cls_buf, len(cls_buf)):
        cls_name = cls_buf.value.lower()
        if any(k in cls_name for k in _SCREENSHOT_CLASSES):
            result = True
    if not result:
        exe_name = _get_window_exe_name(hwnd)
        if exe_name in _SCREENSHOT_EXES:
            result = True
    if len(_SCREENSHOT_HWND_CACHE) > 64:
        _SCREENSHOT_HWND_CACHE.clear()
    _SCREENSHOT_HWND_CACHE[hwnd] = (now + 3.0, result)
    return result


def acquire_single_instance() -> bool:
    """Ensure only one instance of the translator runs at a time."""
    global _SINGLE_INSTANCE_MUTEX
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, "Local\\HuaciTranslator_SingleInstance_Mutex")
    if not handle:
        return True
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        return False
    _SINGLE_INSTANCE_MUTEX = handle
    return True


def make_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Cinnabar square seal with carved inner border
    p.setBrush(QColor("#a61f16"))
    p.setPen(QColor("#821610"))
    p.drawRoundedRect(5, 5, 54, 54, 6, 6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor(250, 246, 238, 155))
    p.drawRoundedRect(10, 10, 44, 44, 3, 3)
    p.setPen(QColor("#faf6ee"))
    font = QFont("SimSun", 30, QFont.Weight.Bold)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, "译")
    p.end()
    return QIcon(pix)


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, on_trigger, get_hotkey_id, on_ocr_trigger, get_ocr_hotkey_id):
        super().__init__()
        self.on_trigger = on_trigger
        self.get_hotkey_id = get_hotkey_id
        self.on_ocr_trigger = on_ocr_trigger
        self.get_ocr_hotkey_id = get_ocr_hotkey_id

    def nativeEventFilter(self, event_type, message):
        if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                if msg.wParam == self.get_hotkey_id():
                    self.on_trigger()
                    return True, 0
                if msg.wParam == self.get_ocr_hotkey_id():
                    self.on_ocr_trigger()
                    return True, 0
        return False, 0


class _OcrWorker(QThread):
    finished_ok = Signal(str, str)
    failed = Signal(str)

    def __init__(self, pixmap, cfg: dict):
        super().__init__()
        self.pixmap = pixmap
        self.cfg = cfg.copy()

    def run(self):
        engine = self.cfg.get("ocr_engine", "offline")
        try:
            if engine == "api":
                text = recognize_pixmap_api(self.pixmap, self.cfg)
                self.finished_ok.emit(text, "API OCR")
            elif engine == "winrt":
                lang = self.cfg.get("winrt_ocr_lang", "zh-Hans-CN")
                text = recognize_pixmap_winrt(self.pixmap, lang=lang)
                tag = "纯英" if lang == "en-US" else "中英"
                self.finished_ok.emit(text, f"系统 OCR·{tag}")
            else:
                text = recognize_pixmap(self.pixmap)
                self.finished_ok.emit(text, "离线 OCR")
        except Exception as exc:
            self.failed.emit(str(exc))


class _TranslateWorker(QThread):
    chunk_ready = Signal(int, str)
    finished_ok = Signal(int, object)
    failed = Signal(int, str)

    def __init__(self, req_id: int, text: str, cfg: dict, glossary: Glossary):
        super().__init__()
        self.req_id = req_id
        self.text = text
        self.cfg = cfg.copy()
        self.glossary = glossary
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self):
        try:
            def _emit_chunk(chunk: str) -> None:
                if not self._cancelled:
                    self.chunk_ready.emit(self.req_id, chunk)

            res = translate_text(
                self.text,
                self.cfg,
                self.glossary,
                on_chunk=_emit_chunk,
            )
            if not self._cancelled:
                self.finished_ok.emit(self.req_id, res)
        except Exception as exc:
            if not self._cancelled:
                self.failed.emit(self.req_id, str(exc))


class TranslatorApp(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.cfg = load_config()
        configure_logging(bool(self.cfg.get("debug_log", False)))
        effective_glossary = self.cfg.get("glossary_path", "") or get_default_glossary_path()
        self.glossary = Glossary(effective_glossary)
        self._worker = None
        self._active_workers = set()
        self._request_id = 0
        self._req_badge_prefix = {}
        self._last_ocr_pixmap = None
        self._hotkey_registered = False
        self._hotkey_id = HOTKEY_ID
        self._active_hotkey_str = ""
        self._ocr_hotkey_registered = False
        self._ocr_hotkey_id = OCR_HOTKEY_ID
        self._active_ocr_hotkey_str = ""

        self.ocr_overlay = ScreenCaptureOverlay()
        self.ocr_overlay.captured.connect(self._on_ocr_captured)

        self.popup = TranslationPopup()
        self.popup.btn_settings.clicked.connect(self.open_settings)
        self.popup.ocr_auto_translate_toggled.connect(self._on_popup_ocr_auto_toggled)
        self.popup.winrt_lang_switch_requested.connect(self._on_winrt_lang_switched)
        self.popup.ocr_translate_requested.connect(
            lambda t: self._start_translation(t, badge_prefix="OCR → ", preserve_position=True)
        )

        self.sel_icon = SelectionIcon()
        self.sel_icon.clicked.connect(self._start_translation)
        self._settings_dlg = None

        # Mouse selection watcher state
        self._lbtn_down = False
        self._down_pos = (0, 0)
        self._down_hwnd = 0
        self._down_clip_seq = 0
        self._down_blocked = False
        self._last_screenshot_hint_time = 0.0
        self._last_up_time = 0.0
        self._last_up_pos = (0, 0)
        self._mouse_timer = QTimer(self)
        self._mouse_timer.timeout.connect(self._poll_mouse_selection)
        self._mouse_timer.start(45)

        self.tray = QSystemTrayIcon(make_tray_icon(), self)
        self.tray.setToolTip(f"译笺 v{APP_VERSION}（热键 {self.cfg.get('hotkey', 'Alt+D')}）")
        menu = QMenu()
        self.act_auto = QAction("划词自动弹出提示", menu)
        self.act_auto.setCheckable(True)
        self.act_auto.setChecked(self.cfg.get("auto_select_mode", "icon") != "off")
        self.act_auto.toggled.connect(self._toggle_auto_mode)
        act_ocr = QAction("截图 OCR 识别", menu)
        act_ocr.triggered.connect(self.start_ocr_capture)
        act_translate = QAction("翻译剪贴板内容", menu)
        act_translate.triggered.connect(self.translate_clipboard)
        act_settings = QAction("设置...", menu)
        act_settings.triggered.connect(self.open_settings)
        act_reload = QAction("重载术语库", menu)
        act_reload.triggered.connect(self.reload_glossary)
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self.quit)
        menu.addAction(self.act_auto)
        menu.addAction(act_ocr)
        menu.addAction(act_translate)
        menu.addAction(act_settings)
        menu.addAction(act_reload)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()
        self.app.aboutToQuit.connect(self._cleanup_tray)

        self._hk_filter = _HotkeyFilter(
            self.on_hotkey,
            lambda: self._hotkey_id,
            self.start_ocr_capture,
            lambda: self._ocr_hotkey_id,
        )
        self.app.installNativeEventFilter(self._hk_filter)
        active_hk = self.register_hotkey(self.cfg.get("hotkey", "Alt+D"), allow_fallback=True)
        active_ocr_hk = self.register_ocr_hotkey(self.cfg.get("ocr_hotkey", "Alt+S"))

        self.tray.showMessage(
            f"译笺 v{APP_VERSION} 已启动",
            f"划词：{active_hk or '未注册'} ｜ 截图 OCR：{active_ocr_hk or '未注册'}（术语 {len(self.glossary.entries)} 条）",
            QSystemTrayIcon.MessageIcon.Information,
            2500,
        )
        # Only pre-warm the currently selected local OCR engine
        ocr_eng = self.cfg.get("ocr_engine", "offline")
        if ocr_eng == "offline":
            QTimer.singleShot(1500, warmup_ocr)
        elif ocr_eng == "winrt":
            QTimer.singleShot(1500, warmup_winrt_ocr)

    def _toggle_auto_mode(self, enabled: bool) -> None:
        if enabled:
            if self.cfg.get("auto_select_mode", "icon") == "off":
                self.cfg["auto_select_mode"] = "icon"
        else:
            self.cfg["auto_select_mode"] = "off"
            self.sel_icon.hide()
        save_config(self.cfg)

    def _is_point_in_own_ui(self, pt) -> bool:
        widgets = [self.popup, self.sel_icon, self.ocr_overlay]
        if self._settings_dlg is not None:
            widgets.append(self._settings_dlg)
        for w in widgets:
            if w.isVisible() and w.geometry().contains(pt):
                return True
        return False

    def _poll_mouse_selection(self) -> None:
        mode = self.cfg.get("auto_select_mode", "icon")
        if mode == "off":
            return

        now = time.monotonic()
        fg_hwnd = user32.GetForegroundWindow()
        if (user32.GetAsyncKeyState(VK_SNAPSHOT) & 0x8000) or _is_screenshot_window(fg_hwnd):
            self._last_screenshot_hint_time = now

        down = bool(user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
        pos = QCursor.pos()
        px, py = pos.x(), pos.y()

        if down and not self._lbtn_down:
            self._lbtn_down = True
            self._down_pos = (px, py)
            self._down_hwnd = fg_hwnd
            self._down_clip_seq = user32.GetClipboardSequenceNumber()
            self._down_blocked = (
                _is_modifier_down()
                or _is_screenshot_window(fg_hwnd)
                or (now - self._last_screenshot_hint_time) < 1.5
            )
            # Clicking outside hides the tiny '译' icon
            if self.sel_icon.isVisible() and not self.sel_icon.geometry().contains(pos):
                self.sel_icon.hide()
            return

        if not down and self._lbtn_down:
            self._lbtn_down = False
            if self._is_point_in_own_ui(pos):
                return
            if (
                self._down_blocked
                or _is_modifier_down()
                or _is_screenshot_window(fg_hwnd)
                or (self._down_hwnd and fg_hwnd and fg_hwnd != self._down_hwnd)
                or user32.GetClipboardSequenceNumber() != self._down_clip_seq
                or (now - self._last_screenshot_hint_time) < 1.5
            ):
                return

            dx = px - self._down_pos[0]
            dy = py - self._down_pos[1]
            dist = math.hypot(dx, dy)

            is_drag = dist >= 14
            is_dblclick = (
                not is_drag
                and (now - self._last_up_time) <= 0.42
                and math.hypot(px - self._last_up_pos[0], py - self._last_up_pos[1]) <= 6
            )

            self._last_up_time = now
            self._last_up_pos = (px, py)

            if is_drag or is_dblclick:
                QTimer.singleShot(160, self._handle_auto_select)

    def _handle_auto_select(self) -> None:
        mode = self.cfg.get("auto_select_mode", "icon")
        if mode == "off":
            return
        if self._is_point_in_own_ui(QCursor.pos()):
            return
        now = time.monotonic()
        fg_now = user32.GetForegroundWindow()
        if (
            self._down_blocked
            or _is_modifier_down()
            or _is_screenshot_window(fg_now)
            or (self._down_hwnd and fg_now and fg_now != self._down_hwnd)
            or user32.GetClipboardSequenceNumber() != self._down_clip_seq
            or (now - self._last_screenshot_hint_time) < 1.5
        ):
            return
        text = grab_selected_text()
        if not text:
            return
        if mode == "direct":
            self._start_translation(text)
        else:
            self.sel_icon.show_for_text(text)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_settings()

    def register_hotkey(self, hotkey_str: str, allow_fallback: bool = False) -> str:
        """Register new hotkey first; only unregister the previous one after success."""
        candidates = [hotkey_str]
        if allow_fallback:
            for fb in FALLBACK_HOTKEYS:
                if fb.upper() != hotkey_str.upper():
                    candidates.append(fb)

        new_id = HOTKEY_ID_ALT if (self._hotkey_registered and self._hotkey_id == HOTKEY_ID) else HOTKEY_ID

        for cand in candidates:
            try:
                mods, vk = parse_hotkey(cand)
            except ValueError as exc:
                if cand == hotkey_str and not allow_fallback:
                    QMessageBox.warning(None, "热键无效", str(exc))
                continue
            if user32.RegisterHotKey(None, new_id, mods, vk):
                if self._hotkey_registered:
                    user32.UnregisterHotKey(None, self._hotkey_id)
                self._hotkey_id = new_id
                self._hotkey_registered = True
                self._active_hotkey_str = cand
                self.tray.setToolTip(f"译笺 v{APP_VERSION}（热键 {cand}）")
                if cand != hotkey_str:
                    self.cfg["hotkey"] = cand
                    save_config(self.cfg)
                    self.tray.showMessage(
                        "原热键被占用，已自动切换",
                        f"{hotkey_str} 不可用，已切换为 {cand}（可在设置中修改）。",
                        QSystemTrayIcon.MessageIcon.Information,
                        3000,
                    )
                return cand

        if self._hotkey_registered:
            # Keep previous working hotkey and restore it in config
            if self._active_hotkey_str and self.cfg.get("hotkey") != self._active_hotkey_str:
                self.cfg["hotkey"] = self._active_hotkey_str
                save_config(self.cfg)
            self.tray.showMessage(
                "热键切换失败",
                f"{hotkey_str} 不可用，已保留原热键 {self._active_hotkey_str}。",
                QSystemTrayIcon.MessageIcon.Warning,
                3000,
            )
            return self._active_hotkey_str

        self.tray.setToolTip("译笺（热键注册失败）")
        self.tray.showMessage(
            "热键注册失败",
            f"{hotkey_str} 及备用热键均被占用，请在设置中手动更换。",
            QSystemTrayIcon.MessageIcon.Warning,
            3000,
        )
        return ""

    def register_ocr_hotkey(self, hotkey_str: str) -> str:
        if not hotkey_str:
            return ""
        new_id = OCR_HOTKEY_ID_ALT if (self._ocr_hotkey_registered and self._ocr_hotkey_id == OCR_HOTKEY_ID) else OCR_HOTKEY_ID
        try:
            mods, vk = parse_hotkey(hotkey_str)
        except ValueError:
            return self._active_ocr_hotkey_str
        if user32.RegisterHotKey(None, new_id, mods, vk):
            if self._ocr_hotkey_registered:
                user32.UnregisterHotKey(None, self._ocr_hotkey_id)
            self._ocr_hotkey_id = new_id
            self._ocr_hotkey_registered = True
            self._active_ocr_hotkey_str = hotkey_str
            return hotkey_str
        return self._active_ocr_hotkey_str

    def start_ocr_capture(self) -> None:
        self.sel_icon.hide()
        self.ocr_overlay.start_capture()

    def _on_winrt_lang_switched(self, lang: str) -> None:
        self.cfg["winrt_ocr_lang"] = lang
        save_config(self.cfg)
        if self._last_ocr_pixmap is not None and not self._last_ocr_pixmap.isNull():
            self._on_ocr_captured(self._last_ocr_pixmap)

    def _on_ocr_captured(self, pixmap) -> None:
        self._last_ocr_pixmap = pixmap
        eng = self.cfg.get("ocr_engine", "offline")
        if eng == "api":
            ocr_label = "API OCR"
            self.popup.set_winrt_lang_button("zh-Hans-CN", visible=False)
        elif eng == "winrt":
            lang = self.cfg.get("winrt_ocr_lang", "zh-Hans-CN")
            ocr_label = f"系统 OCR·{'纯英' if lang == 'en-US' else '中英'}"
            self.popup.set_winrt_lang_button(lang, visible=True)
        else:
            ocr_label = "离线 OCR"
            self.popup.set_winrt_lang_button("zh-Hans-CN", visible=False)
        self.popup.show_ocr_loading(
            auto_translate=bool(self.cfg.get("ocr_auto_translate", False)),
            engine_label=ocr_label,
        )
        worker = _OcrWorker(pixmap, self.cfg)
        self._active_workers.add(worker)
        worker.finished_ok.connect(self._on_ocr_text)
        worker.failed.connect(self._on_ocr_failed)
        worker.finished.connect(lambda w=worker: self._active_workers.discard(w) or w.deleteLater())
        worker.start()

    def _on_popup_ocr_auto_toggled(self, enabled: bool) -> None:
        self.cfg["ocr_auto_translate"] = bool(enabled)
        save_config(self.cfg)

    def _on_ocr_text(self, text: str, ocr_label: str = "离线 OCR") -> None:
        cleaned = (text or "").strip()
        if not cleaned:
            self.popup.show_error("未在截图区域内识别到文字。")
            return
        if self.cfg.get("ocr_auto_translate", False):
            self._start_translation(cleaned, badge_prefix=f"{ocr_label} → ", preserve_position=True)
        else:
            self.popup.show_ocr_result(
                cleaned,
                auto_translate=False,
                engine_label=f"{ocr_label}（仅识别）",
            )

    def _on_ocr_failed(self, msg: str) -> None:
        self.popup.show_error(msg)

    def on_hotkey(self) -> None:
        text = grab_selected_text()
        if not text:
            self.tray.showMessage(
                "未获取到选中文字",
                "请先选中英文文本再按快捷键。",
                QSystemTrayIcon.MessageIcon.Warning,
                1800,
            )
            return
        self._start_translation(text)

    def translate_clipboard(self) -> None:
        text = QApplication.clipboard().text().strip()
        if not text:
            self.tray.showMessage("提示", "剪贴板为空。", QSystemTrayIcon.MessageIcon.Information, 1500)
            return
        self._start_translation(text)

    def _start_translation(self, text: str, badge_prefix: str = "", preserve_position: bool = False) -> None:
        cleaned = clean_pdf_text(text)
        engine = self.cfg.get("engine", "openai")
        label = badge_prefix + (
            f"OpenAI 兼容 ({self.cfg.get('openai_model', 'LLM')})"
            if engine == "openai"
            else "免 Key 在线翻译"
        )
        self._request_id += 1
        req_id = self._request_id
        self._req_badge_prefix[req_id] = badge_prefix

        # Cancel & disconnect previous worker without destroying a running QThread
        if self._worker is not None:
            self._worker.cancel()
            try:
                self._worker.chunk_ready.disconnect()
                self._worker.finished_ok.disconnect()
                self._worker.failed.disconnect()
            except (TypeError, RuntimeError):
                pass

        self.popup.show_loading(cleaned, label, preserve_position=preserve_position)
        worker = _TranslateWorker(req_id, cleaned, self.cfg, self.glossary)
        self._worker = worker
        self._active_workers.add(worker)
        worker.chunk_ready.connect(self._on_stream_chunk)
        worker.finished_ok.connect(self._on_translated)
        worker.failed.connect(self._on_translate_failed)
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))
        worker.start()

    def _on_stream_chunk(self, req_id: int, chunk: str) -> None:
        if req_id == self._request_id:
            self.popup.append_stream_chunk(chunk)

    def _on_translated(self, req_id: int, res: TranslationResult) -> None:
        prefix = self._req_badge_prefix.pop(req_id, "")
        if req_id == self._request_id:
            self.popup.show_result(res.text, prefix + res.engine_used, res.matched_terms, res.note)

    def _on_translate_failed(self, req_id: int, message: str) -> None:
        self._req_badge_prefix.pop(req_id, None)
        if req_id == self._request_id:
            self.popup.show_error(message)

    def _on_worker_finished(self, worker: _TranslateWorker) -> None:
        self._active_workers.discard(worker)
        if self._worker is worker:
            self._worker = None
        worker.deleteLater()

    def reload_glossary(self) -> None:
        effective = self.cfg.get("glossary_path", "") or get_default_glossary_path()
        count = self.glossary.load(effective)
        clear_translation_cache()
        self.tray.showMessage(
            "术语库已重载",
            f"共加载 {count} 条英文→中文术语。",
            QSystemTrayIcon.MessageIcon.Information,
            2000,
        )

    def open_settings(self) -> None:
        if self._settings_dlg is not None and self._settings_dlg.isVisible():
            self._settings_dlg.raise_()
            self._settings_dlg.activateWindow()
            return
        self._settings_dlg = SettingsDialog(self.cfg, self.glossary)
        self._settings_dlg.settings_saved.connect(self._apply_settings)
        self._settings_dlg.show()
        self._settings_dlg.raise_()
        self._settings_dlg.activateWindow()

    def _apply_settings(self, new_cfg: dict) -> None:
        old_hk = self.cfg.get("hotkey", "Alt+D")
        old_ocr_hk = self.cfg.get("ocr_hotkey", "Alt+S")
        old_debug = bool(self.cfg.get("debug_log", False))
        self.cfg = new_cfg
        if bool(self.cfg.get("debug_log", False)) != old_debug:
            configure_logging(bool(self.cfg.get("debug_log", False)))
        effective = self.cfg.get("glossary_path", "") or get_default_glossary_path()
        self.glossary.load(effective)
        clear_translation_cache()
        self.act_auto.blockSignals(True)
        self.act_auto.setChecked(self.cfg.get("auto_select_mode", "icon") != "off")
        self.act_auto.blockSignals(False)
        if self.cfg.get("auto_select_mode", "icon") == "off":
            self.sel_icon.hide()
        new_hk = self.cfg.get("hotkey", "Alt+D")
        if new_hk != old_hk:
            active_hk = self.register_hotkey(new_hk)
            if active_hk:
                self.cfg["hotkey"] = active_hk
        new_ocr_hk = self.cfg.get("ocr_hotkey", "Alt+S")
        if new_ocr_hk != old_ocr_hk:
            active_ocr_hk = self.register_ocr_hotkey(new_ocr_hk)
            if active_ocr_hk:
                self.cfg["ocr_hotkey"] = active_ocr_hk
        save_config(self.cfg)

    def _cleanup_tray(self) -> None:
        if self.tray is not None:
            try:
                self.tray.hide()
                self.tray.setVisible(False)
                self.tray.deleteLater()
                self.app.processEvents()
            except Exception:
                pass
            self.tray = None

    def quit(self) -> None:
        if self._hotkey_registered:
            user32.UnregisterHotKey(None, self._hotkey_id)
            self._hotkey_registered = False
        if self._ocr_hotkey_registered:
            user32.UnregisterHotKey(None, self._ocr_hotkey_id)
            self._ocr_hotkey_registered = False
        for w in list(self._active_workers):
            if hasattr(w, "cancel"):
                w.cancel()
            if w.isRunning():
                w.wait(600)
        self._cleanup_tray()
        shutdown_ocr()
        self.app.quit()


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    if not acquire_single_instance():
        QMessageBox.information(None, "译笺", "译笺已经在后台运行，请查看右下角系统托盘图标。")
        sys.exit(0)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    _ = TranslatorApp(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
