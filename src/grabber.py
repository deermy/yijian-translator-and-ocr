import ctypes
from ctypes import wintypes
import time
from typing import List, Tuple

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Win32 constants
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
VK_CONTROL = 0x11
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1

CF_BITMAP = 2
CF_METAFILEPICT = 3
CF_PALETTE = 9
CF_UNICODETEXT = 13
CF_ENHMETAFILE = 14
CF_DSPBITMAP = 0x0082
CF_DSPMETAFILEPICT = 0x0083
CF_DSPENHMETAFILE = 0x008E
GMEM_MOVEABLE = 0x0002

# Formats backed by GDI handles rather than HGLOBAL memory blocks
_SKIP_BACKUP_FORMATS = {
    CF_BITMAP,
    CF_METAFILEPICT,
    CF_PALETTE,
    CF_ENHMETAFILE,
    CF_DSPBITMAP,
    CF_DSPMETAFILEPICT,
    CF_DSPENHMETAFILE,
}

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def _send_key(vk: int, key_up: bool = False) -> None:
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_KEYUP if key_up else 0
    inp = INPUT(type=INPUT_KEYBOARD, u=_INPUT_UNION(ki=KEYBDINPUT(vk, scan, flags, 0, None)))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    """Parse hotkey like 'Alt+D' or 'Ctrl+Shift+T' into (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
    mods = MOD_NOREPEAT
    vk = 0
    for p in parts:
        if p == "ALT":
            mods |= MOD_ALT
        elif p in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif p == "SHIFT":
            mods |= MOD_SHIFT
        elif p == "WIN":
            mods |= MOD_WIN
        elif len(p) == 1 and ("A" <= p <= "Z" or "0" <= p <= "9"):
            vk = ord(p)
        elif p.startswith("F") and p[1:].isdigit():
            n = int(p[1:])
            if 1 <= n <= 12:
                vk = 0x6F + n
    if vk == 0:
        raise ValueError(f"无法识别的快捷键: {hotkey_str}")
    return mods, vk


def _get_clipboard_text() -> str:
    for _ in range(8):
        if user32.OpenClipboard(None):
            try:
                if user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    h = user32.GetClipboardData(CF_UNICODETEXT)
                    if not h:
                        return ""
                    ptr = kernel32.GlobalLock(h)
                    if not ptr:
                        return ""
                    try:
                        return ctypes.wstring_at(ptr)
                    finally:
                        kernel32.GlobalUnlock(h)
                return ""
            finally:
                user32.CloseClipboard()
        time.sleep(0.015)
    return ""


def _backup_clipboard_formats() -> List[Tuple[int, bytes]]:
    """Backup all HGLOBAL-backed clipboard formats (text, images DIB/DIBV5, file lists CF_HDROP, HTML/RTF, etc.)."""
    backup: List[Tuple[int, bytes]] = []
    for _ in range(8):
        if user32.OpenClipboard(None):
            try:
                fmt = 0
                while True:
                    fmt = user32.EnumClipboardFormats(fmt)
                    if not fmt:
                        break
                    if fmt in _SKIP_BACKUP_FORMATS:
                        continue
                    h = user32.GetClipboardData(fmt)
                    if not h:
                        continue
                    size = kernel32.GlobalSize(h)
                    # Guard against unreasonable sizes (> 64 MB) or invalid handles
                    if not size or size > 64 * 1024 * 1024:
                        continue
                    ptr = kernel32.GlobalLock(h)
                    if not ptr:
                        continue
                    try:
                        data = ctypes.string_at(ptr, size)
                        backup.append((fmt, data))
                    except Exception:
                        pass
                    finally:
                        kernel32.GlobalUnlock(h)
                return backup
            finally:
                user32.CloseClipboard()
        time.sleep(0.015)
    return backup


def _restore_clipboard_formats(backup: List[Tuple[int, bytes]]) -> None:
    """Restore previously backed up clipboard formats; degrades gracefully on failure."""
    if not backup:
        return
    for _ in range(8):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                for fmt, data in backup:
                    try:
                        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                        if not h:
                            continue
                        ptr = kernel32.GlobalLock(h)
                        if not ptr:
                            continue
                        ctypes.memmove(ptr, data, len(data))
                        kernel32.GlobalUnlock(h)
                        user32.SetClipboardData(fmt, h)
                    except Exception:
                        continue
                return
            finally:
                user32.CloseClipboard()
        time.sleep(0.015)


def _send_ctrl_c() -> None:
    # Release any modifier keys held from hotkey before sending Ctrl+C
    for vk_mod in (0x12, 0xA4, 0xA5, 0x10, 0xA0, 0xA1):
        _send_key(vk_mod, key_up=True)
    time.sleep(0.03)
    _send_key(VK_CONTROL, key_up=False)
    time.sleep(0.025)
    _send_key(VK_C, key_up=False)
    time.sleep(0.04)
    _send_key(VK_C, key_up=True)
    time.sleep(0.025)
    _send_key(VK_CONTROL, key_up=True)


def _wait_clipboard_change(old_seq: int, wait_ms: int = 550) -> str:
    steps = max(1, wait_ms // 20)
    for _ in range(steps):
        time.sleep(0.02)
        if user32.GetClipboardSequenceNumber() != old_seq:
            val = _get_clipboard_text()
            if val:
                return val.strip()
            break
    return ""


def grab_selected_text() -> str:
    """Safely copy currently selected text while preserving original clipboard formats (text, images, files, HTML/RTF)."""
    initial_seq = user32.GetClipboardSequenceNumber()
    backup = _backup_clipboard_formats()
    copied = ""

    try:
        _send_ctrl_c()
        copied = _wait_clipboard_change(initial_seq, wait_ms=500)

        # Retry once for slower apps such as WPS PDF
        if not copied and user32.GetClipboardSequenceNumber() == initial_seq:
            time.sleep(0.08)
            retry_seq = user32.GetClipboardSequenceNumber()
            _send_ctrl_c()
            copied = _wait_clipboard_change(retry_seq, wait_ms=450)
    finally:
        # Always restore if the clipboard changed during Ctrl+C (even if copied text was empty)
        if backup and user32.GetClipboardSequenceNumber() != initial_seq:
            time.sleep(0.025)
            _restore_clipboard_formats(backup)

    return copied
