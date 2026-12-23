# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ["gui.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("res/NotoSansSC-Bold.ttf", "res"),
        ("res/NotoSerifSC-Black.ttf", "res"),
        ("res/app.ico", "res"),
        ("res/OFL.txt", "res"),
        ("LICENSE", "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "numpy",
        "setuptools",
        "pkg_resources",
        "win32com",
        "pythoncom",
        "pywintypes",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "fontTools",
        "matplotlib",
        "scipy",
        "pandas",
        "IPython",
        "jupyter",
        "notebook",
        "pytest",
        "cv2",
        "torch",
        "tensorflow",
        "sklearn",
        "unittest",
        "pydoc",
        "doctest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="5000choyen",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon="res/app.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="5000choyen",
)
