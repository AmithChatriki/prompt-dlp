"""Indian addresses and names, by rule. No model: see the decision record.

An address ends at its PIN code, the one reliable anchor. Its start is found by
walking up at most three lines, to the text just after an "address" label or to
a house number, and stopping at any line that looks like a different record.
Names are only taken after a cue that says a person's name follows; unlabelled
names in prose are a known miss.
"""

import re
from collections.abc import Iterator

# Six digits starting 1-9, after the city with a space or hyphen, sometimes 3+3.
_PIN = re.compile(r"(?<=[A-Za-z])[ -](?P<pin>[1-9]\d{2} ?\d{3})(?![\w])")

_SEP = r"\s*[\"']?\s*(?:[:=|\t,]\s*[\"']?\s*)?"
_LEAD_IN = r"(?:\s+[a-z]+){0,5}?\s+(?:is|as)\s+"
_ADDRESS_CUE = re.compile(rf"(?i)(?<![a-z])address(?:{_LEAD_IN}|{_SEP})")
_HOUSE = re.compile(
    r"(?i)(?:h\.?\s?no\.?|house\s+no\.?|flat(?:\s+no\.?)?|plot(?:\s+no\.?)?|door\s+no\.?|#)\s*\d"
    r"|(?<![\w/:.-])\d{1,4}(?:/\d{1,4})?(?=,|[ \t]*$|[ \t]+[A-Z][a-z])",
    re.MULTILINE,
)
_MARKER = re.compile(r"(?i)h\.?\s?no|house|flat|plot|door|#")
# A line that belongs to something else: a log record, another key, a table row.
_OTHER_RECORD = re.compile(r"^\s*(?:\[?\d{4}-\d{2}-\d{2}|[\"']?[\w-]+[\"']?\s*[:=]\s|[\w-]+[,\t]|\|)")
_LINES_UP = 3


def find_addresses(text: str) -> Iterator[tuple[int, int, str]]:
    for m in _PIN.finditer(text):
        start = _address_start(text, m.start("pin"))
        if start is not None:
            yield start, m.end("pin"), "ADDRESS_IN"


def _address_start(text: str, pin_at: int) -> int | None:
    line_start = text.rfind("\n", 0, pin_at) + 1
    line_end = pin_at
    start = None
    for depth in range(_LINES_UP + 1):
        line = text[line_start:line_end]
        cues = list(_ADDRESS_CUE.finditer(line))
        if cues:
            return line_start + cues[-1].end()
        if depth > 0 and _OTHER_RECORD.match(line):
            break
        house = _HOUSE.search(line)
        if house:
            start = line_start + house.start()
            # "H.No.", "Flat" and the like open an address; a bare number might
            # only be part of one, so the walk continues past it.
            if _MARKER.match(house.group()):
                break
        if line_start == 0:
            break
        line_end = line_start - 1
        line_start = text.rfind("\n", 0, line_end) + 1
    return start


_NAME_CUE = re.compile(
    r"(?i)(?<![a-z])(?:customer|client|patient|applicant|account[\s_-]?holder|holder|nominee|"
    r"contact|full|first|last|user|employee|guardian|father'?s?|mother'?s?)[\s_-]*name"
    rf"(?:{_LEAD_IN}|{_SEP})"
    r"|(?<![a-z])(?:mr|mrs|ms|dr|shri|smt|kumari)\.?[ \t]+|(?<![a-z])dear[ \t]+"
)
# Two to four capitalised words on one line. Initials count as words and may
# lead, as in "A. Srinivasan" or "K. R. Meera".
_NAME = re.compile(
    r"(?:[A-Z]\.[ \t]*){1,3}[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){0,2}"
    r"|[A-Z][a-z]+(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z]+)){1,3}"
)


def find_names(text: str) -> Iterator[tuple[int, int, str]]:
    for cue in _NAME_CUE.finditer(text):
        m = _NAME.match(text, cue.end())
        if m:
            yield m.start(), m.end(), "PERSON"
