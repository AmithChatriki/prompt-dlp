"""The menu-bar icon: status, Pause, Paste original once, Open at login, Quit.

pystray runs AppKit's run loop on the main thread, which the pasteboard
provider needs. AppKit objects are only touched on the main thread: menu
actions already run there, and the permission check hands its updates over
with callAfter.
"""

import subprocess
import threading
import time
from pathlib import Path

import pystray
from PyObjCTools.AppHelper import callAfter

from prompt_dlp.agent import Agent
from prompt_dlp.platform.macos import notices, system
from prompt_dlp.platform.macos.adapter import MacPlatform
from prompt_dlp.platform.windows.icon import draw  # Pillow only; shared with Windows

RECHECK_SECONDS = 3.0


def run(agent: Agent, platform: MacPlatform, log_dir: Path) -> None:
    state = {"missing": platform.missing_permissions()}

    def warning(_item) -> str:
        return f"Not allowed yet: {', '.join(state['missing'])}"

    def toggle_pause(icon, _item):
        agent.set_paused(not agent.paused)
        icon.icon = draw(64, agent.paused or bool(state["missing"]))

    def paste_original(_icon, _item):
        agent.paste_original_once()
        platform.notify("Your next paste within 30 seconds goes through unchanged.")

    def toggle_login(_icon, _item):
        system.set_open_at_login(not system.opens_at_login())

    def quit_app(icon, _item):
        platform.stop()
        icon.stop()

    has_missing = lambda _item: bool(state["missing"])  # noqa: E731
    menu = pystray.Menu(
        # Shown first while anything is missing, so a setup gap is the first thing seen.
        pystray.MenuItem(warning, None, enabled=False, visible=has_missing),
        pystray.MenuItem("Open Privacy & Security settings", lambda *_: subprocess.Popen(["open", system.SETTINGS_PANE]), visible=has_missing),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Paste original once", paste_original),
        pystray.MenuItem("Pause", toggle_pause, checked=lambda _item: agent.paused),
        pystray.MenuItem("Open at login", toggle_login, checked=lambda _item: system.opens_at_login(), visible=system.bundled()),
        pystray.MenuItem("Open log folder", lambda *_: subprocess.Popen(["open", str(log_dir)])),
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("prompt-dlp", draw(64, bool(state["missing"])), "Prompt DLP", menu=menu)

    def refresh():
        icon.icon = draw(64, agent.paused or bool(state["missing"]))
        icon.update_menu()

    def watch_permissions():
        # Amber bars until everything is allowed; the menu says what is missing.
        while platform._running.is_set():  # noqa: SLF001
            time.sleep(RECHECK_SECONDS)
            missing = platform.missing_permissions()
            if missing != state["missing"]:
                state["missing"] = missing
                callAfter(refresh)

    def setup(icon):
        icon.visible = True
        notices.setup()
        platform.start()
        if system.bundled():
            if system.first_run():
                system.set_open_at_login(True)
                system.request_paste_access(platform.pasteboard.read_text)
            # On every start, not only the first: after an update macOS may
            # want the permissions granted again for the new build.
            if not platform.tap_ready.wait(3):
                platform.notify("Prompt DLP needs your permission before it can check pastes. Its menu-bar icon lists what is missing.")
                system.request_permissions()
        threading.Thread(target=watch_permissions, name="prompt-dlp-permissions", daemon=True).start()

    icon.run(setup=setup)
