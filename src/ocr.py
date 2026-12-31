import atexit
import base64
import json
import logging
import os
import re
import subprocess
import tempfile
import threading
from typing import List, Optional

from PySide6.QtCore import QBuffer, QIODevice, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

log = logging.getLogger("yijian.ocr")

_engine_lock = threading.Lock()
_rapid_engine = None


def _get_engine():
    global _rapid_engine
    if _rapid_engine is not None:
        return _rapid_engine
    with _engine_lock:
        if _rapid_engine is None:
            from rapidocr_onnxruntime import RapidOCR

            log.info("Initializing RapidOCR engine...")
            _rapid_engine = RapidOCR(use_cls=False)
            log.info("RapidOCR engine ready")
    return _rapid_engine


def warmup_ocr() -> None:
    def _warm():
        try:
            _get_engine()
        except Exception as exc:
            log.warning("RapidOCR warmup failed: %s", exc)

    threading.Thread(target=_warm, daemon=True).start()


def shutdown_ocr() -> None:
    _winrt_worker.shutdown()


# ------------------------------------------------------------------
# Windows built-in WinRT OCR (ultra-fast ~50ms warm, zero extra DLLs)
# ------------------------------------------------------------------
_CREATE_NO_WINDOW = 0x08000000

_WINRT_OCR_SERVER_PS = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null

$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object {
        $_.Name -eq 'AsTask' -and
        $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]

function Await-Op($op, $type) {
    $m = $asTask.MakeGenericMethod($type)
    $t = $m.Invoke($null, @($op))
    $t.Wait()
    return $t.Result
}

$langs = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag })
$engines = @{}
foreach ($tag in $langs) {
    $lo = New-Object Windows.Globalization.Language($tag)
    $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lo)
    if ($null -ne $eng) { $engines[$tag.ToLower()] = $eng }
}
$defaultEngine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()

[Console]::Out.WriteLine((@{ ready = $true; langs = $langs } | ConvertTo-Json -Compress))
[Console]::Out.Flush()

