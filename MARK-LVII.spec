# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(SPECPATH)

# Carpetas del proyecto que viajan dentro de la app
FOLDERS = [
    'actions', 'agents', 'assets', 'config', 'core', 'dashboard',
    'gui', 'localization', 'memory', 'plugins', 'providers',
]
SKIP_DIRS = {'tasks', '__pycache__', '.venv', 'build', 'dist', 'backup', 'backups'}
SKIP_FILES = {'api_keys.json', 'long_term.json', 'routines.json'}          # las claves NO viajan en el instalador
SKIP_EXT = ('.pyc', '.pyo', '.bak')

datas = []
for folder in FOLDERS:
    base = os.path.join(ROOT, folder)
    if not os.path.isdir(base):
        print(f'[AVISO] carpeta no encontrada: {folder}')
        continue
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn in SKIP_FILES or fn.endswith(SKIP_EXT) or '.before_' in fn:
                continue
            rel_dir = os.path.relpath(dirpath, ROOT)
            datas.append((os.path.join(dirpath, fn), rel_dir))

binaries = []
hiddenimports = []
tmp_ret = collect_all('playwright')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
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
    name='MARK-LVII',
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
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MARK-LVII',
)