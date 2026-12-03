"""Win32 clipboard access for the agent. Windows only."""

import ctypes
import struct
import time
from contextlib import contextmanager

from prompt_dlp.platform.windows import api
from prompt_dlp.platform.windows.structs import CF_UNICODETEXT, GMEM_MOVEABLE, HANDLE_FORMATS


class ClipboardBusy(RuntimeError):
    """Another process kept the clipboard open."""


Snapshot = list[tuple[int, bytes]]

# Any data in the first format keeps the whole clipboard out of history and
# cloud sync. The other two say the same thing explicitly (DWORD 0).
_EXCLUSIONS = (
    ("ExcludeClipboardContentFromMonitorProcessing", b"\0"),
    ("CanIncludeInClipboardHistory", struct.pack("<I", 0)),
    ("CanUploadToCloudClipboard", struct.pack("<I", 0)),
)


def _encode(text: str) -> bytes:
    return text.encode("utf-16-le") + b"\0\0"


class Clipboard:
    def __init__(self, owner_hwnd=None, attempts: int = 25, wait: float = 0.01):
        # Writes made through this object are owned by `owner_hwnd`, which is
        # the window that receives WM_RENDERFORMAT for delayed rendering.
        self.owner = owner_hwnd
        self._attempts = attempts
        self._wait = wait
        self._exclusion_formats = [(api.RegisterClipboardFormatW(name), data) for name, data in _EXCLUSIONS]

    @contextmanager
    def _open(self):
        for _ in range(self._attempts):
            if api.OpenClipboard(self.owner):
                break
            time.sleep(self._wait)
        else:
            raise ClipboardBusy("the clipboard is held open by another program")
        try:
            yield
        finally:
            api.CloseClipboard()

    @staticmethod
    def sequence() -> int:
        return api.GetClipboardSequenceNumber()

    def read_text(self) -> str | None:
        with self._open():
            handle = api.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return None
            pointer = api.GlobalLock(handle)
            if not pointer:
                return None
            try:
                return ctypes.wstring_at(pointer)
            finally:
                api.GlobalUnlock(handle)

    def snapshot(self) -> Snapshot:
        """Every format held in global memory, as bytes."""
        saved: Snapshot = []
        with self._open():
            fmt = api.EnumClipboardFormats(0)
            while fmt:
                if fmt not in HANDLE_FORMATS:
                    data = self._read_bytes(fmt)
                    if data is not None:
                        saved.append((fmt, data))
                fmt = api.EnumClipboardFormats(fmt)
        return saved

    def restore(self, saved: Snapshot) -> None:
        with self._open():
            api.EmptyClipboard()
            for fmt, data in saved:
                self._set(fmt, data)
            self._exclude()

    def write_text(self, text: str) -> None:
        with self._open():
            api.EmptyClipboard()
            self._set(CF_UNICODETEXT, _encode(text))
            self._exclude()

    def offer_text_on_request(self) -> None:
        """Clear the clipboard and promise plain text without supplying it.
        Windows asks the owner window for it (WM_RENDERFORMAT) when an app
        pastes, which is how the agent learns the paste has been read."""
        with self._open():
            api.EmptyClipboard()
            api.SetClipboardData(CF_UNICODETEXT, None)
            self._exclude()

    def render_text(self, text: str) -> None:
        """Answer WM_RENDERFORMAT. The requesting app already holds the
        clipboard open, so this must not open it."""
        self._set(CF_UNICODETEXT, _encode(text))

    def render_on_exit(self, text: str) -> None:
        """Answer WM_RENDERALLFORMATS: the owner is going away with a promise
        outstanding."""
        with self._open():
            if api.GetClipboardOwner() == self.owner:
                self.render_text(text)

    @staticmethod
    def _read_bytes(fmt: int) -> bytes | None:
        handle = api.GetClipboardData(fmt)
        if not handle:
            return None
        size = api.GlobalSize(handle)
        pointer = api.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.string_at(pointer, size)
        finally:
            api.GlobalUnlock(handle)

    @staticmethod
    def _set(fmt: int, data: bytes) -> None:
        handle = api.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
        if not handle:
            raise MemoryError("GlobalAlloc failed")
        pointer = api.GlobalLock(handle)
        ctypes.memmove(pointer, data, len(data))
        api.GlobalUnlock(handle)
        # On success the system owns the memory; on failure it is still ours.
        if not api.SetClipboardData(fmt, handle):
            api.GlobalFree(handle)
            raise OSError(ctypes.get_last_error(), f"SetClipboardData failed for format {fmt}")

    def _exclude(self) -> None:
        for fmt, data in self._exclusion_formats:
            self._set(fmt, data)
