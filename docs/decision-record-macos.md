# ADR-004: The macOS paste agent

Status: Accepted, 2026-12-04, after the scripted paste test ([results](../eval/results/adapter-macos.md)) and the manual check ([checklist](macos-manual-check.md)) passed on macOS 27.2.1: Claude Desktop, ChatGPT Desktop, Safari and Comet, with copy-out, undo-then-paste and Spotlight clipboard history checked. Builds on [ADR-001](decision-record.md) and follows the shape of the Windows agent ([ADR-002](decision-record-windows.md)).

## Context

The agent's job is the same on macOS: hold back a paste into a listed AI app, put redacted text on the clipboard, let the paste through, restore the clipboard, and put real values back on copy-out. The engine, the target list and the agent logic are shared; only the adapter (`src/prompt_dlp/platform/macos/`) is new. The four risks from ADR-002 carry over, with macOS-specific forms:

- **Restoring at the wrong moment.** The same leak-or-redact-the-next-paste trade-off.
- **Rich formats.** Text copied from a browser or Pages also sits on the pasteboard as HTML and RTF.
- **The event tap being disabled.** macOS turns off an event tap whose callback is too slow and sends it a `kCGEventTapDisabledByTimeout` event.
- **Permissions.** Unlike Windows, macOS will not let an app see or change other apps' keystrokes until the user grants it in System Settings. An agent that silently lacks a permission protects nothing.
- **Paste privacy.** Since macOS 15.4 the general pasteboard defaults to asking the user whenever an app reads it in code rather than through a paste the user made (`NSPasteboard.AccessBehavior.default`). The agent reads the clipboard on every paste it checks, on every restore and on every copy-out, so without "Always Allow" each of those would raise an alert. The development machine runs macOS 27.2.1, where this is assumed to be on.

## Decision

