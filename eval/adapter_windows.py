"""Scripted paste test for the Windows agent ("Windows adapter" in docs/evaluation.md).

Run on Windows from the repo root, and leave the mouse and keyboard alone while
it runs (about six minutes with the default soak):

    python eval/adapter_windows.py
    python eval/adapter_windows.py --soak 50     # quicker check

Two small windows open. For this run only, one is added to the target list and
the other is not. Each case puts a fixture on the clipboard, focuses a window,
presses Ctrl+V the way a keyboard would, and checks what arrived and what is
left on the clipboard. The real hook, clipboard swap and SendInput path run.
Writes eval/results/adapter-windows.md.
"""

import argparse
import ctypes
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
from prompt_dlp.agent import Agent
from prompt_dlp.engine import scan
from prompt_dlp.platform.windows import api
from prompt_dlp.platform.windows.adapter import WindowsPlatform
from prompt_dlp.platform.windows.clipboard import Clipboard
from prompt_dlp.platform.windows.structs import INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP, VK_CONTROL, VK_V
from prompt_dlp.targets import Target, TargetList

ROOT = Path(__file__).resolve().parents[1]
TARGET_TITLE = "Prompt DLP sink: target"
OTHER_TITLE = "Prompt DLP sink: not a target"
ARRIVAL_TIMEOUT = 5.0
RESTORE_WAIT = 0.5


