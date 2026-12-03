"""Build the labeled paste set. Seeded, so the same command gives the same files.

    python eval/build_dataset.py
"""

import hashlib
import json
import random
from pathlib import Path

from faker import Faker

import difficulty
from documents import CONTEXTS, LABELS, Item, render
from values import GENERATORS, LOOKALIKES

SEED = 2026
PER_ENTITY = 140
BENIGN_ORDINARY = 700
BENIGN_LOOKALIKE = 350
TEST_SHARE = 0.3
DATA = Path(__file__).parent / "data"


def ordinary(rng: random.Random, faker: Faker) -> Item:
    label, value = rng.choice(
        [
            ("amount", f"Rs {rng.randint(100, 99999):,}.00"),
            ("date", f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"),
            ("city", faker.city()),
            ("status", rng.choice(["settled", "pending", "failed", "refunded"])),
            ("version", f"{rng.randint(1, 9)}.{rng.randint(0, 20)}.{rng.randint(0, 9)}"),
            ("count", str(rng.randint(1, 5000))),
            ("region", rng.choice(["ap-south-1", "us-east-1", "eu-west-2"])),
        ]
    )
    return Item(label, label, value)


def positive_items(rng: random.Random, faker: Faker) -> dict[tuple[str, str], list[Item]]:
    """Spread each entity evenly across contexts and its allowed difficulties."""
    buckets: dict[tuple[str, str], list[Item]] = {}
    for entity, generate in GENERATORS.items():
        levels = difficulty.allowed(entity)
        label, key = LABELS[entity]
        for i in range(PER_ENTITY):
            context = CONTEXTS[i % len(CONTEXTS)]
            level = levels[(i // len(CONTEXTS)) % len(levels)]
            value = difficulty.apply(rng, level, entity, generate(rng, faker))
            buckets.setdefault((context, level), []).append(Item(label, key, value, entity))
    return buckets


def build() -> list[dict]:
    rng = random.Random(SEED)
    faker = Faker("en_IN")
    faker.seed_instance(SEED)
    docs = []

    for (context, level), items in sorted(positive_items(rng, faker).items()):
        rng.shuffle(items)
        while items:
            take = rng.randint(2, 4)
            chunk, items = items[:take], items[take:]
            chunk += [ordinary(rng, faker) for _ in range(rng.randint(0, 2))]
            rng.shuffle(chunk)
            doc = render(rng, context, chunk)
            docs.append({"context": context, "difficulty": level, "lookalike": False, "text": doc.text, "entities": doc.entities})

    for i in range(BENIGN_ORDINARY + BENIGN_LOOKALIKE):
        lookalike = i >= BENIGN_ORDINARY
        chunk = [ordinary(rng, faker) for _ in range(rng.randint(1, 3))]
        if lookalike:
            for label, make in rng.sample(LOOKALIKES, rng.randint(1, 2)):
                chunk.append(Item(label, label.replace(" ", "_"), make(rng)))
            rng.shuffle(chunk)
        doc = render(rng, CONTEXTS[i % len(CONTEXTS)], chunk)
        docs.append({"context": CONTEXTS[i % len(CONTEXTS)], "difficulty": "clean", "lookalike": lookalike, "text": doc.text, "entities": []})

    rng.shuffle(docs)
    for n, d in enumerate(docs):
        d["id"] = f"p-{n:04d}"
        d["split"] = "test" if rng.random() < TEST_SHARE else "dev"
    return docs


def main() -> None:
    docs = build()
    DATA.mkdir(exist_ok=True)
    digest = hashlib.sha256()
    for split in ("dev", "test"):
        rows = [{k: v for k, v in d.items() if k != "split"} for d in docs if d["split"] == split]
        body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        digest.update(body.encode())
        (DATA / f"{split}.jsonl").write_text(body, encoding="utf-8")
        positives = sum(1 for r in rows if r["entities"])
        values = sum(len(r["entities"]) for r in rows)
        print(f"{split}: {len(rows)} pastes, {positives} with sensitive values, {values} labeled values")
    (DATA / "VERSION").write_text(digest.hexdigest()[:12] + "\n")
    print("dataset version", digest.hexdigest()[:12])


if __name__ == "__main__":
    main()
