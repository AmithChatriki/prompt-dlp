# Manual check: real apps on macOS

The scripted test (`eval/adapter_macos.py`) drives the real event tap and
pasteboard path against two test windows, because it cannot read what Claude
Desktop or a browser tab received. This checklist covers the real apps. It
takes about fifteen minutes. Record the date, macOS version and app versions
with the results.

## Setup

1. Run from a terminal that has Accessibility and Input Monitoring (System
   Settings > Privacy & Security). macOS grants them to the terminal app.
2. Start the agent: `python -m prompt_dlp`. The menu-bar icon appears (a sheet
   with two bars; amber bars mean a permission is missing, and the menu says which).
   Notices appear as coming from Script Editor while the agent runs as a script.
3. Copy this fixture (from `demo/samples.json`, support ticket):

   ```
   PAN: AKMPR4821K
   Aadhaar: 7260 1815 9082
   AWS_ACCESS_KEY_ID=ASIAEFR6EDT4SYWB5WKH
   ```

## Targets

For each of Claude Desktop, ChatGPT Desktop, Safari on claude.ai, Safari on
chatgpt.com and Comet on gemini.google.com:

| Step | Expected |
|---|---|
| Cmd+V into the message box (do not send) | `<PAN_1>`, `<AADHAAR_1>`, `<AWS_KEY_1>` appear; a notice says "Redacted 3" |
| Cmd+V into Notes straight after | The original fixture, unchanged |
| Cmd+Shift+V into the target | Redacted, as above |
| Cmd+Option+Shift+V into the target | Redacted, as above |
| Menu bar: Paste original once, then Cmd+V into the target | The original fixture; the next Cmd+V is redacted again |
| Cmd+V into the target, then Cmd+Z, then Cmd+V within 10 seconds | The redacted text is undone and the original arrives; the next Cmd+V is redacted again |
| Cmd+V, Cmd+Z, copy something else, Cmd+V | The new text is redacted as usual |
| Send a message asking the app to repeat `<PAN_1>`, then copy the reply with the app's copy button and paste into Notes | The real PAN; `<AWS_KEY_1>` stays a placeholder |
| Spotlight clipboard history (Cmd+Space, then Cmd+4) | Note whether an entry holds the redacted text or a restored value. This records whether Spotlight honours the concealed marker. |

## Not targets

Notes, TextEdit, Terminal, Safari on a non-AI site, and Comet on a non-AI tab:

| Step | Expected |
|---|---|
| Cmd+V | The original fixture, no notice |

## Known gaps to confirm, not fix

- Edit > Paste, right-click > Paste and picking an entry from Spotlight's clipboard history paste the original. Only keyboard pastes are checked.
- A copy made by a target app while another app is in front is not restored (ADR-004, decision 6).
- On a layout that moves V or Z, the key labelled V may not be the one the agent watches.
