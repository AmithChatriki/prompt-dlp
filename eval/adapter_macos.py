"""Scripted paste test for the macOS agent, the counterpart of adapter_windows.py.

Run on a Mac from the repo root, from a terminal that has Accessibility and
Input Monitoring, and leave the mouse and keyboard alone while it runs:

    python eval/adapter_macos.py
    python eval/adapter_macos.py --soak 50     # quicker check

Two small windows open. Click the one titled "Prompt DLP sink: target" when
asked; that makes this app the one in front, and from then on the test moves
between its own two windows. For this run only, the target window is added to
the target list and the other is not. Each case puts a fixture on the
pasteboard, focuses a window, presses Cmd+V the way a keyboard would, and
checks what arrived and what is left on the pasteboard. The real event tap,
pasteboard swap and key posting run. Writes eval/results/adapter-macos.md.
"""

import argparse
import faulthandler
import json
import os
import platform as host
import re
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path

from metrics import percentile

ROOT = Path(__file__).resolve().parents[1]
TARGET_TITLE = "Prompt DLP sink: target"
OTHER_TITLE = "Prompt DLP sink: not a target"
ARRIVAL_TIMEOUT = 5.0
RESTORE_WAIT = 0.5
COPY_WAIT = 1.0  # the copy-out poll runs every 250 ms
PLAIN_TEXT = "public.utf8-plain-text"
HTML = "public.html"


class Sinks:
    """Two Tk windows on the main thread; the test drives them from another."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.windows = {}
        for i, title in enumerate((TARGET_TITLE, OTHER_TITLE)):
            top = tk.Toplevel(self.root)
            top.title(title)
            top.geometry(f"520x220+{80 + i * 560}+120")
            text = tk.Text(top, wrap="char")
            text.pack(fill="both", expand=True)
            self.windows[title] = (top, text)

    def call(self, fn):
        done, box = threading.Event(), {}

        def run():
            try:
                box["value"] = fn()
            except Exception as error:  # surfaced on the calling thread
                box["error"] = error
            done.set()

        self.root.after(0, run)
        if not done.wait(10):
            raise TimeoutError("the test window stopped responding")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def clear(self, title):
        self.call(lambda: self.windows[title][1].delete("1.0", "end"))

    def content(self, title) -> str:
        return self.call(lambda: self.windows[title][1].get("1.0", "end-1c"))

    def focus(self, title):
        from prompt_dlp.platform.macos import observe

        def bring_forward():
            top, text = self.windows[title]
            top.lift()
            top.focus_force()
            text.focus_set()

        for _ in range(40):
            self.call(bring_forward)
            time.sleep(0.03)
            front = observe.front_window()
            if front and front[0].handle == os.getpid() and front[0].title == title:
                return
        front = observe.front_window()
        raise RuntimeError(f"could not bring '{title}' to the front; in front: {front[0] if front else None}")


def wait_until_front(sinks: Sinks) -> None:
    from prompt_dlp.platform.macos import observe

    print(f'Click inside the window titled "{TARGET_TITLE}" to start.')
    while True:
        front = observe.front_window()
        if front and front[0].handle == os.getpid():
            return
        time.sleep(0.1)


def press_cmd_v():
    """Untagged, so the agent treats it exactly like a keyboard."""
    import Quartz

    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, 9, down)
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def as_pasted(text: str) -> str:
    """Tk's text box turns CR and CRLF into LF as it pastes. Compare in that form."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def first_difference(expected: str, received: str) -> str:
    if expected == received:
        return ""
    i = next((k for k, (a, b) in enumerate(zip(expected, received)) if a != b), min(len(expected), len(received)))
    return (
        f"expected {len(expected)} chars, received {len(received)}; first difference at {i}\n"
        f"      expected: {expected[max(0, i - 30):i + 50]!r}\n"
        f"      received: {received[max(0, i - 30):i + 50]!r}"
    )


def fixtures() -> list[tuple[str, str]]:
    samples = json.loads((ROOT / "demo" / "samples.json").read_text(encoding="utf-8"))
    items = [(f"sample: {s['label']}", s["text"]) for s in samples.values()]
    items.append(("nothing sensitive", "How do I write a left join that keeps unmatched rows?"))
    with open(ROOT / "eval" / "data" / "test.jsonl", encoding="utf-8") as f:
        corpus = "\n".join(json.loads(line)["text"] for line in f)
    items.append(("100 KB paste", (corpus * 2)[:100_000]))
    return items


def comparable(snapshot):
    from prompt_dlp.platform.macos.pasteboard import MARKERS

    return [sorted((t, d) for t, d in item.items() if t not in MARKERS) for item in snapshot]


