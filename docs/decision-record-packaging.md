# ADR-003: Packaging and releasing the Windows agent

Status: Proposed, 2026-12-03. Builds on [ADR-002](decision-record-windows.md).

## Context

Users should be able to download the agent from GitHub, install it, and forget about it: no Python, no terminal, running from sign-in. The agent installs a global keyboard hook and reads the clipboard, which antivirus heuristics and Windows SmartScreen treat with suspicion, and it makes no network calls by design (threat T15), which rules out a built-in updater.

## Decision

1. **PyInstaller, folder build, no console.** The app ships as a folder with `prompt-dlp.exe` and its bundled Python. A single packed .exe unpacks itself on every start, which is slower and is a pattern antivirus heuristics flag; UPX compression is off for the same reason.
2. **Inno Setup, per-user install.** Installs to `%LOCALAPPDATA%\Programs\Prompt DLP` with no administrator prompt, adds a Start Menu entry, and offers "Start when I sign in" (ticked by default), stored under the user's `Run` registry key. The uninstaller stops the agent and removes its logs. Upgrading stops a running copy before replacing its files, since the agent has no window for the installer to ask to close.
3. **One copy at a time.** A named mutex stops a second copy from starting, which would install a second hook and swap the clipboard twice. The second copy says the agent is already running and exits.
4. **No console, so errors are dialogs.** A failure at startup shows a message pointing to the log instead of disappearing silently.
5. **Releases from GitHub Actions.** Pushing a tag `vX.Y.Z` that matches `prompt_dlp.__version__` runs the tests, builds the app, runs `prompt-dlp.exe selftest` on the built copy (engine, target list, tray backend, UI Automation, keyboard hook and clipboard listener), builds the installer and attaches it to a GitHub Release. The self-test catches the usual packaging failure: a module the build left out, which only shows up when the frozen app runs.
6. **No automatic updates.** Users install new releases themselves. An update check would be the agent's only network call.

## Alternatives rejected

| Option | Why not |
|---|---|
| Single-file PyInstaller .exe | Slower start, and self-extracting executables are a common antivirus false-positive pattern. |
| MSI (WiX) | More ceremony for the same per-user install; Inno Setup scripts are shorter and its installers are familiar. |
| Microsoft Store (MSIX) | Packaged apps run with restrictions that complicate global keyboard hooks, and Store submission is a separate process. |
| A built-in update check | Breaks the no-network-calls guarantee that the threat model relies on. Distribution through winget can add updates later without it. |

## Consequences

- The installer and the app are unsigned for now, so Windows SmartScreen shows "Windows protected your PC" on first run, and users choose "More info" then "Run anyway". Code signing removes this and reduces antivirus false positives; options include SignPath's free programme for open-source projects and Microsoft's paid Trusted Signing service.
- Users on an old version stay on it until they install a new one.
- `prompt-dlp where` prints nothing in the installed app, which has no console; it remains a developer command for `python -m prompt_dlp where`.
