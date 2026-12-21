"""Exercise clicks across the entire value field in the embedded Options Creator."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_launcher_value_dialog_clicks(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), KIVY_HOME=str(tmp_path / "kivy"),
               SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=90)


if __name__ == "__main__":
    from types import SimpleNamespace
    from unittest.mock import patch

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import RandopolisLauncher, Window

    from kivy.clock import Clock
    from kivy.metrics import dp
    from kivy.tests.common import UnitTestTouch

    from LauncherCreator import OptionRow, create_view
    from Options import FreeText, Range, TextChoice

    class ClickText(FreeText):
        default = "original text"

    class ClickChoice(TextChoice):
        option_preset = 0
        default = "custom"

    class ClickRange(Range):
        range_start = 1
        range_end = 20
        default = 7

    app = RandopolisLauncher()
    app.root = app.build()
    app.root.size = Window.size
    app.ready = True
    create_view()  # Load the embedded creator's actual ValueDialog KV rule.

    def click(x, y):
        touch = UnitTestTouch(x, y)
        touch.button = "left"
        touch.profile.append("button")
        touch.touch_down()
        touch.touch_up()

    for option in (ClickText, ClickChoice, ClickRange):
        initial = option.default
        draft = SimpleNamespace(values={"test": initial}, defaults={"test": initial})
        row = OptionRow(SimpleNamespace(draft=draft), "test", option)
        row.edit()
        Clock.tick()
        Clock.tick()
        dialog = app._dialogs
        entry = dialog.ids.entry
        field = entry.parent
        assert field.width > 0 and field.height > 0

        # Use the visible frame, including the margins and the area below the middle
        # that a hidden search field used to cover.
        points = {
            "bottom": (field.center_x, field.y + dp(2)),
            "left": (field.x + dp(2), field.center_y),
            "right": (field.right - dp(2), field.center_y),
            "top": (field.center_x, field.top - dp(2)),
        }
        for edge, point in points.items():
            entry.focus = False
            click(*point)
            assert entry.focus, f"{option.__name__} did not focus after a click near the {edge} edge"

        entry.text = ""
        entry.insert_text("9")
        assert entry.text == "9"
        assert draft.values["test"] == initial
        button = next(w for w in dialog.walk(restrict=True) if getattr(w, "caption", "") == "Appliquer")
        click(button.center_x, button.y + dp(3))
        assert app._dialogs is None
        assert draft.values["test"] == (9 if option is ClickRange else "9")
