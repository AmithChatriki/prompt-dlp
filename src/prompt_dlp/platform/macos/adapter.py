"""The macOS adapter: event tap, front window, pasteboard swap.

Four threads besides the main one. The tap thread runs the event tap's run
loop and must never block. The worker does everything slow: reading and
swapping the pasteboard, scanning, posting keys, accessibility lookups. The
poller watches the pasteboard's change count for copy-out. The main thread
runs the app's run loop (the menu-bar icon, or Tk in the paste test), which
is where macOS delivers the provider's requests for the promised text, so it
must keep running.
"""

import logging
import queue
import threading
import time

import Quartz
from AppKit import NSWorkspace

from prompt_dlp.agent import Agent
from prompt_dlp.platform.base import Window
from prompt_dlp.platform.macos import notices, observe
from prompt_dlp.platform.macos.pasteboard import Pasteboard

log = logging.getLogger("prompt_dlp")

RENDER_TIMEOUT = 1.0  # restore anyway if the app never asks for the text
MONITOR_GRACE = 0.05  # let clipboard watchers see the new item before the paste
PASTE_ATTEMPTS = 2  # see ADR-002: an app that never asked pasted nothing
SETTLE = 0.15  # after the app reads, before the original goes back
POLL_SECONDS = 0.25  # copy-out: macOS has no clipboard-change notification
TAP_RETRY_SECONDS = 2.0  # while the permissions the event tap needs are missing

OUR_EVENT_TAG = 0x50444C50  # "PDLP", in kCGEventSourceUserData

_CMD = Quartz.kCGEventFlagMaskCommand
_SHIFT = Quartz.kCGEventFlagMaskShift
_OPTION = Quartz.kCGEventFlagMaskAlternate
_CONTROL = Quartz.kCGEventFlagMaskControl
# Paste, Paste and Match Style (two spellings, depending on the app).
_PASTE_MODIFIERS = {_CMD, _CMD | _SHIFT, _CMD | _OPTION | _SHIFT}
# Physical key codes (kVK_ANSI_V, kVK_ANSI_Z). Reading the character in the
# user's layout calls the keyboard-layout service, which macOS only allows on
# the main thread: from the tap thread it stops the process. Layouts that move
# V and Z (Dvorak, AZERTY's Z) are matched by position for now (ADR-004).
_KEYS = {9: "v", 6: "z"}