class Run:
    def __init__(self, sinks, platform, agent, driver):
        self.sinks, self.platform, self.agent, self.driver = sinks, platform, agent, driver
        self.cases: list[dict] = []

    def paste(self, name: str, text: str, title: str, with_html: bool = False) -> dict:
        from prompt_dlp.engine import scan

        self.sinks.clear(title)
        self.sinks.focus(title)
        if with_html:
            html = f"<html><body>{text}</body></html>".encode()
            self.driver.restore([{PLAIN_TEXT: text.encode(), HTML: html}])
        else:
            self.driver.write_text(text)
        before = self.driver.snapshot()
        clipboard_ready = self.driver.read_text() == text

        records_before = len(self.platform.paste_records)
        started = time.perf_counter()
        press_cmd_v()
        arrived, received = None, ""
        while time.perf_counter() - started < ARRIVAL_TIMEOUT:
            received = self.sinks.content(title)
            if received:
                arrived = (time.perf_counter() - started) * 1000
                break
            time.sleep(0.005)
        time.sleep(RESTORE_WAIT)
        settled = self.sinks.content(title)

        is_target = title == TARGET_TITLE
        findings = scan(text)
        expected = self.agent.placeholders.redact(text, findings) if is_target and findings else text
        after = self.driver.snapshot()
        made = len(self.platform.paste_records) > records_before
        case = {
            "record": self.platform.paste_records[-1] if made else None,
            "name": name,
            "window": "target" if is_target else "not a target",
            "routed": as_pasted(settled) == as_pasted(expected),
            "clipboard_ready": clipboard_ready,
            "changed_after_arrival": settled != received,
            "diff": first_difference(as_pasted(expected), as_pasted(settled)),
            "restored": comparable(after) == comparable(before),
            "arrival_ms": arrived,
            "leaked_original": is_target and bool(findings) and as_pasted(settled) == as_pasted(text),
        }
        self.cases.append(case)
        return case

    def copy_out(self) -> dict:
        """Copy text holding a placeholder while the target is in front and
        check the value comes back."""
        from prompt_dlp.engine import scan

        pan = "AKMPR4821K"
        placeholder = self.agent.placeholders.redact(pan, scan(pan))
        reply = f"Here is the PAN you asked about: {placeholder}"
        self.sinks.focus(TARGET_TITLE)
        self.driver.write_text(reply)
        time.sleep(COPY_WAIT)
        got = self.driver.read_text()
        return {"name": "copy out of the target", "restored_values": got == reply.replace(placeholder, pan)}


def report(run: Run, copy_case: dict, soak: list[dict], platform) -> str:
    everything = run.cases + soak
    routed = sum(c["routed"] for c in everything)
    restored = sum(c["restored"] for c in everything)
    leaks = sum(c["leaked_original"] for c in everything)
    target_ms = [c["arrival_ms"] for c in everything if c["window"] == "target" and c["arrival_ms"] is not None]
    other_ms = [c["arrival_ms"] for c in everything if c["window"] != "target" and c["arrival_ms"] is not None]
    added = percentile(target_ms, 0.95) - percentile(other_ms, 0.95) if target_ms and other_ms else float("nan")
    tap_p99 = percentile(platform.tap_times_ms, 0.99) if platform.tap_times_ms else float("nan")
    records = [c["record"] for c in everything if c.get("record")]
    resent = sum(r["attempts"] > 1 for r in records)
    early = sum(r["read_before_paste"] for r in records)
    reads = [r["read_after_ms"] for r in records if r["read_after_ms"] is not None]
    soak_ok = not any(c["leaked_original"] for c in soak)

    gates = [
        ("Routing: redacted text to the target, original to the other window", f"{routed}/{len(everything)}", routed == len(everything)),
        ("Pasteboard holds the original after every paste", f"{restored}/{len(everything)}", restored == len(everything)),
        ("Original text reached the target", str(leaks), leaks == 0),
        ("Copy-out puts values back", "yes" if copy_case["restored_values"] else "no", copy_case["restored_values"]),
        ("Event tap callback time, p99", f"{tap_p99:.2f} ms", tap_p99 <= 10),
        ("Added paste delay, p95", f"{added:.0f} ms", added <= 200),
        ("Event tap disabled by macOS", str(platform.tap_reenabled), platform.tap_reenabled == 0),
        (f"Leak during a {len(soak)}-paste soak", "no" if soak_ok else "yes", soak_ok),
    ]
    lines = [
        "# Results: macOS adapter",
        "",
        f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} on macOS {host.mac_ver()[0]} ({host.machine()}), "
        f"Python {host.python_version()}.",
        "",
        (f"Redacted pastes: {len(records)}. Re-sent because the window never asked for the text: {resent}. "
         f"Promised text read before the paste was sent (a clipboard watcher): {early}. "
         f"Time from paste to read, p95: {percentile(reads, 0.95):.0f} ms.") if reads else "No redacted pastes were read.",
        "",
        "| Check | Result | Pass |",
        "|---|---|---|",
        *[f"| {name} | {value} | {'pass' if ok else 'FAIL'} |" for name, value, ok in gates],
        "",
        "## Cases",
        "",
        "| Fixture | Window | Routed | Pasteboard restored | Arrived after |",
        "|---|---|---|---|---|",
    ]
    for c in run.cases:
        ms = f"{c['arrival_ms']:.0f} ms" if c["arrival_ms"] is not None else "never"
        lines.append(f"| {c['name']} | {c['window']} | {'yes' if c['routed'] else 'NO'} | {'yes' if c['restored'] else 'NO'} | {ms} |")
    failed = [(i, c) for i, c in enumerate(everything) if not (c["routed"] and c["restored"])]
    if failed:
        lines += ["", "## Failures", ""]
        for i, c in failed:
            stage = "matrix" if i < len(run.cases) else f"soak paste {i - len(run.cases) + 1}"
            ms = f"{c['arrival_ms']:.0f} ms" if c["arrival_ms"] is not None else "never arrived"
            lines += [
                f"**{c['name']}**, {c['window']} window, {stage}: routed {c['routed']}, restored {c['restored']}, "
                f"arrived after {ms}, pasteboard held the fixture before the paste: {c['clipboard_ready']}, "
                f"text changed after it first appeared: {c['changed_after_arrival']}.",
                "",
                "```",
                c["diff"] or "(text matched; the pasteboard did not)",
                f"agent record: {c['record']}",
                "```",
                "",
            ]
    return "\n".join(lines) + "\n"


