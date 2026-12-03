"""The general pasteboard, for the agent. macOS only.

The swap works like delayed rendering on Windows: the agent writes an item
that promises plain text without holding it, and macOS asks the agent's
provider for the text when an app reads the paste. That request is the signal
that the paste has been read.
"""

import logging
import threading

import objc
from AppKit import NSPasteboard, NSPasteboardItem, NSPasteboardTypeString
from Foundation import NSData, NSObject

log = logging.getLogger("prompt_dlp")

# The nspasteboard.org convention: clipboard managers that follow it skip
# content carrying these types. The value does not matter.
MARKERS = ("org.nspasteboard.ConcealedType", "org.nspasteboard.TransientType")
_MARKER_DATA = NSData.dataWithBytes_length_(b"", 0)

Snapshot = list[dict[str, bytes]]  # one dict per pasteboard item: type -> data

try:  # macOS 12 and later; keeps our writes off Universal Clipboard
    from AppKit import NSPasteboardContentsCurrentHostOnly as _HOST_ONLY
except ImportError:
    _HOST_ONLY = None

_DATA_PROVIDER = objc.protocolNamed("NSPasteboardItemDataProvider")


class _Provider(NSObject, protocols=[_DATA_PROVIDER]):
    """Hands over the promised text when an app reads the paste."""

    def initWithOwner_(self, owner):
        self = objc.super(_Provider, self).init()
        if self is None:
            return None
        self.owner = owner
        return self

    def pasteboard_item_provideDataForType_(self, pasteboard, item, data_type):
        self.owner._provide(item, data_type)

    def pasteboardFinishedWithDataProvider_(self, pasteboard):
        pass


class Pasteboard:
    def __init__(self):
        self.board = NSPasteboard.generalPasteboard()
        self._provider = _Provider.alloc().initWithOwner_(self)
        self._pending: str | None = None
        self._lock = threading.Lock()
        # Called with no arguments each time the provider hands over text.
        self.on_provided = lambda: None

    # Reading

    def change_count(self) -> int:
        return self.board.changeCount()

    def read_text(self) -> str | None:
        value = self.board.stringForType_(NSPasteboardTypeString)
        return str(value) if value is not None else None

    def access_denied(self) -> bool:
        """True if the user set paste access for this app to Always Deny."""
        import AppKit

        deny = getattr(AppKit, "NSPasteboardAccessBehaviorAlwaysDeny", None)
        if deny is None or not hasattr(self.board, "accessBehavior"):
            return False
        return self.board.accessBehavior() == deny

    def snapshot(self) -> Snapshot:
        """Every item and type, as bytes. Reading a type that another app
        promised makes that app render it, as a paste would."""
        saved: Snapshot = []
        for item in self.board.pasteboardItems() or []:
            types: dict[str, bytes] = {}
            for data_type in item.types() or []:
                data = item.dataForType_(data_type)
                if data is not None:
                    types[str(data_type)] = bytes(data)
            if types:
                saved.append(types)
        return saved

    # Writing. Every write returns the change count it produced, so the
    # adapter can tell its own writes from the user's copies.

    def _clear(self) -> int:
        if _HOST_ONLY is not None and hasattr(self.board, "prepareForNewContentsWithOptions_"):
            return self.board.prepareForNewContentsWithOptions_(_HOST_ONLY)
        return self.board.clearContents()

    @staticmethod
    def _mark(item) -> None:
        for marker in MARKERS:
            item.setData_forType_(_MARKER_DATA, marker)

    def write_text(self, text: str) -> int:
        self._clear()
        item = NSPasteboardItem.alloc().init()
        item.setString_forType_(text, NSPasteboardTypeString)
        self._mark(item)
        self.board.writeObjects_([item])
        return self.change_count()

    def restore(self, saved: Snapshot) -> int:
        self._clear()
        items = []
        for types in saved:
            item = NSPasteboardItem.alloc().init()
            for data_type, data in types.items():
                if data_type not in MARKERS:
                    item.setData_forType_(NSData.dataWithBytes_length_(data, len(data)), data_type)
            items.append(item)
        if items:
            self._mark(items[0])
            self.board.writeObjects_(items)
        return self.change_count()

    def offer_text_on_request(self, text: str) -> int:
        """Replace the pasteboard with a promise of `text` as plain text only."""
        with self._lock:
            self._pending = text
        self._clear()
        item = NSPasteboardItem.alloc().init()
        item.setDataProvider_forTypes_(self._provider, [NSPasteboardTypeString])
        self._mark(item)
        self.board.writeObjects_([item])
        return self.change_count()

    def withdraw(self) -> None:
        with self._lock:
            self._pending = None

    def _provide(self, item, data_type) -> None:
        with self._lock:
            text = self._pending
        # A request after the swap has ended gets an empty string, never the
        # original: by then the original is back on the pasteboard anyway.
        item.setString_forType_(text if text is not None else "", data_type)
        try:
            self.on_provided()
        except Exception:
            log.exception("provider callback failed")
