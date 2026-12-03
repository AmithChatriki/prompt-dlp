"""Turn a clean value into the obfuscated or split form a real paste might carry."""

import random

ZERO_WIDTH = "​"
NER_ENTITIES = {"PERSON", "ADDRESS_IN"}
DIGIT_IDS = {"AADHAAR", "CARD", "PHONE_IN"}
LETTER_IDS = {"PAN", "GSTIN", "IFSC"}


def allowed(entity: str) -> tuple[str, ...]:
    if entity == "PERSON":
        return ("clean",)
    if entity == "ADDRESS_IN":
        return ("clean", "split")
    return ("clean", "obfuscated", "split")


def full_width(s: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in s)


def _insert(rng: random.Random, s: str, piece: str, count: int) -> str:
    chars = list(s)
    for _ in range(count):
        chars.insert(rng.randint(1, len(chars) - 1), piece)
    return "".join(chars)


def _regroup(rng: random.Random, s: str) -> str:
    raw = "".join(c for c in s if c.isalnum())
    size = rng.choice([2, 3])
    sep = rng.choice([" ", "-", ".", " - "])
    return sep.join(raw[i : i + size] for i in range(0, len(raw), size))


def obfuscate(rng: random.Random, entity: str, value: str) -> str:
    moves = ["full_width", "zero_width"]
    if entity in DIGIT_IDS | LETTER_IDS:
        moves.append("regroup")
    if entity in LETTER_IDS:
        moves.append("lower")
    move = rng.choice(moves)
    if move == "full_width":
        return full_width(value)
    if move == "zero_width":
        return _insert(rng, value, ZERO_WIDTH, rng.randint(1, 3))
    if move == "regroup":
        return _regroup(rng, value)
    return value.lower()


def split(rng: random.Random, value: str) -> str:
    # A soft wrap from a narrow terminal or a copied table cell.
    return _insert(rng, value, rng.choice(["\n", "\r\n", "\n  "]), 1)


def apply(rng: random.Random, difficulty: str, entity: str, value: str) -> str:
    if difficulty == "obfuscated":
        return obfuscate(rng, entity, value)
    if difficulty == "split":
        return split(rng, value)
    return value
