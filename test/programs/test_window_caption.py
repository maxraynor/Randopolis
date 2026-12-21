"""Verify the narrow Win32 caption activation guard without touching a real HWND."""

import ctypes
import sys
from unittest.mock import Mock

import pytest

from RandopolisCaption import NativeCaptionGuard

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Win32 caption subclassing only")


@pytest.fixture
def caption_guard(monkeypatch):
    user32 = Mock()
    user32.IsIconic.return_value = False
    user32.IsWindow.return_value = True
    comctl32 = Mock()
    comctl32.SetWindowSubclass.return_value = True
    comctl32.RemoveWindowSubclass.return_value = True
    comctl32.DefSubclassProc.return_value = 17

    def load_library(name, **kwargs):
        return {"user32": user32, "comctl32": comctl32}[name]

    monkeypatch.setattr(ctypes, "WinDLL", load_library, raising=False)
    if not hasattr(ctypes, "WINFUNCTYPE"):
        monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    guard = NativeCaptionGuard(4321, lambda: False)
    return guard, user32, comctl32


@pytest.mark.parametrize("active", [False, True])
def test_activation_reaches_native_window_without_repainting_caption(caption_guard, active):
    guard, _, comctl32 = caption_guard

    result = guard._dispatch(4321, guard._WM_NCACTIVATE, int(active), 1234, guard._SUBCLASS_ID, 0)

    assert result == 17
    comctl32.DefSubclassProc.assert_called_once_with(4321, guard._WM_NCACTIVATE, int(active), -1)


@pytest.mark.parametrize("minimized, fullscreen", [(True, False), (False, True)])
def test_minimize_and_fullscreen_keep_native_activation_parameters(caption_guard, minimized, fullscreen):
    guard, user32, comctl32 = caption_guard
    user32.IsIconic.return_value = minimized
    guard._is_fullscreen = lambda: fullscreen

    guard._dispatch(4321, guard._WM_NCACTIVATE, 0, 1234, guard._SUBCLASS_ID, 0)

    comctl32.DefSubclassProc.assert_called_once_with(4321, guard._WM_NCACTIVATE, 0, 1234)


def test_other_messages_are_forwarded_unchanged(caption_guard):
    guard, _, comctl32 = caption_guard

    guard._dispatch(4321, 0x000F, 5, 6, guard._SUBCLASS_ID, 7)  # WM_PAINT

    comctl32.DefSubclassProc.assert_called_once_with(4321, 0x000F, 5, 6)


def test_hook_is_owned_by_exact_hwnd_and_removed(caption_guard):
    guard, _, comctl32 = caption_guard
    callback = guard._callback
    comctl32.SetWindowSubclass.assert_called_once_with(4321, callback, guard._SUBCLASS_ID, 0)

    guard.release()

    comctl32.RemoveWindowSubclass.assert_called_once_with(4321, callback, guard._SUBCLASS_ID)
    assert guard._callback is None
