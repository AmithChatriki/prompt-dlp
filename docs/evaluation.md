# Evaluation design: Prompt DLP

The headline number is the leak rate: the share of held-out documents in which at least one sensitive value reaches the AI app unredacted. It is reported next to the false-positive rate on benign text, because a detector that redacts everything has a leak rate of zero.

Two evaluations: the engine (detection, placeholders, restore) and the adapter per OS (does the right text reach the right app).

## Engine

### What a document looks like

Each labeled document is one paste. Stored as JSONL in `eval/data/`:

```json
{"id": "p-0142", "text": "...", "context": "logs", "difficulty": "split",
 "lookalike": false, "entities": [{"start": 88, "end": 100, "type": "AADHAAR"}]}
```

Benign documents have an empty `entities` list. All values are synthetic: checksum-valid values come from generators, never from real records.

### Entity types

| Group | Types | Detection tier |
|---|---|---|
| India | AADHAAR, PAN, GSTIN, UPI_ID, IFSC, PHONE_IN | Pattern, checksum where one exists (Verhoeff for Aadhaar, check character for GSTIN) |
| Financial | CARD | Pattern plus Luhn |
| Secrets | AWS_KEY, AWS_SECRET, ANTHROPIC_KEY, OPENAI_KEY, GITHUB_TOKEN, SLACK_TOKEN, PRIVATE_KEY, JWT, CONN_STRING, GENERIC_SECRET | Known prefix or structure; entropy plus assignment context for GENERIC_SECRET |
| Contact | EMAIL | Pattern |
| Personal | PERSON, ADDRESS_IN | Rules: PIN-code anchor for addresses, a preceding cue for names |

Format and checksum rules are checked against the issuing bodies (UIDAI, Income Tax Department, GSTN, NPCI, RBI) when the detectors are written, not taken from memory.

### Segments

Every metric is reported along three axes, one at a time. The full cross product is too sparse to say anything.

- **Entity type**: the 20 types above.
- **Context**: prose (emails, chat, notes), code (source files, `.env`, config), logs (application and server logs, stack traces), tables (CSV, spreadsheet copy, SQL result grids).
- **Difficulty**: clean (value as issued), obfuscated (spaces or dashes inside the value, full-width digits, zero-width characters, mixed case), split (value broken across a line wrap or table cell boundary).

Benign documents carry a fourth flag, `lookalike`: text built to resemble sensitive values without being one. Examples: 12-digit order IDs that fail Verhoeff, git SHAs, UUIDs, base64 image data, ISBNs, published test card numbers, placeholder keys in documentation.

### Metrics

| Metric | Definition |
|---|---|
| Recall | A labeled value counts as caught only if every one of its characters is inside a redacted span. Redacting half a key still leaks the other half. A wrong type label still counts as caught; type accuracy is reported separately. |
| Leak rate | Share of positive documents with at least one value not caught. |
| False-positive rate | Share of benign documents with at least one redaction. Reported separately for look-alike and ordinary benign text. |
| Scan latency | p50 and p95 wall time per paste at 1 KB, 10 KB and 100 KB. |
| Round trip | Redact then restore returns the exact original text. Tested as a property over generated inputs, not as a rate. |

Recall per segment is reported with a 95% Wilson interval. At 40 instances, a measured 0.95 has an interval of roughly 0.83 to 0.99, so small differences between runs are not claimed as improvements.

### Pass thresholds

Provisional until the first baseline run. Any later change to a threshold is recorded in the results log with the reason.

| Segment | Clean | Obfuscated | Split |
|---|---|---|---|
| Checksum-backed (AADHAAR, CARD, GSTIN) | 0.99 | 0.95 | 0.90 |
| Prefix secrets (AWS, ANTHROPIC, OPENAI, GITHUB, SLACK, PRIVATE_KEY, JWT) | 0.99 | 0.90 | 0.90 |
| Format-only (PAN, IFSC, UPI_ID, PHONE_IN, EMAIL) | 0.97 | 0.90 | 0.85 |
| CONN_STRING, GENERIC_SECRET | 0.85 | 0.75 | 0.70 |
| PERSON | 0.80 | n/a | n/a |
| ADDRESS_IN | 0.70 | n/a | 0.60 |

| Other gates | Threshold |
|---|---|
| False-positive rate, ordinary benign text | 2% or lower |
| False-positive rate, look-alike text | 10% or lower |
| p95 latency, 10 KB or smaller | 30 ms |
| Round trip | No failures |

The name and address thresholds are lower on purpose: neither has a checksum. Two spaCy models were measured against them and rejected (see the decision record). The name rule's recall depends on how often a cue precedes the name, and the generated set puts one in front of most names, so its name recall is likely higher than on real pastes.

### Size and split

- 140 instances per entity type, spread evenly across the four contexts and each type's difficulties: 2,800 labeled values in about 940 positive pastes (most hold two to four values).
- 1,050 benign pastes, 350 of them look-alikes.
- About 2,000 pastes in total, split 70/30 into dev and held-out test, which leaves roughly 40 values per entity type in the test set. Detectors are tuned on dev only. The held-out set is run only to report results, and every run is logged.

The set is generated from hand-written templates with values inserted at tracked offsets, so it is cheap to make large and the labels are exact. The cost is variety: real pastes are messier than any template. Hand-written pastes from real-world shapes (stack traces, spreadsheet copies, support tickets) are added during the improvement step and reported as their own segment.

### Where the data comes from

- Generators for checksum-valid identifiers and correctly structured fake keys.
- Hand-written templates for each context, with values inserted at tracked offsets.
- Optional: Claude, run offline, to propose obfuscation variants and look-alikes. Nothing it produces enters the set without hand review, and no real data is sent.

## Windows adapter

A scripted paste test (`eval/adapter_windows.py`) runs the real hook, clipboard swap and SendInput path on Windows. It cannot read what a real AI app received, so it pastes into two test windows: one added to the target list for the run, one not. Fixtures are the demo samples, a paste with nothing sensitive, a 100 KB paste, and a sample with HTML also on the clipboard.

| Metric | Threshold |
|---|---|
| Routing: redacted text reaches the target window, the original reaches the other | 100% |
| Clipboard holds the original after every paste, extra formats included | 100% |
| Original text reached the target | 0 |
| Copy-out from the target puts values back | yes |
| Hook callback time, p99 | 10 ms or lower |
| Added paste delay seen by the user, p95 | 200 ms or lower |
| Hook losses in a 500-paste soak that includes 100 KB pastes | 0 |

Routing and restore are 100% gates, not targets. A single wrong routing means either a leak or a broken paste into a terminal.

Real apps (Claude Desktop, ChatGPT Desktop, browser tabs, and non-targets such as Notepad and VS Code) are checked by hand with [windows-manual-check.md](windows-manual-check.md), and the result is recorded with app versions.

## Reporting

- `eval/results/latest.md` and `latest.json`: run date, engine commit, dataset version, every segment table above.
- `eval/results/history.md`: one row per change, with the change, the metrics it moved, and whether it was kept. This is the record for step 4, where improvements are made one at a time.
