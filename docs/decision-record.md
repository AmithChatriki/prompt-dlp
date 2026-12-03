# ADR-001: Redact at paste time in a desktop agent, detect on-device

Status: Proposed, 2026-12-02

## Context

People paste API keys, customer records, Aadhaar and PAN numbers into AI chat apps without noticing. They do it in browser tabs and in desktop apps such as Claude Desktop and ChatGPT Desktop. Browser extensions cannot see desktop apps, and the extensions that exist mostly block the paste, so people turn them off.

Any tool that inspects pastes sees everything the user pastes. The tool is itself a sensitive component, and its design has to keep that content on the machine.

General-purpose PII detectors cover Indian identifiers (Aadhaar, PAN, GSTIN, UPI ID, IFSC) poorly, and most of these identifiers have a format or checksum that makes deterministic detection cheap and precise.

## Decision

1. A background desktop agent watches for the paste chord (Ctrl+V on Windows, Cmd+V on macOS) and acts only when the foreground window is a listed AI chat target: Claude Desktop, ChatGPT Desktop, or a browser window whose title matches a known AI chat site. Every other app receives the paste untouched.
2. On a target paste the agent reads the clipboard text, scans it locally, and if anything is found it writes the redacted text to the clipboard, re-issues the paste, and puts the original back. A notice shows entity types and counts ("Redacted 2: PAN, AWS key"), never the values, with an option to paste the original instead.
3. Values are replaced with typed, numbered placeholders such as `<PAN_1>`. The placeholder-to-value map lives in process memory only, is never written to disk, expires after a configurable time (default 30 minutes) and is cleared on exit.
4. When text is copied out of a target app, placeholders from the current map are swapped back to their values. Copy-out is detected with a clipboard listener plus a foreground check, not a Ctrl+C hook, because most replies are copied with the app's copy button. Secrets (API keys, tokens, passwords) are not restored by default: the model never needs the real key, and restoring it is the riskiest path (see threat T10).
5. Detection runs on-device and uses no model. Text is normalised first (Unicode NFKC, zero-width characters removed, line wraps rejoined). Identifiers are matched by pattern and checksum (Luhn for cards, Verhoeff for Aadhaar, the GSTIN check character), secrets by known prefix, assignment context or entropy. Addresses are anchored on the PIN code. Names are taken only after a cue such as "customer name", "Mr" or "Dear".
6. The code is split into a platform-independent engine (detection, placeholders, the map and its expiry, policy, the evaluation harness) and thin OS adapters behind one interface: paste hook, foreground app and window title, clipboard read and write, notification, permission check. Windows is the first adapter. macOS is a second adapter, not a rewrite.
7. The agent makes no network calls at runtime. Logs record entity types, counts, target app and timings, never content.

## Alternatives rejected

| Option | Why not |
|---|---|
| Browser extension only | Misses desktop apps, which is where a growing share of AI chat happens. Kept as a later shell over the same engine. |
| Block the paste | Stops legitimate work, so users disable it. Redaction lets the work continue without the sensitive values. |
| Rewrite the clipboard at copy time | Breaks legitimate pastes of the same text into a terminal, IDE or `.env` file. |
| Check content with a cloud model, including Claude | Sends the data we are protecting off the machine. That is the leak. Claude is used offline only, to generate adversarial test cases. |
| Network proxy with TLS interception | Needs a trusted root certificate, breaks certificate pinning in desktop apps, and is an enterprise deployment, not a personal tool. |
| A local NER model for names and addresses | spaCy's small and medium English models caught 58% and 74% of names on the dev set and flagged 22% and 8% of benign pastes, reading Indian place names as people. A larger PII model needs PyTorch, about 1 GB, for a gain that was not measured. |
| Realistic fake values instead of placeholders | A fake PAN with a valid checksum can be mistaken for real data downstream. Typed placeholders keep the redaction visible to the user and the model. |

## Consequences

- Pastes through the right-click menu, the Edit menu or drag-and-drop bypass a keyboard hook, and typed text is never checked. These are documented limits, not bugs.
- Browser detection depends on window titles. A tab whose title does not match, or an AI site not on the list, passes through unscanned.
- Windows silently removes a low-level keyboard hook whose callback runs longer than `LowLevelHooksTimeout` (capped at 1000 ms from Windows 10 1709), and the app is not told. The hook callback therefore only recognises the chord and swallows it. Scanning and re-issuing the paste run on a worker thread, and the hook is reinstalled periodically. The re-issued Ctrl+V arrives as injected input, which the hook must ignore to avoid a loop.
- Names with no cue in front of them, such as "lookup failed for Kavya Dhaliwal", are not caught. On the held-out set, name recall is 78.7%, below its 80% gate.
- A bare ten-digit number starting 6 to 9 is redacted as a phone unless a word like invoice, order, PNR or ID comes just before it. A PNR pasted without its label is redacted too; "paste original" is one click, a leaked phone number cannot be recalled.
- Scanning is pure Python with no model, so there is no long inference call to hold the GIL. The adapter evaluation still measures hook callback latency, since a 100 KB paste takes about 200 ms to scan.
- If the scan fails or overruns its budget, the paste goes through with whatever was found so far and the notice says the scan was partial. Blocking the paste would be safer on paper and is the behaviour that gets the tool uninstalled.
- Windows clipboard history and cloud clipboard would otherwise capture both the redacted and the restored text. Everything the agent writes to the clipboard carries the `ExcludeClipboardContentFromMonitorProcessing` format. The user's own original copy may already be in history before the agent sees it.
- The reply on screen still shows placeholders. Restore applies only when text is copied out.
- A global keyboard hook plus clipboard access looks like a keylogger to antivirus heuristics and to a careful user. Open source, no network calls and a small, readable adapter are the answer. Signed releases come later.
