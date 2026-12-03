"""What happens on a paste or a copy. No OS code: an adapter calls in, and the
agent answers through the Platform contract."""

import hashlib
import logging
import re
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from prompt_dlp.engine import PlaceholderMap, scan
from prompt_dlp.platform.base import Platform, Window
from prompt_dlp.targets import TargetList

log = logging.getLogger("prompt_dlp")

NAMES = {
    "AADHAAR": "Aadhaar", "PAN": "PAN", "GSTIN": "GSTIN", "IFSC": "IFSC", "UPI_ID": "UPI ID",
    "PHONE_IN": "phone", "CARD": "card number", "AWS_KEY": "AWS key", "AWS_SECRET": "AWS secret",
    "ANTHROPIC_KEY": "Anthropic key", "OPENAI_KEY": "OpenAI key", "GITHUB_TOKEN": "GitHub token",
    "SLACK_TOKEN": "Slack token", "PRIVATE_KEY": "private key", "JWT": "session token",
    "CONN_STRING": "connection string", "GENERIC_SECRET": "password", "EMAIL": "email",
    "PERSON": "name", "ADDRESS_IN": "address",
}
PASTE_ORIGINAL_SECONDS = 30
# Undo, then paste again: the way to get the original without the tray menu.
UNDO_WITHIN_SECONDS = 60  # Ctrl+Z this soon after the redacted paste
REPASTE_WITHIN_SECONDS = 10  # then Ctrl+V this soon after the undo
_PLACEHOLDER = re.compile(r"<[A-Z_]+_\d+>")


@dataclass(frozen=True)
class PasteResult:
    action: str  # "redacted", "unchanged", "original", "empty"
    target: str
    counts: Counter
    scan_ms: float = 0.0


def summary(counts: Counter) -> str:
    total = sum(counts.values())
    kinds = ", ".join(NAMES.get(e, e) for e, _ in counts.most_common())
    return f"Redacted {total}: {kinds}"


