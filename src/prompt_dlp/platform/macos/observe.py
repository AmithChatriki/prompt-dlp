"""What the agent can see on macOS: the app and window in front, a browser
tab's address, and which permissions it has. Reads only; nothing here touches
the clipboard or the keyboard.

The tree walk takes its accessibility calls as arguments, so its logic is
tested on any OS. Everything that imports PyObjC is inside functions."""

import time
from collections import deque
from collections.abc import Callable, Iterable

from prompt_dlp.platform.base import Window

# Chromium builds its accessibility tree only for assistive apps. Setting this
# attribute on the app asks it to, without the side effects of the older
# AXEnhancedUserInterface switch (window animations that stall).
CHROMIUM_SWITCH = "AXManualAccessibility"

WEB_AREA = "AXWebArea"


def find_web_area(
    root: object,
    role_of: Callable[[object], str | None],
    children_of: Callable[[object], Iterable[object]],
    limit: int = 4000,
) -> object | None:
    """The first web area under `root`, breadth first. A browser window's web
    area sits under the toolbar and tab strip, a few levels down; `limit`
    stops a runaway walk through a large page."""
    queue, seen = deque([root]), 0
    while queue and seen < limit:
        element = queue.popleft()
        seen += 1
        if role_of(element) == WEB_AREA:
            return element
        queue.extend(children_of(element))
    return None


# --- PyObjC from here on -----------------------------------------------------


def _ax():
    import ApplicationServices as ax

    return ax


def _get(element, attribute: str):
    err, value = _ax().AXUIElementCopyAttributeValue(element, attribute, None)
    return value if err == 0 else None


def _children(element) -> list:
    return list(_get(element, "AXChildren") or [])


def frontmost() -> tuple[str, str, int] | None:
    """(bundle ID, app name, process ID) of the app in front."""
    from AppKit import NSWorkspace

    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None
    return (app.bundleIdentifier() or "", app.localizedName() or "", app.processIdentifier())


# An app that hangs would otherwise stall each accessibility call for the
# system default of several seconds.
AX_TIMEOUT = 0.25


def _app_element(pid: int):
    element = _ax().AXUIElementCreateApplication(pid)
    _ax().AXUIElementSetMessagingTimeout(element, AX_TIMEOUT)
    return element


def focused_window(pid: int):
    return _get(_app_element(pid), "AXFocusedWindow")


def window_title(element) -> str:
    return str(_get(element, "AXTitle") or "")


def process_key(bundle: str, name: str) -> str:
    """What the target list calls an app: its bundle ID, or its name for the
    few processes that have none (a script run from a terminal)."""
    return (bundle or name).lower()


def window_of(pid: int, process: str) -> tuple[Window, object]:
    element = focused_window(pid)
    title = window_title(element) if element is not None else ""
    return Window(process, title, pid), element


def front_window() -> tuple[Window, object] | None:
    front = frontmost()
    if front is None:
        return None
    bundle, name, pid = front
    return window_of(pid, process_key(bundle, name))


def windows_of(pid: int) -> list[str]:
    return [window_title(w) for w in (_get(_app_element(pid), "AXWindows") or [])]


def ask_chromium_for_tree(pid: int) -> bool:
    """True if the app accepted the switch. Safari and non-Chromium apps refuse it."""
    err = _ax().AXUIElementSetAttributeValue(_app_element(pid), CHROMIUM_SWITCH, True)
    return err == 0


def tab_address(window_element) -> str | None:
    """The active tab's address, from the web area's AXURL."""
    area = find_web_area(window_element, lambda e: _get(e, "AXRole"), _children)
    if area is None:
        return None
    url = _get(area, "AXURL")
    if url is None:
        return None
    return str(url.absoluteString()) if hasattr(url, "absoluteString") else str(url)


def timed(fn, *args) -> tuple[object, float]:
    started = time.perf_counter()
    result = fn(*args)
    return result, (time.perf_counter() - started) * 1000


def control_permission_name() -> str:
    """What System Settings calls the permission to watch and control other
    apps. macOS 27 renamed Accessibility (checked on 27.2.1, 2026-12-04)."""
    import platform

    major = int((platform.mac_ver()[0] or "0").split(".")[0])
    return "Device Control and Data Access" if major >= 27 else "Accessibility"


KEYBOARD_PERMISSIONS = ("Accessibility", "Device Control and Data Access", "Input Monitoring")


def permissions() -> dict[str, str]:
    """Each permission the agent needs and its state, in the words System
    Settings uses."""
    import AppKit
    import Quartz

    states = {
        control_permission_name(): "allowed" if _ax().AXIsProcessTrusted() else "not allowed",
        "Input Monitoring": "allowed" if Quartz.CGPreflightListenEventAccess() else "not allowed",
    }
    pasteboard = AppKit.NSPasteboard.generalPasteboard()
    if not hasattr(pasteboard, "accessBehavior"):
        states["Paste from other apps"] = "not reported (macOS or PyObjC too old)"
    else:
        behaviour = pasteboard.accessBehavior()
        # Read the constants from PyObjC rather than hard-coding their values.
        names = {
            getattr(AppKit, f"NSPasteboardAccessBehavior{name}", None): label
            for name, label in (
                ("Default", "never asked yet"),
                ("Ask", "Ask"),
                ("AlwaysAllow", "Always Allow"),
                ("AlwaysDeny", "Always Deny"),
            )
        }
        states["Paste from other apps"] = names.get(behaviour, f"unknown value {behaviour!r}")
    return states
