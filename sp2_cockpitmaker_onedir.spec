# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files('customtkinter') + [
    ('sources/graphics', 'sources/graphics'),
    ('docs', 'docs'),
    ('bin/arduino-cli.exe', 'bin'),
    ('GamePlugin', 'GamePlugin'),
    ('sketches_telemetria', 'sketches_telemetria'),
    ('firmware_presets', 'firmware_presets'),
    ('version_leonardo_r3/firmware_leonardo_r3', 'version_leonardo_r3/firmware_leonardo_r3'),
    ('firmware_buttonbox/perfiles_circuitos', 'firmware_buttonbox/perfiles_circuitos'),
    ('perfiles', 'perfiles'),
    ('profiles', 'profiles'),
    ('config_telemetria_default.json', '.'),
]

hiddenimports = collect_submodules('customtkinter') + ['PIL._tkinter_finder', 'serial.tools.list_ports', 'app.map_exporter']

a = Analysis(
    ['sp2_cockpitmaker_app.py'],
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
    [],
    exclude_binaries=True,
    name='SP2_CockpitMaker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='sources/graphics/logo_sp2_cockpitmaker.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SP2_CockpitMaker',
)
