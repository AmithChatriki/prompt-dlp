"""Swap values for typed placeholders, and back.

The map is the most sensitive thing the app holds, so it lives in memory only
and entries expire.
"""

import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from prompt_dlp.engine.scan import Finding

# Not restored on copy-out unless asked: the model never needs the real key,
# and a reply can be steered into placing a key placeholder inside a URL.
SECRET_ENTITIES = frozenset(
    {
        "AWS_KEY",
        "AWS_SECRET",
        "ANTHROPIC_KEY",
        "OPENAI_KEY",
        "GITHUB_TOKEN",
        "SLACK_TOKEN",
        "PRIVATE_KEY",
        "JWT",
        "CONN_STRING",
        "GENERIC_SECRET",
    }
)

_PLACEHOLDER = re.compile(r"<([A-Z_]+_\d+)>")


@dataclass
class _Entry:
    entity: str
    value: str
    expires_at: float


class PlaceholderMap:
    def __init__(self, ttl_seconds: float = 1800, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl_seconds
        self._clock = clock
        self._by_label: dict[str, _Entry] = {}
        self._by_value: dict[tuple[str, str], str] = {}
        # Counters never go back down, so an expired <PAN_1> can never be
        # restored to a different value that later reused the same label.
        self._counters: dict[str, int] = {}

    def redact(self, text: str, findings: Iterable[Finding]) -> str:
        self._expire()
        parts: list[str] = []
        cursor = 0
        for f in sorted(findings):
            parts.append(text[cursor : f.start])
            parts.append(f"<{self._label_for(f.entity, text[f.start : f.end])}>")
            cursor = f.end
        parts.append(text[cursor:])
        return "".join(parts)

    def restore(self, text: str, include_secrets: bool = False) -> str:
        self._expire()

        def swap(m: re.Match[str]) -> str:
            entry = self._by_label.get(m.group(1))
            if entry is None or (entry.entity in SECRET_ENTITIES and not include_secrets):
                return m.group()
            return entry.value

        return _PLACEHOLDER.sub(swap, text)

    def clear(self) -> None:
        self._by_label.clear()
        self._by_value.clear()

    def __len__(self) -> int:
        self._expire()
        return len(self._by_label)

    def _label_for(self, entity: str, value: str) -> str:
        expires_at = self._clock() + self._ttl
        label = self._by_value.get((entity, value))
        if label is None:
            self._counters[entity] = self._counters.get(entity, 0) + 1
            label = f"{entity}_{self._counters[entity]}"
            self._by_value[(entity, value)] = label
        # Same value, same placeholder, so the model can tell two mentions apart
        # from two different people. Reuse also extends the entry's life.
        self._by_label[label] = _Entry(entity, value, expires_at)
        return label

    def _expire(self) -> None:
        now = self._clock()
        for label in [k for k, e in self._by_label.items() if e.expires_at <= now]:
            entry = self._by_label.pop(label)
            del self._by_value[(entry.entity, entry.value)]
