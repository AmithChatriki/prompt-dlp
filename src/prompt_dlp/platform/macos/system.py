"""What the packaged Mac app asks of macOS: permissions on first run, and
opening at login. Neither applies when the agent runs as a script, where the
terminal holds the permissions and there is no app to open."""

import logging
import sys
from pathlib import Path

log = logging.getLogger("prompt_dlp")

STATE_DIR = Path.home() / "Library" / "Application Support" / "PromptDLP"
SETTINGS_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy"


def bundled() -> bool:
    return bool(getattr(sys, "frozen", False))


def first_run() -> bool:
    """True the first time the app starts for this user; records that it has."""
    marker = STATE_DIR / "first-run-done"
    if marker.exists():
        return False
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    marker.touch()
    return True


def request_permissions() -> None:
    """Show macOS's own prompts for what is missing. Each opens the right
    System Settings pane; the event tap starts once both are granted."""
    import ApplicationServices as ax
    import Quartz

    if not ax.AXIsProcessTrusted():
        ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True})
    if not Quartz.CGPreflightListenEventAccess():
        Quartz.CGRequestListenEventAccess()


def request_paste_access(read_once) -> None:
    """Read the pasteboard once on purpose, so macOS asks and then lists the
    app under paste access, where the user can choose Always Allow."""
    try:
        read_once()
    except Exception:
        log.exception("first pasteboard read failed")


# Opening at login, through SMAppService (macOS 13 and later).

def _service():
    from ServiceManagement import SMAppService

    return SMAppService.mainAppService()


def opens_at_login() -> bool:
    if not bundled():
        return False
    from ServiceManagement import SMAppServiceStatusEnabled

    return _service().status() == SMAppServiceStatusEnabled


def set_open_at_login(enabled: bool) -> bool:
    """True if macOS accepted the change. macOS tells the user itself when an
    app adds a login item."""
    if not bundled():
        return False
    service = _service()
    ok, error = (service.registerAndReturnError_(None) if enabled else service.unregisterAndReturnError_(None))
    if not ok:
        log.warning("open at login %s failed: %s", "on" if enabled else "off", error)
    return bool(ok)
