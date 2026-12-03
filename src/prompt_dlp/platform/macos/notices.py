"""Notices on macOS.

The packaged app posts them through the user notification framework, under
its own name and icon; clicking one does nothing but dismiss it, because the
app has no window to show. That framework needs an app bundle, so when the
agent runs as a script, or if the user turned notifications off, notices go
through osascript instead and macOS shows them as coming from Script Editor.
"""

import logging
import subprocess
import sys
import uuid

log = logging.getLogger("prompt_dlp")

_center = None
_native = None  # None until decided


def _bundled() -> bool:
    return bool(getattr(sys, "frozen", False))


def setup() -> None:
    """Ask once for permission to show notices. macOS shows its own prompt
    the first time; the answer is remembered in System Settings > Notifications."""
    global _center, _native
    if not _bundled():
        _native = False
        return
    try:
        import UserNotifications as un

        _center = un.UNUserNotificationCenter.currentNotificationCenter()

        def answered(granted, error):
            # Logged only. The answer can change later in System Settings, so
            # each notice tries the framework and falls back if it is refused.
            log.info("notifications allowed=%s error=%s", bool(granted), error)

        _center.requestAuthorizationWithOptions_completionHandler_(un.UNAuthorizationOptionAlert, answered)
        _native = True
    except Exception:
        log.exception("user notifications unavailable; using osascript")
        _native = False


def show(message: str) -> None:
    if _native:
        try:
            import UserNotifications as un

            content = un.UNMutableNotificationContent.alloc().init()
            content.setTitle_("Prompt DLP")
            content.setBody_(message)
            request = un.UNNotificationRequest.requestWithIdentifier_content_trigger_(str(uuid.uuid4()), content, None)

            def added(error):
                # Refused, for example while notifications are off for the
                # app: the notice still has to reach the user.
                if error is not None:
                    log.info("notification refused (%s); using osascript", error)
                    _osascript(message)

            _center.addNotificationRequest_withCompletionHandler_(request, added)
            return
        except Exception:
            log.exception("notification failed; using osascript")
    _osascript(message)


def _osascript(message: str) -> None:
    quoted = message.replace("\\", "\\\\").replace('"', '\\"')
    subprocess.Popen(
        ["osascript", "-e", f'display notification "{quoted}" with title "Prompt DLP"'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
