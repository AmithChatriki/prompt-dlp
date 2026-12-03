# How Prompt DLP works

For what it does and how to install it, see the [README](README.md).

## How it works

1. A keyboard hook (Windows) or event tap (macOS) holds back a paste shortcut when an AI chat app is in front.
2. The clipboard text is scanned. If nothing is found, the paste goes through untouched.
3. Otherwise the clipboard is swapped for the redacted text, the paste is sent on, and the original clipboard is put back once the app has read it. The app's read is detected, not guessed: Windows asks for the text through delayed rendering, macOS through a lazy pasteboard item.
4. Each value gets a typed placeholder such as `<PAN_1>`. When text containing placeholders is copied out of an AI app, the real values are put back, except keys and passwords.

The engine is pure Python with no dependencies and no model. The OS adapters are thin and share one target list, [`src/prompt_dlp/targets.toml`](src/prompt_dlp/targets.toml).

## Detection

Patterns plus each identifier's own checksum (Verhoeff for Aadhaar, Luhn for cards, the GSTIN check character), so a random 12-digit order number is not mistaken for an Aadhaar. Before matching, text is normalised: full-width characters, values broken up with spaces or dashes, and values wrapped across two lines are caught. Names need a cue ("Customer name", "Mr", "Dear"); addresses are anchored on the PIN code.

## How well it works

### Detection

Measured on 628 held-out pastes that the rules were never tuned on. A value only counts as caught if every character of it is redacted.

| Measure | Result |
|---|---|
| Pastes with sensitive data where something got through | 10.1% (29 of 287) |
| Ordinary text redacted by mistake | 0 of 232 pastes |
| Look-alikes redacted by mistake (order numbers, hashes, test cards) | 3 of 109 pastes |
| Values caught when obfuscated or wrapped across lines | 98% and 94% |
| Scan time for a 10 KB paste | about 10 ms |

The evaluation set is generated from templates. Real pastes are messier, so treat these numbers as a best case.

### Speed

Measured in the scripted paste test below.

| | Windows 11 | macOS 27 |
|---|---|---|
| Extra time a redacted paste takes, p95 | 37 ms | 55 ms |
| Extra time when there is nothing to redact | about 10 ms | none measurable |
| A 100 KB paste, from Ctrl+V or Cmd+V to text in the window | 173 ms | 154 ms |
| Keyboard check per keystroke, p99 | 0.17 ms | 0.93 ms |

Pastes into apps with no AI chat target, such as Notepad, Notes or a terminal, are never held. In a browser the tab is checked first; reading Safari's tab address takes about 13 ms. On Windows, about 2 in 100 redacted pastes took about a second, because another program, usually Windows clipboard history, held the clipboard at that moment and the agent waited and sent the paste again. This did not happen on macOS.

### Paste test

On Windows 11 and on macOS 27, a scripted test pasted 514 times into a test target and a non-target window: every paste went to the right place, the clipboard was restored every time, and the original text never reached the target. Full results are in [eval/results](eval/results/).

## Tested apps

| | Windows 11 | macOS 27 |
|---|---|---|
| Desktop apps | Claude, ChatGPT | Claude, ChatGPT |
| Browsers, tested by hand | Edge, Comet | Safari, Comet |
| Browsers, set up but not tested by hand | Chrome, Firefox, Brave, Opera, Vivaldi, Arc | Chrome |

Browser tabs are matched by window title, except Comet on Windows and Safari on macOS, which are matched by the tab's address because their titles do not reliably name the site.

## Limitations in detail

- Names without a cue are missed: about one name in five, including names in a spreadsheet column.
- Short passwords with no keyword such as "password" nearby are missed.
- Checked shortcuts: Ctrl+V, Ctrl+Shift+V and Shift+Insert on Windows; Cmd+V, Cmd+Shift+V and Cmd+Option+Shift+V on macOS. Right-click paste, the Edit menu, drag-and-drop, clipboard history (Spotlight on macOS) and typed text are not checked.
- On macOS, keys are recognised by their position on a US keyboard, so layouts that move V or Z, such as Dvorak, are not handled yet.
- On macOS, a reply copied from an AI app while another app is in front does not get its values put back.
- Both apps are unsigned. Windows shows SmartScreen on first run; macOS needs Open Anyway, and may need its permission granted again after an update.

## Build from source

Needs Python 3.11 or later.

```
python -m venv .venv
.venv\Scripts\activate             # macOS: source .venv/bin/activate
pip install -e ".[dev,windows]"    # macOS: ".[dev,macos]"
pytest
```

| Task | Command |
|---|---|
| Run the agent | `python -m prompt_dlp` |
| Show what the agent sees for the window in front | `python -m prompt_dlp where` |
| Run the held-out evaluation | `python eval/harness.py` |
| Run the paste test | `python eval/adapter_windows.py` or `python eval/adapter_macos.py` |
| Build the Windows installer (needs Inno Setup 6) | `powershell -ExecutionPolicy Bypass -File packaging\build.ps1` |
| Build the macOS app and disk image | `bash packaging/build_macos.sh` |

On macOS, the terminal you run the agent or the paste test from needs Device Control and Data Access (Accessibility before macOS 27).

Pushing a tag such as `v0.2.0` builds both on GitHub Actions and publishes them as a release.

## Design documents

- [Decision record](docs/decision-record.md): why paste-time redaction, on-device, with placeholders
- [Threat model](docs/threat-model.md): what it protects against, and what it does not
- [Evaluation design](docs/evaluation.md): how detection is measured
- [Windows agent](docs/decision-record-windows.md) and [packaging](docs/decision-record-packaging.md)
- [macOS agent](docs/decision-record-macos.md) and [packaging](docs/decision-record-macos-packaging.md)
- Manual checklists: [Windows](docs/windows-manual-check.md), [macOS](docs/macos-manual-check.md)
