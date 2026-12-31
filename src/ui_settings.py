from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)
from config import APP_VERSION, get_default_glossary_path
from glossary import Glossary
from ocr import check_winrt_ocr_missing_packs
from translator import fetch_openai_models


EDITORIAL_SETTINGS_STYLE = """
QDialog {
    background-color: #faf6ee;
    color: #1e1c1a;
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
    font-size: 14px;
    font-weight: 700;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}
QLabel#heading {
    color: #1e1c1a;
    font-family: "SimSun", "Noto Serif SC", "Georgia", serif;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 2px;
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
QLabel {
    color: #2d2925;
    font-size: 12px;
    font-weight: 600;
}
QLabel#hint {
    color: #7a7063;
    font-size: 11px;
    font-weight: 400;
}
QCheckBox {
    color: #3a352f;
    font-size: 12px;
    spacing: 6px;
}
QLineEdit, QComboBox {
    background-color: #fffdf8;
    border: 1px solid #d2c5b0;
    border-radius: 2px;
    color: #1e1c1a;
    padding: 6px 9px;
    font-size: 12px;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #a61f16;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QPushButton {
    background-color: transparent;
    border: 1px solid #c5b8a3;
    border-radius: 2px;
    color: #1e1c1a;
    font-size: 12px;
    font-weight: 600;
    padding: 6px 14px;
}
QPushButton:hover {
    border-color: #a61f16;
    color: #a61f16;
    background-color: #f2eade;
}
QPushButton#saveBtn {
    background-color: #a61f16;
    border-color: #821610;
    color: #faf6ee;
}
QPushButton#saveBtn:hover {
    background-color: #1e1c1a;
    border-color: #1e1c1a;
    color: #faf6ee;
}
"""


class _ModelsWorker(QThread):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, base_url: str, api_key: str):
        super().__init__()
        self.base_url = base_url
        self.api_key = api_key

    def run(self):
        try:
            models = fetch_openai_models(self.base_url, self.api_key)
            self.done.emit(models)
        except Exception as exc:
            self.failed.emit(str(exc))


