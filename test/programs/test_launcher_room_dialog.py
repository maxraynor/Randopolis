"""Exercise forwarded room links in the kiosk on a private Win32 desktop."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from threading import Event
from types import ModuleType
from unittest.mock import patch

import pytest


@pytest.mark.gui
@pytest.mark.skipif(os.environ.get("AP_TEST_GUI") != "1" or sys.platform != "win32",
                    reason="requires the isolated Kivy desktop")
def test_launcher_room_dialog(tmp_path):
    root = Path(__file__).resolve().parents[2]
    isolated = tmp_path.resolve()
    env = {
        **os.environ,
        "PYTHONPATH": str(root),
        "APPDATA": str(isolated),
        "LOCALAPPDATA": str(isolated),
        "USERPROFILE": str(isolated),
        "TEMP": str(isolated),
        "TMP": str(isolated),
        "KIVY_HOME": str(isolated / "kivy"),
        "KIVY_LOG_MODE": "PYTHON",
        "KIVY_NO_ARGS": "1",
        "KIVY_NO_CONSOLELOG": "1",
        "KIVY_NO_FILELOG": "1",
        "SKIP_REQUIREMENTS_UPDATE": "1",
    }
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", "-u", str(Path(__file__).resolve()), "--child", str(isolated)],
        cwd=isolated,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    log = isolated / "result.log"
    assert completed.returncode == 0, (
        log.read_text(encoding="utf-8") if log.exists() else completed.stdout + completed.stderr
    )


def _wait_for(predicate, clock, timeout=6):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "Kivy event did not finish in time"
        clock.tick()
        time.sleep(0.01)


def _exercise(tmp):
    import Utils

    Utils.user_path.cached_path = str(tmp)
    with patch("platformdirs.user_config_dir", return_value=str(tmp)):
        from LauncherUI import RandopolisLauncher, _MAX_PENDING_ROOM_LINKS, title
        from kivy.clock import Clock
        from worlds import AutoWorldRegister, LauncherComponents

    text_client = next(c for c in LauncherComponents.components if c.display_name == "Text Client")
    apquest_client = next(c for c in LauncherComponents.components
                          if c.supports_uri and c.game_name == "APQuest")
    # The archive-loading path is covered in test_launcher_apworlds.
    tracker_module = ModuleType("worlds.tracker")
    exec(
        "class TrackerWorld:\n"
        "    game = 'Universal Tracker'\n"
        "def connect_room(uri):\n"
        "    raise AssertionError('The chooser must not launch automatically')\n",
        vars(tracker_module),
    )
    tracker = LauncherComponents.Component("Universal Tracker", func=tracker_module.connect_room,
                                           component_type=LauncherComponents.Type.CLIENT)
    LauncherComponents.components.append(tracker)
    secret = "TEST-ROOM-CREDENTIAL-DO-NOT-DISPLAY"
    cold_uri = f"archipelago://localhost:38281?game=missing-cold&password={secret}"
    first_uri = f"archipelago://localhost:38281?game=APQuest&password={secret}-one"
    second_uri = f"archipelago://localhost:38281?game=missing-two&password={secret}-two"

    app = RandopolisLauncher([text_client], (cold_uri,))
    app.root = app.build()
    app.root.ids.splash.start()
    with (
        patch.object(app, "refresh_components"),
        patch.object(app, "open_component") as open_component,
        patch.dict(sys.modules, {"worlds.tracker": tracker_module}),
        patch.dict(AutoWorldRegister.world_types, {"Universal Tracker": tracker_module.TrackerWorld}),
    ):
        # A forwarded copy received during loading must coalesce into the cold chooser.
        app.receive_room_link(cold_uri)
        app.receive_room_link(cold_uri)
        app.receive_room_link(first_uri)
        app.receive_room_link(first_uri)
        app.receive_room_link(second_uri)
        app.receive_room_link(None)
        assert list(app._room_link_queue) == [cold_uri, first_uri, second_uri]

        app._finish_loading("all", [], 0)
        cold_dialog = app._dialogs
        assert cold_dialog is not None
        assert cold_dialog.heading == "Rejoindre une partie"
        assert "2 autres liens en attente" in cold_dialog.body
        assert list(app._room_link_queue) == [first_uri, second_uri]
        Clock.tick()
        assert app._dialogs is cold_dialog
        assert all(secret not in value for value in (cold_dialog.heading, cold_dialog.body))
        cold_captions = [button.caption for button in cold_dialog.ids.actions.children]
        assert cold_captions.count(title(tracker)) == 1
        assert title(text_client) in cold_captions
        assert all(secret not in caption for caption in cold_captions)
        open_component.assert_not_called()
        app.receive_room_link(cold_uri)
        assert list(app._room_link_queue) == [first_uri, second_uri]

        cold_choice = next(button for button in cold_dialog.ids.actions.children
                           if button.caption == title(text_client))
        cold_choice.trigger_action(duration=0)
        open_component.assert_called_once_with(text_client, cold_uri)
        # A registered client that is removed must disappear from the next chooser.
        LauncherComponents.components.remove(tracker)

        # The queued requests remain hidden behind an in-flight APWorld install.
        release = Event()

        def paused_install(paths, *, on_progress):
            on_progress(1, paths[0])
            assert release.wait(5)
            yield LauncherComponents.APWorldInstallResult(paths[0], "installed", "Chargé")

        with patch.object(LauncherComponents, "iter_install_apworlds", paused_install):
            app._install_worlds(["launcher-room-dialog-test.apworld"])
            install_dialog = app._dialogs
            assert install_dialog is not None and install_dialog.heading == "Installation des APWorlds"
            Clock.tick()
            assert app._dialogs is install_dialog
            release.set()
            _wait_for(lambda: app._dialogs is not None and app._dialogs.heading == "Rejoindre une partie", Clock)

        room_dialog = app._dialogs
        assert room_dialog is not None
        assert "Un autre lien en attente" in room_dialog.body
        assert any(button.caption == title(text_client) for button in room_dialog.ids.actions.children)
        assert any(button.caption == title(apquest_client) for button in room_dialog.ids.actions.children)
        assert all(button.caption != title(tracker) for button in room_dialog.ids.actions.children)
        assert all(secret not in value for value in (room_dialog.heading, room_dialog.body))
        app.receive_room_link(first_uri)
        assert list(app._room_link_queue) == [second_uri]

        first_choice = next(button for button in room_dialog.ids.actions.children
                            if button.caption == title(apquest_client))
        first_choice.trigger_action(duration=0)
        assert open_component.call_args.args == (apquest_client, first_uri)
        _wait_for(lambda: app._dialogs is not None, Clock)

        room_dialog = app._dialogs
        assert room_dialog is not None and room_dialog.heading == "Rejoindre une partie"
        assert room_dialog.body == "Choisissez le client à utiliser pour cette connexion."
        second_choice = next(button for button in room_dialog.ids.actions.children
                             if button.caption == title(text_client))
        second_choice.trigger_action(duration=0)
        assert open_component.call_args.args == (text_client, second_uri)
        Clock.tick()
        assert app._dialogs is None
        assert not app._room_link_queue and app._active_room_uri is None

        # A link must wait for an unrelated dialog. Resolve clients only after
        # it closes, so a newly registered APWorld can handle the request.
        original_dialog = app.dialog("Commentaire du YAML", "Texte en cours")
        late_uri = f"archipelago://Alice%20Example:{secret}@[::1]:4184?game=NewWorld&room=%2f"
        app.receive_room_link(late_uri)
        Clock.tick()
        assert app._dialogs is original_dialog and original_dialog.body == "Texte en cours"
        custom = LauncherComponents.Component("NewWorld Client", component_type=LauncherComponents.Type.CLIENT,
                                              supports_uri=True, game_name="NewWorld")
        with patch.object(LauncherComponents, "components", [text_client, custom, tracker]):
            original_dialog.dismiss(animation=False)
            _wait_for(lambda: app._dialogs is not None, Clock)
            dialog = app._dialogs
            captions = [button.caption for button in dialog.ids.actions.children]
            assert captions.count(title(tracker)) == 1
            assert title(text_client) in captions and title(custom) in captions
            assert all(secret not in value for value in (dialog.heading, dialog.body, *captions))
            choice = next(b for b in dialog.ids.actions.children if b.caption == title(tracker))
            choice.trigger_action(duration=0)
            assert open_component.call_args.args == (tracker, late_uri)

            # The compatible game client remains selectable as well.
            custom_uri = "archipelago://localhost:4184?game=NewWorld&room=other"
            app.receive_room_link(custom_uri)
            _wait_for(lambda: app._dialogs is not None, Clock)
            choice = next(b for b in app._dialogs.ids.actions.children if b.caption == title(custom))
            choice.trigger_action(duration=0)
            assert open_component.call_args.args == (custom, custom_uri)

        # The previously loaded module alone is insufficient once its component is removed.
        app.receive_room_link("archipelago://localhost:4184?game=removed-tracker")
        _wait_for(lambda: app._dialogs is not None, Clock)
        assert all(button.caption != title(tracker) for button in app._dialogs.ids.actions.children)
        choice = next(b for b in app._dialogs.ids.actions.children if b.caption == title(text_client))
        choice.trigger_action(duration=0)

        # Distinct arrivals are capped, and stop discards the queued credentials.
        for index in range(_MAX_PENDING_ROOM_LINKS + 2):
            app.receive_room_link(f"archipelago://localhost:38281?game=missing-{index}&password={secret}")
        assert len(app._room_link_queue) == _MAX_PENDING_ROOM_LINKS
        app.on_stop()
        assert not app._room_link_queue and app._active_room_uri is None


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--child":
        raise SystemExit(2)
    tmp = Path(sys.argv[2])
    tmp.mkdir(parents=True, exist_ok=True)
    with (tmp / "result.log").open("w", encoding="utf-8", buffering=1) as stream:
        sys.stdout = sys.stderr = stream
        try:
            _exercise(tmp)
        except BaseException:
            traceback.print_exc()
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
