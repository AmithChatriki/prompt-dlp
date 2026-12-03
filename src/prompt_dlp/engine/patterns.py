r"""Pattern detectors: a regex, plus a validator where the format has a checksum.

Boundaries are explicit lookarounds rather than \b, so each detector says what
may touch a value. Number detectors refuse letters on either side: twelve
digits inside a hex hash are not an Aadhaar.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from prompt_dlp.engine.checksums import gstin_valid, luhn_valid, verhoeff_valid
from prompt_dlp.engine.known_public import AWS_DOC_EXAMPLES, FORGE_REMOTES, TEST_CARDS, UPI_HANDLES


@dataclass(frozen=True)
class Pattern:
    entity: str
    regex: re.Pattern[str]
    # Gets the match, not just its text, so a check can look at what surrounds it.
    validate: Callable[[re.Match[str]], bool] | None = None

    def find(self, text: str) -> Iterator[tuple[int, int, str]]:
        for m in self.regex.finditer(text):
            if self.validate is None or self.validate(m):
                yield m.start(), m.end(), self.entity


def _digits(s: str) -> str:
    return "".join(c for c in s if c.isdigit())


def _preceded_by(m: re.Match[str], words: re.Pattern[str], reach: int = 40) -> bool:
    return bool(words.search(m.string[max(0, m.start() - reach) : m.start()]))


def _aadhaar(m: re.Match[str]) -> bool:
    return verhoeff_valid(_digits(m.group()))


def _card(m: re.Match[str]) -> bool:
    d = _digits(m.group())
    return 13 <= len(d) <= 19 and luhn_valid(d) and d not in TEST_CARDS


def _gstin(m: re.Match[str]) -> bool:
    return gstin_valid(m.group().upper())


def _aws_key(m: re.Match[str]) -> bool:
    return m.group() not in AWS_DOC_EXAMPLES


def _email(m: re.Match[str]) -> bool:
    # Prefix, not equality: across a joined line break the remote runs into
    # the next word ("git@github.com" + "version").
    return not m.group().lower().startswith(FORGE_REMOTES)


_UPI_WORDS = re.compile(r"(?i)\b(?:upi|vpa)")


def _upi(m: re.Match[str]) -> bool:
    return m.group().rsplit("@", 1)[1].lower() in UPI_HANDLES or _preceded_by(m, _UPI_WORDS)


_AWS_SECRET_WORDS = re.compile(r"(?i)aws|secret")


def _entropy(s: str) -> float:
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values())


def _aws_secret(m: re.Match[str]) -> bool:
    # Mixed case plus a digit rules out hex hashes. Then either a nearby word
    # says what it is, or the characters are as varied as random output:
    # random 40-character base64 measures 4.46 bits per character at the 1st
    # percentile, long camelCase identifiers and paths 3.9 to 4.3.
    v = m.group()
    mixed = any(c.islower() for c in v) and any(c.isupper() for c in v) and any(c.isdigit() for c in v)
    if not mixed or v in AWS_DOC_EXAMPLES:
        return False
    return _preceded_by(m, _AWS_SECRET_WORDS, reach=60) or _entropy(v) >= 4.4


_PHONE_WORDS = re.compile(r"(?i)phone|mobile|\bmob\b|\bcell|contact|whats\s?app|\btel\b|\bph\b|\bcall")
# Letter boundaries rather than \b, so "invoice_no" and "orderId" still count.
_REFERENCE_WORDS = re.compile(
    r"(?i)(?<![a-z])(?:invoice|inv|order|pnr|ref|reference|txn|transaction|ticket|booking|account|acct|a/c|id|no)(?![a-z])|#"
)


def _phone(m: re.Match[str]) -> bool:
    # Ten digits starting 6-9 are redacted unless the text just before calls
    # them something else. A redacted PNR costs one click on "paste original";
    # a leaked phone number cannot be taken back.
    v = m.group()
    if v.startswith(("+91", "0")) or " " in v or "-" in v or _preceded_by(m, _PHONE_WORDS):
        return True
    return not _preceded_by(m, _REFERENCE_WORDS, reach=20)


# Fourth character of a PAN is the holder type: P person, C company, H HUF,
# F firm, A AOP, T trust, B BOI, L local authority, J juridical person, G government.
_PAN_CORE = r"[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]"

PATTERNS: tuple[Pattern, ...] = (
    Pattern(
        "PRIVATE_KEY",
        re.compile(
            r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----.+?-----END (?:[A-Z]+ )*PRIVATE KEY-----",
            re.DOTALL,
        ),
    ),
    Pattern("JWT", re.compile(r"eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+")),
    Pattern("ANTHROPIC_KEY", re.compile(r"sk-ant-[\w-]{20,}")),
    Pattern("OPENAI_KEY", re.compile(r"sk-(?!ant-)(?:proj-)?[\w-]{20,}")),
    Pattern(
        "GITHUB_TOKEN",
        re.compile(r"(?<![\w])(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{80,})(?![\w])"),
    ),
    Pattern("SLACK_TOKEN", re.compile(r"(?<![\w])xox[abposr]-[A-Za-z0-9-]{10,}")),
    # Any URL carrying user:password@ is a credential, whatever the scheme.
    Pattern(
        "CONN_STRING",
        re.compile(r"(?<![\w+.-])[a-z][a-z0-9+.-]{1,20}://[^\s:/@\"'`]+:[^\s@/\"'`]+@[^\s/\"'`,]+(?:/[^\s\"'`,]*)?"),
    ),
    # "=" may precede the value (KEY=value) but not follow it: base64 padding
    # comes only at the end, so a trailing "=" means a longer string.
    Pattern("AWS_SECRET", re.compile(r"(?<![A-Za-z0-9/+])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])"), _aws_secret),
    Pattern("AWS_KEY", re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])"), _aws_key),
    Pattern(
        "GSTIN",
        re.compile(rf"(?<![A-Z0-9])\d{{2}}{_PAN_CORE}[1-9A-Z]Z[0-9A-Z](?![A-Z0-9])", re.IGNORECASE),
        _gstin,
    ),
    # People type identifiers in lower case; the issuer prints them upper case.
    Pattern("PAN", re.compile(rf"(?<![A-Z0-9]){_PAN_CORE}(?![A-Z0-9])", re.IGNORECASE)),
    Pattern("IFSC", re.compile(r"(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])", re.IGNORECASE)),
    Pattern(
        "EMAIL",
        # A TLD is all lower or all upper case. Mixed case means the domain has
        # run into the next word, usually across a joined line break.
        re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:[a-z]{2,}|[A-Z]{2,})(?![\w])"),
        _email,
    ),
    # A UPI handle has no dot after the PSP name, which is what separates it from an email.
    Pattern("UPI_ID", re.compile(r"(?<![\w.-])[\w.-]{2,}@[A-Za-z]{2,}(?![\w]|\.\w)"), _upi),
    Pattern("AADHAAR", re.compile(r"(?<![\w])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\w])"), _aadhaar),
    # Printed as one run, in fours, or 4-6-5 / 4-6-4 (Amex, Diners). A separator
    # allowed anywhere would read two dates on consecutive lines as a card.
    Pattern(
        "CARD",
        re.compile(r"(?<![\w])(?:\d{13,19}|\d{4}([ -])\d{4}\1\d{4}\1\d{1,7}|\d{4}([ -])\d{6}\2\d{4,5})(?![\w])"),
        _card,
    ),
    Pattern(
        "PHONE_IN",
        re.compile(r"(?<![\w+])(?:\+91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\w])"),
        _phone,
    ),
)
