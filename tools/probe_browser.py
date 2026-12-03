"""Show what a browser exposes through UI Automation, to decide how the agent
can tell which tab is active when the window title does not say.

    pip install uiautomation
    python tools/probe_browser.py --delay 6

Switch to the browser window before the delay runs out. Prints the address
bars, page documents and tabs it finds, with how long each lookup took. Runs
on your machine only; nothing is sent anywhere.
"""

import argparse
import sys
import time


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Windows only.")
    import uiautomation as auto

    from prompt_dlp.platform.windows.adapter import WindowsPlatform

    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=6.0)
    parser.add_argument("--depth", type=int, default=25)
    args = parser.parse_args()

    print(f"Switch to the browser. Reading it in {args.delay:g} seconds...")
    time.sleep(args.delay)
    hwnd = auto.GetForegroundWindow()
    window = WindowsPlatform().foreground()
    print(f"process: {window.process}\ntitle:   {window.title}\n")

    started = time.perf_counter()
    root = auto.ControlFromHandle(hwnd)
    print(f"window name via UI Automation: {root.Name!r}")

    shown = 0
    for control, depth in auto.WalkControl(root, maxDepth=args.depth):
        kind = control.ControlTypeName
        if kind not in ("EditControl", "DocumentControl", "TabItemControl", "ComboBoxControl"):
            continue
        detail = ""
        try:
            value = control.GetPattern(auto.PatternId.ValuePattern)
            if value is not None and value.Value:
                detail += f" value={value.Value[:120]!r}"
        except Exception:
            pass
        try:
            item = control.GetPattern(auto.PatternId.SelectionItemPattern)
            if item is not None:
                detail += f" selected={item.IsSelected}"
        except Exception:
            pass
        elapsed = (time.perf_counter() - started) * 1000
        print(f"{elapsed:7.0f} ms  depth {depth:2d}  {kind:<16} name={control.Name[:80]!r}{detail}")
        shown += 1
        if shown >= 60:
            print("(stopped after 60 controls)")
            break
    print(f"\nwalk took {(time.perf_counter() - started) * 1000:.0f} ms")


if __name__ == "__main__":
    main()
