@echo off
chcp 65001 >nul
where python >nul 2>nul
if errorlevel 1 (
    echo 未找到 python，请先安装 Python 3.8 或更高版本并加入 PATH。
    exit /b 1
)
python -m pip install --upgrade pip pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --clean ctfile_dl.spec || exit /b 1
python -m PyInstaller --noconfirm --clean ctfile_gui.spec || exit /b 1
echo.
echo 构建完成：dist\ctfile-dl.exe、dist\ctfile-dl-gui.exe
echo 若目标机器是 Windows 7 或需要 32 位程序，请改用 build_exe_win7.bat。
