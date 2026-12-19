# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['app_configurador.py'],
    pathex=[],
    binaries=[],
    datas=[('sources/graphics', 'sources/graphics'), ('bin', 'bin'), ('docs', 'docs'), ('firmware_buttonbox/perfiles_circuitos', 'firmware_buttonbox/perfiles_circuitos')],
    hiddenimports=[],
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
    name='app_configurador',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
