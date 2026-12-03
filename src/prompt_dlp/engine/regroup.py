"""Identifiers written in unusual groupings: "UT.IB.06.71.73.6", "23-45-67-89-01-24".

The fixed patterns only accept the layouts issuers print. Here a run of short
alphanumeric groups joined by one separator is collapsed, and every stretch of
consecutive groups with the right total length is checked against the strict
format and its checksum. Requiring the same separator throughout keeps a date
followed by an amount ("2026-11-28 4500") from being read as one number.
"""

import re
from collections.abc import Iterator

from prompt_dlp.engine.checksums import gstin_valid, isbn13_valid, luhn_valid, verhoeff_valid
from prompt_dlp.engine.known_public import TEST_CARDS

_GROUP = re.compile(r"[A-Za-z0-9]{1,6}(?![A-Za-z0-9])")
_SEPARATOR = re.compile(r" ?[-.] ?| ")

_PAN = r"[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]"

# Entity, strict full-match format of the collapsed value, extra check.
_FORMATS = (
    ("AADHAAR", re.compile(r"[2-9]\d{11}"), verhoeff_valid),
    ("CARD", re.compile(r"\d{13,19}"), lambda v: luhn_valid(v) and v not in TEST_CARDS and not _isbn(v)),
    ("GSTIN", re.compile(rf"\d{{2}}{_PAN}[1-9A-Z]Z[0-9A-Z]"), gstin_valid),
    ("PAN", re.compile(_PAN), None),
    ("IFSC", re.compile(r"[A-Z]{4}0[A-Z0-9]{6}"), None),
    # Regrouped phones only with the trunk or country prefix; ten bare digits
    # in odd groups are more often a reference number.
    ("PHONE_IN", re.compile(r"(?:0|91)[6-9]\d{9}"), None),
)


def find(text: str) -> Iterator[tuple[int, int, str]]:
    for run, sep in _runs(text):
        # A space run mixes in the words around the value ("tried with 687 645
        # 291 288 and"), so any stretch of it may be the value. A dash or dot
        # run is the value itself, and stretches of it would read pieces of an
        # ISBN or a version string as an identifier.
        stretches = _stretches(run) if sep == " " else [(0, len(run))]
        best: tuple[int, int, str] | None = None
        for i, j in stretches:
            value = "".join(text[a:b] for a, b in run[i:j]).upper()
            entity = _identify(value)
            start, end = run[i][0], run[j - 1][1]
            if entity and (best is None or end - start > best[1] - best[0]):
                best = (start, end, entity)
        if best:
            yield best


def _runs(text: str) -> Iterator[tuple[list[tuple[int, int]], str]]:
    """Maximal runs of three or more short groups with the same separator.
    A group can end one run and start the next."""
    groups = [(m.start(), m.end()) for m in _GROUP.finditer(text)
              if m.start() == 0 or not text[m.start() - 1].isalnum()]
    i = 0
    while i < len(groups) - 1:
        sep = text[groups[i][1] : groups[i + 1][0]]
        if not _SEPARATOR.fullmatch(sep):
            i += 1
            continue
        j = i + 1
        while j + 1 < len(groups) and text[groups[j][1] : groups[j + 1][0]] == sep:
            j += 1
        if j - i >= 2:
            yield groups[i : j + 1], sep
        i = j


def _stretches(run: list[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    for i in range(len(run)):
        length = 0
        for j in range(i + 1, len(run) + 1):
            length += run[j - 1][1] - run[j - 1][0]
            if length > 19:
                break
            if j - i >= 2:
                yield i, j


def _isbn(value: str) -> bool:
    # Books are printed with dashes, and one in ten ISBNs also passes Luhn.
    return value.startswith(("978", "979")) and isbn13_valid(value)


def _identify(value: str) -> str | None:
    for entity, fmt, check in _FORMATS:
        if fmt.fullmatch(value) and (check is None or check(value)):
            return entity
    return None
