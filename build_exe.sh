#!/usr/bin/env bash
set -e
python3 -m pip install --upgrade pyinstaller
python3 -m PyInstaller --noconfirm --clean ctfile_dl.spec
echo "构建完成：dist/ctfile-dl（当前平台的可执行文件，Linux/macOS 下不是 .exe）"
