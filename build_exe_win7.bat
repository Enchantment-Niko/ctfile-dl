@echo off
chcp 65001 >nul
echo 本脚本用于在 Windows 7 SP1 上构建 32 位（x86）可执行文件。
echo 需要已安装 32 位 Python 3.8.10（最后一个支持 Windows 7 的 Python 版本）。
echo.

python -c "import sys,struct;sys.exit(0 if sys.version_info[:2]==(3,8) and struct.calcsize('P')==4 else 1)"
if errorlevel 1 (
    echo [错误] 当前 Python 不是 3.8 的 32 位版本。
    echo         请安装 python-3.8.10.exe（Windows x86-32 版）后重试。
    exit /b 1
)

python -m pip install --upgrade "pip<24.1" || exit /b 1
python -m pip install "pyinstaller==5.13.2" || exit /b 1
python -m PyInstaller --noconfirm --clean ctfile_dl.spec || exit /b 1
python -m PyInstaller --noconfirm --clean ctfile_gui.spec || exit /b 1

echo.
echo 构建完成：dist\ctfile-dl.exe、dist\ctfile-dl-gui.exe（32 位，可在 Windows 7 SP1 及以上运行）
