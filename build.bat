@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo [1/2] Building YiJian (译笺) with PyInstaller...
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging\yijian.spec
if errorlevel 1 (
    echo Build failed!
    pause
    exit /b 1
)

echo [2/2] Done! Output is in: %~dp0dist\译笺\
pause
