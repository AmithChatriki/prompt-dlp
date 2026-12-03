"""The Windows adapter: keyboard hook, foreground window, clipboard swap.

Two threads besides the caller's. The pump thread owns the hook, a hidden
message-only window and the message loop; it must never block, because the hook
callback and WM_RENDERFORMAT both run on it. The worker thread does everything
slow: reading the clipboard, scanning, sending keys, waiting for the render.
"""

import contextlib
import ctypes
import logging
import os
import queue
import threading
import time
from ctypes import wintypes as w

from prompt_dlp.agent import Agent
from prompt_dlp.platform.base import Window
from prompt_dlp.platform.windows import api
from prompt_dlp.platform.windows.clipboard import Clipboard, ClipboardBusy
from prompt_dlp.platform.windows.structs import (
    HWND_MESSAGE, KBDLLHOOKSTRUCT, OUR_INPUT_TAG, PROCESS_QUERY_LIMITED_INFORMATION, VK_CONTROL,
    VK_INSERT, VK_LWIN, VK_MENU, VK_RWIN, VK_SHIFT, VK_V, VK_Z, WH_KEYBOARD_LL, WM_APP, WM_CLIPBOARDUPDATE,
    WM_KEYDOWN, WM_RENDERALLFORMATS, WM_RENDERFORMAT, WM_SYSKEYDOWN, WM_TIMER, INPUT, key_input,
)

log = logging.getLogger("prompt_dlp")

try:  # Needed only for browsers matched by address (see targets.toml).
    import uiautomation as uia
except ImportError:
    uia = None

RENDER_TIMEOUT = 1.0  # restore anyway if the app never asks for the text
# Every clipboard write wakes the programs watching it (clipboard history,
# clipboard managers), and each opens the clipboard for a moment. An app that
# tries to paste while one of them holds it gets nothing, and some apps do not
# retry, so the paste is only re-sent once the clipboard is free.
MONITOR_GRACE = 0.03
FREE_WAIT = 0.3
# With delayed rendering an app can only get the text by asking for it, so an
# app that never asked pasted nothing, and the paste can be sent once more
# without doubling it. The exception is an app slower than RENDER_TIMEOUT.
PASTE_ATTEMPTS = 2
SETTLE = 0.15  # after the app reads, before the original goes back
HOOK_REFRESH_MS = 60_000
_REFRESH_TIMER = 1
_WM_QUIT_PUMP = WM_APP + 1
_CLASS_NAME = "PromptDLPMessageWindow"


def _down(vk: int) -> bool:
    return bool(api.GetAsyncKeyState(vk) & 0x8000)


