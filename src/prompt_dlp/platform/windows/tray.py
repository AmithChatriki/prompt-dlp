"""The tray icon: status, Pause, Paste original once, Quit, and the notices."""

import os
from pathlib import Path

import pystray

from prompt_dlp.agent import Agent
from prompt_dlp.platform.windows.adapter import WindowsPlatform
from prompt_dlp.platform.windows.icon import draw as _draw_icon


def _icon(paused: bool):
    return _draw_icon(64, paused)


def run(agent: Agent, platform: WindowsPlatform, log_dir: Path) -> None:
    def toggle_pause(icon, _item):
        agent.set_paused(not agent.paused)
        icon.icon = _icon(agent.paused)
        icon.title = "Prompt DLP (paused)" if agent.paused else "Prompt DLP"

    def paste_original(icon, _item):
        agent.paste_original_once()
        icon.notify("Your next paste within 30 seconds goes through unchanged.", "Prompt DLP")

    def quit_app(icon, _item):
        platform.stop()
        icon.stop()

    icon = pystray.Icon(
        "prompt-dlp",
        _icon(False),
        "Prompt DLP",
        menu=pystray.Menu(
            pystray.MenuItem("Paste original once", paste_original),
            pystray.MenuItem("Pause", toggle_pause, checked=lambda _item: agent.paused),
            pystray.MenuItem("Open log folder", lambda *_: os.startfile(log_dir)),
            pystray.MenuItem("Quit", quit_app),
        ),
    )
    platform.on_notice = lambda message: icon.notify(message, "Prompt DLP")

    def setup(icon):
        icon.visible = True
        platform.start()

    icon.run(setup=setup)
