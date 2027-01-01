# 译笺 · v1.0.0

> 一款宣纸笺纸与朱砂方印美学的轻量桌面划词翻译 & 截图 OCR 工具（Windows / PySide6）。  
> 专为阅读英文技术文档、芯片手册（Datasheet）、论文与工程笔记设计，支持术语库强制约束、三引擎 OCR、离线/API 自由切换。

---

## 核心特性

- **宣纸信笺美学**：米白宣纸底色、朱砂双线抬头、方印徽章、自适应高度（原文 2～5 行、译文 4.5～10.5 行、OCR 识别结果 4.5～12.5 行，后续可自由拖拽调整）。
- **划词即译 & 快捷复制**：
  - 鼠标划词弹出 **`译` / `复`** 印章，支持一键翻译或直接复制选中文本。
  - 翻译弹窗内置 **复制译文 / 复制原文 / 复制对照**。
  - **截图与组合键防误触**：自动识别常见截图遮罩与 `PrtSc` / 修饰键拖拽，避免覆盖剪贴板里的截图；退出时完整恢复文本、图片（DIB）、文件列表、富文本等剪贴板格式。
- **三引擎截图 OCR（`Alt+S`）**：
  - **离线识别（RapidOCR）**：PaddleOCR ONNX 本地模型，中英混排通吃，免联网免 Token。
  - **Windows 系统 OCR（WinRT）**：常驻预热极速（~50 ms），零额外体积；切换时自动检测 `en-US` / `zh-Hans-CN` 语言包并给出安装提示。
  - **API 视觉识别**：复用当前 OpenAI 兼容多模态模型，内存 Base64 直传（不落盘），公式与复杂排版识别最准。
  - 支持 **纯识别** 与 **识别后自动翻译** 自由切换（设置窗口与识别结果弹窗内均可一键切换，且支持临时点 **「翻译此文本」**）。
- **专业术语库强制约束**：
  - 内置 **92 条**以太网交换机 / TSN / ASIC / FPGA / RTL / SerDes 基础术语库（`default_glossary.csv`），支持缩写保留不译。
  - 支持导入自定义 WPS/CSV 术语库（6 列：`源语言,目标语言,原文,译文,是否翻译,区分大小写`）。
- **性能与工程可靠性**：
  - **LRU 译文缓存**（256 条，重复划词秒出并标注 `[缓存]`）。
  - **`requests.Session` 连接复用** + 对 `429 / 5xx` 与网络抖动有限退避重试。
  - **流式首字零延迟显示**，后续 chunk 按 70 ms 合并刷新，长译文滚动顺滑。
  - **并发请求安全**：请求序号隔离 + 线程安全回收，快速连划不串词、不崩溃。
  - **API Key 安全存储**：使用 Windows 原生 **DPAPI**（`CryptProtectData`）按当前系统用户加密落盘，不再明文保存。
  - **可选调试日志**：设置内开启后轮转写入同目录 `yijian.log`（512 KB × 2，不记录 API Key）。
  - **热键切换保护**：先注册新热键成功后再释放旧热键，避免失败后失去热键。
  - **高分屏 / 多显示器适配**：OCR 框选遮罩跨全部显示器合成，弹窗自动防溢出。

---

## 快速开始

