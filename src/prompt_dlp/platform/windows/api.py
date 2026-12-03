"""ctypes bindings for the Win32 calls the agent makes. Windows only.

Every function gets explicit argtypes and restype: on 64-bit Windows the ctypes
default of a C int truncates handles and pointers."""

import ctypes
from ctypes import wintypes as w

from prompt_dlp.platform.windows.structs import INPUT, KBDLLHOOKSTRUCT  # noqa: F401  (re-exported)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, w.WPARAM, w.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", w.HINSTANCE),
        ("hIcon", w.HICON),
        ("hCursor", w.HANDLE),
        ("hbrBackground", w.HBRUSH),
        ("lpszMenuName", w.LPCWSTR),
        ("lpszClassName", w.LPCWSTR),
    ]


def _bind(dll, name, restype, *argtypes):
    fn = getattr(dll, name)
    fn.restype = restype
    fn.argtypes = argtypes
    return fn


# Hook and message loop
SetWindowsHookExW = _bind(user32, "SetWindowsHookExW", w.HHOOK, ctypes.c_int, HOOKPROC, w.HINSTANCE, w.DWORD)
CallNextHookEx = _bind(user32, "CallNextHookEx", LRESULT, w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM)
UnhookWindowsHookEx = _bind(user32, "UnhookWindowsHookEx", w.BOOL, w.HHOOK)
GetMessageW = _bind(user32, "GetMessageW", w.BOOL, ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
TranslateMessage = _bind(user32, "TranslateMessage", w.BOOL, ctypes.POINTER(w.MSG))
DispatchMessageW = _bind(user32, "DispatchMessageW", LRESULT, ctypes.POINTER(w.MSG))
PostMessageW = _bind(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
PostQuitMessage = _bind(user32, "PostQuitMessage", None, ctypes.c_int)
GetModuleHandleW = _bind(kernel32, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
RegisterClassW = _bind(user32, "RegisterClassW", w.ATOM, ctypes.POINTER(WNDCLASSW))
CreateWindowExW = _bind(
    user32, "CreateWindowExW", w.HWND,
    w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID,
)
DefWindowProcW = _bind(user32, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
DestroyWindow = _bind(user32, "DestroyWindow", w.BOOL, w.HWND)
SetTimer = _bind(user32, "SetTimer", ctypes.c_size_t, w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p)

# Foreground window and keyboard
GetForegroundWindow = _bind(user32, "GetForegroundWindow", w.HWND)
WNDENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
EnumWindows = _bind(user32, "EnumWindows", w.BOOL, WNDENUMPROC, w.LPARAM)
IsWindowVisible = _bind(user32, "IsWindowVisible", w.BOOL, w.HWND)
SetForegroundWindow = _bind(user32, "SetForegroundWindow", w.BOOL, w.HWND)
BringWindowToTop = _bind(user32, "BringWindowToTop", w.BOOL, w.HWND)
AttachThreadInput = _bind(user32, "AttachThreadInput", w.BOOL, w.DWORD, w.DWORD, w.BOOL)
GetWindowThreadProcessId = _bind(user32, "GetWindowThreadProcessId", w.DWORD, w.HWND, ctypes.POINTER(w.DWORD))
InternalGetWindowText = _bind(user32, "InternalGetWindowText", ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int)
OpenProcess = _bind(kernel32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
QueryFullProcessImageNameW = _bind(kernel32, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
CloseHandle = _bind(kernel32, "CloseHandle", w.BOOL, w.HANDLE)
GetAsyncKeyState = _bind(user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
SendInput = _bind(user32, "SendInput", w.UINT, w.UINT, ctypes.POINTER(INPUT), ctypes.c_int)

# Clipboard
OpenClipboard = _bind(user32, "OpenClipboard", w.BOOL, w.HWND)
CloseClipboard = _bind(user32, "CloseClipboard", w.BOOL)
EmptyClipboard = _bind(user32, "EmptyClipboard", w.BOOL)
GetClipboardData = _bind(user32, "GetClipboardData", w.HANDLE, w.UINT)
SetClipboardData = _bind(user32, "SetClipboardData", w.HANDLE, w.UINT, w.HANDLE)
EnumClipboardFormats = _bind(user32, "EnumClipboardFormats", w.UINT, w.UINT)
RegisterClipboardFormatW = _bind(user32, "RegisterClipboardFormatW", w.UINT, w.LPCWSTR)
GetClipboardSequenceNumber = _bind(user32, "GetClipboardSequenceNumber", w.DWORD)
GetClipboardOwner = _bind(user32, "GetClipboardOwner", w.HWND)
GetOpenClipboardWindow = _bind(user32, "GetOpenClipboardWindow", w.HWND)
AddClipboardFormatListener = _bind(user32, "AddClipboardFormatListener", w.BOOL, w.HWND)
RemoveClipboardFormatListener = _bind(user32, "RemoveClipboardFormatListener", w.BOOL, w.HWND)
GlobalAlloc = _bind(kernel32, "GlobalAlloc", w.HGLOBAL, w.UINT, ctypes.c_size_t)
GlobalLock = _bind(kernel32, "GlobalLock", w.LPVOID, w.HGLOBAL)
GlobalUnlock = _bind(kernel32, "GlobalUnlock", w.BOOL, w.HGLOBAL)
GlobalSize = _bind(kernel32, "GlobalSize", ctypes.c_size_t, w.HGLOBAL)
GlobalFree = _bind(kernel32, "GlobalFree", w.HGLOBAL, w.HGLOBAL)
GetCurrentThreadId = _bind(kernel32, "GetCurrentThreadId", w.DWORD)

# Single instance and startup errors
CreateMutexW = _bind(kernel32, "CreateMutexW", w.HANDLE, w.LPVOID, w.BOOL, w.LPCWSTR)
MessageBoxW = _bind(user32, "MessageBoxW", ctypes.c_int, w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT)
