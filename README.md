# Prompt DLP

Prompt DLP removes API keys, passwords and Indian identity numbers from text you paste into AI chat apps, and puts the real values back when you copy the reply out. It runs on your computer, uses no AI model and never connects to the internet.

[![Download for Windows](https://img.shields.io/badge/Download-Windows-1D1C1A?style=for-the-badge)](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-Setup.exe)
[![Download for macOS](https://img.shields.io/badge/Download-macOS-1D1C1A?style=for-the-badge)](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-macOS.dmg)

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
- A notification tells you what was redacted. To paste the original instead, press **Ctrl+Z**, then **Ctrl+V** (on a Mac, **Cmd+Z**, then **Cmd+V**).

Tested on Windows in Claude Desktop, ChatGPT Desktop, and Claude, ChatGPT and Gemini in Edge and Comet. Tested on macOS in Claude Desktop, ChatGPT, Safari and Comet. Chrome is set up on both, and Firefox, Brave, Opera, Vivaldi and Arc on Windows, but these have not been tested by hand.

## Install (Windows)

1. [Download the installer](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-Setup.exe) and run it. No administrator rights are needed.
2. The installer is not code-signed yet, so Windows may show "Windows protected your PC". Choose **More info**, then **Run anyway**.
3. Leave **Start Prompt DLP when I sign in** ticked.

Prompt DLP then runs in the system tray, near the clock. Right-click its icon to pause it, paste the original once, open the log folder or quit. To remove it, use Settings > Apps.

It does not update itself, because it makes no network connections. To update, install a newer release over the old one.

## Install (macOS)

Needs a Mac with Apple silicon and macOS 13 or later.

1. [Download the disk image](https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-macOS.dmg), open it, and drag **Prompt DLP** onto **Applications**.
2. Open Prompt DLP from Applications. The app is not signed with an Apple Developer ID yet, so macOS blocks it the first time. Go to **System Settings > Privacy & Security**, scroll down, and choose **Open Anyway** next to the message about Prompt DLP.
3. macOS asks to let Prompt DLP "control this Mac and access your data". Choose **Open System Settings** and switch Prompt DLP on under **Device Control and Data Access** (called **Accessibility** before macOS 27, where **Input Monitoring** is needed as well). This is how it notices Cmd+V before the app you paste into does.
4. If macOS asks whether Prompt DLP may paste from other apps, choose **Always Allow**. It reads the clipboard only when you paste into an AI app, and when you copy out of one.
5. Allow notifications, so you can see what was redacted.

Prompt DLP then runs in the menu bar and opens at login. Its icon has amber bars, and its menu says what is missing, until everything it needs is allowed. It starts checking pastes as soon as it is, without a restart.

After installing a newer release, macOS keeps the old permission for the old build: Prompt DLP's menu says Device Control and Data Access is missing even though its switch is on. Remove Prompt DLP from that list with the **−** button, then allow it again when asked. This stops once the app is signed with a Developer ID.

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

On Windows 11 and on macOS 27, a scripted test pasted 514 times into a test target and a non-target window: every paste went to the right place, the clipboard was restored every time, and the original text never reached the target. The full results are in [eval/results](eval/results/).

## Limitations

- Names are only recognised after a cue such as "customer name", "Mr" or "Dear". About one name in five is missed, including names in a spreadsheet column.
- Short passwords with no keyword such as "password" nearby are missed.
- Only keyboard pastes are checked (Ctrl+V, Ctrl+Shift+V and Shift+Insert on Windows; Cmd+V, Cmd+Shift+V and Cmd+Option+Shift+V on macOS). Right-click paste, the Edit menu, drag-and-drop, pasting from clipboard history (Spotlight on macOS) and typed text are not.
- On macOS, the keys are recognised by their position on a US keyboard, so layouts that move V or Z, such as Dvorak, are not handled yet. A reply copied from an AI app while another app is in front does not get its values put back.
- Browser tabs are recognised by their window title, so a conversation renamed to something without "Claude", "ChatGPT" or "Gemini" in it is missed. Comet is checked by the tab's address instead.
- The evaluation set is generated from templates. Real pastes are messier, so treat the numbers above as a best case.

## Privacy

- Everything happens on your computer. There is no model, no server and no telemetry.
- The placeholder-to-value map is kept in memory only and expires after 30 minutes.
- Text written to the clipboard by Prompt DLP is kept out of clipboard history and cloud sync: Windows clipboard history, and on macOS, Spotlight's clipboard history and Universal Clipboard.
- The log records the types and counts of what was redacted, never the text.

## Build from source

Needs Python 3.11 or later.

```
python -m venv .venv
.venv\Scripts\activate             # macOS: source .venv/bin/activate
pip install -e ".[dev,windows]"        # macOS: ".[dev,macos]"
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

On macOS, the terminal you run the agent or the paste test from needs Accessibility and Input Monitoring.

Pushing a tag such as `v0.2.0` builds both on GitHub Actions and publishes them as a release.

## Design documents

- [Decision record](docs/decision-record.md): why paste-time redaction, on-device, with placeholders
- [Threat model](docs/threat-model.md): what it protects against, and what it does not
- [Evaluation design](docs/evaluation.md): how detection is measured
- [Windows agent](docs/decision-record-windows.md) and [packaging](docs/decision-record-packaging.md)
- [macOS agent](docs/decision-record-macos.md) and [packaging](docs/decision-record-macos-packaging.md)

## License

MIT. See [LICENSE](LICENSE).
