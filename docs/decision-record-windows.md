# ADR-002: The Windows paste agent

Status: Accepted, 2026-12-03, after the scripted paste test passed on Windows 11 ([results](../eval/results/adapter-windows.md)). Builds on [ADR-001](decision-record.md).

## Context

ADR-001 fixes what happens on a paste: intercept the chord in a listed AI app, swap in redacted text, let the paste through, put the original back. On Windows four things can go wrong in that sequence:

- **Restoring at the wrong moment.** Restore before the app reads the clipboard and it pastes the original, which is the leak the product exists to stop. Restore late and the user's next paste elsewhere gets redacted text.
- **Rich formats.** Text copied from a browser or Office also sits on the clipboard as HTML and RTF. An app that prefers HTML would paste the unredacted HTML even if the plain text was swapped.
- **The hook being dropped.** Windows removes a low-level keyboard hook whose callback runs past `LowLevelHooksTimeout`, without telling the app.
- **Our own clipboard writes** look like the user copying, and would trigger the copy-out path.

## Decision

1. **Hook.** A `WH_KEYBOARD_LL` hook on a dedicated thread with its own message loop. The callback only recognises a paste chord (Ctrl+V, Ctrl+Shift+V, Shift+Insert), reads the foreground window's process name and title, and swallows the chord if the window is a target. Titles are read with `InternalGetWindowText`, which does not send a message to the window, so a hung app cannot stall the callback. Process names are cached per process ID. Scanning never happens in the callback. The hook is reinstalled every 60 seconds.
2. **Our own keystrokes are tagged, not all injected input.** The re-issued paste carries a marker in `dwExtraInfo` and the hook skips only that. Pastes injected by other tools (AutoHotkey, remote-desktop clients) are still checked.
3. **Swap with delayed rendering.** A worker thread copies every memory-based clipboard format, empties the clipboard, and offers plain text only, rendered on request (`SetClipboardData` with no data). It re-issues the user's chord. When the app asks for the text, Windows sends `WM_RENDERFORMAT` and the agent hands over the redacted text. The original formats are restored 150 ms after that, or after 1 second if the app never asks. Because only plain text is offered, an app cannot pick up the original HTML. If the clipboard changed during the swap (the user copied something new), it is not restored.
4. **Nothing found, nothing touched.** If the scan finds nothing, the chord is re-issued and the clipboard is never modified.
5. **Every write is kept out of clipboard history and cloud sync**, with `ExcludeClipboardContentFromMonitorProcessing` plus `CanIncludeInClipboardHistory` and `CanUploadToCloudClipboard` set to 0. Our writes are recorded by clipboard sequence number, so the copy-out path ignores them.
6. **Copy-out** listens with `AddClipboardFormatListener`. It acts when the process that owns the new clipboard content is a target, which covers the app's own copy button, not just Ctrl+C.
7. **Paste original: undo, then paste again.** After a redacted paste the notice says "press Ctrl+Z, then Ctrl+V". Ctrl+Z in the same window within 60 seconds of the redacted paste, then Ctrl+V within 10 seconds of the undo, pastes the original once. The hook sees Ctrl+Z but does not swallow it, so the app undoes as usual. The bypass applies only if the clipboard still holds the text that was redacted: the agent keeps a SHA-256 hash of it in memory, never the text, so undoing and then pasting something new is still redacted. The tray menu's "Paste original once" stays as a fallback. A dedicated chord was rejected because Ctrl+Alt+V is AltGr+V on many keyboard layouts and Ctrl+Shift+V is already "paste as plain text" in browsers; a button on the notice needs the WinRT notification API and takes focus away from the chat box.
8. **Tray app** with `pystray` and `Pillow`: status icon, Pause, Paste original once, Quit, and the notices. Neither makes network calls.
9. **One target list** (`src/prompt_dlp/targets.toml`) shared with the future macOS adapter: desktop apps by process name, browser tabs by process name plus a title pattern. `python -m prompt_dlp where` prints what the agent sees for the window in front, so the patterns can be checked against real apps.

## Alternatives rejected

| Option | Why not |
|---|---|
| Restore after a fixed delay | Too short leaks the original into a slow app. Too long redacts the next paste somewhere else. Delayed rendering reports the actual read. |
| Swap only the plain-text format, leave HTML and RTF | A browser or rich editor pastes the HTML, which still holds the original values. |
| Skip all injected input | Pastes from automation tools and remote-desktop clients would bypass scanning. |
| Read the window title with `GetWindowText` | Sends `WM_GETTEXT` to the window; a hung target would block the hook callback past its timeout. |

## Consequences

- After a redacted paste the clipboard is restored from a copy. Formats held as GDI handles (old-style bitmaps, metafiles) are not copied; `CF_DIB` images are. An app that supplied delayed formats loses ownership of the clipboard.
- About 2% of redacted pastes are not read the first time: the agent sends the paste, the clipboard was free a moment before, and the window never asks for the text. The likely cause is a program that watches the clipboard opening it just as the window tries to; in the final soak test Explorer, which runs Windows clipboard history, held the clipboard just before 3 of 173 redacted pastes, and 4 were not read first time. Two mitigations: the agent waits until the clipboard is free before sending the paste, and if the window has not asked for the text within a second it sends the paste once more. With delayed rendering an app cannot get the text without asking, so the second paste cannot double the first, unless an app takes longer than a second to respond to a paste. In the final soak all 4 misses were recovered this way, at the cost of a one-second delay for those pastes.
- An app that reads the clipboard twice, more than 150 ms apart, gets the original on the second read. The adapter test measures whether real targets do this.
- Browser tabs are recognised by window title in Chrome, Edge and most browsers (Edge checked 2026-12-03). Comet keeps a fixed window title, so for Comet the agent reads the active tab's address through UI Automation and matches the site (claude.ai, chatgpt.com, gemini.google.com). Every Ctrl+V into Comet is held back for that lookup. Finding the address bar took 91 to 546 ms in testing (the slow end is the first lookup, while Comet switches its accessibility support on), so it is found in the background when a Comet window comes to the front and kept. Reading a kept address bar took under 1 ms, which is the delay a paste into Comet actually pays. If the address cannot be read, the agent falls back to the title. Reading through UI Automation switches on Comet's accessibility support, which costs it some memory. The address is never logged.
- The agent only sees keyboard pastes. Right-click, the Edit menu and drag-and-drop bypass it, as ADR-001 records.
- None of the Win32 code can run in the Linux build environment. The scripted paste test (`eval/adapter_windows.py`) and the manual checklist ([windows-manual-check.md](windows-manual-check.md)) are the evidence that it works.
