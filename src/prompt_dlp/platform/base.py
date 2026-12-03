"""The contract every OS adapter implements. The agent and the engine never
call OS APIs; an adapter never decides what to redact."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Window:
    process: str  # executable name, e.g. "claude.exe"
    title: str
    handle: int = field(default=0, compare=False)  # the OS window handle, where there is one


class Platform(Protocol):
    def read_text(self) -> str | None:
        """Plain text on the clipboard, or None if there is none."""

    def paste_unchanged(self) -> None:
        """Re-issue the paste that was held back, with the clipboard untouched."""

    def paste_redacted(self, text: str) -> bool:
        """Paste `text` into the foreground window in place of the clipboard,
        then restore the clipboard. True if the window read the text."""

    def write_text(self, text: str) -> None:
        """Replace the clipboard with `text`, kept out of clipboard history."""

    def notify(self, message: str) -> None:
        """Show a short notice to the user."""

    def active_address(self, window: Window) -> str | None:
        """The address of the active tab in a browser window, or None if it
        cannot be read."""

    def missing_permissions(self) -> list[str]:
        """OS permissions the agent needs and does not have."""
