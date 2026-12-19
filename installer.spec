# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files('customtkinter') + [
    ('build/payload.zip', '.'),
    ('sources/graphics/logo_sp2_cockpitmaker.png', 'sources/graphics'),
    ('sources/graphics/logo_sp2_cockpitmaker.ico', 'sources/graphics'),
]

hiddenimports = collect_submodules('customtkinter') + ['PIL._tkinter_finder', 'serial.tools.list_ports']

a = Analysis(
    ['installer_app.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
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
    a.binaries,
    a.datas,
    [],
    name='Instalador_SP2_CockpitMaker',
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
    icon='sources/graphics/logo_sp2_cockpitmaker.ico',
)
