# -*- mode: python ; coding: utf-8 -*-


# The project only actually imports pdfplumber/pandas/reportlab, but pandas'
# PyInstaller hook pulls in optional heavy stuff "just in case" it's used
# (plotting, scientific computing, notebook tooling) — none of which
# extractor_ops.py's code path touches. Excluding them cut the built app from
# ~315MB to a small fraction of that. If a future change genuinely needs one
# of these, remove it from this list rather than deleting the whole list.
a = Analysis(
    ['extractor_ops.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib', 'scipy', 'pyarrow',
        'IPython', 'ipykernel', 'jupyter', 'jupyter_client', 'jupyter_core', 'notebook', 'jedi', 'traitlets',
        'tkinter', 'PyQt5', 'PySide2', 'PySide6', 'PyQt6',
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# onedir mode (not onefile): the .exe sits next to its dependencies already
# unpacked, instead of self-extracting into a temp dir on every launch — much
# faster startup with heavy deps like pandas/reportlab/pdfplumber. Distribute
# the whole dist/extractor_ops/ folder; Base de dados/ still goes beside the
# .exe inside it, same as before.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='extractor_ops',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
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
    name='extractor_ops',
)