class Sinks:
    """Two Tk windows on the main thread; the test drives them from another."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.windows = {}
        for title in (TARGET_TITLE, OTHER_TITLE):
            top = tk.Toplevel(self.root)
            top.title(title)
            top.geometry("520x220")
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

    def hwnd(self, title) -> int:
        return self.call(lambda: int(self.windows[title][0].wm_frame(), 16))

    def clear(self, title):
        self.call(lambda: self.windows[title][1].delete("1.0", "end"))

    def content(self, title) -> str:
        return self.call(lambda: self.windows[title][1].get("1.0", "end-1c"))

    def focus(self, title):
        hwnd = self.hwnd(title)

        def bring_forward() -> bool:
            # Runs on the Tk thread, which owns the window. Windows hands the
            # foreground only to a thread sharing input with the current
            # foreground window, so this thread attaches for the switch.
            # (A lone Alt tap also works but opens the window's menu mode.)
            front = api.GetForegroundWindow()
            if front == hwnd:
                return True
            me = api.GetCurrentThreadId()
            front_thread = api.GetWindowThreadProcessId(front, None) if front else 0
            attached = bool(front_thread) and front_thread != me and api.AttachThreadInput(front_thread, me, True)
            try:
                api.BringWindowToTop(hwnd)
                api.SetForegroundWindow(hwnd)
                self.windows[title][1].focus_set()
            finally:
                if attached:
                    api.AttachThreadInput(front_thread, me, False)
            return api.GetForegroundWindow() == hwnd

        for _ in range(20):
            if self.call(bring_forward):
                return
            time.sleep(0.05)
        front = api.GetForegroundWindow()
        raise RuntimeError(f"could not bring '{title}' to the front; in front: {api_title(front)!r}")


def api_title(hwnd) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    if hwnd:
        api.InternalGetWindowText(hwnd, buffer, len(buffer))
    return buffer.value


def as_pasted(text: str) -> str:
    """Tk's text box turns CRLF into LF as it pastes, in every window, whether
    or not the agent touched the paste. Compare text in that form."""
    return text.replace("\r\n", "\n")


def first_difference(expected: str, received: str) -> str:
    if expected == received:
        return ""
    i = next((k for k, (a, b) in enumerate(zip(expected, received)) if a != b), min(len(expected), len(received)))
    return (
        f"expected {len(expected)} chars, received {len(received)}; first difference at {i}\n"
        f"      expected: {expected[max(0, i - 30):i + 50]!r}\n"
        f"      received: {received[max(0, i - 30):i + 50]!r}"
    )


def press_ctrl_v():
    """Untagged, so the agent treats it exactly like a keyboard."""
    def key(vk, up=False):
        event = INPUT(type=INPUT_KEYBOARD)
        event.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if up else 0, time=0, dwExtraInfo=0)
        return event

    events = (INPUT * 4)(key(VK_CONTROL), key(VK_V), key(VK_V, up=True), key(VK_CONTROL, up=True))
    api.SendInput(4, events, ctypes.sizeof(INPUT))


def fixtures() -> list[tuple[str, str]]:
    samples = json.loads((ROOT / "demo" / "samples.json").read_text(encoding="utf-8"))
    items = [(f"sample: {s['label']}", s["text"]) for s in samples.values()]
    items.append(("nothing sensitive", "How do I write a left join that keeps unmatched rows?"))
    with open(ROOT / "eval" / "data" / "test.jsonl", encoding="utf-8") as f:
        corpus = "\n".join(json.loads(line)["text"] for line in f)
    items.append(("100 KB paste", (corpus * 2)[:100_000]))
    return items


class Run:
    def __init__(self, sinks: Sinks, platform: WindowsPlatform, agent: Agent, driver: Clipboard):
        self.sinks, self.platform, self.agent, self.driver = sinks, platform, agent, driver
        self.cases: list[dict] = []
        self.html_format = api.RegisterClipboardFormatW("HTML Format")

    def paste(self, name: str, text: str, title: str, with_html: bool = False) -> dict:
        self.sinks.clear(title)
        self.sinks.focus(title)
        if with_html:
            html = f"Version:0.9\r\n<html><body>{text}</body></html>".encode("utf-8") + b"\0"
            self.driver.restore([(13, text.encode("utf-16-le") + b"\0\0"), (self.html_format, html)])
        else:
            self.driver.write_text(text)
        before = self.driver.snapshot()
        clipboard_ready = self.driver.read_text() == text

        records_before = len(self.platform.paste_records)
        started = time.perf_counter()
        press_ctrl_v()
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
        if is_target and findings:
            expected = self.agent.placeholders.redact(text, findings)
        else:
            expected = text
        after = self.driver.snapshot()
        made = len(self.platform.paste_records) > records_before
        record = self.platform.paste_records[-1] if made else None
        case = {
            "record": record,
            "name": name,
            "window": "target" if is_target else "not a target",
            "routed": as_pasted(settled) == as_pasted(expected),
            "clipboard_ready": clipboard_ready,
            "changed_after_arrival": settled != received,
            "diff": first_difference(as_pasted(expected), as_pasted(settled)),
            "restored": _comparable(after) == _comparable(before),
            "arrival_ms": arrived,
            "leaked_original": is_target and bool(findings) and as_pasted(settled) == as_pasted(text),
        }
        self.cases.append(case)
        return case

    def copy_out(self) -> dict:
        """Copy text holding a placeholder 'from' the target and check the value comes back."""
        # The ticket sample was pasted earlier, so its PAN already has a placeholder.
        pan = "AKMPR4821K"
        placeholder = self.agent.placeholders.redact(pan, scan(pan))
        reply = f"Here is the PAN you asked about: {placeholder}"
        self.sinks.focus(TARGET_TITLE)
        Clipboard(self.sinks.hwnd(TARGET_TITLE)).write_text(reply)
        time.sleep(RESTORE_WAIT)
        got = self.driver.read_text()
        expected = self.agent.placeholders.restore(reply)
        return {"name": "copy out of the target", "restored_values": got == expected == reply.replace(placeholder, pan)}


def _comparable(snapshot):
    # Exclusion markers are added by the agent's own writes; compare the content.
    markers = {api.RegisterClipboardFormatW(n) for n in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")}
    return sorted((fmt, data) for fmt, data in snapshot if fmt not in markers and fmt not in (1, 7, 16))


def report(run: Run, copy_case: dict, soak: list[dict], platform: WindowsPlatform) -> str:
    everything = run.cases + soak
    routed = sum(c["routed"] for c in everything)
    restored = sum(c["restored"] for c in everything)
    leaks = sum(c["leaked_original"] for c in everything)
    target_ms = [c["arrival_ms"] for c in everything if c["window"] == "target" and c["arrival_ms"] is not None]
    other_ms = [c["arrival_ms"] for c in everything if c["window"] != "target" and c["arrival_ms"] is not None]
    added = percentile(target_ms, 0.95) - percentile(other_ms, 0.95) if target_ms and other_ms else float("nan")
    hook_p99 = percentile(platform.hook_times_ms, 0.99) if platform.hook_times_ms else float("nan")
    records = [c["record"] for c in everything if c.get("record")]
    resent = sum(r["attempts"] > 1 for r in records)
    busy = sum(r["busy_probes"] > 0 for r in records)
    holders = sorted({h for r in records for h in r["holders"]})
    readers = sorted({r["reader"] for r in records if r["reader"]})
    reads = [r["read_after_ms"] for r in records if r["read_after_ms"] is not None]
    # A dropped hook lets a target paste through untouched, so the original
    # text arrives. A misrouted paste is counted under routing, not here.
    soak_ok = not any(c["leaked_original"] for c in soak)

    gates = [
        ("Routing: redacted text to the target, original to the other window", f"{routed}/{len(everything)}", routed == len(everything)),
        ("Clipboard holds the original after every paste", f"{restored}/{len(everything)}", restored == len(everything)),
        ("Original text reached the target", str(leaks), leaks == 0),
        ("Copy-out puts values back", "yes" if copy_case["restored_values"] else "no", copy_case["restored_values"]),
        ("Hook callback time, p99", f"{hook_p99:.2f} ms", hook_p99 <= 10),
        ("Added paste delay, p95", f"{added:.0f} ms", added <= 200),
        (f"Hook lost during a {len(soak)}-paste soak", "no" if soak_ok else "yes", soak_ok),
    ]
    lines = [
        "# Results: Windows adapter",
        "",
        f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} on {host.platform()}, Python {host.python_version()}. "
        f"Hook installed {platform.hook_installs} times (refreshed every 60 s).",
        "",
        f"Redacted pastes: {len(records)}. Re-sent because the window never asked for the text: {resent}. "
        f"Clipboard busy just before the paste: {busy}{' (held by ' + ', '.join(holders) + ')' if holders else ''}. "
        f"Text read by: {', '.join(readers) or 'n/a'}. "
        f"Time from paste to read, p95: {percentile(reads, 0.95):.0f} ms." if reads else "No redacted pastes were read.",
        "",
        "| Check | Result | Pass |",
        "|---|---|---|",
        *[f"| {name} | {value} | {'pass' if ok else 'FAIL'} |" for name, value, ok in gates],
        "",
        "## Cases",
        "",
        "| Fixture | Window | Routed | Clipboard restored | Arrived after |",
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
                f"arrived after {ms}, clipboard held the fixture before the paste: {c['clipboard_ready']}, "
                f"text changed after it first appeared: {c['changed_after_arrival']}.",
                "",
                "```",
                c["diff"] or "(text matched; the clipboard did not)",
                f"agent record: {c['record']}",
                "```",
                "",
            ]
    lines += ["", "Real AI apps are checked by hand: [docs/windows-manual-check.md](../../docs/windows-manual-check.md)."]
    return "\n".join(lines) + "\n"


def drive(sinks: Sinks, args, results: dict):
    platform = WindowsPlatform()
    exe = os.path.basename(sys.executable).lower()
    targets = TargetList.load().with_extra(Target("eval sink", frozenset({exe}), re.compile(rf"^{re.escape(TARGET_TITLE)}$")))
    agent = Agent(platform, targets)
    platform.attach(agent)
    platform.on_notice = lambda _message: None
    platform.start()
    # Windows refuses clipboard data written with no owner window, so the
    # test's own writes are owned by the window that is not a target.
    run = Run(sinks, platform, agent, Clipboard(sinks.hwnd(OTHER_TITLE)))

    for name, text in fixtures():
        for title in (TARGET_TITLE, OTHER_TITLE):
            case = run.paste(name, text, title)
            print(f"{case['window']:>13}  {name:<28} routed={case['routed']} restored={case['restored']}")
            if not case["routed"]:
                print(f"      clipboard held the fixture before the paste: {case['clipboard_ready']}; "
                      f"text changed after it first appeared: {case['changed_after_arrival']}")
                print(f"      {case['diff']}")
    for title in (TARGET_TITLE, OTHER_TITLE):
        run.paste("sample with HTML on the clipboard", fixtures()[0][1], title, with_html=True)
    copy_case = run.copy_out()
    print(f"copy out: {copy_case['restored_values']}")

    soak, items = [], fixtures()
    soak_run = Run(sinks, platform, agent, run.driver)
    if not all(c["routed"] for c in run.cases):
        print("routing failed in the matrix; skipping the soak until that is fixed")
        args.soak = 0
    for i in range(args.soak):
        name, text = items[i % len(items)]
        case = soak_run.paste(name, text, TARGET_TITLE if i % 2 == 0 else OTHER_TITLE)
        soak.append(case)
        if not (case["routed"] and case["restored"]):
            ms = f"{case['arrival_ms']:.0f} ms" if case["arrival_ms"] is not None else "never"
            print(f"soak paste {i + 1} FAILED: {case['window']}, {name}, arrived after {ms}, "
                  f"clipboard ready {case['clipboard_ready']}, changed after arrival {case['changed_after_arrival']}")
            print(f"      {case['diff'] or 'text matched; the clipboard was not restored'}")
            print(f"      agent record: {case['record']}")
            print(f"      agent record: {case['record']}")
        if (i + 1) % 50 == 0:
            print(f"soak {i + 1}/{args.soak}")

    out = ROOT / "eval" / "results" / "adapter-windows.md"
    out.write_text(report(run, copy_case, soak, platform), encoding="utf-8")
    results["path"] = out
    platform.stop()
    sinks.call(sinks.root.quit)


def main():
    if sys.platform != "win32":
        raise SystemExit("This test drives the Windows clipboard and keyboard; run it on Windows.")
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