class Agent:
    def __init__(
        self,
        platform: Platform,
        targets: TargetList,
        placeholders: PlaceholderMap | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.platform = platform
        self.targets = targets
        # The keys named in notices: Ctrl on Windows, Cmd on macOS.
        self.undo_key, self.paste_key = getattr(platform, "shortcuts", ("Ctrl+Z", "Ctrl+V"))
        self.placeholders = placeholders or PlaceholderMap()
        self._clock = clock
        self._lock = threading.Lock()
        self._paused = False
        self._original_until = 0.0
        # The last redacted paste, as (window key, hash of the original text,
        # time). Only a hash: the original text is not kept.
        self._last_redacted: tuple[object, bytes, float] | None = None
        self._undo_armed: tuple[object, bytes, float] | None = None

    # Called from the hook thread, so it must stay cheap: no clipboard, no
    # scan, no address lookup. It answers "might this be a target?".
    def target_for(self, window: Window) -> str | None:
        if self._paused:
            return None
        return self.targets.candidate(window)

    def resolve(self, window: Window) -> str | None:
        """Which target the window is, looking up the tab's address where the
        title cannot be trusted. Falls back to the title if the lookup fails."""
        if not self.targets.needs_address(window):
            return self.targets.match(window)
        started = time.perf_counter()
        address = self.platform.active_address(window)
        lookup_ms = (time.perf_counter() - started) * 1000
        if address is None:
            log.warning("could not read the active tab's address in %s; matching on the title", window.process)
            return self.targets.match(window)
        target = self.targets.match(window, address)
        # The address itself is not logged: it can identify what the user was doing.
        log.info("address lookup process=%s ms=%.1f target=%s", window.process, lookup_ms, target)
        return target

    def on_paste(self, window: Window) -> PasteResult:
        resolved = self.resolve(window)
        if resolved is None:
            self.platform.paste_unchanged()
            return PasteResult("not a target", window.process, Counter())
        target = resolved
        with self._lock:
            if self._clock() < self._original_until:
                self._original_until = 0.0
                self.platform.paste_unchanged()
                log.info("paste target=%s action=original", target)
                return PasteResult("original", target, Counter())

        text = self.platform.read_text()
        if not text:
            self.platform.paste_unchanged()
            return PasteResult("empty", target, Counter())

        if self._consume_undo(window, text):
            self.platform.paste_unchanged()
            log.info("paste target=%s action=original-after-undo", target)
            return PasteResult("original", target, Counter())

        started = time.perf_counter()
        findings = scan(text)
        scan_ms = (time.perf_counter() - started) * 1000
        if not findings:
            self.platform.paste_unchanged()
            log.info("paste target=%s action=unchanged chars=%d scan_ms=%.1f", target, len(text), scan_ms)
            return PasteResult("unchanged", target, Counter(), scan_ms)

        with self._lock:
            redacted = self.placeholders.redact(text, findings)
        delivered = self.platform.paste_redacted(redacted)
        counts = Counter(f.entity for f in findings)
        if delivered:
            with self._lock:
                self._last_redacted = (_window_key(window), _digest(text), self._clock())
            self.platform.notify(f"{summary(counts)}. To paste the original instead, press {self.undo_key}, then {self.paste_key}.")
        else:
            # The app never read the clipboard, so nothing was pasted. Say so
            # rather than report a redaction the user cannot see.
            self.platform.notify(f"The paste did not go through to {target}. Press {self.paste_key} again.")
        # Types and counts only: the log must never become a copy of the paste.
        log.info(
            "paste target=%s action=redacted delivered=%s chars=%d scan_ms=%.1f entities=%s",
            target, delivered, len(text), scan_ms, dict(counts),
        )
        return PasteResult("redacted", target, counts, scan_ms)

    def on_undo(self, window: Window) -> None:
        """Ctrl+Z in a target. If it follows a redacted paste into the same
        window, the next paste of that same text goes through as the original."""
        with self._lock:
            last = self._last_redacted
            if last and last[0] == _window_key(window) and self._clock() - last[2] <= UNDO_WITHIN_SECONDS:
                self._undo_armed = (last[0], last[1], self._clock())

    def _consume_undo(self, window: Window, text: str) -> bool:
        with self._lock:
            armed, self._undo_armed = self._undo_armed, None
            if not armed:
                return False
            key, digest, at = armed
            # Same window, same text, soon after the undo. Anything else, such
            # as new text copied after the undo, is redacted as usual.
            return key == _window_key(window) and digest == _digest(text) and self._clock() - at <= REPASTE_WITHIN_SECONDS

    def on_copy(self, window: Window, text: str | None) -> int:
        """Put real values back into text copied out of a target. Returns how
        many placeholders were replaced."""
        if not text or not _PLACEHOLDER.search(text):
            return 0
        target = self.resolve(window)
        if not target:
            return 0
        with self._lock:
            restored = self.placeholders.restore(text)
        replaced = len(_PLACEHOLDER.findall(text)) - len(_PLACEHOLDER.findall(restored))
        if replaced:
            self.platform.write_text(restored)
            kept = len(_PLACEHOLDER.findall(restored))
            note = f" {kept} secret placeholder{'s' if kept != 1 else ''} kept." if kept else ""
            self.platform.notify(f"Put back {replaced} value{'s' if replaced != 1 else ''} in the copied text.{note}")
            log.info("copy target=%s restored=%d kept=%d", target, replaced, kept)
        return replaced

    def paste_original_once(self) -> None:
        with self._lock:
            self._original_until = self._clock() + PASTE_ORIGINAL_SECONDS

    @property
    def paused(self) -> bool:
        return self._paused

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        log.info("paused=%s", paused)


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def _window_key(window: Window) -> object:
    # The window handle where the OS gives one; otherwise the app.
    return window.handle or window.process.lower()
