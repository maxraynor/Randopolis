"""Kivy window-density regression test for a Windows GUI test desktop."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(
    os.environ.get("AP_TEST_GUI") != "1" or sys.platform != "win32",
    reason="requires AP_TEST_GUI=1 on a Windows Kivy display",
)
def test_window_hover_uses_positive_density(tmp_path):
    # Kivy owns process-wide state; keep its app data inside this test's temp dir.
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    from ctypes import windll
    from unittest.mock import patch

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    # Kivy creates Window during import, possibly before SDL has focus.
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        with patch.object(windll.user32, "GetDpiForWindow", return_value=0) as query:
            import kvui
    assert query.called
    from kivy.base import EventLoop
    from kivy.input.providers.mouse import MouseMotionEventProvider
    from kivy.metrics import Metrics

    window = kvui.Window
    assert EventLoop.window is window
    provider = MouseMotionEventProvider("density-regression", "")
    provider.start()

    def move_mouse(index):
        queued_events = len(provider.waiting_event)
        window._fix_mouse_pos(40 + index, 50 + index)
        hover_events = [
            event
            for event_type, event in list(provider.waiting_event)[queued_events:]
            if event_type in {"begin", "update"} and event.type_id == "hover"
        ]
        assert hover_events, "Kivy's mouse provider did not queue a hover event"

    try:
        assert (window.dpi, window._density) == (96, 1)
        move_mouse(0)
        for i, dpi in enumerate((144, 120, 192, 96), start=1):
            # A real scale change followed by a failed query must keep that scale.
            with patch.object(windll.user32, "GetDpiForWindow", side_effect=[dpi, 0]):
                window._update_density_and_dpi()
                assert (window.dpi, window._density) == (dpi, dpi / 96)
                window._update_density_and_dpi()
            assert (window.dpi, window._density) == (dpi, dpi / 96)
            assert Metrics.dpi > 0
            move_mouse(2 * i - 1)

            # Also cover a direct density reset without a DPI notification.
            window._density = 0
            assert window._density == dpi / 96
            move_mouse(2 * i)
    finally:
        provider.stop()
