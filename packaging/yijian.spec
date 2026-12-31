# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))
SRC = os.path.join(ROOT, 'src')

a = Analysis(
    [os.path.join(SRC, 'main.py')],
    pathex=[SRC],
    binaries=[],
    datas=[(os.path.join(SRC, 'default_glossary.csv'), '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineQuick',
        'PySide6.QtPdf',
        'PySide6.QtPdfWidgets',
        'PySide6.QtQuick',
        'PySide6.QtQml',
        'PySide6.QtMultimedia',
        'PySide6.QtSql',
        'PySide6.QtNetwork',
        'PySide6.QtOpenGL',
        'PySide6.QtTest',
        'PySide6.QtXml',
        'PySide6.QtDBus',
        'PySide6.QtBluetooth',
        'PySide6.QtPositioning',
        'PySide6.QtWebSockets',
        'PySide6.QtWebChannel',
        'PySide6.QtPrintSupport',
        'PySide6.QtDesigner',
        'PySide6.QtCharts',
        'PySide6.QtSvg',
        'PySide6.QtSvgWidgets',
        'tkinter',
        'unittest',
        'pydoc',
        'xmlrpc',
        'setuptools',
        'wheel',
        'distutils',
        'pip',
        'cryptography',
        'OpenSSL',
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

# Strip unused Qt6 DLLs / plugins / non-zh_CN translations to keep _internal slim
_DROP_SUBSTRINGS = (
    'opengl32sw.dll',
    'Qt6Quick',
    'Qt6Qml',
    'Qt6Pdf',
    'Qt6OpenGL',
    'Qt6Network',
    'Qt6Svg',
    'Qt6VirtualKeyboard',
    'qdirect2d.dll',
    'qoffscreen.dll',
    'qminimal.dll',
    'qtiff.dll',
    'qwebp.dll',
    'qpdf.dll',
    'qsvg.dll',
    'qicns.dll',
    'qtga.dll',
    'qwbmp.dll',
    'qsvgicon.dll',
    'qtuiotouchplugin.dll',
    'qtvirtualkeyboardplugin.dll',
    'qt_help_zh_CN.qm',
)

def _keep_entry(entry):
    name = entry[0].replace('/', '\\')
    if any(k in name for k in _DROP_SUBSTRINGS):
        return False
    if 'PySide6\\translations\\' in name and 'zh_CN' not in name:
        return False
    return True

a.binaries = [b for b in a.binaries if _keep_entry(b)]
a.datas = [d for d in a.datas if _keep_entry(d)]

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='译笺',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(SRC, 'app.ico')],
    contents_directory='_internal',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='译笺',
)