while ($null -ne ($line = [Console]::In.ReadLine())) {
    $raw = $line.Trim()
    if ($raw -eq '__QUIT__') { break }
    if (-not $raw) { continue }
    $parts = $raw.Split('|', 2)
    if ($parts.Length -eq 2) {
        $reqLang = $parts[0].Trim().ToLower()
        $path = $parts[1].Trim()
    } else {
        $reqLang = ''
        $path = $raw
    }
    try {
        $engine = $null
        if ($reqLang -and $engines.ContainsKey($reqLang)) {
            $engine = $engines[$reqLang]
        } elseif ($reqLang -like 'en*' -and $engines.ContainsKey('en-us')) {
            $engine = $engines['en-us']
        } elseif ($reqLang -like 'zh*' -and $engines.ContainsKey('zh-hans-cn')) {
            $engine = $engines['zh-hans-cn']
        } else {
            $engine = $defaultEngine
        }
        if ($null -eq $engine) {
            throw "未安装对应的 Windows OCR 语言包。"
        }
        $file = Await-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
        $stream = Await-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        try {
            $decoder = Await-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bmp = Await-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $result = Await-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
            $lines = @()
            foreach ($l in $result.Lines) { $lines += $l.Text }
            $txt = ($lines -join "`n")
            $resp = @{ ok = $true; text = $txt } | ConvertTo-Json -Compress
        } finally {
            $stream.Dispose()
        }
    } catch {
        $resp = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
    }
    [Console]::Out.WriteLine($resp)
    [Console]::Out.Flush()
}
"""


def _clean_ocr_cjk_spaces(text: str) -> str:
    if not text:
        return ""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        s = re.sub(
            r"(?<=[\u4e00-\u9fff，。；：、！？）】》」”])\s+(?=[\u4e00-\u9fff（【《「“，。；：、！？])",
            "",
            s,
        )
        lines.append(s)
    return "\n".join(lines).strip()


def get_winrt_ocr_languages() -> List[str]:
    """Return installed Windows OCR recognizer language tags (e.g. ['zh-Hans-CN', 'en-US'])."""
    ps_cmd = (
        "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
        "[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null; "
        "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | "
        "ForEach-Object { $_.LanguageTag }"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
        if proc.returncode != 0:
            return []
        return [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    except Exception:
        return []


def check_winrt_ocr_missing_packs() -> tuple[List[str], List[str]]:
    """Return (installed_langs, missing_recommended_langs)."""
    installed = get_winrt_ocr_languages()
    lower = {x.lower() for x in installed}
    missing = []
    if not any(x.startswith("en-") for x in lower):
        missing.append("en-US")
    if not any(x.startswith("zh-hans") or x == "zh-cn" for x in lower):
        missing.append("zh-Hans-CN")
    return installed, missing


class _WarmWinrtWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._script_path = os.path.join(tempfile.gettempdir(), "yijian_winrt_ocr_server.ps1")

    def _ensure_started(self) -> subprocess.Popen:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        with open(self._script_path, "w", encoding="utf-8-sig") as f:
            f.write(_WINRT_OCR_SERVER_PS)
        proc = subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                self._script_path,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        ready_line = proc.stdout.readline() if proc.stdout else ""
        if '"ready"' not in ready_line:
            proc.kill()
            raise RuntimeError("无法启动 Windows 系统 OCR 服务")
        self._proc = proc
        return proc

    def warmup(self) -> None:
        with self._lock:
            try:
                self._ensure_started()
            except Exception as exc:
                log.warning("WinRT OCR warmup failed: %s", exc)

    def recognize(self, image_path: str, lang: str = "zh-Hans-CN") -> str:
        with self._lock:
            proc = self._ensure_started()
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(f"{lang}|{image_path}\n")
            proc.stdin.flush()
            resp_line = proc.stdout.readline()
            if not resp_line:
                self.shutdown()
                raise RuntimeError("Windows 系统 OCR 进程意外退出")
            data = json.loads(resp_line)
            if not data.get("ok"):
                raise RuntimeError(f"系统 OCR 识别失败：{data.get('error', '未知错误')}")
            text = str(data.get("text", ""))
            return text.strip() if lang.lower().startswith("en") else _clean_ocr_cjk_spaces(text)

    def shutdown(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin is not None:
                proc.stdin.write("__QUIT__\n")
                proc.stdin.flush()
                proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


_winrt_worker = _WarmWinrtWorker()
atexit.register(_winrt_worker.shutdown)


def warmup_winrt_ocr() -> None:
    threading.Thread(target=_winrt_worker.warmup, daemon=True).start()


def recognize_pixmap_winrt(pixmap: QPixmap, lang: str = "zh-Hans-CN") -> str:
    if pixmap.isNull():
        return ""
    fd, tmp_png = tempfile.mkstemp(prefix="yijian_winrt_", suffix=".png")
    os.close(fd)
    try:
        if not pixmap.save(tmp_png, "PNG"):
            raise RuntimeError("无法保存截图临时文件")
        return _winrt_worker.recognize(tmp_png, lang=lang)
    finally:
        try:
            os.remove(tmp_png)
        except OSError:
            pass


def recognize_image_file(image_path: str) -> str:
    """Run offline RapidOCR (PaddleOCR ONNX) on an image file (excellent CN/EN/mixed accuracy)."""
    engine = _get_engine()
    result, _ = engine(image_path, use_cls=False)
    if not result:
        return ""
    lines = [str(item[1]).strip() for item in result if item and len(item) >= 2 and str(item[1]).strip()]
    text = "\n".join(lines).strip()
    log.info("RapidOCR OK lines=%d len=%d", len(lines), len(text))
    return text


def _prepare_ocr_pixmap(pixmap: QPixmap) -> QPixmap:
    """Add a clean white margin and gently upscale very small crops for optimal OCR accuracy."""
    dpr = pixmap.devicePixelRatio() or 1.0
    logical_w = pixmap.width() / dpr
    logical_h = pixmap.height() / dpr
    # Keep normal screenshots native size for crisp word spacing and fast CPU inference;
    # only gently upscale very tiny crops (< 320px).
    scale = 1.5 if max(logical_w, logical_h) < 320 else 1.0
    max_side = max(pixmap.width(), pixmap.height())
    if max_side * scale > 1920:
        scale = max(1.0, 1920.0 / max_side)

    if scale > 1.05:
        scaled = pixmap.scaled(
            int(round(pixmap.width() * scale)),
            int(round(pixmap.height() * scale)),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    else:
        scaled = pixmap

    pad = 16
    padded = QPixmap(scaled.width() + pad * 2, scaled.height() + pad * 2)
    padded.fill(QColor(255, 255, 255))
    painter = QPainter(padded)
    painter.drawPixmap(pad, pad, scaled)
    painter.end()
    return padded


def recognize_pixmap(pixmap: QPixmap) -> str:
    """Preprocess & save a cropped QPixmap to a temp PNG, run RapidOCR, and clean up."""
    if pixmap.isNull():
        return ""
    prepared = _prepare_ocr_pixmap(pixmap)
    fd, tmp_png = tempfile.mkstemp(prefix="yijian_ocr_", suffix=".png")
    os.close(fd)
    try:
        if not prepared.save(tmp_png, "PNG"):
            raise RuntimeError("无法保存截图临时文件")
        return recognize_image_file(tmp_png)
    finally:
        try:
            os.remove(tmp_png)
        except OSError:
            pass


def recognize_pixmap_api(pixmap: QPixmap, cfg: dict) -> str:
    """Recognize text from a cropped QPixmap using the configured OpenAI-compatible vision API."""
    if pixmap.isNull():
        return ""
    base_url = str(cfg.get("openai_base_url", "") or "").strip().rstrip("/")
    api_key = str(cfg.get("openai_api_key", "") or "").strip()
    model = str(cfg.get("openai_model", "") or "").strip() or "deepseek-v4.1-flash"
    timeout = int(cfg.get("timeout_sec", 25))
    if not base_url:
        raise ValueError("未配置 OpenAI 兼容 API Base URL")
    if not api_key and "localhost" not in base_url and "127.0.0.1" not in base_url:
        raise ValueError("未填写 API Key")

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pixmap.save(buf, "PNG"):
        raise RuntimeError("无法编码截图为 PNG")
    b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
    data_url = f"data:image/png;base64,{b64}"

    from translator import _SESSION_ID, _request_with_retry

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if "opencode.ai" in base_url:
        headers["x-opencode-session"] = _SESSION_ID

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是精准的 OCR 文字识别引擎。请逐字识别图片中的所有文字（含中英文、数字、符号、公式），"
                    "按原排版换行输出；只输出识别出的文字本身，不要任何解释、引号或前缀。"
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请识别图中全部文字："},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ],
        "temperature": 0.0,
    }
    resp = _request_with_retry(
        "POST",
        base_url + "/chat/completions",
        retries=1,
        json=payload,
        headers=headers,
        timeout=timeout,
    )
    if not resp.ok:
        raise RuntimeError(f"API OCR 失败 HTTP {resp.status_code}: {resp.text[:300]}")
    body = resp.json()
    text = body["choices"][0]["message"]["content"].strip()
    log.info("API OCR OK model=%s len=%d", model, len(text))
    return text


class ScreenCaptureOverlay(QWidget):
    """Multi-monitor High-DPI region selection overlay for OCR."""

    captured = Signal(QPixmap)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._screen_pixmap: Optional[QPixmap] = None
        self._virtual_geo = QRect()

    def start_capture(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            self.cancelled.emit()
            return
        virtual = QRect()
        for s in screens:
            virtual = virtual.united(s.geometry())
        self._virtual_geo = virtual

        max_dpr = max((s.devicePixelRatio() for s in screens), default=1.0)
        canvas = QPixmap(int(virtual.width() * max_dpr), int(virtual.height() * max_dpr))
        canvas.setDevicePixelRatio(max_dpr)
        canvas.fill(QColor(0, 0, 0))
        painter = QPainter(canvas)
        for s in screens:
            shot = s.grabWindow(0)
            g = s.geometry()
            painter.drawPixmap(g.topLeft() - virtual.topLeft(), shot)
        painter.end()

        self._screen_pixmap = canvas
        self._origin = None
        self._current = None
        self.setGeometry(virtual)
        self.show()
        self.raise_()
        self.activateWindow()

    def _selection_rect(self) -> QRect:
        if self._origin is None or self._current is None:
            return QRect()
        return QRect(self._origin, self._current).normalized()

    def paintEvent(self, event) -> None:
        if self._screen_pixmap is None:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self._screen_pixmap)
        p.fillRect(self.rect(), QColor(20, 18, 16, 105))

        sel = self._selection_rect()
        if not sel.isNull() and sel.width() > 2 and sel.height() > 2:
            dpr = self._screen_pixmap.devicePixelRatio()
            src = QRect(
                int(sel.x() * dpr),
                int(sel.y() * dpr),
                int(sel.width() * dpr),
                int(sel.height() * dpr),
            )
            p.drawPixmap(sel, self._screen_pixmap, src)
            pen = QPen(QColor("#a61f16"), 2)
            p.setPen(pen)
            p.drawRect(sel)

            label = f"{sel.width()} × {sel.height()}"
            badge_w = p.fontMetrics().horizontalAdvance(label) + 12
            badge_h = p.fontMetrics().height() + 6
            bx = sel.x()
            by = sel.y() - badge_h - 4
            if by < 4:
                by = sel.y() + 4
            p.fillRect(QRect(bx, by, badge_w, badge_h), QColor(22, 22, 20, 200))
            p.setPen(QColor("#faf6ee"))
            p.drawText(QRect(bx, by, badge_w, badge_h), Qt.AlignmentFlag.AlignCenter, label)
        p.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._origin is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._origin is not None:
            self._current = event.position().toPoint()
            sel = self._selection_rect()
            self.hide()
            if sel.width() >= 10 and sel.height() >= 10 and self._screen_pixmap is not None:
                dpr = self._screen_pixmap.devicePixelRatio()
                src = QRect(
                    int(sel.x() * dpr),
                    int(sel.y() * dpr),
                    int(sel.width() * dpr),
                    int(sel.height() * dpr),
                )
                cropped = self._screen_pixmap.copy(src)
                self._screen_pixmap = None
                self.captured.emit(cropped)
            else:
                self._screen_pixmap = None
                self.cancelled.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(event)

    def _cancel(self) -> None:
        self._screen_pixmap = None
        self.hide()
        self.cancelled.emit()
