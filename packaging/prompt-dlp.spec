# PyInstaller build of the tray agent, as a folder (not one packed .exe): it
# starts faster and is less likely to be flagged by antivirus heuristics, which
# matters for a program with a keyboard hook. UPX is off for the same reason.
#
#   python packaging/make_icon.py
#   python -m PyInstaller --noconfirm --clean --distpath dist --workpath build packaging/prompt-dlp.spec

import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = os.path.dirname(SPECPATH)

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[os.path.join(ROOT, "src")],
    datas=[(os.path.join(ROOT, "src", "prompt_dlp", "targets.toml"), "prompt_dlp")] + collect_data_files("uiautomation"),
    binaries=collect_dynamic_libs("uiautomation"),
    # pystray picks its backend at run time, so the analysis cannot see it.
    hiddenimports=["pystray._win32", "prompt_dlp.platform.windows.tray"],
    # The evaluation and tests use the first four. Pillow imports numpy when it
    # is installed, but the icon does not need it.
    excludes=["tkinter", "faker", "hypothesis", "pytest", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="prompt-dlp",
    console=False,
    icon=os.path.join(SPECPATH, "prompt-dlp.ico"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="prompt-dlp", upx=False)
