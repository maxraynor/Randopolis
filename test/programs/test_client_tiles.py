"""Exercise the kiosk's KV bindings with real Kivy buttons on a test desktop."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_client_tile_activation(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), KIVY_HOME=str(tmp_path / "kivy"), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    from unittest.mock import patch

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import ComponentTile, KioskAction, RandopolisLauncher, Window
    from kivy.clock import Clock
    from kivy.tests.common import UnitTestTouch

    from LauncherCatalog import filter_components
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

    # Missing saved names stay stored, but do not hide the empty-state prompt.
    home = app.root.ids.home_favorites
    missing_name = "Regression Unavailable Favorite"
    app.favorites = [missing_name]
    app.refresh_components()
    assert app.favorites == [missing_name]
    assert not home.children and app.root.ids.add_favorites.visible

    # The home grid keeps existing compact cards when an unrelated favorite changes.
    zulu = Component("Regression Zulu Favorite", component_type=Type.TOOL)
    alpha = Component("Regression Alpha Favorite", component_type=Type.TOOL)
    components.extend((zulu, alpha))
    app.toggle_favorite(zulu)
    zulu_tile = next(tile for tile in home.children if tile.component is zulu)
    assert zulu_tile.compact and not app.root.ids.add_favorites.visible
    app.toggle_favorite(alpha)
    assert next(tile for tile in home.children if tile.component is zulu) is zulu_tile
    assert [tile.component for tile in reversed(home.children)] == [alpha, zulu]

    # Removing an unrelated favorite retains the remaining tile, and adding it back
    # in reverse display order still follows filter_components' natural sort.
    app.toggle_favorite(alpha)
    assert next(tile for tile in home.children if tile.component is zulu) is zulu_tile
    app.toggle_favorite(alpha)
    expected_home = filter_components(components, "favorites", "", app.favorites)
    assert [tile.component for tile in reversed(home.children)] == expected_home == [alpha, zulu]
    assert missing_name in app.favorites

    # Toggling a star in the library must not build any widgets, even off-screen.
    app.navigate("library")
    Clock.tick()
    results = app.root.ids.results
    website = builtin("Randopolis Website")
    website_tile = next(tile for tile in results.children if tile.component is website)
    assert next(tile for tile in results.children if tile.component is zulu) is zulu_tile
    assert not zulu_tile.compact
    before_star_change = tuple(results.children)
    before_card_count = len(app._cards)
    website_star = next(
        widget for widget in website_tile.children
        if isinstance(widget, KioskAction) and widget.glyph in ("star", "star-outline")
    )
    assert not website_star.active
    website_star.dispatch("on_release")
    assert website.display_name in app.favorites and website_star.active
    assert tuple(results.children) == before_star_change and len(app._cards) == before_card_count
    website_star.dispatch("on_release")
    assert website.display_name not in app.favorites and not website_star.active
    assert tuple(results.children) == before_star_change and len(app._cards) == before_card_count

    # Moving between foreground views reuses the same tile and switches presentation.
    app.navigate("home")
    assert next(tile for tile in home.children if tile.component is zulu) is zulu_tile
    assert zulu_tile.compact
    assert [tile.component for tile in reversed(home.children)] == filter_components(
        components, "favorites", "", app.favorites
    )

    # Removing one item from the favorites page leaves the other cached cards intact.
    app.navigate("favorites")
    Clock.tick()
    results = app.root.ids.results
    alpha_result = next(tile for tile in results.children if tile.component is alpha)
    zulu_result = next(tile for tile in results.children if tile.component is zulu)
    assert [tile.component for tile in reversed(results.children)] == filter_components(
        components, "favorites", "", app.favorites
    )
    app.toggle_favorite(alpha)
    Clock.tick()
    assert alpha_result not in results.children
    assert next(tile for tile in results.children if tile.component is zulu) is zulu_result
    assert [tile.component for tile in reversed(results.children)] == filter_components(
        components, "favorites", "", app.favorites
    )
    assert app.favorites == [missing_name, zulu.display_name]

    # Remove the last visible favorite but retain the missing persisted name.
    app.toggle_favorite(zulu)
    Clock.tick()
    assert not results.children and app.favorites == [missing_name]
    app.navigate("home")
    assert not home.children and app.root.ids.add_favorites.visible

    # A formerly unavailable name appears when a custom component later registers.
    missing = Component(missing_name, component_type=Type.TOOL)
    components.append(missing)
    app.refresh_components()
    assert app.favorites == [missing_name]
    assert [tile.component for tile in reversed(home.children)] == [missing]
    assert not app.root.ids.add_favorites.visible

    # A registry refresh keeps unchanged cards, but reflects updated APWorld metadata.
    original = home.children[0]
    app.refresh_components()
    assert home.children[0] is original
    missing.description = "New description"
    app.refresh_components()
    assert home.children[0].subtitle == "New description"

    # A resize used to leave only the bottom-right of the visible grid scrollable.
    # Send wheel events through the window, not directly to the ScrollView.
    app.root.remove_widget(app.root.ids.splash)
    Window.add_widget(app.root)
    app.navigate("library", "all")
    scroll = app.root.ids.library_scroll
    for size in ((1024, 700), (1136, 770)):
        Window.size = size
        for _ in range(5):
            Clock.tick()
        assert results.height > scroll.height > 100
        for fx, fy in ((0.1, 0.9), (0.5, 0.5), (0.9, 0.1)):
            scroll.scroll_y = 1
            Clock.tick()
            x, y = scroll.to_window(scroll.x + fx * scroll.width, scroll.y + fy * scroll.height)
            touch = UnitTestTouch(x, y)
            touch.profile.append("button")
            touch.button = "scrollup"
            touch.touch_down()
            touch.touch_up()
            Clock.tick()
            assert scroll.scroll_y < 1, (size, x, y)
