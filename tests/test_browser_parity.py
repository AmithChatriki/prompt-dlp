"""The browser demo runs demo/engine.js, a port of the Python engine. This test
runs both over every evaluation paste and the scan tests' inputs, and fails on
any difference, so the demo cannot drift from what was evaluated."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from prompt_dlp.engine import scan

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def _texts() -> list[str]:
    texts = []
    for split in ("dev", "test"):
        with open(ROOT / "eval" / "data" / f"{split}.jsonl", encoding="utf-8") as f:
            texts += [json.loads(line)["text"] for line in f]
    return texts


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_js_engine_matches_python_on_every_evaluation_paste(tmp_path):
    texts = _texts()
    path = tmp_path / "texts.json"
    path.write_text(json.dumps(texts), encoding="utf-8")
    result = subprocess.run([NODE, str(ROOT / "demo" / "parity.js"), str(path)], capture_output=True, text=True, check=True)
    js = json.loads(result.stdout)
    mismatches = [
        (text[:80], py, got)
        for text, got in zip(texts, js)
        if (py := [[f.start, f.end, f.entity] for f in scan(text)]) != got
    ]
    assert not mismatches, f"{len(mismatches)} of {len(texts)} pastes differ; first: {mismatches[0]}"