class WindowsPlatform:
    def __init__(self):
        self.agent: Agent | None = None
        self.on_notice = lambda message: log.info("notice: %s", message)
        self.hook_times_ms: list[float] = []
        self.hook_installs = 0
        # One record per redacted paste: what happened between the swap and
        # the read. Process names and timings only, never text.
        self.paste_records: list[dict] = []
        self._record: dict | None = None
        # Address bars found through UI Automation, by window handle. Finding
        # one takes about half a second; reading a found one is quick, so they
        # are kept and looked up ahead of time when the window comes to the front.
        self._address_bars: dict[int, object] = {}
        self._warming: set[int] = set()
        self._last_front = None

        self._jobs: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._rendered = threading.Event()
        self._pending_text: str | None = None
        self._expected_sequence = 0
        self._own_sequences: set[int] = set()
        self._chord: tuple[tuple[int, ...], int] = ((VK_CONTROL,), VK_V)
        self._process_names: dict[int, str] = {}
        self._hwnd = None
        self._hook = None
        self._pump_thread_id = 0
        self.clipboard: Clipboard | None = None

        # ctypes callbacks must outlive the threads that use them.
        self._hook_proc = api.HOOKPROC(self._on_key)
        self._wnd_proc = api.WNDPROC(self._on_message)

    # Lifecycle

    def attach(self, agent: Agent) -> None:
        self.agent = agent

    def start(self) -> None:
        threading.Thread(target=self._pump, name="prompt-dlp-pump", daemon=True).start()
        if not self._ready.wait(5):
            raise RuntimeError("the keyboard hook thread did not start")
        threading.Thread(target=self._work, name="prompt-dlp-worker", daemon=True).start()

    def stop(self) -> None:
        self._jobs.put(None)
        if self._hwnd:
            api.PostMessageW(self._hwnd, _WM_QUIT_PUMP, 0, 0)

    # Platform contract

    def read_text(self) -> str | None:
        return self.clipboard.read_text()

    def paste_unchanged(self) -> None:
        self._send_chord()

    def paste_redacted(self, text: str) -> bool:
        saved = self.clipboard.snapshot()
        self._rendered.clear()
        self._pending_text = text
        self._record = record = {"attempts": 0, "read_after_ms": None, "reader": None, "busy_probes": 0, "holders": []}
        self.clipboard.offer_text_on_request()
        self._remember_own_write()
        delivered = False
        for attempt in range(1, PASTE_ATTEMPTS + 1):
            self._wait_for_free_clipboard()
            record["attempts"] = attempt
            sent_at = time.perf_counter()
            self._send_chord()
            if self._rendered.wait(RENDER_TIMEOUT):
                record["read_after_ms"] = round((time.perf_counter() - sent_at) * 1000, 1)
                delivered = True
                break
            log.warning("the app did not read the paste (attempt %d of %d)", attempt, PASTE_ATTEMPTS)
        self.paste_records.append(record)
        if len(self.paste_records) > 1000:
            del self.paste_records[:500]
        if delivered:
            time.sleep(SETTLE)
        self._pending_text = None
        if Clipboard.sequence() == self._expected_sequence:
            self.clipboard.restore(saved)
            self._remember_own_write()
        else:
            log.warning("clipboard changed during the swap; the original was not put back")
        return delivered

    def _wait_for_free_clipboard(self) -> None:
        time.sleep(MONITOR_GRACE)
        deadline = time.monotonic() + FREE_WAIT
        while time.monotonic() < deadline:
            if api.OpenClipboard(self._hwnd):
                api.CloseClipboard()
                return
            if self._record is not None:
                self._record["busy_probes"] += 1
                holder = self._window(api.GetOpenClipboardWindow())
                name = holder.process if holder else "(no window)"
                if name not in self._record["holders"]:
                    self._record["holders"].append(name)
            time.sleep(0.005)
        log.warning("clipboard still held by another program; pasting anyway")

    def write_text(self, text: str) -> None:
        self.clipboard.write_text(text)
        self._remember_own_write()

    def notify(self, message: str) -> None:
        self.on_notice(message)

    def missing_permissions(self) -> list[str]:
        return []  # a low-level hook needs no permission on Windows

    def active_address(self, window: Window) -> str | None:
        if uia is None:
            log.warning("uiautomation is not installed; browsers matched by address fall back to the title")
            return None
        for _ in range(2):  # a kept address bar can go stale; find it again once
            bar = self._address_bar(window.handle)
            if bar is None:
                return None
            try:
                return bar.GetValuePattern().Value
            except Exception:
                self._address_bars.pop(window.handle, None)
        return None

    def _address_bar(self, hwnd: int):
        bar = self._address_bars.get(hwnd)
        if bar is not None or uia is None or not hwnd:
            return bar
        root = uia.ControlFromHandle(hwnd)
        # Chromium's address bar class is the same in every language; its
        # accessible name is the fallback and is English-only.
        for condition in ({"ClassName": "OmniboxViewViews"}, {"Name": "Address and search bar"}):
            candidate = root.EditControl(searchDepth=12, **condition)
            if candidate.Exists(0):
                self._address_bars[hwnd] = candidate
                if len(self._address_bars) > 64:
                    self._address_bars.pop(next(iter(self._address_bars)))
                return candidate
        log.warning("no address bar found in window %s", hwnd)
        return None

    # Pump thread

    def _pump(self) -> None:
        self._pump_thread_id = api.GetCurrentThreadId()
        instance = api.GetModuleHandleW(None)
        wc = api.WNDCLASSW(lpfnWndProc=self._wnd_proc, hInstance=instance, lpszClassName=_CLASS_NAME)
        api.RegisterClassW(ctypes.byref(wc))
        self._hwnd = api.CreateWindowExW(
            0, _CLASS_NAME, "Prompt DLP", 0, 0, 0, 0, 0, w.HWND(HWND_MESSAGE), None, instance, None
        )
        self.clipboard = Clipboard(self._hwnd)
        api.AddClipboardFormatListener(self._hwnd)
        self._install_hook()
        api.SetTimer(self._hwnd, _REFRESH_TIMER, HOOK_REFRESH_MS, None)
        self._ready.set()

        msg = w.MSG()
        while api.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            api.TranslateMessage(ctypes.byref(msg))
            api.DispatchMessageW(ctypes.byref(msg))

        api.RemoveClipboardFormatListener(self._hwnd)
        if self._hook:
            api.UnhookWindowsHookEx(self._hook)

    def _install_hook(self) -> None:
        # Windows drops a hook whose callback overruns, without telling us, so
        # it is replaced on a timer rather than trusted to still be there.
        new = api.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, api.GetModuleHandleW(None), 0)
        if not new:
            log.error("SetWindowsHookExW failed: %d", ctypes.get_last_error())
            return
        if self._hook:
            api.UnhookWindowsHookEx(self._hook)
        self._hook = new
        self.hook_installs += 1

    def _on_key(self, n_code: int, w_param: int, l_param: int) -> int:
        started = time.perf_counter()
        try:
            if n_code == 0 and w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                event = KBDLLHOOKSTRUCT.from_address(l_param)
                if event.dwExtraInfo != OUR_INPUT_TAG:
                    self._warm_if_new_front()
                    chord = self._paste_chord(event.vkCode)
                    if chord and self.agent:
                        window = self.foreground()
                        if window and self.agent.target_for(window):
                            self._jobs.put(("paste", window, chord))
                            return 1  # swallow: the worker re-issues it
                    elif self.agent and self._is_undo(event.vkCode):
                        # Not swallowed: the app undoes as usual, and the agent
                        # notes it in case the user pastes the same text again.
                        window = self.foreground()
                        if window and self.agent.target_for(window):
                            self._jobs.put(("undo", window))
        except Exception:
            log.exception("keyboard hook error; letting the key through")
        finally:
            self.hook_times_ms.append((time.perf_counter() - started) * 1000)
            if len(self.hook_times_ms) > 10_000:
                del self.hook_times_ms[:5_000]
        return api.CallNextHookEx(None, n_code, w_param, l_param)

    def _warm_if_new_front(self) -> None:
        """When a different window is in front, and it is a browser matched by
        address, have the worker find its address bar before any paste."""
        hwnd = api.GetForegroundWindow()
        if hwnd == self._last_front:
            return
        self._last_front = hwnd
        if not hwnd or not self.agent or hwnd in self._address_bars or hwnd in self._warming:
            return
        window = self._window(hwnd)
        if window and self.agent.targets.needs_address(window):
            self._warming.add(hwnd)
            self._jobs.put(("warm", window))

    @staticmethod
    def _is_undo(vk: int) -> bool:
        return vk == VK_Z and _down(VK_CONTROL) and not (_down(VK_SHIFT) or _down(VK_MENU) or _down(VK_LWIN) or _down(VK_RWIN))

    @staticmethod
    def _paste_chord(vk: int) -> tuple[tuple[int, ...], int] | None:
        ctrl, shift, alt = _down(VK_CONTROL), _down(VK_SHIFT), _down(VK_MENU)
        win = _down(VK_LWIN) or _down(VK_RWIN)
        if alt or win:
            return None  # Ctrl+Alt is AltGr on many layouts
        if vk == VK_V and ctrl:
            return ((VK_CONTROL, VK_SHIFT) if shift else (VK_CONTROL,)), VK_V
        if vk == VK_INSERT and shift and not ctrl:
            return (VK_SHIFT,), VK_INSERT
        return None

    def _on_message(self, hwnd, msg, w_param, l_param):
        try:
            if msg == WM_RENDERFORMAT:
                if self._pending_text is not None:
                    if self._record is not None:
                        reader = self._window(api.GetOpenClipboardWindow())
                        self._record["reader"] = reader.process if reader else "(no window)"
                    self.clipboard.render_text(self._pending_text)
                    self._remember_own_write()
                    self._rendered.set()
                return 0
            if msg == WM_RENDERALLFORMATS:
                if self._pending_text is not None:
                    self.clipboard.render_on_exit(self._pending_text)
                return 0
            if msg == WM_CLIPBOARDUPDATE:
                own = api.GetClipboardOwner() == hwnd or Clipboard.sequence() in self._own_sequences
                if not own:
                    self._jobs.put(("copy",))
                return 0
            if msg == WM_TIMER and w_param == _REFRESH_TIMER:
                self._install_hook()
                return 0
            if msg == _WM_QUIT_PUMP:
                api.DestroyWindow(hwnd)
                api.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("window message error")
        return api.DefWindowProcW(hwnd, msg, w_param, l_param)

    # Worker thread

    def _work(self) -> None:
        # UI Automation is COM, which must be initialised on the thread using it.
        with uia.UIAutomationInitializerInThread() if uia else contextlib.nullcontext():
            self._work_loop()

    def _work_loop(self) -> None:
        while (job := self._jobs.get()) is not None:
            try:
                if job[0] == "warm":
                    self._address_bar(job[1].handle)
                    self._warming.discard(job[1].handle)
                elif job[0] == "undo":
                    self.agent.on_undo(job[1])
                elif job[0] == "paste":
                    _, window, self._chord = job
                    self.agent.on_paste(window)
                elif job[0] == "copy":
                    window = self._clipboard_source()
                    if window and self.agent.target_for(window):
                        self.agent.on_copy(window, self.clipboard.read_text())
            except ClipboardBusy:
                log.warning("clipboard busy; %s skipped", job[0])
                if job[0] == "paste":
                    self._send_chord()  # never eat the user's paste
            except Exception:
                log.exception("%s failed", job[0])

    def _send_chord(self) -> None:
        modifiers, key = self._chord
        pressed = [vk for vk in modifiers if not _down(vk)]
        events = [key_input(vk) for vk in pressed] + [key_input(key), key_input(key, up=True)]
        events += [key_input(vk, up=True) for vk in reversed(pressed)]
        array = (INPUT * len(events))(*events)
        sent = api.SendInput(len(events), array, ctypes.sizeof(INPUT))
        if sent != len(events):
            log.error("SendInput sent %d of %d events: %d", sent, len(events), ctypes.get_last_error())

    def _remember_own_write(self) -> None:
        self._expected_sequence = Clipboard.sequence()
        self._own_sequences.add(self._expected_sequence)
        if len(self._own_sequences) > 256:
            self._own_sequences = {self._expected_sequence}

    # Windows and processes

    def foreground(self) -> Window | None:
        return self._window(api.GetForegroundWindow())

    def windows_of(self, process: str) -> list[Window]:
        """Visible titled top-level windows of one app, for the `where` check."""
        found: list[Window] = []

        def visit(hwnd, _l_param):
            if api.IsWindowVisible(hwnd):
                window = self._window(hwnd)
                if window and window.process == process and window.title:
                    found.append(window)
            return True

        api.EnumWindows(api.WNDENUMPROC(visit), 0)
        return found

    def _clipboard_source(self) -> Window | None:
        """The app that put the new content on the clipboard. The foreground
        window's title is used when it belongs to that app, which it does when
        a reply is copied from a browser tab."""
        owner = self._window(api.GetClipboardOwner())
        front = self.foreground()
        if owner and front and owner.process == front.process:
            return front
        return owner or front

    def _window(self, hwnd) -> Window | None:
        if not hwnd:
            return None
        pid = w.DWORD()
        api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = ctypes.create_unicode_buffer(512)
        api.InternalGetWindowText(hwnd, title, len(title))
        return Window(self._process_name(pid.value), title.value, int(hwnd))

    def _process_name(self, pid: int) -> str:
        name = self._process_names.get(pid)
        if name is not None:
            return name
        name = ""
        handle = api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if handle:
            try:
                buffer = ctypes.create_unicode_buffer(1024)
                size = w.DWORD(len(buffer))
                if api.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                    name = os.path.basename(buffer.value).lower()
            finally:
                api.CloseHandle(handle)
        if len(self._process_names) > 512:
            self._process_names.clear()
        self._process_names[pid] = name
        return name
