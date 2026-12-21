"""Exercise the actual KV library, comments, progress and recovery on an isolated Kivy display."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_player_controls(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    from unittest.mock import patch

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import RandopolisLauncher

    from kivy.uix.textinput import TextInput

    from LauncherGeneration import load_comments, scan_players
    from LauncherPlayers import PlayersView
    from settings import get_settings

    folder = Path.cwd() / "Players"
    for name in ("Alice", "Bob", "Bobby"):
        directory = folder / name / "Duo"
        directory.mkdir(parents=True)
        (directory / "jeu.yaml").write_text(f"name: {name}\ngame: APQuest\nAPQuest: {{}}\n", encoding="utf-8")
    generator = get_settings().generator
    generator.player_files_path = str(folder)
    app = RandopolisLauncher()
    app.root = app.build()
    app.ready = True
    with patch.object(PlayersView, "refresh"):
        app.open_tool("players")
    view = app.tools["players"]
    entries = scan_players(generator)
    view._scanned(entries, {}, "", 0)
    available = view.ids.available.ids.rows
    assert len(available.data) == 9
    view.toggle_folder("Alice")
    assert len(available.data) == 7
    view.edit_comment(entries[0])
    editor = app._dialogs
    field = next(w for w in editor.walk(restrict=True) if isinstance(w, TextInput))
    assert field.multiline
    field.text = "Soirée du samedi"
    editor.ids.actions.children[0].trigger_action(duration=0)
    assert load_comments(generator) == {"Alice/Duo/jeu.yaml": field.text}
    assert not app._dialogs
    view.search.text = "soiree"
    assert len(available.data) == 3 and available.data[-1]["entry"] == entries[0]
    view.search.text = ""
    assert len(available.data) == 7
    view.add_visible("Bob")
    assert list(view.selected) == [entries[1].path]
    view.add_visible("Alice")
    assert view.player_count == 2
    assert [r["player"] for r in view.ids.chosen.ids.rows.data] == ["Alice", "Bob"]

    view.running = True
    view._show_step(7, "2/5")
    assert "2/5" in view.ids.current_step.text and view.ids.generation_progress.opacity
    app.navigate("home")
    assert app.root.ids.generation_status.visible
    app.root.ids.generation_status.trigger_action(duration=0)
    assert app.page == "players"
    view._finished(False, "Fill.FillError: Game appears as unbeatable. Aborting.", 0)
    assert not view.running and view.has_result and not app.generation_status
    assert view.player_count == 2 and "impossible" in app._dialogs.heading
    app._dialogs.dismiss(animation=False)
    assert not view.ids.generate.disabled
    view.running = True
    view._finished(True, "Done. Enjoy.", 0)
    assert view.success and app._dialogs.heading == "Seed générée !"
    app._dialogs.dismiss(animation=False)
