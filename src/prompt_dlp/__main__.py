"""Command line.

    prompt-dlp                 run the tray agent (Windows); what the installed app does
    prompt-dlp where           show what the agent sees for the window in front
    prompt-dlp selftest        check a built copy works; exit code 0 if it does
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


def run() -> None:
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
    handler = RotatingFileHandler(log_dir / "agent.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("prompt_dlp")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.info("starting version=%s", __version__)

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


def selftest() -> int:
    """Check that a built copy has everything it needs: run by the release
    pipeline on the packaged .exe, which has no console, so results go to a file."""
    _require_windows()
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

    for name, fn in (("engine", engine), ("targets", targets), ("tray icon", tray_icon),
                     ("UI Automation", ui_automation), ("hook and clipboard", hook_and_clipboard)):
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
