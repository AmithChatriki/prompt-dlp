# Prompt DLP

Prompt DLP removes API keys, passwords and Indian identity numbers from text you paste into AI chat apps, and puts the real values back when you copy the reply out. It runs on your computer, uses no AI model and never connects to the internet.

<p align="center">
  <a href="https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-Setup.exe"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/download-windows-dark.svg"><img src="docs/assets/download-windows.svg" alt="Download for Windows" width="272" height="60"></picture></a>
  &nbsp;
  <a href="https://github.com/AmithChatriki/prompt-dlp/releases/latest/download/PromptDLP-macOS.dmg"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/download-macos-dark.svg"><img src="docs/assets/download-macos.svg" alt="Download for macOS" width="272" height="60"></picture></a>
</p>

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

- You will not notice it: a redacted paste lands at most about 55 ms later than a normal one, under the tenth of a second where a delay starts to show.
- Only pastes into Claude, ChatGPT and Gemini are changed, in their desktop apps and in the browser. Pasting anywhere else works as normal.
- When you copy the reply out, `<PAN_1>` turns back into the real PAN. Keys and passwords stay as placeholders: the model never needs them.
- A notification tells you what was redacted. To paste the original instead, press **Ctrl+Z**, then **Ctrl+V** (on a Mac, **Cmd+Z**, then **Cmd+V**).

## Install (Windows)

1. Download the installer with the button above and run it. No administrator rights are needed.
2. If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. The installer is not code-signed yet.
3. Leave **Start Prompt DLP when I sign in** ticked.

Prompt DLP runs in the system tray. Right-click its icon to pause it or quit. To update, install a newer release over the old one; to remove it, use Settings > Apps.

## Install (macOS)

Needs a Mac with Apple silicon and macOS 13 or later.

1. Download the disk image with the button above, open it, and drag **Prompt DLP** onto **Applications**.
2. Open Prompt DLP. The first time, macOS blocks it because it is not signed with an Apple Developer ID yet: go to **System Settings > Privacy & Security** and choose **Open Anyway**.
3. When macOS asks to let Prompt DLP control this Mac, allow it under **Device Control and Data Access** (**Accessibility** before macOS 27).
4. If macOS asks whether it may paste from other apps, choose **Always Allow**. Allow notifications too.

Prompt DLP runs in the menu bar and opens at login. Until it has everything it needs, its icon has amber bars and its menu says what is missing.

After an update, macOS may keep the permission for the old version. If the menu says Device Control and Data Access is missing while its switch is on, remove Prompt DLP from that list with **−** and allow it again.

## What it detects

| Group | Types |
|---|---|
| Indian identifiers | Aadhaar, PAN, GSTIN, IFSC, UPI ID, mobile numbers |
| Payment | Card numbers |
| Credentials | AWS access keys and secrets, Anthropic, OpenAI, GitHub and Slack tokens, private keys, JWTs, database connection strings, passwords |
| Personal | Email addresses, names, Indian postal addresses |

## Limitations

- In about one paste in ten with sensitive data, something still gets through: for example a name with no cue such as "Customer name" or "Dear" in front of it, or a short password with no keyword nearby.
- Only keyboard pastes are checked. Right-click paste, the Edit menu, drag-and-drop and clipboard history are not.
- A browser conversation renamed to something without "Claude", "ChatGPT" or "Gemini" in its title may be missed.

## Privacy

- Everything happens on your computer: no model, no server, no telemetry.
- Real values are kept in memory only, for 30 minutes.
- What Prompt DLP puts on the clipboard is kept out of clipboard history and cloud sync.
- The log records what kinds of values were redacted, never the text.

## Technical details

How it works, how accurate it is, which apps it was tested in, how to build it, and the design decisions behind it: [HOW-IT-WORKS.md](HOW-IT-WORKS.md).

## License

MIT. See [LICENSE](LICENSE).
