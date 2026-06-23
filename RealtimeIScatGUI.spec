# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


ROOT = Path.cwd()
PLUGIN_DIR = ROOT / "RealtimeIScatPythonPlugin"
GXIPY_DIR = PLUGIN_DIR / "gxipy"
ICON_DIR = PLUGIN_DIR / "iscat_icon"
ICON_FILE = ICON_DIR / "iscat_app.ico"
DLL_DIR = ROOT / "APIDll" / "Win64"


datas = [
    (str(GXIPY_DIR), "gxipy"),
    (str(ICON_DIR), "iscat_icon"),
    (str(PLUGIN_DIR / "README.md"), "."),
]

binaries = []
if DLL_DIR.exists():
    binaries.extend((str(path), "APIDll/Win64") for path in DLL_DIR.glob("*.dll"))


a = Analysis(
    [str(PLUGIN_DIR / "realtime_iscat_gui.py")],
    pathex=[str(PLUGIN_DIR), str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "gxipy",
        "cv2",
        "numpy",
        "PyQt5",
        "PyQt5.QtCore",
        "PyQt5.QtGui",
        "PyQt5.QtWidgets",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RealtimeIScatGUI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_FILE) if ICON_FILE.exists() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="RealtimeIScatGUI",
)
