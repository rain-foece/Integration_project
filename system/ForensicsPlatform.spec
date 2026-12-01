# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 单文件配置：启动器、后端、前端与离线验证器。"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

PROJECT_ROOT = Path(SPECPATH).parent

datas = [(str(PROJECT_ROOT / "web"), "web")]
for resource, destination in [
    (PROJECT_ROOT / "alembic", "alembic"),
    (PROJECT_ROOT / "alembic.ini", "."),
]:
    if resource.exists():
        datas.append((str(resource), destination))

hiddenimports = sorted(
    set(
        [
            "aiosqlite",
            "sqlalchemy.ext.asyncio",
            "pydantic_settings",
            "webview",
            "webview.platforms.winforms",
            "webview.platforms.edgechromium",
            "webview.js",
            "webview.util",
            "clr",
            "pythonnet",
            "launcher.bootstrap",
            "passlib.handlers.bcrypt",
            "gmssl",
            "rfc3161_client",
            "asn1crypto",
            "uvicorn.loops.asyncio",
            "uvicorn.protocols.http.auto",
            "uvicorn.protocols.websockets.auto",
        ]
        + collect_submodules("server")
        + collect_submodules("verifier")
        + collect_submodules("alembic")
    )
)

excludes = [
    "tkinter",
    "matplotlib",
    "numpy",
    "pandas",
    "PIL",
    "cv2",
    "tensorflow",
    "torch",
    "jupyter",
    "IPython",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "gtk",
]

a = Analysis(
    [str(PROJECT_ROOT / "launcher" / "desktop_app.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ForensicsPlatform",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT_ROOT / "system" / "app.ico"),
    version=str(PROJECT_ROOT / "system" / "version_info.txt"),
)
