#!/usr/bin/env bash
set -e
python3 -m pip install --upgrade pyinstaller
python3 -m PyInstaller --noconfirm --clean ctfile_dl.spec
python3 -m PyInstaller --noconfirm --clean ctfile_gui.spec
echo "构建完成：dist/ctfile-dl（命令行）、dist/ctfile-dl-gui（图形界面）"
echo "Linux 下图形界面需要系统安装 tk 运行库（Debian/Ubuntu：apt install python3-tk）。"
