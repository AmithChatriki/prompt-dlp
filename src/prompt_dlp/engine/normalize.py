"""Fold look-alike characters so patterns see the value a human would read.

Detection runs on the folded text, but redaction must cut the original, so
every folded character keeps the index of the original character it came from.
"""

import re
import unicodedata
from dataclasses import dataclass

# Characters that render as nothing and are a cheap way to break a regex.
_INVISIBLE = frozenset("​‌‍⁠﻿­")

# A line break plus the indentation around it: what a terminal or table cell
# wrap inserts into a long value.
BREAK = re.compile(r"[ \t]*\r?\n[ \t]*")


@dataclass(frozen=True)
class Folded:
    text: str
    origin: tuple[int, ...]

    def original_span(self, start: int, end: int) -> tuple[int, int]:
        return self.origin[start], self.origin[end - 1] + 1


def fold(text: str, join_breaks: bool = False) -> Folded:
    dropped = set()
    if join_breaks:
        for m in BREAK.finditer(text):
            dropped.update(range(m.start(), m.end()))
    chars: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(text):
        if ch in _INVISIBLE or i in dropped:
            continue
        # Per-character NFKC keeps the index mapping exact. Full-width digits
        # and letters, the case that matters here, fold one-to-one anyway.
        for out in unicodedata.normalize("NFKC", ch):
            chars.append(out)
            origin.append(i)
    return Folded("".join(chars), tuple(origin))
