# -*- mode: python ; coding: utf-8 -*-
# Build (onedir):  python -m PyInstaller EmailTool.spec --noconfirm --clean
# Ket qua: dist\EmailTool\EmailTool.exe. Gmail gui thu: moi may tu nhap trong tool (nut 📧), khong dong goi .env.
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("customtkinter")

a = Analysis(['app_gui_pro.py'], pathex=[], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             hookspath=[], runtime_hooks=[], excludes=["PySide6", "PyQt5", "PyQt6", "matplotlib", "playwright"],
             noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='EmailTool', debug=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False, icon='email_icon.ico')
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='EmailTool')