def drive(sinks: Sinks, args, results: dict):
    try:
        from AppKit import NSRunningApplication

        from prompt_dlp.agent import Agent
        from prompt_dlp.platform.macos import observe
        from prompt_dlp.platform.macos.adapter import MacPlatform
        from prompt_dlp.platform.macos.pasteboard import Pasteboard
        from prompt_dlp.targets import Target, TargetList

        wait_until_front(sinks)
        me = NSRunningApplication.currentApplication()
        process = observe.process_key(me.bundleIdentifier() or "", me.localizedName() or "")
        print(f"this test runs as '{process}'")
        targets = TargetList.load().with_extra(Target("eval sink", frozenset({process}), re.compile(rf"^{re.escape(TARGET_TITLE)}$")))
        # AppKit objects are made on the main thread, which Tk runs.
        platform = sinks.call(MacPlatform)
        agent = Agent(platform, targets)
        platform.attach(agent)
        platform.on_notice = lambda _message: None
        platform.start()
        if not platform.tap_ready.wait(5):
            raise RuntimeError("the event tap was refused: allow this terminal under Accessibility and Input Monitoring")
        run = Run(sinks, platform, agent, sinks.call(Pasteboard))

        for name, text in fixtures():
            for title in (TARGET_TITLE, OTHER_TITLE):
                case = run.paste(name, text, title)
                print(f"{case['window']:>13}  {name:<28} routed={case['routed']} restored={case['restored']}")
                if not case["routed"]:
                    print(f"      pasteboard held the fixture before the paste: {case['clipboard_ready']}; "
                          f"text changed after it first appeared: {case['changed_after_arrival']}")
                    print(f"      {case['diff']}")
                    print(f"      agent record: {case['record']}")
        for title in (TARGET_TITLE, OTHER_TITLE):
            case = run.paste("sample with HTML on the pasteboard", fixtures()[0][1], title, with_html=True)
            print(f"{case['window']:>13}  {'sample with HTML':<28} routed={case['routed']} restored={case['restored']}")
        copy_case = run.copy_out()
        print(f"copy out: {copy_case['restored_values']}")

        soak, items = [], fixtures()
        if not all(c["routed"] for c in run.cases):
            print("routing failed in the matrix; skipping the soak until that is fixed")
            args.soak = 0
        for i in range(args.soak):
            name, text = items[i % len(items)]
            case = run.paste(name, text, TARGET_TITLE if i % 2 == 0 else OTHER_TITLE)
            run.cases.pop()
            soak.append(case)
            if not (case["routed"] and case["restored"]):
                print(f"soak paste {i + 1} FAILED: {case['window']}, {name}")
                print(f"      {case['diff'] or 'text matched; the pasteboard was not restored'}")
                print(f"      agent record: {case['record']}")
            if (i + 1) % 50 == 0:
                print(f"soak {i + 1}/{args.soak}")

        out = ROOT / "eval" / "results" / "adapter-macos.md"
        out.write_text(report(run, copy_case, soak, platform), encoding="utf-8")
        results["path"] = out
        platform.stop()
    except Exception:
        import traceback

        traceback.print_exc()
    finally:
        sinks.call(sinks.root.quit)


def main():
    if sys.platform != "darwin":
        raise SystemExit("This test drives the macOS pasteboard and keyboard; run it on a Mac.")
    faulthandler.enable(all_threads=True)  # a crash in native code prints each thread's Python stack
    parser = argparse.ArgumentParser()
    parser.add_argument("--soak", type=int, default=500)
    args = parser.parse_args()
    sinks, results = Sinks(), {}
    worker = threading.Thread(target=drive, args=(sinks, args, results), daemon=True)
    sinks.root.after(500, worker.start)
    sinks.root.mainloop()
    if "path" in results:
        print(f"wrote {results['path'].relative_to(ROOT)}")
    else:
        raise SystemExit("the run did not finish; see the error above")


if __name__ == "__main__":
    main()
