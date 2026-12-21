"""Use the real kiosk controls with a private test feed. Never run setup or contact GitHub."""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1", reason="requires a Kivy display")
def test_release_dialog(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root), SKIP_REQUIREMENTS_UPDATE="1",
               KIVY_HOME=str(tmp_path / "kivy"), USERPROFILE=str(tmp_path), APPDATA=str(tmp_path),
               LOCALAPPDATA=str(tmp_path), KIVY_NO_ARGS="1")
    subprocess.run([sys.executable, __file__], cwd=tmp_path, env=env, check=True, timeout=60)


def _exercise():
    import RandopolisFeed
    import RandopolisUpdater
    import Utils
    from RandopolisRelease import Release, UpdateError

    Utils.user_path.cached_path = str(Path.cwd())
    with patch("platformdirs.user_config_dir", return_value=str(Path.cwd())):
        from LauncherUI import RandopolisLauncher

    from kivy.clock import Clock

    def wait_for(predicate):
        deadline = time.monotonic() + 8
        while not predicate():
            assert time.monotonic() < deadline, app.update_message
            Clock.tick()

    def action(name):
        button = control(name)
        assert not button.disabled and button.visible
        button.trigger_action(duration=0)

    def control(name):
        buttons = app._dialogs.ids.actions.children[0].ids
        return buttons["release_" + name]

    def rect(button):
        x, y = button.to_window(*button.pos)
        return x, y, x + button.width, y + button.height

    old_check = threading.Event()
    start = threading.Event()
    beta_start = threading.Event()
    transfer = threading.Event()
    downloaded = []
    candidate = RandopolisFeed.Candidate(Release("V1.1.0-beta.3", "beta", 12000, "a" * 64), b"stub")

    def check(channel):
        if channel == "stable":
            start.set()
            old_check.wait(6)  # Deliberately finish after switching to beta.
            return None
        beta_start.set()
        return candidate

    def install(offer, progress, cancel):
        assert offer is candidate
        downloaded.append(offer.release.tag)
        progress(3000, 12000)
        if len(downloaded) == 1:
            assert cancel.wait(6)
            raise UpdateError("Annulé")
        progress(12000, 12000)
        assert not cancel.is_set()
        transfer.set()

    app = RandopolisLauncher()
    app.root = app.build()
    app.ready = True
    with (patch.object(RandopolisUpdater, "installed", return_value=True),
          patch.object(RandopolisFeed, "check", side_effect=check),
          patch.object(RandopolisUpdater, "install", side_effect=install),
          patch.object(app, "stop") as stop):
        app.updates.start()
        wait_for(start.is_set)
        assert not app._dialogs  # Startup does not interrupt the kiosk.
        app.root.ids.launcher_update.trigger_action(duration=0)
        action("beta")
        check_button = control("check")
        wait_for(lambda: check_button.width > 0 and check_button.height > 0)
        for _ in range(6):
            Clock.tick()
        assert check_button.visible and check_button.disabled
        x, y, right, top = rect(check_button)
        old_check.set()
        wait_for(beta_start.is_set)
        wait_for(lambda: app.update_state == "available")
        for _ in range(5):
            Clock.tick()
        assert app.release_channel == "beta"
        assert Utils.persistent_load()["launcher"]["release_channel"] == "beta"
        assert app.update_state == "available" and not downloaded
        for name in ("install", "github"):
            button = control(name)
            assert button.visible and not button.disabled
            x2, y2, right2, top2 = rect(button)
            assert x2 >= right or right2 <= x or y2 >= top or top2 <= y
        action("stable")
        wait_for(lambda: app.update_state == "current" and app.update_wait > 0)
        check_button = control("check")
        assert check_button.visible and check_button.disabled
        assert check_button.caption.startswith("Vérifier dans ")
        action("beta")
        wait_for(lambda: app.update_state == "available")
        action("install")
        wait_for(lambda: app.update_progress == .25)
        assert app._dialogs.busy and not app._dialogs.auto_dismiss
        action("cancel")
        wait_for(lambda: app.update_state == "available")
        stop.assert_not_called()
        assert not app._dialogs.busy and app._dialogs.auto_dismiss
        action("install")
        wait_for(transfer.is_set)
        wait_for(lambda: stop.called)
        assert app.update_state == "preparing" and app.update_progress == 1
        assert len(downloaded) == 2
        stop.assert_called_once_with()
        app.updates.stop()
        app._dialogs.dismiss(animation=False)


if __name__ == "__main__":
    _exercise()
