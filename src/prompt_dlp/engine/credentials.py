"""Passwords and other secrets with no fixed shape.

The only signal is where they sit: on the same line, shortly after a word like
"password" or "token". The candidate must also look generated, so the words of
an ordinary sentence after "password" are not taken for one.
"""

import re
from collections.abc import Iterator

# The rest of the identifier is consumed too, so AWS_SECRET_ACCESS_KEY=value
# yields the value and not "_ACCESS_KEY=value".
_KEYWORD = re.compile(r"(?i)(?:pass(?:word|wd|phrase)?|pwd|secret|token|api[_-]?key)[\w.-]*")
# A token may contain "=" or ":" but not start with one, so "password=abc"
# yields "abc".
_TOKEN = re.compile(r"[^\s\"'`,|;=:][^\s\"'`,|;]*")
_REACH = 60


def find(text: str) -> Iterator[tuple[int, int, str]]:
    for kw in _KEYWORD.finditer(text):
        line_end = text.find("\n", kw.end())
        window_end = min(kw.end() + _REACH, len(text) if line_end == -1 else line_end)
        for tok in _TOKEN.finditer(text, kw.end(), window_end):
            value = tok.group().rstrip(".")
            if _looks_generated(value):
                yield tok.start(), tok.start() + len(value), "GENERIC_SECRET"
                break


def _looks_generated(value: str) -> bool:
    if len(value) < 8:
        return False
    classes = sum(
        (
            any(c.islower() for c in value),
            any(c.isupper() for c in value),
            any(c.isdigit() for c in value),
            any(not c.isalnum() for c in value),
        )
    )
    return classes >= 3 or (classes == 2 and len(value) >= 12)
