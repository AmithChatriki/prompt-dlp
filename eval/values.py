"""Synthetic values. Checksum-bearing ones are valid by construction, so a miss
is the detector's fault, not the data's."""

import base64
import json
import random
import re
import string

from faker import Faker

from prompt_dlp.engine.checksums import gstin_check_char, luhn_valid, verhoeff_check_digit, verhoeff_valid

UPPER = string.ascii_uppercase
ALNUM = string.ascii_letters + string.digits
B64 = ALNUM + "+/"
URLSAFE = ALNUM + "-_"


def _pick(rng: random.Random, alphabet: str, n: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(n))


def _digits(rng: random.Random, n: int) -> str:
    return _pick(rng, string.digits, n)


def aadhaar(rng, faker):
    body = rng.choice("23456789") + _digits(rng, 10)
    d = body + verhoeff_check_digit(body)
    return rng.choice([f"{d[:4]} {d[4:8]} {d[8:]}", d])


def pan(rng, faker):
    return _pick(rng, UPPER, 3) + rng.choice("PCHFATBLJG") + _pick(rng, UPPER, 1) + _digits(rng, 4) + _pick(rng, UPPER, 1)


def gstin(rng, faker):
    first14 = f"{rng.randint(1, 37):02d}" + pan(rng, faker) + rng.choice("123456789") + "Z"
    return first14 + gstin_check_char(first14)


def ifsc(rng, faker):
    return rng.choice(["SBIN", "HDFC", "ICIC", "UTIB", "KKBK", "PUNB", "CNRB", "BARB"]) + "0" + _digits(rng, 6)


def upi_id(rng, faker):
    handle = faker.first_name().lower() + rng.choice(["", ".", "_"]) + _digits(rng, rng.randint(0, 4))
    return handle + "@" + rng.choice(["okaxis", "oksbi", "okhdfcbank", "okicici", "ybl", "paytm", "ibl", "upi"])


def phone_in(rng, faker):
    n = rng.choice("6789") + _digits(rng, 9)
    return rng.choice([f"+91 {n[:5]} {n[5:]}", f"+91{n}", n, f"0{n}", f"{n[:5]} {n[5:]}"])


def card(rng, faker):
    prefix, length = rng.choice([("4", 16), ("51", 16), ("55", 16), ("37", 15), ("6521", 16)])
    while True:
        d = prefix + _digits(rng, length - len(prefix))
        if luhn_valid(d):
            break
    if length == 16 and rng.random() < 0.6:
        return " ".join(d[i : i + 4] for i in range(0, 16, 4))
    return d


def email(rng, faker):
    return faker.user_name() + "@" + rng.choice([faker.free_email_domain(), faker.domain_name()])


