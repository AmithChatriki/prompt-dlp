# Prompt DLP

Prompt DLP removes API keys, passwords and Indian identity numbers from text you paste into AI chat apps, and puts the real values back when you copy the reply out. It runs on your computer, uses no AI model and never connects to the internet.

[![Download for Windows](https://img.shields.io/badge/Download-Windows-1D1C1A?style=for-the-badge)](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-Setup.exe)
![macOS: coming soon](https://img.shields.io/badge/macOS-coming%20soon-D9A030?style=for-the-badge)

## What it does

You copy a support ticket and paste it into Claude:

```
Customer name: Priya Raghavan
PAN: AKMPR4821K
Aadhaar: 7260 1815 9082
AWS_SECRET_ACCESS_KEY=/hBKqFYY/kv5ZJr3J1TWDtkwtDDb+xHKas1VOqg6
```

Claude receives:

```
Customer name: <PERSON_1>
PAN: <PAN_1>
Aadhaar: <AADHAAR_1>
AWS_SECRET_ACCESS_KEY=<AWS_SECRET_1>
```

- Only pastes into AI chat apps are changed. Pasting into Notepad, a terminal or an IDE works as normal.
- When you copy Claude's reply out, `<PAN_1>` turns back into the real PAN. Keys and passwords stay as placeholders: the model never needs them.
- A notification tells you what was redacted. To paste the original instead, press **Ctrl+Z**, then **Ctrl+V**.

Tested in Claude Desktop, ChatGPT Desktop, and Claude, ChatGPT and Gemini in Edge and Comet. Chrome, Firefox, Brave, Opera, Vivaldi and Arc are set up the same way as Edge but have not been tested by hand.

## Install (Windows)

1. [Download the installer](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-Setup.exe) and run it. No administrator rights are needed.
2. The installer is not code-signed yet, so Windows may show "Windows protected your PC". Choose **More info**, then **Run anyway**.
3. Leave **Start Prompt DLP when I sign in** ticked.

Prompt DLP then runs in the system tray, near the clock. Right-click its icon to pause it, paste the original once, open the log folder or quit. To remove it, use Settings > Apps.

It does not update itself, because it makes no network connections. To update, install a newer release over the old one.

## What it detects

| Group | Types |
|---|---|
| Indian identifiers | Aadhaar, PAN, GSTIN, IFSC, UPI ID, mobile numbers |
| Payment | Card numbers |
| Credentials | AWS access keys and secrets, Anthropic, OpenAI, GitHub and Slack tokens, private keys, JWTs, database connection strings, passwords |
| Personal | Email addresses, names, Indian postal addresses |

Detection uses patterns plus each identifier's own checksum (Verhoeff for Aadhaar, Luhn for cards, the GSTIN check character), so a random 12-digit order number is not mistaken for an Aadhaar. It also catches values written in full-width characters, broken up with spaces or dashes, or wrapped across two lines.

## How well it works

Measured on 628 held-out pastes that the rules were never tuned on. A value only counts as caught if every character of it is redacted.

| Measure | Result |
|---|---|
| Pastes with sensitive data where something got through | 10.1% (29 of 287) |
| Ordinary text redacted by mistake | 0 of 232 pastes |
| Look-alikes redacted by mistake (order numbers, hashes, test cards) | 3 of 109 pastes |
| Values caught when obfuscated or wrapped across lines | 98% and 94% |
| Scan time for a 10 KB paste | about 10 ms |

On Windows 11, a scripted test pasted 514 times into a test target and a non-target window: every paste went to the right place, the clipboard was restored every time, and the original text never reached the target. The full results are in [eval/results](eval/results/).

## Limitations

- Names are only recognised after a cue such as "customer name", "Mr" or "Dear". About one name in five is missed, including names in a spreadsheet column.
- Short passwords with no keyword such as "password" nearby are missed.
- Only keyboard pastes are checked (Ctrl+V, Ctrl+Shift+V, Shift+Insert). Right-click paste, drag-and-drop and typed text are not.
- Browser tabs are recognised by their window title, so a conversation renamed to something without "Claude", "ChatGPT" or "Gemini" in it is missed. Comet is checked by the tab's address instead.
- The evaluation set is generated from templates. Real pastes are messier, so treat the numbers above as a best case.

## Privacy

- Everything happens on your computer. There is no model, no server and no telemetry.
- The placeholder-to-value map is kept in memory only and expires after 30 minutes.
- Text written to the clipboard by Prompt DLP is kept out of Windows clipboard history and cloud sync.
- The log records the types and counts of what was redacted, never the text.

## Build from source

Needs Python 3.11 or later.

```
python -m venv .venv
.venv\Scripts\activate             # macOS: source .venv/bin/activate
pip install -e ".[dev,windows]"
pytest
```

| Task | Command |
|---|---|
| Run the agent (Windows) | `python -m prompt_dlp` |
| Show what the agent sees for the window in front | `python -m prompt_dlp where` |
| Run the held-out evaluation | `python eval/harness.py` |
| Run the Windows paste test | `python eval/adapter_windows.py` |
| Build the installer (needs Inno Setup 6) | `powershell -ExecutionPolicy Bypass -File packaging\build.ps1` |

Pushing a tag such as `v0.1.0` builds the installer on GitHub Actions and publishes it as a release.

## Design documents

- [Decision record](docs/decision-record.md): why paste-time redaction, on-device, with placeholders
- [Threat model](docs/threat-model.md): what it protects against, and what it does not
- [Evaluation design](docs/evaluation.md): how detection is measured
- [Windows agent](docs/decision-record-windows.md) and [packaging](docs/decision-record-packaging.md)

## License

MIT. See [LICENSE](LICENSE).
