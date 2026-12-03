# ADR-005: Packaging and releasing the macOS agent

Status: Accepted, 2026-12-04, after the app built locally passed its self-test and was installed and checked on macOS 27.2.1: first-run permission prompt, login item, native notices, a redacted paste into Claude Desktop, and an update with the permission granted again without a restart. Builds on [ADR-004](decision-record-macos.md) and mirrors the Windows packaging ([ADR-003](decision-record-packaging.md)).

## Context

Mac users should be able to download the agent from GitHub, install it and forget about it, as on Windows. Three things differ on macOS:

- **Gatekeeper.** An app downloaded from the internet that is not signed with an Apple Developer ID and notarised is blocked on first open. Since macOS 15 the old right-click > Open bypass is gone; the user allows it once in System Settings > Privacy & Security > Open Anyway.
- **Permissions are tied to the code signature.** Accessibility, Input Monitoring and paste access are granted to an app identified by its signature. An ad-hoc signature changes with every build, so macOS may treat each update as a new app and ask again.
- **Notifications need an app bundle.** Run as a script, the agent's notices come from Script Editor, and clicking one opens Script Editor.

## Decision

1. **Unsigned for now.** The app is signed ad hoc (`codesign --sign -`), which Apple silicon requires to run it at all, but not with a Developer ID, and it is not notarised. A Developer ID costs 99 USD a year; it can be added later without changing the app.
2. **PyInstaller app bundle**, `Prompt DLP.app`, bundle ID `io.github.amithchatriki.promptdlp`, with `LSUIElement` so it lives in the menu bar only, not in the Dock or the app switcher.
3. **A disk image**, `PromptDLP-macOS.dmg`, holding the app and a link to Applications to drag it onto. The file name is fixed so the README can link to the latest release's copy.
4. **First run** turns on opening at login (`SMAppService`, macOS 13 and later; macOS itself tells the user a login item was added), shows macOS's own prompts for the keyboard permissions, and reads the pasteboard once so macOS lists the app under paste access. The menu-bar icon has amber bars and its menu names what is missing until everything is allowed. The event tap retries every two seconds, so the agent starts protecting as soon as the permissions are granted, without a restart.
   - On macOS 27 the keyboard permission is **Device Control and Data Access**, which replaced Accessibility. Granting it alone was enough for the event tap, while the Input Monitoring check (`CGPreflightListenEventAccess`) kept reporting it missing and the app was not listed under Input Monitoring. So the keyboard permissions count as granted whenever the tap is running, whatever the separate checks say (checked on 27.2.1, 2026-12-04).
   - No paste-access prompt appeared on first run on 27.2.1, and the app did not report paste access as missing. Whether macOS 27 asks a packaged app at all is still to be seen on a machine where it has never run.
5. **Native notices** through the user notification framework, under the app's own name. Clicking one only dismisses it. If the user turns notifications off for the app, notices fall back to `osascript`.
6. **Releases from GitHub Actions**, a second job beside the Windows one on the same tag: tests, build, ad-hoc signature, a self-test of the built app (engine, target list, menu-bar backend, Apple frameworks), the disk image, and the upload to the same release.
7. **Apple silicon only.** macOS 27 runs only on Apple silicon. Intel Macs on older versions are not built for; a universal build needs a universal Python and can be added if anyone asks.

## Alternatives rejected

| Option | Why not |
|---|---|
| Developer ID and notarisation now | 99 USD a year before anyone has asked for the Mac build. Recorded as the next step instead. |
| A .pkg installer | Needs administrator rights and adds an installer users must trust; dragging an app to Applications is what Mac users expect. |
| py2app | Works, but the Windows build already uses PyInstaller; one tool for both keeps the spec files alike. |
| A login item through a LaunchAgent plist | `SMAppService` is the current API, and macOS lists the item where users look for it (General > Login Items). |

## Consequences

- Every user must allow the app once in System Settings > Privacy & Security > Open Anyway, and grant the keyboard permission. The README walks through it.
- After an update, the keyboard permission stays with the previous build: on macOS 27.2.1 (2026-12-04) the rebuilt app's event tap was refused while the switch still showed on. Removing the app from the list and allowing it again fixed it. The app asks for the permission on every start while the tap is refused, and its menu names the fix. Signing with a Developer ID removes the problem.
- The self-test on the build machine checks that the app's parts are present, not that the event tap works: the build machine has no permissions to grant. The scripted paste test and the manual checklist remain the evidence for that.
