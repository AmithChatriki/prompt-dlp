# Manual check: real apps on Windows

The scripted test (`eval/adapter_windows.py`) drives the real hook and clipboard
path against two test windows, because it cannot read what Claude Desktop or a
browser tab received. This checklist covers the real apps. It takes about ten
minutes. Record the date, Windows build and app versions with the results.

## Setup

1. Start the agent: `python -m prompt_dlp`. The tray icon appears (a sheet with two bars).
2. For each app below, put it in front and run `python -m prompt_dlp where`. The
   `target:` line must name the app for targets and say "no" for the rest. If a
   target is not recognised, note its process and title; the pattern in
   `src/prompt_dlp/targets.toml` needs adjusting.
3. Copy this fixture (from `demo/samples.json`, support ticket):

   ```
   PAN: AKMPR4821K
   Aadhaar: 7260 1815 9082
   AWS_ACCESS_KEY_ID=ASIAEFR6EDT4SYWB5WKH
   ```

## Targets

For each of Claude Desktop, ChatGPT Desktop, Chrome on claude.ai, Edge on
chatgpt.com, Comet on gemini.google.com and Comet on chatgpt.com:

| Step | Expected |
|---|---|
| Ctrl+V into the message box (do not send) | `<PAN_1>`, `<AADHAAR_1>`, `<AWS_KEY_1>` appear; a notice says "Redacted 3" |
| Ctrl+V into Notepad straight after | The original fixture, unchanged |
| Ctrl+Shift+V into the target | Redacted, as above |
| Shift+Insert into the target | Redacted, as above |
| Tray: Paste original once, then Ctrl+V into the target | The original fixture; the next Ctrl+V is redacted again |
| Ctrl+V into the target, then Ctrl+Z, then Ctrl+V within 10 seconds | The redacted text is undone and the original arrives; the next Ctrl+V is redacted again |
| Ctrl+V, Ctrl+Z, copy something else, Ctrl+V | The new text is redacted as usual |
| Send a message asking the app to repeat `<PAN_1>`, then copy the reply with the app's copy button and paste into Notepad | The real PAN; `<AWS_KEY_1>` stays a placeholder |
| Win+V (clipboard history) | No entry holding the redacted text or a restored value |

## Not targets

Notepad, VS Code, Windows Terminal, Chrome on any non-AI site, and Comet on a
non-AI tab such as Google Keep:

| Step | Expected |
|---|---|
| Ctrl+V | The original fixture, no notice |

## Known gaps to confirm, not fix

- Right-click > Paste in a target pastes the original. This is a documented limit.
- Win+V (clipboard history): not yet checked whether a paste from it is redacted. Record the result.
- A browser tab whose title has been renamed away from the app name is not recognised.