1. **Event tap.** A `CGEventTap` on the session, in active (filtering) mode, for key-down events only. The callback recognises a paste chord (Cmd+V, Cmd+Shift+V, Cmd+Option+Shift+V) by the key's physical code, reads the frontmost app's bundle ID, and swallows the chord if that app has any target. The worker then reads the window title (or the tab's address) and pastes unchanged if the window is not a target. The callback makes no accessibility calls, because a hung app can stall one, and does not ask which character the key types in the user's layout, because that call is allowed only on the main thread: from the tap thread macOS stops the process. Scanning never happens in the callback. On `kCGEventTapDisabledByTimeout` or `ByUserInput` the tap is re-enabled at once and the event is logged.
2. **Our own keystrokes are tagged.** The re-issued paste carries a marker in the event's `kCGEventSourceUserData` field and the tap skips only that, the same rule as `dwExtraInfo` on Windows.
3. **Swap with lazy data.** The worker copies every pasteboard item and type, clears the pasteboard, and writes one item that promises plain text through an `NSPasteboardItemDataProvider` instead of supplying it. When the target app reads the paste, macOS calls the provider, which hands over the redacted text. That call is the macOS equivalent of `WM_RENDERFORMAT`: it says the paste has been read. The original items are restored 150 ms after that, or after 1 second if the app never asks. Only plain text is offered, so an app cannot pick up the original HTML. If the pasteboard's `changeCount` moved for another reason during the swap, it is not restored.
4. **Nothing found, nothing touched.** Same as Windows.
5. **Kept out of history and other devices.** Every write first calls `prepareForNewContents(with: .currentHostOnly)`, which keeps it off Universal Clipboard, and adds the `org.nspasteboard.ConcealedType` and `org.nspasteboard.TransientType` markers, which clipboard managers that follow the nspasteboard.org convention skip.
6. **Copy-out by polling.** macOS has no clipboard-change notification, so the agent checks `NSPasteboard.changeCount` every 250 ms. It acts when the frontmost app at the time of the change is a target. This is weaker than Windows, which reports the app that owns the clipboard: a copy made by a target app in the background is missed, and real values are not restored for it.
7. **Paste original: undo, then paste again.** Cmd+Z, then Cmd+V, with the same time windows and SHA-256 check as ADR-002.
8. **Browser tabs.** Window titles come from the Accessibility API (the focused window's `AXTitle`), which needs no extra permission beyond the one the event tap already requires. For browsers whose title does not follow the tab, the address is read from the web area's `AXURL`, found in advance and cached, as on Windows.
   - **Safari** (`com.apple.Safari`): the window title is the page's own title, which does not always name the site (claude.ai's sign-in page is "Sign in or create an account | Claude.ai"). Safari is matched on the address instead, read from `AXURL` in 25 ms the first time and 13 ms after that (checked 2026-12-03).
   - **Comet** (`ai.perplexity.comet`): unlike on Windows, the window title follows the active tab ("Google Gemini - Comet - Life"), so it is matched by title. Its address could not be read, which the title makes unnecessary.
   - **Chrome** (`com.google.Chrome`): the window title follows the active tab, so the title rule applies as on Windows. Chrome builds its accessibility tree only when an assistive app asks for it, so an address lookup, if ever needed, is slow the first time. Chrome is listed but not tested by hand, the same status as Chrome on Windows.
9. **Target list.** `targets.toml` gains macOS entries keyed by bundle ID (for example `com.anthropic.claudefordesktop`), next to the Windows executable names. `python -m prompt_dlp where` prints the bundle ID and title for the window in front, so every entry is checked on a real Mac rather than guessed.
10. **Three permissions, checked at start and shown.** Accessibility (`AXIsProcessTrusted`), Input Monitoring (`CGPreflightListenEventAccess`), and paste access set to Always Allow (`NSPasteboard.general.accessBehavior`). On first run the agent reads the clipboard once on purpose, so that macOS lists it under paste access, then walks the user through the three settings. If any is missing, the menu-bar icon shows a warning and the menu opens the right System Settings pane. It never claims to be protecting while it cannot.
11. **When the clipboard cannot be read, the paste goes through.** If paste access is denied, a paste into a target is passed on unchanged and the notice says it was not checked and why. This is ADR-001's rule for a failed scan: blocking would be safer on paper and is the behaviour that gets the tool uninstalled.
12. **Menu-bar app** with `pystray` and AppKit on the main thread. The main thread must keep running: it is where macOS asks the provider for the promised text. Notices go through `osascript` while the agent runs as a script, and macOS shows them as coming from Script Editor; the packaged app will use the user notification API, which needs an app bundle.

## Alternatives rejected

| Option | Why not |
|---|---|
| Listen-only event tap | Cannot swallow the paste, so the original would reach the app before the swap. |
| Restore after a fixed delay | Same reasons as on Windows; the lazy provider reports the actual read. |
| Read titles with `CGWindowListCopyWindowInfo` | Window titles there need the Screen Recording permission, a third and more alarming prompt. |
| Read browser addresses with AppleScript | Needs a separate Automation permission per browser, and not every browser supports it. |
| Post the re-issued paste with `CGEventPostToPid` | Avoids a focus race but is ignored by some apps; posting to the session is the documented path. To be measured, not assumed. |

## Consequences

- The user must grant Accessibility (and on recent macOS, Input Monitoring) to the app, once. If the app's code signature changes between versions, macOS may ask again; signing every release with the same Developer ID avoids that (see the open question below).
- Copy-out from an app in the background is missed (decision 6).
- Pasting from Spotlight's clipboard history is not checked: Spotlight inserts the text itself, so no Cmd+V reaches the target (seen 2026-12-04).
- Paste and undo are recognised by key position, as on a US keyboard. On a layout that moves V or Z, such as Dvorak or AZERTY, the key labelled V may not be the one the agent watches. Fixing this means looking up the layout's key codes on the main thread when the layout changes.
- In the scripted paste test on macOS 27.2.1 (2026-12-03), 514 of 514 pastes were routed correctly with the pasteboard restored each time and no leak. All 173 redacted pastes were read within 5 ms (p95) of the paste being sent; none needed re-sending, and nothing read the promised text before the paste. Tap callback 0.93 ms at p99; added paste delay 55 ms at p95; the tap was never disabled ([results](../eval/results/adapter-macos.md)).
- Setting up takes three trips to System Settings, more than on Windows, where none are needed. A user who skips paste access gets a warning icon and an unchecked paste, not a broken app.
- macOS clipboard managers are not obliged to honour the nspasteboard.org markers. Spotlight's clipboard history does (checked on macOS 27.2.1); third-party managers must be checked one by one. The user's own copies are recorded as usual: the agent cannot keep what the user copied out of a history.
- None of this code runs in the Linux build environment. A scripted paste test (`eval/adapter_macos.py`, the same shape as the Windows one) and a manual checklist are the evidence that it works.

## To verify on a real Mac before acceptance

1. That a lazy pasteboard provider is called when Claude Desktop, ChatGPT Desktop and the browsers paste, and not ahead of time. Confirmed for a Tk window in the scripted test; real apps are in the manual check.
2. Which apps read the pasteboard twice, and how far apart.
3. Bundle IDs and window titles for every target, from `where`.
4. Whether Chromium browsers expose `AXURL` on the web area, and how long finding it takes.
5. ~~Whether Spotlight's clipboard history skips content marked concealed.~~ It does, on macOS 27.2.1 (2026-12-04): after a redacted paste into Claude Desktop, the history listed the user's own copy of the text but neither the redacted promise nor the restored original.
6. ~~Event tap callback time at p99, and whether the tap is ever disabled for timeout during the soak test.~~ 0.93 ms, never disabled in a 500-paste soak.
7. Which operations raise the paste alert: reading `changeCount`, checking types with the `detect` methods, writing, and the lazy provider being asked for data.
8. ~~Comet's bundle ID, and whether its window title follows the tab on macOS.~~ Checked with `where` on 2026-12-03, as were Claude Desktop (`com.anthropic.claudefordesktop`), ChatGPT (`com.openai.codex`) and Safari.

## Open question

**Signing.** Distributing a Mac app that people can open without a scary warning, and that keeps its permissions across updates, needs an Apple Developer ID (99 USD a year) and notarisation. Without it, users have to allow the app in System Settings > Privacy & Security on first open, and may have to re-grant Accessibility after each update. This only affects packaging, not the adapter, so it can be decided later.