def aws_key(rng, faker):
    return rng.choice(["AKIA", "ASIA"]) + _pick(rng, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", 16)


def aws_secret(rng, faker):
    return _pick(rng, B64, 40)


def anthropic_key(rng, faker):
    return "sk-ant-api03-" + _pick(rng, URLSAFE, 93) + "AA"


def openai_key(rng, faker):
    return "sk-proj-" + _pick(rng, URLSAFE, rng.randint(48, 120))


def github_token(rng, faker):
    if rng.random() < 0.7:
        return rng.choice(["ghp_", "gho_", "ghs_"]) + _pick(rng, ALNUM, 36)
    return "github_pat_" + _pick(rng, ALNUM, 22) + "_" + _pick(rng, ALNUM, 59)


def slack_token(rng, faker):
    return rng.choice(["xoxb-", "xoxp-"]) + _digits(rng, 12) + "-" + _digits(rng, 13) + "-" + _pick(rng, ALNUM, 24)


def private_key(rng, faker):
    kind = rng.choice(["RSA ", "EC ", "OPENSSH ", ""])
    lines = [_pick(rng, B64, 64) for _ in range(rng.randint(3, 6))]
    return f"-----BEGIN {kind}PRIVATE KEY-----\n" + "\n".join(lines) + f"\n-----END {kind}PRIVATE KEY-----"


def jwt(rng, faker):
    def part(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    header = part({"alg": "HS256", "typ": "JWT"})
    payload = part({"sub": str(rng.randint(10**5, 10**7)), "name": faker.name(), "iat": rng.randint(1_600_000_000, 1_800_000_000)})
    return f"{header}.{payload}.{_pick(rng, URLSAFE, 43)}"


def conn_string(rng, faker):
    scheme, port = rng.choice([("postgresql", 5432), ("mysql", 3306), ("mongodb", 27017), ("redis", 6379)])
    user = faker.user_name()
    password = _pick(rng, ALNUM + "!#%^*", rng.randint(10, 20))
    host = rng.choice(["db", "prod-db", "analytics", "cache"]) + "." + faker.domain_name()
    return f"{scheme}://{user}:{password}@{host}:{port}/{faker.word()}"


def generic_secret(rng, faker):
    return _pick(rng, ALNUM + "!@#$%^&*", rng.randint(12, 24))


def person(rng, faker):
    return faker.name()


def address_in(rng, faker):
    # Faker's en_IN postcodes can start with 0; real PIN codes start with 1-9.
    return re.sub(r"\d{6}$", lambda _: str(rng.randint(110000, 999999)), faker.address())


GENERATORS = {
    "AADHAAR": aadhaar,
    "PAN": pan,
    "GSTIN": gstin,
    "UPI_ID": upi_id,
    "IFSC": ifsc,
    "PHONE_IN": phone_in,
    "CARD": card,
    "AWS_KEY": aws_key,
    "AWS_SECRET": aws_secret,
    "ANTHROPIC_KEY": anthropic_key,
    "OPENAI_KEY": openai_key,
    "GITHUB_TOKEN": github_token,
    "SLACK_TOKEN": slack_token,
    "PRIVATE_KEY": private_key,
    "JWT": jwt,
    "CONN_STRING": conn_string,
    "GENERIC_SECRET": generic_secret,
    "EMAIL": email,
    "PERSON": person,
    "ADDRESS_IN": address_in,
}


# Look-alikes: things that resemble a sensitive value and are not one.
def _failing(rng, n, valid):
    while True:
        d = rng.choice("23456789") + _digits(rng, n - 1)
        if not valid(d):
            return d


def _order_number(rng):
    d = _failing(rng, 12, verhoeff_valid)
    return f"{d[:4]} {d[4:8]} {d[8:]}"


def _isbn(rng):
    body = "978" + _digits(rng, 9)
    check = -sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(body)) % 10
    return f"{body[:3]}-{body[3]}-{body[4:7]}-{body[7:]}-{check}"


LOOKALIKES = (
    ("order number", _order_number),
    ("tracking id", lambda rng: _failing(rng, 16, luhn_valid)),
    ("invoice no", lambda rng: rng.choice("6789") + _digits(rng, 9)),
    ("commit", lambda rng: _pick(rng, "0123456789abcdef", 40)),
    ("request id", lambda rng: "-".join(_pick(rng, "0123456789abcdef", n) for n in (8, 4, 4, 4, 12))),
    ("isbn", _isbn),
    ("sku", lambda rng: _pick(rng, UPPER, 3) + rng.choice("DEKMNQRSUVWXYZ") + _pick(rng, UPPER, 1) + _digits(rng, 4) + _pick(rng, UPPER, 1)),
    ("docs example key", lambda rng: "AKIAIOSFODNN7EXAMPLE"),
    ("stripe test card", lambda rng: rng.choice(["4242 4242 4242 4242", "4111 1111 1111 1111"])),
    ("ssh remote", lambda rng: "git@github.com"),
    ("service account", lambda rng: rng.choice(["admin@localhost", "postgres@localhost", "root@buildhost"])),
    ("key placeholder", lambda rng: rng.choice(["sk-ant-...", "<your-api-key>", "sk-xxxx", "ghp_XXXXXXXX"])),
)