class MacPlatform:
    shortcuts = ("Cmd+Z", "Cmd+V")

    def __init__(self):
        self.agent: Agent | None = None
        self.on_notice = notices.show
        self.tap_times_ms: list[float] = []
        self.tap_reenabled = 0
        # One record per redacted paste: what happened between the swap and
        # the read. Timings only, never text.
        self.paste_records: list[dict] = []
        self._record: dict | None = None

        self.pasteboard = Pasteboard()
        self.pasteboard.on_provided = self._on_provided
        self._rendered = threading.Event()
        self._chord_sent = False
        self._chord: tuple[int, int] = (9, _CMD)
        self._own_counts: set[int] = set()
        self._jobs: queue.Queue = queue.Queue()
        self._running = threading.Event()
        self._tap = None
        self._tap_loop = None
        self.tap_ready = threading.Event()  # set once keystrokes are being checked
        self.tap_refused = threading.Event()  # set while macOS refuses the tap
        self._source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
        self._callback = self._on_event  # kept alive for the tap's lifetime

    # Lifecycle

    def attach(self, agent: Agent) -> None:
        self.agent = agent

    def start(self) -> None:
        """Start checking. Without Accessibility and Input Monitoring macOS
        refuses the event tap; the tap thread then retries every few seconds,
        so granting them in System Settings takes effect without a restart."""
        self._running.set()
        threading.Thread(target=self._tap_thread, name="prompt-dlp-tap", daemon=True).start()
        threading.Thread(target=self._work, name="prompt-dlp-worker", daemon=True).start()
        threading.Thread(target=self._poll, name="prompt-dlp-poller", daemon=True).start()

    def stop(self) -> None:
        self._running.clear()
        self._jobs.put(None)
        if self._tap_loop is not None:
            Quartz.CFRunLoopStop(self._tap_loop)

    # Platform contract

    def read_text(self) -> str | None:
        if self.pasteboard.access_denied():
            self.notify(
                "This paste was not checked: paste access for Prompt DLP is set to Always Deny. "
                "Change it in System Settings > Privacy & Security."
            )
            return None
        return self.pasteboard.read_text()

    def paste_unchanged(self) -> None:
        self._post_chord()

    def paste_redacted(self, text: str) -> bool:
        saved = self.pasteboard.snapshot()
        self._rendered.clear()
        self._chord_sent = False
        self._record = record = {"attempts": 0, "read_after_ms": None, "read_before_paste": False}
        expected = self.pasteboard.offer_text_on_request(text)
        self._own_counts.add(expected)
        time.sleep(MONITOR_GRACE)

        delivered = False
        if self._rendered.is_set():
            # Something read the promise before the paste was sent: a clipboard
            # watcher. The text is now on the pasteboard and there is no read
            # signal left, so paste once and wait the full timeout. The paste
            # must not be re-sent: it may already have gone through.
            record["read_before_paste"] = True
            record["attempts"] = 1
            self._chord_sent = True
            self._post_chord()
            time.sleep(RENDER_TIMEOUT)
            delivered = True
        else:
            for attempt in range(1, PASTE_ATTEMPTS + 1):
                record["attempts"] = attempt
                sent_at = time.perf_counter()
                self._chord_sent = True
                self._post_chord()
                if self._rendered.wait(RENDER_TIMEOUT):
                    record["read_after_ms"] = round((time.perf_counter() - sent_at) * 1000, 1)
                    delivered = True
                    break
                log.warning("the app did not read the paste (attempt %d of %d)", attempt, PASTE_ATTEMPTS)
            if delivered:
                time.sleep(SETTLE)

        self.paste_records.append(record)
        if len(self.paste_records) > 1000:
            del self.paste_records[:500]
        self.pasteboard.withdraw()
        if self.pasteboard.change_count() == expected:
            self._own_counts.add(self.pasteboard.restore(saved))
        else:
            log.warning("clipboard changed during the swap; the original was not put back")
        return delivered

    def write_text(self, text: str) -> None:
        self._own_counts.add(self.pasteboard.write_text(text))

    def notify(self, message: str) -> None:
        self.on_notice(message)

    def missing_permissions(self) -> list[str]:
        # "not reported" is macOS before 15.4, which has no paste permission.
        missing = [
            name for name, state in observe.permissions().items()
            if state not in ("allowed", "Always Allow") and not state.startswith("not reported")
        ]
        if self.tap_ready.is_set():
            # The event tap is running, so the keyboard permissions are in
            # place, whatever the separate checks say. On macOS 27 the Input
            # Monitoring check stays false when Device Control and Data Access
            # alone covers the tap (2026-12-04).
            return [name for name in missing if name not in observe.KEYBOARD_PERMISSIONS]
        if self.tap_refused.is_set():
            # The tap is refused. After an update the toggle can still show as
            # on, held by the previous build's signature, and the checks agree
            # with it; the fix is to remove the app from the list and allow it
            # again. Name the permission that actually unblocks the tap.
            control = observe.control_permission_name()
            keyboard = [name for name in missing if name in observe.KEYBOARD_PERMISSIONS]
            others = [name for name in missing if name not in observe.KEYBOARD_PERMISSIONS]
            note = f"{control} (if it is already on, remove Prompt DLP from that list and allow it again)"
            return [note, *others] if control not in keyboard else [control, *others]
        return missing

    def active_address(self, window: Window) -> str | None:
        element = observe.focused_window(window.handle)
        return observe.tab_address(element) if element is not None else None

    def _on_provided(self) -> None:
        # Runs on the main thread, when an app reads the promised text.
        if self._record is not None and not self._chord_sent:
            log.info("the promised text was read before the paste was sent")
        self._rendered.set()

    # Tap thread

    def _tap_thread(self) -> None:
        mask = Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown)
        logged = False
        while self._running.is_set():
            self._tap = Quartz.CGEventTapCreate(
                Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap, Quartz.kCGEventTapOptionDefault,
                mask, self._callback, None,
            )
            if self._tap is not None:
                break
            self.tap_refused.set()
            if not logged:
                log.warning("event tap refused: %s is not allowed yet, or is held by a previous build; retrying",
                            observe.control_permission_name())
                logged = True
            time.sleep(TAP_RETRY_SECONDS)
        if self._tap is None:
            return
        self.tap_refused.clear()
        log.info("event tap installed; pastes are being checked")
        source = Quartz.CFMachPortCreateRunLoopSource(None, self._tap, 0)
        self._tap_loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(self._tap_loop, source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(self._tap, True)
        self.tap_ready.set()
        Quartz.CFRunLoopRun()

    def _on_event(self, _proxy, event_type, event, _refcon):
        if event_type in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
            # macOS turns a slow tap off; turn it straight back on.
            self.tap_reenabled += 1
            Quartz.CGEventTapEnable(self._tap, True)
            log.warning("event tap was disabled (%s); re-enabled", event_type)
            return event
        started = time.perf_counter()
        try:
            if event_type != Quartz.kCGEventKeyDown or self.agent is None or self.agent.paused:
                return event
            if Quartz.CGEventGetIntegerValueField(event, Quartz.kCGEventSourceUserData) == OUR_EVENT_TAG:
                return event
            flags = Quartz.CGEventGetFlags(event) & (_CMD | _SHIFT | _OPTION | _CONTROL)
            if not flags & _CMD or flags & _CONTROL:
                return event
            keycode = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
            char = _KEYS.get(keycode)
            if char is None:
                return event
            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None:
                return event
            process = observe.process_key(app.bundleIdentifier() or "", app.localizedName() or "")
            if not self.agent.targets.covers(process):
                return event
            pid = app.processIdentifier()
            if char == "v" and flags in _PASTE_MODIFIERS:
                # Held back for every window of an app that has a target. The
                # worker reads the title or address and pastes unchanged if
                # this window is not one.
                self._jobs.put(("paste", pid, process, (keycode, flags)))
                return None
            if char == "z" and flags == _CMD:
                self._jobs.put(("undo", pid, process))  # not swallowed: the app undoes as usual
            return event
        except Exception:
            log.exception("event tap error; letting the key through")
            return event
        finally:
            self.tap_times_ms.append((time.perf_counter() - started) * 1000)
            if len(self.tap_times_ms) > 10_000:
                del self.tap_times_ms[:5_000]

    def _post_chord(self) -> None:
        keycode, flags = self._chord
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(self._source, keycode, down)
            Quartz.CGEventSetFlags(event, flags)
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGEventSourceUserData, OUR_EVENT_TAG)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    # Worker thread

    def _work(self) -> None:
        while (job := self._jobs.get()) is not None:
            try:
                if job[0] == "paste":
                    _, pid, process, self._chord = job
                    window, _element = observe.window_of(pid, process)
                    self.agent.on_paste(window)
                elif job[0] == "undo":
                    _, pid, process = job
                    self.agent.on_undo(observe.window_of(pid, process)[0])
                elif job[0] == "copy":
                    _, window = job
                    if self.agent.target_for(window) or self.agent.targets.needs_address(window):
                        self.agent.on_copy(window, self.pasteboard.read_text())
            except Exception:
                log.exception("%s failed", job[0])
                if job[0] == "paste":
                    self._post_chord()  # never eat the user's paste

    # Poller thread

    def _poll(self) -> None:
        last = self.pasteboard.change_count()
        while self._running.is_set():
            time.sleep(POLL_SECONDS)
            try:
                count = self.pasteboard.change_count()
                if count == last:
                    continue
                last = count
                if count in self._own_counts:
                    continue
                if len(self._own_counts) > 256:
                    self._own_counts = {c for c in self._own_counts if c >= count - 16}
                # macOS does not say which app copied; the app in front is
                # taken to be the one (ADR-004, decision 6).
                front = observe.front_window()
                if front is not None and self.agent is not None and self.agent.targets.covers(front[0].process):
                    self._jobs.put(("copy", front[0]))
            except Exception:
                log.exception("pasteboard poll failed")

