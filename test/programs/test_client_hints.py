"""Kivy regression test. Run with AP_TEST_GUI=1 on a graphical test desktop."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_apworld_hint_column(tmp_path):
    # Kivy owns process-wide state and kvui must be its first importer.
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), KIVY_HOME=str(tmp_path / "kivy"), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    from kvui import HintLabel, KivyJSONtoTextParser, ThemedApp, TooltipLabel
    from RandopolisUI import register_brand

    app = ThemedApp()
    app.ctx = object()
    register_brand()
    row = HintLabel()
    assert {cell.sort_key for cell in row.children} == {
        "receiving", "item", "finding", "location", "entrance", "status",
    }

    # Universal Tracker appends a seventh column from Python after super().__init__().
    column = TooltipLabel(sort_key="finding", text="", halign="center", valign="center", pos_hint={"center_y": 0.5})
    row.add_widget(column)
    assert column.sort_key == "finding"
    assert 0 < column.size_hint_x < sum(cell.size_hint_x for cell in row.children if cell is not column)
    explicit = TooltipLabel(sort_key="item", size_hint_x=0.25, halign="left")
    row.add_widget(explicit)
    assert explicit.size_hint_x == 0.25 and explicit.halign == "left"
    assert TooltipLabel(text="Option").sort_key == ""
    with pytest.raises(TypeError):
        TooltipLabel(unknown_argument=True)

    # The first packet can populate the hints before the chat parser has run.
    parser = KivyJSONtoTextParser(app.ctx)
    assert parser.handle_node({"text": "Test", "refs": ["Info"]}) == "[ref=0|Info]Test[/ref]"
