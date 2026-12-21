"""Windows nonclient painting for the integrated launcher and client title bars."""

import logging

_ORPHANED_CAPTION_GUARDS = set()


class NativeCaptionGuard:
    """Prevent Win32 from repainting the caption after SDL removes it."""

    _WM_NCACTIVATE = 0x0086
    _SUBCLASS_ID = 0x52504E43  # "RPNC", unique to Randopolis's caption guard.

    def __init__(self, hwnd, is_fullscreen):
        import ctypes
        from ctypes import wintypes

        self.hwnd = hwnd
        self._is_fullscreen = is_fullscreen
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._comctl32 = ctypes.WinDLL("comctl32", use_last_error=True)
        lresult = ctypes.c_ssize_t
        wparam = ctypes.c_size_t
        lparam = ctypes.c_ssize_t
        uint_ptr = ctypes.c_size_t
        subclass_proc = ctypes.WINFUNCTYPE(
            lresult, wintypes.HWND, wintypes.UINT, wparam, lparam, uint_ptr, uint_ptr,
        )
        self._user32.IsIconic.argtypes = [wintypes.HWND]
        self._user32.IsIconic.restype = wintypes.BOOL
        self._user32.IsWindow.argtypes = [wintypes.HWND]
        self._user32.IsWindow.restype = wintypes.BOOL
        self._comctl32.SetWindowSubclass.argtypes = [
            wintypes.HWND, subclass_proc, uint_ptr, uint_ptr,
        ]
        self._comctl32.SetWindowSubclass.restype = wintypes.BOOL
        self._comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wparam, lparam]
        self._comctl32.DefSubclassProc.restype = lresult
        self._comctl32.RemoveWindowSubclass.argtypes = [wintypes.HWND, subclass_proc, uint_ptr]
        self._comctl32.RemoveWindowSubclass.restype = wintypes.BOOL
        self._callback = subclass_proc(self._dispatch)
        if not self._comctl32.SetWindowSubclass(hwnd, self._callback, self._SUBCLASS_ID, 0):
            raise OSError(ctypes.get_last_error(), "SetWindowSubclass failed for Randopolis title bar")
        self._installed = True

    def _dispatch(self, hwnd, message, wparam, lparam, _subclass_id, _reference_data):
        if message == self._WM_NCACTIVATE:
            try:
                suppress_caption_paint = not self._user32.IsIconic(hwnd) and not self._is_fullscreen()
            except Exception:
                suppress_caption_paint = False
            if suppress_caption_paint:
                # DefWindowProc still receives activation; -1 only tells it not
                # to repaint the nonclient area over Kivy's integrated header.
                lparam = -1
        return self._comctl32.DefSubclassProc(hwnd, message, wparam, lparam)

    def release(self):
        if not self._installed:
            return
        try:
            removed = bool(self._comctl32.RemoveWindowSubclass(self.hwnd, self._callback, self._SUBCLASS_ID))
        except Exception:
            removed = False
        if not removed:
            try:
                removed = not bool(self._user32.IsWindow(self.hwnd))
            except Exception:
                removed = False
        if removed:
            self._installed = False
            self._callback = None
        else:
            # Keep ctypes' callback alive if Win32 still has it attached. This
            # failure should be exceptional; the HWND remains the owner.
            _ORPHANED_CAPTION_GUARDS.add(self)
            logging.warning("Could not remove Randopolis's caption guard from HWND %r", self.hwnd)