class SettingsDialog(QDialog):
    settings_saved = Signal(dict)

    def __init__(self, cfg: dict, glossary: Glossary, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"译笺 v{APP_VERSION} · 设置")
        self.setMinimumWidth(520)
        self.setModal(False)
        self.setStyleSheet(EDITORIAL_SETTINGS_STYLE)
        self.cfg = cfg.copy()
        self.glossary = glossary
        self._worker = None
        self._active_workers = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        kicker = QLabel("译 笺 · 偏 好 设 置")
        kicker.setObjectName("kicker")
        head_row = QHBoxLayout()
        head_row.setSpacing(8)
        seal = QLabel("译")
        seal.setObjectName("sealBadge")
        seal.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading = QLabel(f"译笺 · 设置  v{APP_VERSION}")
        heading.setObjectName("heading")
        head_row.addWidget(seal, 0, Qt.AlignmentFlag.AlignVCenter)
        head_row.addWidget(heading)
        head_row.addStretch(1)
        rule_box = QVBoxLayout()
        rule_box.setContentsMargins(0, 1, 0, 1)
        rule_box.setSpacing(2)
        rule = QFrame()
        rule.setObjectName("mastheadRule")
        sub_rule = QFrame()
        sub_rule.setObjectName("mastheadSubRule")
        rule_box.addWidget(rule)
        rule_box.addWidget(sub_rule)
        root.addWidget(kicker)
        root.addLayout(head_row)
        root.addLayout(rule_box)

        note = QLabel("提示：打开此窗口时仍可正常划词翻译（使用的是当前已保存的设置）。")
        note.setObjectName("hint")
        root.addWidget(note)

        form = QFormLayout()
        form.setSpacing(10)

        self.cmb_engine = QComboBox()
        self.cmb_engine.addItem("OpenAI 兼容接口（推荐 / 支持 OpenCode Go）", "openai")
        self.cmb_engine.addItem("免 Key 在线翻译", "free")
        idx = self.cmb_engine.findData(self.cfg.get("engine", "openai"))
        if idx >= 0:
            self.cmb_engine.setCurrentIndex(idx)
        form.addRow("默认翻译引擎：", self.cmb_engine)

        self.cmb_free_engine = QComboBox()
        self.cmb_free_engine.addItem("自动轮询（必应 → 火山 → Google → Chrome通道 → MyMemory）", "auto")
        self.cmb_free_engine.addItem("微软必应翻译（Bing，国内直连稳）", "bing")
        self.cmb_free_engine.addItem("火山翻译（字节，国内直连快）", "volcengine")
        self.cmb_free_engine.addItem("Google 翻译（GTX）", "google")
        self.cmb_free_engine.addItem("Google 翻译（Chrome 通道）", "google_clients5")
        self.cmb_free_engine.addItem("MyMemory（有每日免费额度）", "mymemory")
        fidx = self.cmb_free_engine.findData(self.cfg.get("free_engine", "auto"))
        if fidx >= 0:
            self.cmb_free_engine.setCurrentIndex(fidx)
        form.addRow("免 Key 首选引擎：", self.cmb_free_engine)

        self.chk_fallback = QCheckBox("OpenAI 接口失败或未填 Key 时，自动降级到免 Key 兜底")
        self.chk_fallback.setChecked(bool(self.cfg.get("fallback_to_free", True)))
        form.addRow("", self.chk_fallback)

        self.edt_base_url = QLineEdit(self.cfg.get("openai_base_url", ""))
        self.edt_base_url.setPlaceholderText("示例：https://api.openai.com/v1")
        form.addRow("API Base URL：", self.edt_base_url)

        key_row = QHBoxLayout()
        self.edt_api_key = QLineEdit(self.cfg.get("openai_api_key", ""))
        self.edt_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.edt_api_key.setPlaceholderText("填入你的 API Key（本机 Windows DPAPI 加密保存）")
        self.btn_toggle_key = QPushButton("显示")
        self.btn_toggle_key.setCheckable(True)
        self.btn_toggle_key.toggled.connect(self._toggle_key_echo)
        key_row.addWidget(self.edt_api_key, 1)
        key_row.addWidget(self.btn_toggle_key)
        form.addRow("API Key：", key_row)

        model_row = QHBoxLayout()
        self.cmb_model = QComboBox()
        self.cmb_model.setEditable(True)
        current_model = self.cfg.get("openai_model", "deepseek-v4.1-flash")
        if current_model:
            self.cmb_model.addItem(current_model)
            self.cmb_model.setCurrentText(current_model)
        self.btn_fetch_models = QPushButton("获取模型列表")
        self.btn_fetch_models.clicked.connect(self._fetch_models)
        model_row.addWidget(self.cmb_model, 1)
        model_row.addWidget(self.btn_fetch_models)
        form.addRow("模型名称：", model_row)

        self.edt_hotkey = QLineEdit(self.cfg.get("hotkey", "Alt+D"))
        self.edt_hotkey.setPlaceholderText("例如 Alt+D 或 Ctrl+Alt+D")
        form.addRow("全局划词热键：", self.edt_hotkey)

        self.edt_ocr_hotkey = QLineEdit(self.cfg.get("ocr_hotkey", "Alt+S"))
        self.edt_ocr_hotkey.setPlaceholderText("例如 Alt+S 或 Ctrl+Shift+O")
        form.addRow("截图 OCR 热键：", self.edt_ocr_hotkey)

        self.cmb_ocr_engine = QComboBox()
        self.cmb_ocr_engine.addItem("RapidOCR（离线识别，适合中英混排，第一次冷启动较慢，后续较快）", "offline")
        self.cmb_ocr_engine.addItem("Windows 系统 OCR（极速，适合单语种OCR，混排能力弱）", "winrt")
        self.cmb_ocr_engine.addItem("API 视觉识别（更准，需联网）", "api")
        oidx = self.cmb_ocr_engine.findData(self.cfg.get("ocr_engine", "offline"))
        if oidx >= 0:
            self.cmb_ocr_engine.setCurrentIndex(oidx)
        self.cmb_ocr_engine.currentIndexChanged.connect(self._on_ocr_engine_changed)
        form.addRow("OCR 识别引擎：", self.cmb_ocr_engine)

        self.chk_ocr_auto_translate = QCheckBox("截图 OCR 识别后自动翻译")
        self.chk_ocr_auto_translate.setChecked(bool(self.cfg.get("ocr_auto_translate", False)))
        form.addRow("", self.chk_ocr_auto_translate)

        self.cmb_auto_mode = QComboBox()
        self.cmb_auto_mode.addItem("划词后弹出「译」印章（推荐）", "icon")
        self.cmb_auto_mode.addItem("划词后直接弹出译文框", "direct")
        self.cmb_auto_mode.addItem("关闭（仅使用快捷键）", "off")
        aidx = self.cmb_auto_mode.findData(self.cfg.get("auto_select_mode", "icon"))
        if aidx >= 0:
            self.cmb_auto_mode.setCurrentIndex(aidx)
        form.addRow("鼠标划词触发：", self.cmb_auto_mode)

        gloss_row = QHBoxLayout()
        self.edt_glossary = QLineEdit(self.cfg.get("glossary_path", ""))
        self.btn_default_gloss = QPushButton("使用内置")
        self.btn_default_gloss.clicked.connect(self._use_default_glossary)
        self.btn_browse = QPushButton("浏览...")
        self.btn_browse.clicked.connect(self._browse_glossary)
        gloss_row.addWidget(self.edt_glossary, 1)
        gloss_row.addWidget(self.btn_default_gloss)
        gloss_row.addWidget(self.btn_browse)
        form.addRow("术语库 CSV：", gloss_row)

        self.lbl_gloss_info = QLabel(f"当前已加载：{len(self.glossary.entries)} 条英文→中文术语")
        self.lbl_gloss_info.setObjectName("hint")
        form.addRow("", self.lbl_gloss_info)

        self.chk_debug_log = QCheckBox("启用调试日志（轮转写入同目录 yijian.log）")
        self.chk_debug_log.setChecked(bool(self.cfg.get("debug_log", False)))
        form.addRow("", self.chk_debug_log)

        root.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.btn_cancel = QPushButton("关闭")
        self.btn_save = QPushButton("保存并应用")
        self.btn_save.setObjectName("saveBtn")
        self.btn_save.setDefault(True)
        self.btn_cancel.clicked.connect(self.close)
        self.btn_save.clicked.connect(self._save)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

    def _toggle_key_echo(self, checked: bool) -> None:
        self.edt_api_key.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.btn_toggle_key.setText("隐藏" if checked else "显示")

    def _on_ocr_engine_changed(self) -> None:
        if self.cmb_ocr_engine.currentData() != "winrt":
            return
        installed, missing = check_winrt_ocr_missing_packs()
        if not missing:
            return
        cmds = "\n".join(
            f"Add-WindowsCapability -Online -Name Language.OCR~~~{tag}~0.0.1.0"
            for tag in missing
        )
        QMessageBox.information(
            self,
            "Windows OCR 语言包提示",
            f"检测到当前系统已安装的 OCR 语言包：{', '.join(installed) if installed else '无'}\n"
            f"缺少推荐语言包：{', '.join(missing)}\n\n"
            "缺少英文包（en-US）会导致英文 PDF 识别出现乱码。\n"
            "可在「Windows 设置 → 时间和语言 → 语言」添加对应语言，或在管理员 PowerShell 执行：\n\n"
            f"{cmds}",
        )

    def _use_default_glossary(self) -> None:
        path = get_default_glossary_path()
        if not path:
            QMessageBox.information(self, "提示", "未找到内置术语库文件 default_glossary.csv。")
            return
        self.edt_glossary.setText(path)
        tmp = Glossary(path)
        self.lbl_gloss_info.setText(f"预览内置术语库：{len(tmp.entries)} 条英文→中文术语")

    def _browse_glossary(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择术语库 CSV 文件", self.edt_glossary.text(), "CSV 文件 (*.csv);;所有文件 (*)"
        )
        if path:
            self.edt_glossary.setText(path)
            tmp = Glossary(path)
            self.lbl_gloss_info.setText(f"预览可加载：{len(tmp.entries)} 条英文→中文术语")

    def _fetch_models(self) -> None:
        base_url = self.edt_base_url.text().strip()
        api_key = self.edt_api_key.text().strip()
        if not base_url:
            QMessageBox.warning(self, "提示", "请先填写 API Base URL")
            return
        if self._worker is not None:
            try:
                self._worker.done.disconnect()
                self._worker.failed.disconnect()
            except (TypeError, RuntimeError):
                pass
        self.btn_fetch_models.setEnabled(False)
        self.btn_fetch_models.setText("获取中...")
        worker = _ModelsWorker(base_url, api_key)
        self._worker = worker
        self._active_workers.add(worker)
        worker.done.connect(self._on_models_ok)
        worker.failed.connect(self._on_models_err)
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))
        worker.start()

    def _on_worker_finished(self, worker: _ModelsWorker) -> None:
        self._active_workers.discard(worker)
        if self._worker is worker:
            self._worker = None
        worker.deleteLater()

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            try:
                self._worker.done.disconnect()
                self._worker.failed.disconnect()
            except (TypeError, RuntimeError):
                pass
            self._worker = None
        for w in list(self._active_workers):
            if w.isRunning():
                w.wait(150)
        super().closeEvent(event)

    def _on_models_ok(self, models: list) -> None:
        self.btn_fetch_models.setEnabled(True)
        self.btn_fetch_models.setText("获取模型列表")
        if not models:
            QMessageBox.information(self, "提示", "未返回可用模型，请手动输入模型名。")
            return
        curr = self.cmb_model.currentText().strip()
        self.cmb_model.clear()
        self.cmb_model.addItems(models)
        if curr in models:
            self.cmb_model.setCurrentText(curr)
        QMessageBox.information(self, "成功", f"已获取 {len(models)} 个可用模型。")

    def _on_models_err(self, err: str) -> None:
        self.btn_fetch_models.setEnabled(True)
        self.btn_fetch_models.setText("获取模型列表")
        QMessageBox.warning(self, "获取失败", f"无法获取模型列表：\n{err}")

    def _save(self) -> None:
        self.cfg["engine"] = self.cmb_engine.currentData()
        self.cfg["free_engine"] = self.cmb_free_engine.currentData()
        self.cfg["fallback_to_free"] = self.chk_fallback.isChecked()
        self.cfg["openai_base_url"] = self.edt_base_url.text().strip()
        self.cfg["openai_api_key"] = self.edt_api_key.text().strip()
        self.cfg["openai_model"] = self.cmb_model.currentText().strip()
        self.cfg["hotkey"] = self.edt_hotkey.text().strip() or "Alt+D"
        self.cfg["ocr_hotkey"] = self.edt_ocr_hotkey.text().strip() or "Alt+S"
        self.cfg["ocr_engine"] = self.cmb_ocr_engine.currentData()
        self.cfg["ocr_auto_translate"] = self.chk_ocr_auto_translate.isChecked()
        self.cfg["auto_select_mode"] = self.cmb_auto_mode.currentData()
        self.cfg["glossary_path"] = self.edt_glossary.text().strip()
        self.cfg["debug_log"] = self.chk_debug_log.isChecked()
        self.settings_saved.emit(self.cfg.copy())
        self.close()
