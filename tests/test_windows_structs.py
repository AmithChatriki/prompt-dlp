"""SendInput rejects a batch whose INPUT size is wrong, and a hook that misreads
KBDLLHOOKSTRUCT sees garbage. These layouts use fixed-width types, so their
sizes can be checked on any 64-bit build machine."""

import ctypes

import pytest

from prompt_dlp.platform.windows import structs

pytestmark = pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="sizes below are for 64-bit")


def test_input_matches_win64_layout():
    assert ctypes.sizeof(structs.INPUT) == 40
    assert structs.INPUT.u.offset == 8


def test_keyboard_hook_struct_matches_win64_layout():
    assert ctypes.sizeof(structs.KBDLLHOOKSTRUCT) == 24
    assert structs.KBDLLHOOKSTRUCT.dwExtraInfo.offset == 16


def test_our_keystrokes_carry_the_tag_and_insert_is_extended():
    event = structs.key_input(structs.VK_INSERT, up=True)
    assert event.ki.dwExtraInfo == structs.OUR_INPUT_TAG
    assert event.ki.dwFlags == structs.KEYEVENTF_KEYUP | structs.KEYEVENTF_EXTENDEDKEY
