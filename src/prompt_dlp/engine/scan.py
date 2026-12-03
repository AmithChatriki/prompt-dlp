import re
import string
from dataclasses import dataclass

from prompt_dlp.engine.normalize import BREAK, Folded, fold
from prompt_dlp.engine import credentials, personal, regroup
from prompt_dlp.engine.patterns import PATTERNS


# Most specific first: on an exact tie the earlier finder names the type, so a
# key after "token=" is reported as that key, not as a generic secret.
_FINDERS = (*(p.find for p in PATTERNS), regroup.find, credentials.find, personal.find_addresses, personal.find_names)
_NEW_FIELD = re.compile(
    r"\[?\d{4}-\d{2}-\d{2}"  # log timestamp
    r"|[\"'][\w.-]+[\"']\s*:"  # "key":
    r"|[A-Za-z_][\w.-]*\s*(?:=(?=[^\s=])|:\s|[,\t])"  # KEY=v, key: v, key<TAB>, key,
    r"|[A-Z][a-z]+ [a-z]"  # a sentence
    r"|#\s|//"  # a comment
    r"|\|"  # a table row
)
_FULL_WIDTH = "".join(chr(c) for c in range(0xFF01, 0xFF5F))
_VALUE_CHARS = frozenset(string.ascii_letters + string.digits + "+/=_-.@#$%^&*!:" + _FULL_WIDTH)


@dataclass(frozen=True, order=True)
class Finding:
    start: int
    end: int
    entity: str


def scan(text: str) -> list[Finding]:
    """Return non-overlapping findings as spans of the original text."""
    candidates = _match(fold(text))
    candidates += _match_across_breaks(text)
    return _resolve_overlaps(candidates)


def _match_across_breaks(text: str) -> list[Finding]:
    """Catch values wrapped onto the next line.

    Each break is joined on its own, with only the line before and the line
    after it. Joining the whole text at once glues a wrapped value onto the
    start of the following line, so its boundary check fails, and turns
    unrelated numbers on consecutive lines into one long number.
    """
    found = []
    for m in BREAK.finditer(text):
        # A line that opens a new log record, field or sentence is not the
        # tail of a wrapped value. Joining it glues the next key or word onto
        # the value, so the redaction spills over it.
        if _NEW_FIELD.match(text, m.end()):
            continue
        # A wrap splits a value, so both edges of the break are value characters.
        # Most breaks end a sentence or a record and can be skipped cheaply.
        if m.start() == 0 or m.end() == len(text):
            continue
        if text[m.start() - 1] not in _VALUE_CHARS or text[m.end()] not in _VALUE_CHARS:
            continue
        lo = text.rfind("\n", 0, m.start()) + 1
        hi = text.find("\n", m.end())
        hi = len(text) if hi == -1 else hi
        window = text[lo:hi]
        for f in _match(fold(window, join_breaks=True)):
            if f.start < m.start() - lo and f.end > m.end() - lo:
                found.append(Finding(f.start + lo, f.end + lo, f.entity))
    return found


def _match(folded: Folded) -> list[Finding]:
    found = []
    for find in _FINDERS:
        for start, end, entity in find(folded.text):
            found.append(Finding(*folded.original_span(start, end), entity))
    return found


def _resolve_overlaps(candidates: list[Finding]) -> list[Finding]:
    # The longer match wins: a GSTIN contains a PAN, a +91 number contains a
    # bare one, and redacting the outer span covers both. Ties keep detector order.
    by_length = sorted(candidates, key=lambda f: (-(f.end - f.start), f.start))
    kept: list[Finding] = []
    for f in by_length:
        if all(f.end <= k.start or f.start >= k.end for k in kept):
            kept.append(f)
    return sorted(kept)
