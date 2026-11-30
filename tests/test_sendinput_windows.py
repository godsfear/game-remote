import ctypes
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_input_struct_matches_windows_layout():
    from game_remote.input.backend import KeyEvent
    from game_remote.input.keys import scan_code
    from game_remote.input.sendinput import INPUT, KEYEVENTF_SCANCODE, _to_input

    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
    inp = _to_input(KeyEvent("ArrowUp", scan_code("ArrowUp"), down=False))
    assert inp.ki.wScan == 0x48
    assert inp.ki.dwFlags & KEYEVENTF_SCANCODE
    assert inp.ki.dwFlags & 0x0001  # extended
    assert inp.ki.dwFlags & 0x0002  # key up


def test_pause_goes_as_the_key_and_not_as_its_scan_code():
    from game_remote.input.backend import KeyEvent
    from game_remote.input.keys import scan_code
    from game_remote.input.sendinput import KEYEVENTF_SCANCODE, _to_input

    inp = _to_input(KeyEvent("Pause", scan_code("Pause"), down=True))
    assert (inp.ki.wVk, inp.ki.wScan, inp.ki.dwFlags) == (0x13, 0x45, 0)
    up = _to_input(KeyEvent("Pause", scan_code("Pause"), down=False))
    assert up.ki.dwFlags == 0x0002 and not up.ki.dwFlags & KEYEVENTF_SCANCODE


def test_foreground_info_does_not_crash():
    from game_remote.input.windows import foreground_info

    info = foreground_info()
    assert isinstance(info.title, str)
