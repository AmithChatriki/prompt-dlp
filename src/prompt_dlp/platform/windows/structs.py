"""Win32 structures and constants. Fixed-width types throughout (not
ctypes.wintypes), so the layouts are the same on every OS and their sizes can be
tested away from Windows."""

import ctypes
from ctypes import c_int32, c_size_t, c_uint16, c_uint32

ULONG_PTR = c_size_t

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
WM_TIMER = 0x0113
WM_CLIPBOARDUPDATE = 0x031D
WM_RENDERFORMAT, WM_RENDERALLFORMATS = 0x0305, 0x0306
WM_APP = 0x8000
HWND_MESSAGE = -3

VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
VK_LWIN, VK_RWIN = 0x5B, 0x5C
VK_INSERT, VK_V, VK_Z = 0x2D, 0x56, 0x5A

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002

CF_UNICODETEXT = 13
# Formats whose data is a GDI or other handle rather than global memory; they
# cannot be copied as bytes and are left out of a clipboard snapshot.
HANDLE_FORMATS = frozenset({2, 3, 9, 14, 0x80, 0x82, 0x83, 0x8E})
GMEM_MOVEABLE = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Marks keystrokes the agent sends itself, so its own hook lets them through.
OUR_INPUT_TAG = 0x50444C50  # "PDLP"


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", c_uint32),
        ("scanCode", c_uint32),
        ("flags", c_uint32),
        ("time", c_uint32),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", c_int32),
        ("dy", c_int32),
        ("mouseData", c_uint32),
        ("dwFlags", c_uint32),
        ("time", c_uint32),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", c_uint16),
        ("wScan", c_uint16),
        ("dwFlags", c_uint32),
        ("time", c_uint32),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", c_uint32), ("wParamL", c_uint16), ("wParamH", c_uint16)]


class _InputUnion(ctypes.Union):
    # MOUSEINPUT is the largest member; without it INPUT is too small and
    # SendInput rejects the whole batch.
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", c_uint32), ("u", _InputUnion)]


def key_input(vk: int, up: bool = False) -> INPUT:
    flags = KEYEVENTF_KEYUP if up else 0
    if vk == VK_INSERT:
        flags |= KEYEVENTF_EXTENDEDKEY
    event = INPUT(type=INPUT_KEYBOARD)
    event.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=OUR_INPUT_TAG)
    return event
