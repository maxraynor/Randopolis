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
    import threading
    import time
    from unittest.mock import patch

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

        with (
            patch.object(LauncherWindWakerDownload, "install_patcher") as install,
            patch.object(LauncherWindWaker, "launch_patcher") as start,
            patch.object(Utils, "open_filename", return_value="wwrando.zip"),
        ):
            app.open_builtin("The Wind Waker Patcher")
            assert "nightly.link" in app._dialogs.body
            app._dialogs.dismiss(animation=False)
            install.assert_not_called()
            start.assert_not_called()

            app._drop_file(None, b"partie.aptww")
            install.side_effect = RuntimeError("Hors ligne")
            choose("Télécharger et ouvrir")
            wait_for(lambda: app._dialogs and app._dialogs.body == "Hors ligne")
            start.assert_not_called()
            install.side_effect = None
            choose("Importer le ZIP et ouvrir")
            wait_for(lambda: not app._dialogs)
            install.assert_called_with("wwrando.zip")
            start.assert_called_once_with("partie.aptww")

            exe = LauncherWindWaker.patcher_path()
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.touch()
            app.open_builtin("The Wind Waker Patcher")
            wait_for(lambda: not app._dialogs)
            assert install.call_count == 2
            start.assert_called_with(None)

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
