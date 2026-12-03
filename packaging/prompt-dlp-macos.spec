# PyInstaller build of the menu-bar agent as "Prompt DLP.app". Run through
# packaging/build_macos.sh, which also signs it ad hoc and makes the .dmg.
#
# LSUIElement keeps it out of the Dock and the app switcher: it lives in the
# menu bar only, like the Windows agent lives in the tray.

import os
import re

ROOT = os.path.dirname(SPECPATH)
with open(os.path.join(ROOT, "src", "prompt_dlp", "__init__.py"), encoding="utf-8") as f:
    VERSION = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[os.path.join(ROOT, "src")],
    datas=[(os.path.join(ROOT, "src", "prompt_dlp", "targets.toml"), "prompt_dlp")],
    # pystray picks its backend at run time, and the macOS modules are
    # imported inside functions, so the analysis cannot see them.
    hiddenimports=[
        "pystray._darwin",
        "prompt_dlp.platform.macos.adapter",
        "prompt_dlp.platform.macos.tray",
        "PyObjCTools.AppHelper",
        "ApplicationServices",
        "Quartz",
        "ServiceManagement",
        "UserNotifications",
    ],
    # The evaluation and tests use these; the Windows-only UI Automation
    # package is not installed on a Mac build anyway.
    excludes=["tkinter", "faker", "hypothesis", "pytest", "numpy", "uiautomation"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="prompt-dlp",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="prompt-dlp", upx=False)
app = BUNDLE(
    coll,
    name="Prompt DLP.app",
    icon=os.path.join(SPECPATH, "prompt-dlp.png"),
    bundle_identifier="io.github.amithchatriki.promptdlp",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "Prompt DLP",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSUIElement": True,
        "LSMinimumSystemVersion": "13.0",  # SMAppService, for opening at login
        "NSHumanReadableCopyright": "Copyright (c) 2026 Amit Chatriki. MIT License.",
    },
)
