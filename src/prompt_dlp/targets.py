"""Which windows count as AI chat apps. The list itself is targets.toml."""

import re
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from prompt_dlp.platform.base import Window


@dataclass(frozen=True)
class Target:
    name: str
    processes: frozenset[str]
    title: re.Pattern[str] | None
    address: re.Pattern[str] | None = None

    def matches(self, window: Window, address: str | None = None, by_address: bool = False) -> bool:
        if window.process.lower() not in self.processes:
            return False
        if by_address:
            return bool(self.address and address and self.address.search(address))
        return self.title is None or bool(self.title.search(window.title))


class TargetList:
    def __init__(self, targets: list[Target], address_browsers: frozenset[str] = frozenset()):
        self.targets = targets
        self.address_browsers = address_browsers

    @classmethod
    def load(cls, path: Path | None = None) -> "TargetList":
        raw = path.read_text(encoding="utf-8") if path else resources.files("prompt_dlp").joinpath("targets.toml").read_text(encoding="utf-8")
        return cls.parse(tomllib.loads(raw))

    @classmethod
    def parse(cls, config: dict) -> "TargetList":
        browsers = [b.lower() for b in config.get("browsers", [])]
        targets = []
        for entry in config["target"]:
            processes: list[str] = []
            for p in entry["process"]:
                processes += browsers if p == "@browsers" else [p.lower()]
            title = re.compile(entry["title"], re.IGNORECASE) if entry.get("title") else None
            address = re.compile(entry["address"], re.IGNORECASE) if entry.get("address") else None
            targets.append(Target(entry["name"], frozenset(processes), title, address))
        return cls(targets, frozenset(b.lower() for b in config.get("address_browsers", [])))

    def with_extra(self, target: Target) -> "TargetList":
        return TargetList([*self.targets, target], self.address_browsers)

    def needs_address(self, window: Window) -> bool:
        return window.process.lower() in self.address_browsers

    def match(self, window: Window, address: str | None = None) -> str | None:
        """The target this window is. For an address browser, `address` is the
        active tab's address; without it the window title is used."""
        by_address = self.needs_address(window) and address is not None
        for target in self.targets:
            if target.matches(window, address, by_address):
                return target.name
        return None

    def covers(self, process: str) -> bool:
        """True if any target is in this app, whatever its window title. The
        macOS event tap decides on this alone, because reading a title there
        is an accessibility call that a hung app can stall."""
        process = process.lower()
        return any(process in target.processes for target in self.targets)

    def candidate(self, window: Window) -> str | None:
        """For the keyboard hook, which cannot look up an address: a window
        that may be a target. Every window of an address browser may be."""
        if self.needs_address(window):
            return f"{window.process} (checked by address)"
        return self.match(window)
