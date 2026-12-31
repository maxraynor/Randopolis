"""Drive the real kiosk controls without importing from the machine's Archipelago profile."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_import_dialog(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), KIVY_HOME=str(tmp_path / "kivy"), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    import time
    import zipfile
    from unittest.mock import patch

    import Utils

    source = Path.cwd() / "Archipelago"
    target = Path.cwd() / "Randopolis"
    for folder in ("Players", "output", "custom_worlds"):
        (source / folder).mkdir(parents=True)
    target.mkdir()
    Utils.user_path.cached_path = str(target)
    with patch("platformdirs.user_config_dir", return_value=str(target)):
        from LauncherUI import RandopolisLauncher
        from LauncherImportPaths import target_folders
        from kivy.clock import Clock

    player_data = "name: Alice\ngame: APQuest\nAPQuest: {}\n"
    (source / "Players/player.yaml").write_text(player_data)
    (source / "output/test.zip").write_bytes(b"seed")
    with zipfile.ZipFile(source / "custom_worlds/unit_import_ui.apworld", "w") as archive:
        archive.writestr("unit_import_ui/__init__.py", 'raise AssertionError("This must not run on import")')
        archive.writestr("unit_import_ui/archipelago.json",
                         '{"game":"Unit Import UI","version":7,"compatible_version":7}')
    app = RandopolisLauncher()
    app.root = app.build()
    app.ready = True
    target_paths = target_folders()

    def wait_dialog(title):
        deadline = time.monotonic() + 10
        while app._import_busy or not app._dialogs or app._dialogs.heading != title:
            assert time.monotonic() < deadline, (title, app._dialogs and app._dialogs.body)
            Clock.tick()

    def click(text):
        button = next(item for item in app._dialogs.ids.actions.children if item.caption == text)
        button.trigger_action(duration=0)

    def wait_players():
        deadline = time.monotonic() + 10
        Clock.tick()
        while app.tools["players"].scanning:
            assert time.monotonic() < deadline
            Clock.tick()

    with (patch("LauncherImportPaths.find_archipelago", return_value=None) as detect,
          patch("Utils.open_directory", return_value=str(source)), patch.object(app, "stop") as stop):
        app.update_state = "downloading"
        app.show_import()
        assert app._dialogs.heading == "Import indisponible"
        app._dialogs.dismiss(animation=False)
        detect.assert_not_called()
        app.update_state = "idle"
        app.root.ids.import_data.trigger_action(duration=0)
        wait_dialog("Importer depuis Archipelago")
        click("Choisir un dossier")
        wait_dialog("Aperçu de l’import")
        assert str(source) in app._dialogs.body
        assert any("APWorld" in getattr(w, "text", "") for w in app._dialogs.walk(restrict=True))
        click("Annuler")
        assert not (target_paths.players / "player.yaml").exists()
        assert not app.restart_requested

        detect.return_value = source
        app.open_tool("players")
        wait_players()
        app.show_files()
        click("Importer depuis Archipelago")
        wait_dialog("Aperçu de l’import")
        click("Importer")
        assert app._import_busy and app._request_close()
        assert not app.restart_requested
        wait_dialog("Import terminé")
        assert not app._request_close()
        assert (target_paths.players / "player.yaml").read_text() == player_data
        assert (target_paths.output / "test.zip").read_bytes() == b"seed"
        assert (target_paths.worlds / "unit_import_ui.apworld").is_file()
        assert "worlds.unit_import_ui" not in sys.modules
        click("Plus tard")
        assert app._dialogs is None
        assert not app.restart_requested
        stop.assert_not_called()
        wait_players()
        assert target_paths.players / "player.yaml" in app.tools["players"].files
        app.close_tool()

        app.show_import()
        wait_dialog("Aperçu de l’import")
        assert not any(item.caption == "Importer" for item in app._dialogs.ids.actions.children)
        click("Annuler")
        (source / "output/keep.apsave").write_bytes(b"old")
        app.show_import()
        wait_dialog("Aperçu de l’import")
        (target_paths.output / "keep.apsave").write_bytes(b"new")
        click("Importer")
        wait_dialog("Import terminé")
        assert not any(item.caption == "Redémarrer Randopolis" for item in app._dialogs.ids.actions.children)
        click("Fermer")
        assert (target_paths.output / "keep.apsave").read_bytes() == b"new"

        (source / "output/another.apsave").write_bytes(b"save")
        app.show_import()
        wait_dialog("Aperçu de l’import")
        click("Importer")
        wait_dialog("Import terminé")
        stop.assert_not_called()
        click("Redémarrer Randopolis")
        assert (target_paths.output / "another.apsave").read_bytes() == b"save"
        assert app.restart_requested
        stop.assert_called_once_with()