### 方式一：Windows 安装包 / 绿色便携版（推荐）
前往 [Releases](https://github.com/deermy/yijian-translator-and-ocr/releases/latest) 下载：
- **安装包（推荐）**：`YiJian-yijian-translator-and-ocr-v1.0.0-win-x64-Setup.exe`（免管理员权限，自动创建快捷方式与卸载项，可选开机自启，覆盖安装不覆盖 `settings.json`）
- **便携版**：`YiJian-yijian-translator-and-ocr-v1.0.0-win-x64.zip`（解压到任意目录，保留同级 `_internal\` 文件夹，双击 **`译笺.exe`** 启动；升级直接覆盖解压即可）

> 若遇 Windows SmartScreen 拦截提示，点击「更多信息 → 仍要运行」；使用便携版 `.zip` 若无法启动，可右键 `.zip`「属性 → 勾选解除锁定」后再解压。

### 方式二：源码运行
```powershell
pip install -r requirements.txt
# 如需使用离线 RapidOCR（可选）：
pip install -r requirements-ocr.txt
pythonw src\main.py
```
或直接双击根目录的 **`start_src.bat`**。

### 方式三：自行编译（生成 exe）
```powershell
pip install -r requirements.txt pyinstaller
# 可选：如果需要内置离线 RapidOCR
pip install -r requirements-ocr.txt
build.bat
```
编译产物位于 `dist\译笺\`（包含 `译笺.exe` 与 `_internal\`）。

---

## 初次配置（OpenAI 兼容接口）

1. 双击右下角托盘图标（或右键 → **设置...**，或点弹窗右上角 **设置**）。
2. 填写：
   - **默认翻译引擎**：`OpenAI 兼容接口`
   - **API Base URL**：填写 OpenAI 兼容 API URL（示例：`https://api.openai.com/v1`）
   - **API Key**：填入你的 Key（保存时自动通过 Windows DPAPI 加密写入 `settings.json`）
   - **模型名称**：点击 **「获取模型列表」** 选择，或手动输入模型名
   - **OCR 识别引擎**：按需选择 `RapidOCR` / `Windows 系统 OCR` / `API 视觉识别`
3. 点击 **「保存并应用」**。

更详细的配置与排障说明见 [docs/初次配置说明.md](docs/初次配置说明.md)。

---

## 默认快捷键

| 快捷键 | 功能 |
| :--- | :--- |
| **`Alt + D`** | 划词翻译（被占用时自动切换备用热键） |
| **`Alt + S`** | 截图 OCR 识别（可选识别后自动翻译） |
| **`Esc`** | 收起翻译/识别弹窗或取消截图框选 |

---

## 仓库目录结构

```text
.
├── .gitignore                  # 忽略本地配置、exe、_internal/、dist/、build/
├── README.md                   # 项目说明
├── requirements.txt            # 核心运行依赖（PySide6, requests）
├── requirements-ocr.txt        # 可选离线 OCR 依赖（rapidocr-onnxruntime）
├── start_src.bat               # 源码模式快速启动
├── build.bat                   # 一键 PyInstaller 编译脚本
├── docs/
│   └── 初次配置说明.md          # 接口配置与排障说明
├── packaging/
│   ├── yijian.spec             # PyInstaller 精简打包配置
│   └── yijian.iss              # Inno Setup 安装包脚本（可选）
└── src/
    ├── main.py                 # 入口、托盘、热键、线程与 OCR 调度
    ├── config.py               # 配置读写（原子写入）与 Windows DPAPI 加密
    ├── translator.py           # OpenAI 流式/非流式、兜底翻译、LRU 缓存、重试
    ├── ocr.py                  # 框选遮罩 + RapidOCR / WinRT OCR / API 视觉识别
    ├── grabber.py              # 安全划词与剪贴板全格式备份恢复
    ├── glossary.py             # 术语库匹配与提示词规则构建
    ├── default_glossary.csv    # 内置 92 条工程基础术语库
    ├── settings.default.json   # 无密钥默认配置模板
    ├── ui_popup.py             # 译笺悬浮弹窗与划词印章
    ├── ui_settings.py          # 设置窗口
    └── app.ico                 # 多尺寸宣纸朱砂方印图标
```

---

## 打包说明

直接双击 `build.bat` 或在仓库根目录运行：
```powershell
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\yijian.spec
```

> 说明：打包产物已自动剔除未使用的 Qt6 DLL/插件与非简体中文翻译包，保持 `onedir` 极速启动与较小体积；如需在干净环境中构建，建议使用仅安装 `PySide6-Essentials` 的虚拟环境。

---

## 安全与隐私

- `settings.json` 与 `yijian.log*` 已加入 `.gitignore`，切勿提交至版本库。
- `openai_api_key` 使用 Windows DPAPI 加密为 `openai_api_key_dpapi` 存储，仅当前 Windows 用户账户可解密。
- 若使用 **离线 RapidOCR** 或 **Windows 系统 OCR**，截图完全在本地处理，不会上传任何图片。
