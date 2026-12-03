"""Command line.

    prompt-dlp                 run the agent in the tray (Windows) or menu bar (macOS)
    prompt-dlp where           show what the agent sees for the window in front (Windows, macOS)
    prompt-dlp selftest        check a built copy works (Windows, macOS); exit code 0 if it does
    prompt-dlp --version
"""

import argparse
import ctypes
import logging
import os
import sys
import time
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from prompt_dlp import __version__

_MUTEX_NAME = "Local\\PromptDLP.Agent"
_ERROR_ALREADY_EXISTS = 183
_MB_ICONINFORMATION, _MB_ICONERROR = 0x40, 0x10


def _log_dir() -> Path:
    if sys.platform == "darwin":
        path = Path.home() / "Library" / "Logs" / "PromptDLP"
        path.mkdir(parents=True, exist_ok=True)
        return path
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "PromptDLP"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _require_windows() -> None:
    if sys.platform != "win32":
        raise SystemExit("The paste agent runs on Windows for now. The engine and evaluation run anywhere.")


def _message(text: str, icon: int) -> None:
    # The installed app has no console, so anything the user must see is a dialog.
    from prompt_dlp.platform.windows import api

    api.MessageBoxW(None, text, "Prompt DLP", icon)


def _start_log(log_dir: Path) -> logging.Logger:
    handler = RotatingFileHandler(log_dir / "agent.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("prompt_dlp")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.info("starting version=%s", __version__)
    return logger


def _run_macos() -> None:
    import fcntl

    from prompt_dlp.agent import Agent
    from prompt_dlp.platform.macos import tray
    from prompt_dlp.platform.macos.adapter import MacPlatform
    from prompt_dlp.targets import TargetList

    log_dir = _log_dir()
    # One copy at a time: two would install two taps and swap the pasteboard
    # twice. The lock goes when the process exits, however it exits.
    lock = open(log_dir / "agent.lock", "w")  # noqa: SIM115  (held for the process lifetime)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        message = "Prompt DLP is already running. Its icon is in the menu bar; quit that copy from its menu first."
        if getattr(sys, "frozen", False):
            # The app has no window or console, so without this it would
            # seem to do nothing when opened.
            import subprocess

            quoted = message.replace('"', '\\"')
            subprocess.run(["osascript", "-e", f'display alert "Prompt DLP" message "{quoted}"'], check=False)
        raise SystemExit(message)
    logger = _start_log(log_dir)
    platform = MacPlatform()
    missing = platform.missing_permissions()
    if missing:
        logger.warning("missing permissions: %s", missing)
        print(f"Not allowed yet: {', '.join(missing)}. See System Settings > Privacy & Security.")
    agent = Agent(platform, TargetList.load())
    platform.attach(agent)
    print(f"Running. The icon is in the menu bar; quit from its menu. The log is {log_dir / 'agent.log'}.")
    try:
        tray.run(agent, platform, log_dir)
    except Exception:
        logger.exception("the agent stopped")
        raise


def run() -> None:
    if sys.platform == "darwin":
        _run_macos()
        return
    _require_windows()
    from prompt_dlp.agent import Agent
    from prompt_dlp.platform.windows import api, tray
    from prompt_dlp.platform.windows.adapter import WindowsPlatform
    from prompt_dlp.targets import TargetList

    # Two copies would install two hooks and swap the clipboard twice. Windows
    # releases the mutex when this process exits, however it exits.
    api.CreateMutexW(None, False, _MUTEX_NAME)
    if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
        _message("Prompt DLP is already running. Its icon is in the system tray, near the clock.", _MB_ICONINFORMATION)
        return

    log_dir = _log_dir()
    logger = _start_log(log_dir)

    try:
        platform = WindowsPlatform()
        agent = Agent(platform, TargetList.load())
        platform.attach(agent)
        tray.run(agent, platform, log_dir)
    except Exception:
        logger.exception("the agent stopped")
        _message(f"Prompt DLP stopped because of an error. Details are in\n{log_dir / 'agent.log'}", _MB_ICONERROR)
        raise


def where(delay: float) -> None:
    if sys.platform == "darwin":
        _where_macos(delay)
        return
    _require_windows()
    from prompt_dlp.platform.windows.adapter import WindowsPlatform
    from prompt_dlp.targets import TargetList

    print(f"Switch to the window to check. Reading it in {delay:g} seconds...")
    time.sleep(delay)
    platform, targets = WindowsPlatform(), TargetList.load()
    window = platform.foreground()
    if not window:
        raise SystemExit("No window is in front.")
    print(f"process: {window.process}")
    print(f"title:   {window.title}")
    if targets.needs_address(window):
        started = time.perf_counter()
        address = platform.active_address(window)
        first_ms = (time.perf_counter() - started) * 1000
        rereads = []
        for _ in range(5):
            started = time.perf_counter()
            platform.active_address(window)
            rereads.append((time.perf_counter() - started) * 1000)
        print(f"address: {address if address is not None else 'could not be read'}")
        print(f"lookup:  first {first_ms:.0f} ms, then {max(rereads):.1f} ms at most over 5 re-reads")
        target = targets.match(window, address) if address is not None else targets.match(window)
    else:
        target = targets.match(window)
    print(f"target:  {target or 'no, pastes here are left alone'}")
    # A browser can have several windows, and an installed web app is a window
    # of its own; listing them shows which title belongs to which.
    others = [w for w in platform.windows_of(window.process) if w != window]
    if others:
        print(f"other {window.process} windows:")
        for other in others:
            print(f"  {other.title}  ->  {targets.match(other) or 'not a target'}")


def _where_macos(delay: float) -> None:
    from prompt_dlp.platform.macos import observe
    from prompt_dlp.targets import TargetList

    # Run from a terminal, macOS grants these to the terminal app, not to Python.
    print("Permissions (for the app running this command):")
    states = observe.permissions()
    for name, state in states.items():
        print(f"  {name:22} {state}")
    control = observe.control_permission_name()
    if states[control] != "allowed":
        raise SystemExit(
            f"\nWindow titles need {control}. Allow your terminal app in System Settings >"
            f" Privacy & Security > {control}, quit and reopen the terminal, then run this again."
        )

    print(f"\nSwitch to the window to check. Reading it in {delay:g} seconds...")
    time.sleep(delay)
    targets = TargetList.load()
    front = observe.front_window()
    if front is None:
        raise SystemExit("No app is in front.")
    window, element = front
    print(f"bundle:  {window.process}")
    print(f"title:   {window.title or '(none)'}")
    print(f"target by title:   {targets.match(window) or 'no'}")
    if element is None:
        print("address: no focused window to read")
        return

    address, first_ms = observe.timed(observe.tab_address, element)
    note = ""
    if address is None and observe.ask_chromium_for_tree(window.handle):
        # Chromium builds the tree after being asked; give it a moment.
        time.sleep(0.5)
        address, first_ms = observe.timed(observe.tab_address, element)
        note = " (after asking Chromium for its accessibility tree)"
    if address is None:
        print("address: could not be read")
    else:
        rereads = [observe.timed(observe.tab_address, element)[1] for _ in range(5)]
        print(f"address: {address}{note}")
        print(f"lookup:  first {first_ms:.0f} ms, then {max(rereads):.0f} ms at most over 5 re-reads")
        by_address = targets.match(window, address) if targets.needs_address(window) else None
        print(f"target by address: {by_address or 'no (or this app is not on the address list)'}")
    others = [t for t in observe.windows_of(window.handle) if t != window.title]
    if others:
        print("other windows of this app:")
        for title in others:
            print(f"  {title}")


def selftest() -> int:
    """Check that a built copy has everything it needs: run by the release
    pipeline on the packaged app, which has no console, so results go to a file."""
    if sys.platform not in ("win32", "darwin"):
        raise SystemExit("selftest checks a packaged Windows or macOS app.")
    out = _log_dir() / "selftest.log"
    lines, failed = [f"version {__version__}"], False

    def check(name, fn):
        nonlocal failed
        try:
            lines.append(f"ok    {name}: {fn()}")
        except Exception:
            failed = True
            lines.append(f"FAIL  {name}\n{traceback.format_exc()}")

    def engine():
        from prompt_dlp.engine import PlaceholderMap, scan

        # A made-up key, written in two parts so secret scanners do not take
        # this file for a leak. Joined, it has the shape of a real one.
        text = "PAN AKMPR4821K key " + "AKIA" + "Q3EGXPLM7RTZ5W4B"
        redacted = PlaceholderMap().redact(text, scan(text))
        assert redacted == "PAN <PAN_1> key <AWS_KEY_1>", redacted
        return redacted

    def targets():
        from prompt_dlp.targets import TargetList

        return f"{len(TargetList.load().targets)} targets"

    def tray_icon():
        import pystray  # noqa: F401  (the Windows backend must be bundled)

        from prompt_dlp.platform.windows.icon import draw

        return f"icon {draw().size}"

    def ui_automation():
        import uiautomation

        with uiautomation.UIAutomationInitializerInThread():
            return f"desktop is {uiautomation.GetRootControl().ClassName!r}"

    def hook_and_clipboard():
        from prompt_dlp.platform.windows.adapter import WindowsPlatform

        platform = WindowsPlatform()
        platform.start()
        installs = platform.hook_installs
        platform.stop()
        assert installs >= 1, "keyboard hook was not installed"
        return f"hook installed, clipboard listener on window {platform._hwnd}"  # noqa: SLF001

    def mac_tray():
        import pystray  # noqa: F401  (the macOS backend must be bundled)

        from prompt_dlp.platform.macos import tray  # noqa: F401
        from prompt_dlp.platform.windows.icon import draw

        return f"icon {draw().size}"

    def mac_frameworks():
        # Imports only: the build machine has no permissions to grant, and
        # reading the pasteboard there could raise a paste-access prompt.
        import ApplicationServices  # noqa: F401
        import Quartz  # noqa: F401
        import ServiceManagement  # noqa: F401
        import UserNotifications  # noqa: F401

        from prompt_dlp.platform.macos.adapter import MacPlatform

        platform = MacPlatform()
        return f"adapter built, pasteboard change count {platform.pasteboard.change_count()}"

    if sys.platform == "darwin":
        checks = (("engine", engine), ("targets", targets), ("menu-bar icon", mac_tray), ("frameworks", mac_frameworks))
    else:
        checks = (("engine", engine), ("targets", targets), ("tray icon", tray_icon),
                  ("UI Automation", ui_automation), ("hook and clipboard", hook_and_clipboard))
    for name, fn in checks:
        check(name, fn)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="prompt-dlp")
    parser.add_argument("--version", action="version", version=f"prompt-dlp {__version__}")
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("where", help="show what the agent sees for the window in front")
    check.add_argument("--delay", type=float, default=3.0)
    sub.add_parser("selftest", help="check that this copy has everything it needs")
    args = parser.parse_args()
    if args.command == "where":
        where(args.delay)
    elif args.command == "selftest":
        sys.exit(selftest())
    else:
        run()


if __name__ == "__main__":
    main()
