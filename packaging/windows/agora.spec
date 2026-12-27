# -*- mode: python ; coding: utf-8 -*-
"""Build PyInstaller d'Agora pour Windows.

    pip install pyinstaller
    pyinstaller --noconfirm --clean packaging/windows/agora.spec

Le résultat est un fichier unique dist/Agora.exe qui contient le serveur,
l'interface et les icônes. Aucune installation de Python n'est nécessaire
sur la machine qui l'exécute.
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parents[1]
WEB = ROOT / "agora" / "web"

a = Analysis(
    [str(ROOT / "packaging" / "windows" / "entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(WEB), "web")],
    hiddenimports=[
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        "uvicorn.lifespan.off",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PIL", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Agora",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "packaging" / "windows" / "agora.ico"),
)
