"""Run the engine over the labeled set and write results by segment.

    python eval/harness.py                      # held-out test set
    python eval/harness.py --split dev          # tuning set
    python eval/harness.py --note "what changed"  # also append a row to history.md
"""

import argparse
import json
import subprocess
import time
import tomllib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from metrics import Rate, covered, percentile
from prompt_dlp.engine import scan

HERE = Path(__file__).parent
RESULTS = HERE / "results"
SIZE_BUCKETS = {"1kb": 1_000, "10kb": 10_000, "100kb": 100_000}
LATENCY_RUNS = 30


def load(split: str) -> list[dict]:
    with open(HERE / "data" / f"{split}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def evaluate(docs: list[dict]) -> dict:
    by = {axis: defaultdict(lambda: Rate(0, 0)) for axis in ("entity", "context", "difficulty", "cell")}
    type_correct = Rate(0, 0)
    leaked_docs = Rate(0, 0)
    fp = {"ordinary": Rate(0, 0), "lookalike": Rate(0, 0)}
    # A finding that reaches past its value redacts neighbouring text: a key
    # name, a label, the next field. Recall cannot see this.
    spill = Rate(0, 0)
    fp_entities: Counter[str] = Counter()
    misses: dict[str, list[str]] = defaultdict(list)
    false_hits: list[tuple[str, str]] = []

    for doc in docs:
        findings = scan(doc["text"])
        spans = [(f.start, f.end) for f in findings]
        if not doc["entities"]:
            rate = fp["lookalike" if doc["lookalike"] else "ordinary"]
            rate.total += 1
            if findings:
                rate.hits += 1
                fp_entities.update(f.entity for f in findings)
                false_hits.extend((f.entity, doc["text"][f.start : f.end]) for f in findings)
            continue

        labelled = set()
        for label in doc["entities"]:
            labelled.update(range(label["start"], label["end"]))
        for f in findings:
            spill.total += 1
            spill.hits += any(i not in labelled for i in range(f.start, f.end))

        leaked = False
        for label in doc["entities"]:
            hit = covered(spans, label["start"], label["end"])
            keys = {
                "entity": label["type"],
                "context": doc["context"],
                "difficulty": doc["difficulty"],
                "cell": (label["type"], doc["difficulty"]),
            }
            for axis, key in keys.items():
                by[axis][key].total += 1
                by[axis][key].hits += hit
            if hit:
                type_correct.total += 1
                type_correct.hits += any(
                    f.entity == label["type"] and f.start <= label["start"] and f.end >= label["end"] for f in findings
                )
            else:
                leaked = True
                misses[label["type"]].append(doc["text"][label["start"] : label["end"]])
        leaked_docs.total += 1
        leaked_docs.hits += leaked

    return {
        "by": by,
        "type_correct": type_correct,
        "leak_rate": leaked_docs,
        "fp": fp,
        "spill": spill,
        "fp_entities": fp_entities,
        "misses": misses,
        "false_hits": false_hits,
    }


def latency(docs: list[dict]) -> dict[str, dict[str, float]]:
    # Real pastes, concatenated to size, so the text has the same mix of hits and noise.
    corpus = "\n".join(d["text"] for d in docs)
    out = {}
    for name, size in SIZE_BUCKETS.items():
        paste = (corpus * (size // len(corpus) + 1))[:size]
        scan(paste)
        samples = []
        for _ in range(LATENCY_RUNS):
            t0 = time.perf_counter()
            scan(paste)
            samples.append((time.perf_counter() - t0) * 1000)
        out[name] = {"p50_ms": percentile(samples, 0.5), "p95_ms": percentile(samples, 0.95)}
    return out


def gates(result: dict, lat: dict, thresholds: dict) -> list[dict]:
    rows = []
    for group, entities in thresholds["groups"].items():
        for level, minimum in thresholds["recall"][group].items():
            rate = Rate(0, 0)
            for e in entities:
                cell = result["by"]["cell"].get((e, level))
                if cell:
                    rate.hits += cell.hits
                    rate.total += cell.total
            rows.append({"gate": f"recall {group} {level}", "value": rate.value, "n": rate.total, "threshold": minimum, "pass": rate.value >= minimum})
    for kind, maximum in thresholds["false_positive_rate"].items():
        rate = result["fp"][kind]
        rows.append({"gate": f"false positives {kind}", "value": rate.value, "n": rate.total, "threshold": maximum, "pass": rate.value <= maximum})
    spill = result["spill"]
    limit_spill = thresholds["spill_rate"]["maximum"]
    rows.append({"gate": "spill past the value", "value": spill.value, "n": spill.total, "threshold": limit_spill, "pass": spill.value <= limit_spill})
    p95 = lat["10kb"]["p95_ms"]
    limit = thresholds["latency_p95_ms"]["pattern_tier_10kb"]
    rows.append({"gate": "p95 latency 10 KB (ms)", "value": p95, "n": LATENCY_RUNS, "threshold": limit, "pass": p95 <= limit})
    return rows


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True, cwd=HERE).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "uncommitted"


def _pct(x: float) -> str:
    return "n/a" if x != x else f"{x * 100:.1f}%"


def _rate_table(title: str, rates: dict, order=None) -> list[str]:
    lines = [f"### {title}", "", "| Segment | Caught | Recall | 95% interval |", "|---|---|---|---|"]
    for key in order or sorted(rates):
        if key not in rates:
            continue
        r = rates[key]
        lo, hi = r.wilson()
        lines.append(f"| {key} | {r.hits}/{r.total} | {_pct(r.value)} | {_pct(lo)} to {_pct(hi)} |")
    return lines + [""]


def _shown(s: str) -> str:
    return s.encode("unicode_escape").decode()[:60].replace("|", "\\|")


def report(split: str, docs: list[dict], result: dict, lat: dict, gate_rows: list[dict], meta: dict) -> str:
    leak = result["leak_rate"]
    fp = result["fp"]
    passed = sum(g["pass"] for g in gate_rows)
    lines = [
        f"# Results: {split} set",
        "",
        f"Leak rate {_pct(leak.value)} ({leak.hits} of {leak.total} pastes with sensitive values let at least one through). "
        f"False positives: {_pct(fp['ordinary'].value)} of ordinary benign pastes, {_pct(fp['lookalike'].value)} of look-alikes. "
        f"Gates passed: {passed} of {len(gate_rows)}.",
        "",
        f"Run {meta['run_at']}, engine commit {meta['commit']}, dataset {meta['dataset']}, {len(docs)} pastes.",
        "",
        "## Gates",
        "",
        "| Gate | Value | n | Threshold | Result |",
        "|---|---|---|---|---|",
    ]
    for g in gate_rows:
        value = f"{g['value']:.1f}" if "latency" in g["gate"] else _pct(g["value"])
        threshold = f"{g['threshold']}" if "latency" in g["gate"] else _pct(g["threshold"])
        lines.append(f"| {g['gate']} | {value} | {g['n']} | {threshold} | {'pass' if g['pass'] else 'FAIL'} |")
    lines += ["", "## Recall by segment", ""]
    lines += _rate_table("Entity type", result["by"]["entity"])
    lines += _rate_table("Context", result["by"]["context"], ["prose", "code", "logs", "tables"])
    lines += _rate_table("Difficulty", result["by"]["difficulty"], ["clean", "obfuscated", "split"])
    tc = result["type_correct"]
    sp = result["spill"]
    lines += [
        f"Type label correct on {_pct(tc.value)} of caught values. "
        f"{_pct(sp.value)} of findings in pastes with sensitive values ({sp.hits} of {sp.total}) reach past the labelled value.",
        "",
    ]
    lines += ["## False positives", "", "| Benign kind | Flagged | Rate |", "|---|---|---|"]
    for kind, r in fp.items():
        lines.append(f"| {kind} | {r.hits}/{r.total} | {_pct(r.value)} |")
    lines += ["", "| Detector | False hits |", "|---|---|"]
    lines += [f"| {e} | {n} |" for e, n in result["fp_entities"].most_common()]
    lines += ["", "## Scan latency, pattern tier", "", "| Paste size | p50 ms | p95 ms |", "|---|---|---|"]
    lines += [f"| {k} | {v['p50_ms']:.2f} | {v['p95_ms']:.2f} |" for k, v in lat.items()]
    lines += ["", "## Examples", "", "Synthetic values, shown escaped. Three per detector.", "", "| Missed | Value |", "|---|---|"]
    for entity in sorted(result["misses"]):
        lines += [f"| {entity} | `{_shown(v)}` |" for v in result["misses"][entity][:3]]
    lines += ["", "| False hit | Text |", "|---|---|"]
    seen: Counter[str] = Counter()
    for entity, text in result["false_hits"]:
        if seen[entity] < 3:
            seen[entity] += 1
            lines.append(f"| {entity} | `{_shown(text)}` |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--note", help="append a row to results/history.md describing this change")
    args = parser.parse_args()

    docs = load(args.split)
    thresholds = tomllib.loads((HERE / "thresholds.toml").read_text())
    result = evaluate(docs)
    lat = latency(docs)
    gate_rows = gates(result, lat, thresholds)
    meta = {
        "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "commit": _commit(),
        "dataset": (HERE / "data" / "VERSION").read_text().strip(),
    }

    RESULTS.mkdir(exist_ok=True)
    stem = "latest" if args.split == "test" else "latest-dev"
    (RESULTS / f"{stem}.md").write_text(report(args.split, docs, result, lat, gate_rows, meta), encoding="utf-8")
    summary = {
        **meta,
        "split": args.split,
        "leak_rate": result["leak_rate"].value,
        "fp_ordinary": result["fp"]["ordinary"].value,
        "fp_lookalike": result["fp"]["lookalike"].value,
        "spill_rate": result["spill"].value,
        "spill": [result["spill"].hits, result["spill"].total],
        "leaked_pastes": [result["leak_rate"].hits, result["leak_rate"].total],
        "pastes": len(docs),
        "segments": {
            axis: {k: [r.hits, r.total] for k, r in sorted(result["by"][axis].items())}
            for axis in ("entity", "context", "difficulty")
        },
        "false_positives": {k: [r.hits, r.total] for k, r in result["fp"].items()},
        "latency_ms": lat,
        "gates": gate_rows,
    }
    (RESULTS / f"{stem}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    passed = sum(g["pass"] for g in gate_rows)
    print(f"{args.split}: leak {_pct(summary['leak_rate'])}, fp ordinary {_pct(summary['fp_ordinary'])}, "
          f"fp look-alike {_pct(summary['fp_lookalike'])}, spill {_pct(summary['spill_rate'])}, gates {passed}/{len(gate_rows)}")

    if args.note:
        history = RESULTS / "history.md"
        if not history.exists():
            history.write_text("| Date | Split | Change | Leak rate | FP ordinary | FP look-alike | Gates |\n|---|---|---|---|---|---|---|\n")
        with open(history, "a", encoding="utf-8") as f:
            f.write(f"| {meta['run_at'][:10]} | {args.split} | {args.note} | {_pct(summary['leak_rate'])} | "
                    f"{_pct(summary['fp_ordinary'])} | {_pct(summary['fp_lookalike'])} | {passed}/{len(gate_rows)} |\n")


if __name__ == "__main__":
    main()
