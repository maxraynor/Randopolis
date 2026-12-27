"""Exercise hosting and background APWorld installation through the real kiosk controls."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_launcher_actions(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), KIVY_HOME=str(tmp_path / "kivy"), SKIP_REQUIREMENTS_UPDATE="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


if __name__ == "__main__":
    import hashlib
    import threading
    import time
    from unittest.mock import Mock, patch

    import yaml

    import Utils

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import RandopolisLauncher
    from kivy.clock import Clock

    from worlds import LauncherComponents

    app = RandopolisLauncher()
    app.root = app.build()
    app.ready = True
    host = next(c for c in LauncherComponents.components if c.display_name == "Host")

    def choose(label):
        action = next(button for button in app._dialogs.ids.actions.children if button.caption == label)
        action.trigger_action(duration=0)

    with patch("LauncherUI.launch") as launch, patch("webbrowser.open", return_value=True) as browser:
        app.root.ids.host.trigger_action(duration=0)
        assert app._dialogs.heading == "Héberger une partie"
        app._dialogs.dismiss(animation=False)
        launch.assert_not_called()
        browser.assert_not_called()

        app.root.ids.host.trigger_action(duration=0)
        choose("Sur Randopolis")
        browser.assert_called_once_with("https://randopolis.fr/uploads")
        launch.assert_not_called()
        assert not app._dialogs

        app.open_component(host)
        choose("En local")
        launch.assert_called_once_with(list(LauncherComponents.get_exe(host)), True)
        browser.assert_called_once()
        launch.reset_mock()

        # Opening a seed file still goes straight to the local server.
        app.open_component(host, "Partie.zip")
        launch.assert_called_once_with([*LauncherComponents.get_exe(host), "Partie.zip"], True)
        assert not app._dialogs

        browser.return_value = False
        app.open_builtin("Host")
        choose("Sur Randopolis")
        assert "https://randopolis.fr/uploads" in app._dialogs.body
        app._dialogs.dismiss(animation=False)

    def wait_for(condition):
        deadline = time.monotonic() + 5
        while not condition():
            assert time.monotonic() < deadline
            Clock.tick()

    if Utils.is_windows:
        import LauncherWindWaker
        import LauncherWindWakerDownload

        installation = Path.cwd() / "isolated installation"
        original_local_path = Utils.local_path

        def isolated_local_path(*parts):
            if parts[:2] == ("tools", "WindWaker"):
                return str(installation.joinpath(*parts))
            return original_local_path(*parts)

        with (
            patch.object(LauncherWindWakerDownload, "install_patcher") as install,
            patch.object(LauncherWindWaker, "launch_patcher") as start,
            patch.object(Utils, "open_filename", return_value="wwrando.zip"),
        ):
            start.side_effect = LauncherWindWaker.PatcherUnavailable("Patcher absent")
            app.open_builtin("The Wind Waker Patcher")
            wait_for(lambda: app._dialogs and not app._dialogs.busy)
            assert "nightly.link" in app._dialogs.body
            app._dialogs.dismiss(animation=False)
            install.assert_not_called()
            start.assert_called_once_with(None)
            start.reset_mock()

            app._drop_file(None, b"partie.aptww")
            wait_for(lambda: app._dialogs and not app._dialogs.busy)
            start.assert_called_once_with("partie.aptww")
            start.reset_mock()
            start.side_effect = None
            install.side_effect = RuntimeError("Hors ligne")
            choose("Télécharger et ouvrir")
            wait_for(lambda: app._dialogs and "Hors ligne" in app._dialogs.body)
            start.assert_not_called()
            install.side_effect = None
            choose("Importer le ZIP et ouvrir")
            wait_for(lambda: not app._dialogs)
            install.assert_called_with("wwrando.zip")
            start.assert_called_once_with("partie.aptww")

            assert install.call_count == 2

        # A packaged executable works offline from the tool, a drop and the patch picker.
        bundled = installation / "tools" / "WindWaker" / "The Wind Waker Archipelago Randomizer.exe"
        bundled.parent.mkdir(parents=True)
        bundled.write_bytes(b"bundled patcher fixture")
        profile = Path(Utils.user_path("WindWaker"))
        models = profile / "models"
        models.mkdir(parents=True, exist_ok=True)
        model = models / "custom.dat"
        model.write_bytes(b"user model")
        settings = profile / "settings.txt"
        settings.write_text("plando_file: previous.aptww\nbase_file: original.iso\n", encoding="utf-8")
        drop = Path.cwd() / "dropped.aptww"
        selected = Path.cwd() / "selected.aptww"
        drop.write_bytes(b"drop")
        selected.write_bytes(b"selected")
        process = Mock()
        process.poll.return_value = None
        digest = hashlib.sha256(bundled.read_bytes()).hexdigest().upper()
        with (
            patch.object(Utils, "local_path", side_effect=isolated_local_path),
            patch.object(LauncherWindWaker, "_PATCHER_SHA256", digest),
            patch.object(LauncherWindWaker, "_patcher_process", None),
            patch.object(LauncherWindWaker.subprocess, "Popen", return_value=process) as popen,
            patch.object(LauncherWindWakerDownload, "install_patcher", side_effect=AssertionError("offline")),
            patch.object(LauncherComponents, "open_filename", return_value=str(selected)),
        ):
            app.open_builtin("The Wind Waker Patcher")
            wait_for(lambda: not app._dialogs)
            assert settings.read_text(encoding="utf-8").startswith("plando_file: previous.aptww")
            process.poll.return_value = 0
            app._drop_file(None, os.fsencode(drop))
            wait_for(lambda: not app._dialogs)
            assert Path(yaml.safe_load(settings.read_text(encoding="utf-8"))["plando_file"]) == drop
            app.open_builtin("Open Patch")
            wait_for(lambda: not app._dialogs)
            config = yaml.safe_load(settings.read_text(encoding="utf-8"))
            assert Path(config["plando_file"]) == selected
            assert config["base_file"] == "original.iso"
            assert model.read_bytes() == b"user model"
            assert popen.call_count == 3
            for args, kwargs in popen.call_args_list:
                assert args[0] == [str(bundled)]
                assert Path(kwargs["cwd"]) == profile
            assert not (Path(Utils.user_path()) / "tools" / "WindWaker").exists()

    release = threading.Event()
    updates = []
    imports = []

    def paused_import(paths, *, on_progress):
        imports.append(threading.current_thread())
        on_progress(1, paths[0])
        assert release.wait(5)
        yield LauncherComponents.APWorldInstallResult(paths[0], "installed", "Chargé")

    def refresh():
        updates.append(threading.current_thread())

    with (
        patch.object(LauncherComponents, "iter_install_apworlds", paused_import),
        patch.object(app, "refresh_components", refresh),
    ):
        app._install_worlds(["first.apworld"])
        try:
            wait_for(lambda: "first.apworld" in app._dialogs.body)
            assert app._dialogs.busy and not app._dialogs.auto_dismiss and not updates
            app._install_worlds(["second.apworld"])
        finally:
            release.set()
        wait_for(lambda: not app._dialogs)
        assert len(imports) == 1 and imports[0] is not threading.main_thread()
        assert updates == [threading.main_thread()]

    with patch.object(LauncherComponents, "iter_install_apworlds", side_effect=SystemExit("interrupted")):
        app._install_worlds(["bad.apworld"])
        wait_for(lambda: not app._dialogs.busy)
        assert app._dialogs.heading == "Installation interrompue" and app._dialogs.auto_dismiss
        app._dialogs.dismiss(animation=False)
    assert not app._installing_worlds
