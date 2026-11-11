# -*- mode: python ; coding: utf-8 -*-
# Build (onedir):  python -m PyInstaller ZaloTool.spec --noconfirm --clean
# Ket qua: dist\ZaloTool\ZaloTool.exe. Du lieu (accounts.json, zalo_profiles, templates.json, log, File Excel)
# duoc tao canh .exe khi chay. Trinh duyet: Microsoft Edge co san tren may (xem config.BROWSER_CHANNEL).
import os

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = [], [], []
for pkg in ("playwright", "customtkinter"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
hiddenimports += ["gui", "cli"]   # main.py import dong trong ham

a = Analysis(['main.py'], pathex=[os.path.abspath(os.path.join(SPECPATH, ".."))],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], runtime_hooks=[], excludes=["PySide6", "PyQt5", "PyQt6", "matplotlib"],
             noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ZaloTool', debug=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='ZaloTool')
