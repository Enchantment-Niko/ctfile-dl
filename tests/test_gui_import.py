#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import tkinter
except ImportError:
    print("跳过：当前 Python 没有 tkinter")
    sys.exit(0)

import ctfile_gui

def main():
    assert callable(ctfile_gui.main)
    assert hasattr(ctfile_gui, "App")
    assert ctfile_gui.VERIFY["仅校验大小"] == "size"
    assert ctfile_gui.CARRIERS["电信"] == 1
    print("GUI 模块导入测试通过")

if __name__ == "__main__":
    main()
