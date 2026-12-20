"""Exercise the kiosk's KV bindings with real Kivy buttons on a test desktop."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_client_tile_activation(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    from unittest.mock import patch

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import ComponentTile, RandopolisLauncher, Window

    from kivy.tests.common import UnitTestTouch

    from worlds.LauncherComponents import Component, Type, components

    app = RandopolisLauncher()
    app.root = app.build()
    app.ready = True
    launched = []
    app.open_component = lambda component, **kwargs: launched.append(component)
    first = ComponentTile(Component("Text Client"), compact=True)
    other = ComponentTile(Component("Custom", component_type=Type.CLIENT))
    tool = ComponentTile(Component("Tool", component_type=Type.TOOL))

    assert first.hint and other.hint and not tool.hint

    def click(tile, start, button="left", double=False, x=200):
        tile.size = (400, 80)
        tile.do_layout()
        touch = UnitTestTouch(x, 40)
        touch.scale_for_screen(*Window.size)
        touch.button = button
        touch.profile.append("button")
        touch.time_start = start
        touch.is_double_tap = double
        assert tile.on_touch_down(touch)
        touch.grab_current = tile
        assert tile.on_touch_up(touch)
        touch.grab_current = None

    click(first, 1)
    assert first.key_focus and not launched
    click(other, 1.01, double=True)
    assert other.key_focus and not first.key_focus and not launched
    click(other, 1.02, double=True)
    assert launched == [other.component]
    click(other, 1.03, double=True)
    click(other, 10)
    click(other, 10.01, x=150)
    click(other, 10.02, button="right", x=150, double=True)
    assert launched == [other.component]

    # Enter / Space use trigger_action, even when last_touch is still populated.
    other.trigger_action(duration=0)
    click(tool, 11)
    assert launched == [other.component, other.component, tool.component]

    def builtin(name):
        return next(c for c in components if c.display_name == name)

    for component in (builtin("Open Patch"), builtin("Randopolis Discord"), builtin("Randopolis Website"),
                      Component("Game Adjuster", component_type=Type.ADJUSTER),
                      Component("Game Patcher", component_type=Type.TOOL)):
        launched.clear()
        tile = ComponentTile(component)
        click(tile, 12)
        assert tile.key_focus and tile.hint and not launched
        click(tile, 12.02, double=True)
        assert launched == [component]

    launched.clear()
    # ButtonBehavior compares grab_current by identity, not to the KV weak proxy.
    patch_button = app.root.ids.patch.__self__
    patch_button.pos = (0, 0)
    click(patch_button, 13, x=50)
    assert not launched
    click(patch_button, 13.02, double=True, x=50)
    assert launched == [builtin("Open Patch")]

    # Home and library use the same persistent names, including custom tools.
    custom = Component("My Custom Tool", component_type=Type.TOOL)
    components.append(custom)
    home = app.root.ids.home_favorites
    app.favorites = ["Unavailable World"]
    app._show_home_favorites()
    assert not home.children and app.root.ids.add_favorites.visible
    app.toggle_favorite(custom)
    app.toggle_favorite(builtin("Randopolis Website"))
    assert {tile.component for tile in home.children} == {custom, builtin("Randopolis Website")}
    assert all(tile.compact for tile in home.children) and not app.root.ids.add_favorites.visible
    app.toggle_favorite(custom)
    app.toggle_favorite(builtin("Randopolis Website"))
    assert app.favorites == ["Unavailable World"] and not home.children
