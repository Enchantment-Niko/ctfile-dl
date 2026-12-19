#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later

import os
import re

from setuptools import setup

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ctfile_dl.py")

with open(SRC, encoding="utf-8") as f:
    TEXT = f.read()
VERSION = re.search(r'^VERSION = "([^"]+)"', TEXT, re.M).group(1)
LONG_DESC = ""
README = os.path.join(HERE, "README.md")
if os.path.exists(README):
    with open(README, encoding="utf-8") as f:
        LONG_DESC = f.read()

setup(
    name="ctfile-dl",
    version=VERSION,
    description="城通网盘（ctfile）分享链接下载器",
    long_description=LONG_DESC,
    long_description_content_type="text/markdown",
    license="GPL-3.0-or-later",
    py_modules=["ctfile_dl", "ctfile_gui"],
    python_requires=">=3.8",
    entry_points={
        "console_scripts": ["ctfile-dl=ctfile_dl:cli"],
        "gui_scripts": ["ctfile-dl-gui=ctfile_gui:main"],
    },
    classifiers=[
        "Environment :: Console",
        "Environment :: X11 Applications",
        "Environment :: Win32 (MS Windows)",
        "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)",
        "Programming Language :: Python :: 3",
        "Topic :: Utilities",
    ],
)
