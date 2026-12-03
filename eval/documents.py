"""Assemble pastes for each context. Values are inserted at tracked offsets, so
labels are exact by construction instead of found again by search."""

import random
from dataclasses import dataclass, field

LABELS = {
    "AADHAAR": ("Aadhaar", "aadhaar_no"),
    "PAN": ("PAN", "pan"),
    "GSTIN": ("GSTIN", "gstin"),
    "UPI_ID": ("UPI ID", "upi_id"),
    "IFSC": ("IFSC", "ifsc_code"),
    "PHONE_IN": ("mobile", "phone"),
    "CARD": ("card number", "card_number"),
    "AWS_KEY": ("AWS access key", "AWS_ACCESS_KEY_ID"),
    "AWS_SECRET": ("AWS secret", "AWS_SECRET_ACCESS_KEY"),
    "ANTHROPIC_KEY": ("Anthropic key", "ANTHROPIC_API_KEY"),
    "OPENAI_KEY": ("OpenAI key", "OPENAI_API_KEY"),
    "GITHUB_TOKEN": ("GitHub token", "GITHUB_TOKEN"),
    "SLACK_TOKEN": ("Slack bot token", "SLACK_BOT_TOKEN"),
    "PRIVATE_KEY": ("private key", "private_key"),
    "JWT": ("session token", "auth_token"),
    "CONN_STRING": ("connection string", "DATABASE_URL"),
    "GENERIC_SECRET": ("password", "DB_PASSWORD"),
    "EMAIL": ("email", "email"),
    "PERSON": ("customer name", "customer_name"),
    "ADDRESS_IN": ("address", "address"),
}


@dataclass
class Item:
    label: str
    key: str
    value: str
    entity: str | None = None


@dataclass
class Doc:
    parts: list[str] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    _length: int = 0

    def add(self, text: str) -> None:
        self.parts.append(text)
        self._length += len(text)

    def value(self, item: Item) -> None:
        if item.entity:
            self.entities.append({"start": self._length, "end": self._length + len(item.value), "type": item.entity})
        self.add(item.value)

    @property
    def text(self) -> str:
        return "".join(self.parts)


def _prose(rng: random.Random, doc: Doc, items: list[Item]) -> None:
    doc.add(rng.choice(["Hi team,\n", "Hey, quick one. ", "Can you help me debug this?\n", "Summarise this ticket for me:\n", "Draft a reply to this customer:\n"]))
    for it in items:
        before, after = rng.choice(
            [
                (f"The {it.label} we have on file is ", "."),
                (f"They sent their {it.label} as ", ", can you check it?"),
                (f"{it.label.capitalize()}: ", ""),
                ("I tried with ", " and it still fails."),
                ("Use ", " for now."),
            ]
        )
        doc.add(before)
        doc.value(it)
        doc.add(after + rng.choice([" ", "\n"]))
    doc.add(rng.choice(["Thanks.", "Let me know what you think.", "", "Need this by EOD."]))


def _code(rng: random.Random, doc: Doc, items: list[Item]) -> None:
    # Unquoted .env values matter: nothing stops a value running into the next line.
    style = rng.choice(["env", "env_plain", "python", "yaml", "json"])
    opener = {"env": "# local overrides\nLOG_LEVEL=info\n", "env_plain": "LOG_LEVEL=info\n", "python": "settings = {\n", "yaml": "service:\n  name: billing\n", "json": "{\n"}[style]
    closer = {"env": "PORT=8080\n", "env_plain": "PORT=8080\n", "python": "}\nclient = connect(**settings)\n", "yaml": "  replicas: 2\n", "json": '  "debug": false\n}\n'}[style]
    doc.add(opener)
    for it in items:
        before, after = {
            "env": (f"{it.key.upper()}=\"", "\"\n"),
            "env_plain": (f"{it.key.upper()}=", "\n"),
            "python": (f"    \"{it.key.lower()}\": \"", "\",\n"),
            "yaml": (f"  {it.key.lower()}: ", "\n"),
            "json": (f"  \"{it.key.lower()}\": \"", "\",\n"),
        }[style]
        doc.add(before)
        doc.value(it)
        doc.add(after)
    doc.add(closer)


def _logs(rng: random.Random, doc: Doc, items: list[Item]) -> None:
    noise = ["GET /health 200 2ms", "cache warm complete", "retrying in 500ms", "worker 3 idle", "job queued"]
    t = rng.randint(0, 80000)
    for it in items + [None] * rng.randint(2, 4):
        t += rng.randint(1, 90)
        level = rng.choice(["INFO", "WARN", "ERROR", "DEBUG"])
        doc.add(f"2026-11-28T{t // 3600 % 24:02d}:{t // 60 % 60:02d}:{t % 60:02d}Z {level} [{rng.choice(['api', 'auth', 'payments', 'kyc'])}] ")
        if it is None:
            doc.add(rng.choice(noise) + "\n")
            continue
        before, after = rng.choice([(f"{it.key.lower()}=", ""), ("lookup failed for ", ""), (f"{it.label} ", " rejected by upstream")])
        doc.add(before)
        doc.value(it)
        doc.add(after + "\n")


def _tables(rng: random.Random, doc: Doc, items: list[Item]) -> None:
    style = rng.choice(["csv", "markdown", "tsv"])
    doc.add({"csv": "field,value\n", "markdown": "| field | value |\n|---|---|\n", "tsv": "field\tvalue\n"}[style])
    for it in items:
        quote = '"' if "\n" in it.value or "," in it.value else ""
        before, after = {
            "csv": (f"{it.key.lower()},{quote}", f"{quote}\n"),
            "markdown": (f"| {it.label} | ", " |\n"),
            "tsv": (f"{it.key.lower()}\t", "\n"),
        }[style]
        doc.add(before)
        doc.value(it)
        doc.add(after)


RENDERERS = {"prose": _prose, "code": _code, "logs": _logs, "tables": _tables}
CONTEXTS = tuple(RENDERERS)


def render(rng: random.Random, context: str, items: list[Item]) -> Doc:
    doc = Doc()
    RENDERERS[context](rng, doc, items)
    return doc
