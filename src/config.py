import base64
import ctypes
from ctypes import wintypes
import json
import os
import shutil
import sys
from pathlib import Path

APP_VERSION = "1.0.0"

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    APP_DIR = Path(__file__).resolve().parent
    RESOURCE_DIR = APP_DIR

CONFIG_FILE = APP_DIR / "settings.json"
DPAPI_PREFIX = "dpapi:"


def get_default_glossary_path() -> str:
    """Return path to the bundled default glossary CSV if present."""
    for base in (RESOURCE_DIR, APP_DIR):
        p = base / "default_glossary.csv"
        if p.exists():
            return str(p)
    return ""


DEFAULT_CONFIG = {
    "engine": "openai",
    "free_engine": "auto",  # "auto" | "bing" | "volcengine" | "google" | "google_clients5" | "mymemory"
    "fallback_to_free": True,
    "openai_base_url": "示例：https://api.openai.com/v1",
    "openai_api_key": "",
    "openai_model": "deepseek-v4.1-flash",
    "hotkey": "Alt+D",
    "ocr_hotkey": "Alt+S",
    "ocr_engine": "offline",  # "offline" | "winrt" | "api"
    "winrt_ocr_lang": "zh-Hans-CN",  # "zh-Hans-CN" | "en-US"
    "ocr_auto_translate": False,
    "auto_select_mode": "icon",  # "icon" | "direct" | "off"
    "glossary_path": "",
    "timeout_sec": 25,
    "debug_log": False,
}


# ------------------------------------------------------------------
# Windows DPAPI secret encryption (zero external dependencies)
# ------------------------------------------------------------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


_crypt32 = ctypes.windll.crypt32
_kernel32 = ctypes.windll.kernel32
_crypt32.CryptProtectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB),
    wintypes.LPCWSTR,
    ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptProtectData.restype = wintypes.BOOL
_crypt32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(_DATA_BLOB),
    ctypes.POINTER(wintypes.LPWSTR),
    ctypes.POINTER(_DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(_DATA_BLOB),
]
_crypt32.CryptUnprotectData.restype = wintypes.BOOL
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p


def encrypt_secret(plaintext: str) -> str:
    """Encrypt string with Windows DPAPI (current user scope), returning 'dpapi:<b64>'."""
    if not plaintext:
        return ""
    raw = plaintext.encode("utf-8")
    in_buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob = _DATA_BLOB(len(raw), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DATA_BLOB()
    # CRYPTPROTECT_UI_FORBIDDEN = 0x01
    if not _crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        "YiJian API Key",
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    ):
        raise OSError("CryptProtectData failed")
    try:
        enc = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        return DPAPI_PREFIX + base64.b64encode(enc).decode("ascii")
    finally:
        _kernel32.LocalFree(out_blob.pbData)


def decrypt_secret(token: str) -> str:
    """Decrypt a 'dpapi:<b64>' string using Windows DPAPI; returns plaintext on failure only if not prefixed."""
    if not token:
        return ""
    if not token.startswith(DPAPI_PREFIX):
        return token
    try:
        enc = base64.b64decode(token[len(DPAPI_PREFIX):].encode("ascii"))
    except Exception:
        return ""
    in_buf = ctypes.create_string_buffer(enc, len(enc))
    in_blob = _DATA_BLOB(len(enc), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_char)))
    out_blob = _DATA_BLOB()
    if not _crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        0x01,
        ctypes.byref(out_blob),
    ):
        print("[config] Failed to decrypt API key with DPAPI", file=sys.stderr)
        return ""
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode("utf-8", errors="replace")
    finally:
        _kernel32.LocalFree(out_blob.pbData)


def load_config() -> dict:
    cfg = DEFAULT_CONFIG.copy()
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                dpapi_val = data.pop("openai_api_key_dpapi", "")
                cfg.update(data)
                if dpapi_val:
                    cfg["openai_api_key"] = decrypt_secret(str(dpapi_val))
                elif data.get("openai_api_key"):
                    # Seamless legacy plaintext migration on next save
                    cfg["openai_api_key"] = str(data["openai_api_key"])
        except Exception as exc:
            try:
                bak = CONFIG_FILE.with_suffix(".json.corrupt.bak")
                shutil.copy2(CONFIG_FILE, bak)
            except OSError:
                pass
            print(f"[config] Failed to load {CONFIG_FILE}: {exc}", file=sys.stderr)
    return cfg


def save_config(cfg: dict) -> None:
    data = cfg.copy()
    raw_key = str(data.get("openai_api_key", "") or "").strip()
    data["openai_api_key"] = ""
    if raw_key:
        try:
            data["openai_api_key_dpapi"] = encrypt_secret(raw_key)
        except Exception as exc:
            print(f"[config] DPAPI encrypt failed, falling back to plaintext: {exc}", file=sys.stderr)
            data["openai_api_key"] = raw_key
            data.pop("openai_api_key_dpapi", None)
    else:
        data.pop("openai_api_key_dpapi", None)

    tmp_file = CONFIG_FILE.with_suffix(".json.tmp")
    content = json.dumps(data, ensure_ascii=False, indent=2)
    tmp_file.write_text(content, encoding="utf-8")
    os.replace(tmp_file, CONFIG_FILE)
