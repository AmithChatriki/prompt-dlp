"""Assemble the demo as one self-contained page: the browser engine, the sample
pastes and the latest held-out results are inlined, so the page always shows the
run that is in the repo.

    python demo/build.py
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent


def results() -> dict:
    latest = json.loads((ROOT / "eval" / "results" / "latest.json").read_text(encoding="utf-8"))
    if latest["split"] != "test":
        raise SystemExit("eval/results/latest.json is not a held-out run; run python eval/harness.py first")
    parity_pastes = sum(
        1 for split in ("dev", "test") for _ in open(ROOT / "eval" / "data" / f"{split}.jsonl", encoding="utf-8")
    )
    return {
        "run_at": latest["run_at"],
        "dataset": latest["dataset"],
        "pastes": latest["pastes"],
        "leaked": latest["leaked_pastes"][0],
        "positive": latest["leaked_pastes"][1],
        "false_positives": latest["false_positives"],
        "spill": latest["spill"],
        "segments": latest["segments"],
        "gates_passed": sum(g["pass"] for g in latest["gates"]),
        "gates_total": len(latest["gates"]),
        "p95_10kb_ms": latest["latency_ms"]["10kb"]["p95_ms"],
        "parity_pastes": parity_pastes,
    }


def main() -> None:
    page = (HERE / "page.html").read_text(encoding="utf-8")
    engine = (HERE / "engine.js").read_text(encoding="utf-8")
    samples = json.loads((HERE / "samples.json").read_text(encoding="utf-8"))
    # "</" inside inlined JSON could close the script element early.
    def inline(obj):
        return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")

    for marker, value in (("/*@ENGINE@*/", engine), ("/*@SAMPLES@*/", inline(samples)), ("/*@RESULTS@*/", inline(results()))):
        if page.count(marker) != 1:
            raise SystemExit(f"{marker} must appear exactly once in page.html")
        page = page.replace(marker, value)
    out = HERE / "dist" / "prompt-dlp.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)} ({len(page.encode()) // 1024} KB)")


if __name__ == "__main__":
    main()
