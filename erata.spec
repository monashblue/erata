# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = collect_submodules("uvicorn") + collect_submodules("multipart")
datas = [("web", "web"), ("data", "data")] + collect_data_files("docx")

a = Analysis(
    ["launcher.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "httpx"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Erata",
    console=True,
    icon="web/favicon.ico",
)
coll = COLLECT(exe, a.binaries, a.datas, name="Erata")
