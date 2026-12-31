"""Launcher routing must continue to work for clients registered by APWorlds."""

import importlib.util
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import Launcher
from worlds import AutoWorldRegister, LauncherComponents
from worlds.LauncherComponents import Component, SuffixIdentifier, Type


def test_room_link_uses_live_registry_and_preserves_original_arguments():
    uri = "archipelago://Alice%20B:None@localhost:4184?game=Demo%202&room=local"
    text = Component("Text Client", func=Mock())
    game = Component("Game", func=Mock(), component_type=Type.CLIENT, supports_uri=True, game_name="Demo 2")
    other = Component("Alternative", func=Mock(), component_type=Type.CLIENT, supports_uri=True, game_name="Demo 2")
    no_uri = Component("Offline Client", func=Mock(), game_name="Demo 2")
    with patch.object(LauncherComponents, "components", [text, no_uri]), patch.object(Launcher, "run_gui") as gui:
        Launcher.main({"Patch|Game|Component|url": uri})
        text.func.assert_called_once_with(uri)
        gui.assert_not_called()

        # An APWorld can register one or more additional clients while the launcher is open.
        LauncherComponents.components.extend([game, other])
        Launcher.main({"Patch|Game|Component|url": uri, "args": ("--extra",)})
        gui.assert_called_once_with([text, game, other], (uri, "--extra"))
        no_uri.func.assert_not_called()
        game.func.assert_not_called()
        other.func.assert_not_called()


def test_unpacked_tracker_is_available_without_an_apworld_archive(tmp_path):
    package = tmp_path / "tracker"
    package.mkdir()
    init = package / "__init__.py"
    init.write_text(
        "class TrackerWorld:\n"
        "    game = 'Universal Tracker'\n"
        "def connect_room(uri):\n"
        "    raise AssertionError('unexpected launch')\n",
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location("worlds.tracker", init)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = Component("Text Client", func=Mock())
    tracker = Component("Universal Tracker", func=module.connect_room, component_type=Type.CLIENT)
    impostor = Component("Universal Tracker", func=Mock(), component_type=Type.CLIENT)
    with (
        patch.dict(sys.modules, {"worlds.tracker": module}),
        patch.dict(AutoWorldRegister.world_types, {"Universal Tracker": module.TrackerWorld}),
        patch.object(LauncherComponents, "components", [text, impostor, tracker]),
    ):
        assert Launcher.room_client_choices([text]) == [text, tracker]
        assert Launcher.room_client_choices([text, tracker]) == [text, tracker]
        LauncherComponents.components.remove(tracker)
        assert Launcher.room_client_choices([text]) == [text]


def test_open_uri_argument_accepts_one_valid_link_without_normalizing_it():
    uri = "ARCHIPELAGO://Alice%20B:None@localhost:4184?game=Demo%202&room=local"

    assert Launcher._parse_open_uri_argument(("--OPEN-URI", uri)) == uri
    ipv6 = "archipelago://Alice:%22pass%22@[::1]:38281"
    assert Launcher._parse_open_uri_argument(("--open-uri", ipv6)) == ipv6
    randopolis_uri = "RaNDoPoLiS://Alice%2520B:pass%2F@[2001:db8::1]:38281?game=Demo%20%32&room=%2f"
    assert Launcher._parse_open_uri_argument(("--open-uri", randopolis_uri)) == (
        "archipelago://Alice%2520B:pass%2F@[2001:db8::1]:38281?game=Demo%20%32&room=%2f"
    )
    assert Launcher._parse_open_uri_argument(("Custom Client", "--", "--open-uri", uri)) is None


def test_open_uri_argument_rejects_malformed_or_extra_arguments_without_echoing_uri():
    uri = "archipelago://Alice:private-pass@localhost:not-a-port?game=Demo"
    invalid_arguments = (
        ("--open-uri",),
        ("--open-uri", "https://example.com/"),
        ("--open-uri", "archipelago://"),
        ("--open-uri", uri),
        ("--open-uri", "archipelago://host:"),
        ("--open-uri", "archipelago://host:0"),
        ("--open-uri", "archipelago://host:65536"),
        ("--open-uri", "archipelago://[::1"),
        ("--open-uri", "archipelago://host/?game=Bad%2"),
        ("--open-uri", "archipelago://host/?game=Bad name"),
        ("--open-uri", 'archipelago://host/"'),
        ("--open-uri", "archipelago://host\\path"),
        ("--open-uri", "archipelago://host:123?game=Demo", "--extra"),
        ("--open-uri=archipelago://host:123?game=Demo",),
        ("--open-uri", "randopolis://"),
        ("--open-uri", "RANDOPOLIS://Alice:private-pass@localhost:not-a-port?game=Demo"),
        ("--open-uri", "randopolis://host/?game=Bad%"),
        ("--open-uri", "randopolis://host:123?game=Demo", "--extra"),
    )

    for arguments in invalid_arguments:
        with pytest.raises(ValueError) as error:
            Launcher._parse_open_uri_argument(arguments)
        assert "private-pass" not in str(error.value)


def test_open_uri_always_opens_client_chooser_with_text_client_alone_or_compatible_clients():
    uri = "ARCHIPELAGO://Alice%20B:None@localhost:4184?game=Demo%202&room=local"
    text = Component("Text Client", func=Mock())
    game = Component("Game", func=Mock(), component_type=Type.CLIENT, supports_uri=True, game_name="Demo 2")
    with patch.object(LauncherComponents, "components", [text]), patch.object(Launcher, "run_gui") as gui:
        Launcher.main({"Patch|Game|Component|url": uri, "open_uri": True})
        gui.assert_called_once_with([text], (uri,))
        text.func.assert_not_called()

        gui.reset_mock()
        LauncherComponents.components.append(game)
        Launcher.main({"Patch|Game|Component|url": uri, "open_uri": True})
        gui.assert_called_once_with([text, game], (uri,))
        game.func.assert_not_called()


def test_randopolis_positional_link_normalizes_for_text_client_and_dynamic_apworld_clients():
    uri = "RaNdOpOlIs://Alice%20B:None@[::1]:4184?game=Demo%202&room=local"
    native_uri = "archipelago://Alice%20B:None@[::1]:4184?game=Demo%202&room=local"
    text = Component("Text Client", func=Mock())
    game = Component("Game", func=Mock(), component_type=Type.CLIENT, supports_uri=True, game_name="Demo 2")
    alternative = Component("Alternative", func=Mock(), component_type=Type.CLIENT,
                            supports_uri=True, game_name="Demo 2")
    with patch.object(LauncherComponents, "components", [text]), patch.object(Launcher, "run_gui") as gui:
        # With no registered game client the legacy path launches Text Client directly.
        Launcher.main({"Patch|Game|Component|url": uri})
        text.func.assert_called_once_with(native_uri)
        gui.assert_not_called()

        # APWorld clients registered after launch receive the native scheme through the chooser.
        LauncherComponents.components.extend([game, alternative])
        Launcher.main({"Patch|Game|Component|url": uri, "args": ("--extra",)})
        gui.assert_called_once_with([text, game, alternative], (native_uri, "--extra"))
        game.func.assert_not_called()
        alternative.func.assert_not_called()


def test_open_uri_normalizes_randopolis_before_always_opening_chooser():
    uri = "RANDOPOLIS://Alice:None@localhost:4184?game=Demo"
    native_uri = "archipelago://Alice:None@localhost:4184?game=Demo"
    text = Component("Text Client", func=Mock())
    game = Component("Game", func=Mock(), component_type=Type.CLIENT, supports_uri=True, game_name="Demo")
    with patch.object(LauncherComponents, "components", [text, game]), patch.object(Launcher, "run_gui") as gui:
        normalized = Launcher._parse_open_uri_argument(("--open-uri", uri))
        Launcher.main({"Patch|Game|Component|url": normalized, "open_uri": True})

    gui.assert_called_once_with([text, game], (native_uri,))
    text.func.assert_not_called()
    game.func.assert_not_called()


def test_malformed_positional_room_link_is_rejected_without_echoing_credentials():
    uri = "randopolis://Alice:private-pass@localhost:not-a-port?game=Demo"

    with pytest.raises(ValueError) as error:
        Launcher.main({"Patch|Game|Component|url": uri})

    assert "private-pass" not in str(error.value)


@pytest.mark.parametrize("arguments", [
    ("--open-uri", "RaNdOpOlIs://Alice:private-pass@localhost:not-a-port"),
    ("randopolis://Alice:private-pass@localhost:not-a-port",),
])
def test_cli_rejects_malformed_room_links_without_echoing_credentials(arguments, monkeypatch, capsys):
    launcher_path = str(Path(Launcher.__file__).resolve())
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock())
    monkeypatch.setattr(sys, "argv", [launcher_path, *arguments])
    with patch("multiprocessing.set_start_method"), patch("Utils.init_logging"):
        with pytest.raises(SystemExit) as error:
            runpy.run_path(launcher_path, run_name="__main__")

    assert error.value.code == 2
    assert "private-pass" not in capsys.readouterr().err


@pytest.mark.parametrize("filename", ["Randopolis.exe", "RandopolisLauncher.exe", "ArchipelagoLauncher.exe"])
def test_open_uri_sets_launcher_working_directory_before_module_updates(tmp_path, monkeypatch, filename):
    launcher_path = str(Path(Launcher.__file__).resolve())
    install_dir = tmp_path / "launcher"
    unrelated_dir = tmp_path / "downloads"
    install_dir.mkdir()
    unrelated_dir.mkdir()

    def check_directory():
        assert Path.cwd() == install_dir
        raise RuntimeError("ModuleUpdate stub reached")

    monkeypatch.chdir(unrelated_dir)
    activation = Mock()
    monkeypatch.setitem(sys.modules, "LauncherActivation", activation)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock(update=check_directory))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(install_dir / filename))
    monkeypatch.setattr(sys, "argv", [launcher_path, "--open-uri", "archipelago://localhost:4184"])
    with pytest.raises(RuntimeError, match="ModuleUpdate stub reached"):
        runpy.run_path(launcher_path, run_name="__main__")
    if sys.platform == "win32":
        activation.claim_or_forward.return_value.close.assert_called_once_with()


@pytest.mark.parametrize(("arguments", "link"), [
    ([], None),
    (["--open-uri", "randopolis://Alice%20B:None@localhost:4184?game=Demo%202&room=X"],
     "archipelago://Alice%20B:None@localhost:4184?game=Demo%202&room=X"),
    (["--open-uri", "archipelago://Lona:None@localhost:4184?game=APQuest"],
     "archipelago://Lona:None@localhost:4184?game=APQuest"),
])
def test_activation_exits_before_loading_worlds_or_creating_another_window(monkeypatch, arguments, link):
    launcher_path = str(Path(Launcher.__file__).resolve())
    activation, update, ui = Mock(), Mock(), Mock()
    activation.claim_or_forward.return_value = None
    monkeypatch.setitem(sys.modules, "LauncherActivation", activation)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", update)
    monkeypatch.setitem(sys.modules, "LauncherUI", ui)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", [launcher_path, *arguments])
    with patch("os.chdir"), patch("Utils.init_logging") as init_logging, pytest.raises(SystemExit) as result:
        runpy.run_path(launcher_path, run_name="__main__")
    assert result.value.code == 0
    assert activation.claim_or_forward.call_count == 1
    received, validate = activation.claim_or_forward.call_args.args
    assert received == link
    assert not validate("https://example.com/")
    update.update.assert_not_called()
    init_logging.assert_not_called()
    ui.RandopolisLauncher.assert_not_called()


def test_failed_handoff_does_not_duplicate_the_kiosk_or_log_credentials(monkeypatch, capsys):
    launcher_path = str(Path(Launcher.__file__).resolve())
    uri = "randopolis://Alice:private-pass@localhost:4184?game=APQuest"
    activation, update = Mock(), Mock()
    activation.claim_or_forward.side_effect = OSError(uri)
    monkeypatch.setitem(sys.modules, "LauncherActivation", activation)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", update)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", [launcher_path, "--open-uri", uri])
    with patch("os.chdir"), pytest.raises(SystemExit) as result:
        runpy.run_path(launcher_path, run_name="__main__")
    assert result.value.code == 1
    assert "private-pass" not in capsys.readouterr().err
    update.update.assert_not_called()


@pytest.mark.parametrize("minimized", [False, True])
def test_activation_wakes_only_minimized_windows_and_uses_the_ui_thread(monkeypatch, minimized):
    import ctypes

    activation, app, user32, clock, window = (Mock() for _ in range(5))
    app._stopped = False
    user32.IsIconic.return_value = minimized
    window.get_window_info.return_value.window = 4321
    monkeypatch.setattr(ctypes, "WinDLL", Mock(return_value=user32), raising=False)
    monkeypatch.setitem(sys.modules, "kivy.clock", Mock(Clock=clock))
    monkeypatch.setitem(sys.modules, "kivy.core.window", Mock(Window=window))
    Launcher._bind_activation(activation, app)
    receive = activation.bind.call_args.args[0]
    receive("randopolis://Lona:None@localhost:4184?game=APQuest")
    if minimized:
        user32.ShowWindowAsync.assert_called_once_with(4321, 9)
    else:
        user32.ShowWindowAsync.assert_not_called()
    app.receive_room_link.assert_not_called()
    window.raise_window.assert_not_called()
    clock.schedule_once.call_args.args[0](0)
    window.raise_window.assert_called_once_with()
    app.receive_room_link.assert_called_once_with("archipelago://Lona:None@localhost:4184?game=APQuest")

    # Queued callbacks must be harmless if the user closed the window meanwhile.
    receive(None)
    app._stopped = True
    clock.schedule_once.call_args.args[0](0)
    window.raise_window.assert_called_once_with()
    app.receive_room_link.assert_called_once()


def test_frozen_launcher_routing(monkeypatch):
    monkeypatch.setattr(LauncherComponents, "is_frozen", lambda: True)
    monkeypatch.setattr(LauncherComponents, "local_path", lambda name: name)
    expected = "Randopolis.exe" if LauncherComponents.is_windows else "ArchipelagoLauncher"
    for name in ("Launcher", "ArchipelagoLauncher.exe", "RandopolisLauncher.exe", expected):
        assert LauncherComponents.get_exe(name) == [expected]

    # Custom clients with only a Python callback reopen the launcher for a patch.
    launcher = next(c for c in LauncherComponents.components if c.script_name == "Launcher")
    client = Component("Custom Client", func=Mock(), file_identifier=SuffixIdentifier(".apdemo"))
    with (
        patch.object(LauncherComponents, "components", [launcher, client]),
        patch.object(LauncherComponents, "open_filename", return_value="Player One.apdemo"),
        patch.object(LauncherComponents, "launch_exe") as launch,
    ):
        LauncherComponents.open_patch()
        launch.assert_called_once_with([expected, "Player One.apdemo"], False)


def test_custom_client_handles_patch_and_cli_without_opening_the_kiosk():
    run = Mock()
    refresh = Mock()
    client = Component("Standalone", func=run, component_type=Type.CLIENT,
                       file_identifier=SuffixIdentifier(".apdemo"))
    with (
        patch.object(LauncherComponents, "components", [client]),
        patch.object(Launcher, "refresh_components", refresh),
        patch.object(Launcher, "run_gui") as gui,
    ):
        Launcher.main({"Patch|Game|Component|url": "Player One.apdemo", "args": ("--connect", "localhost")})
        run.assert_called_once_with("Player One.apdemo", "--connect", "localhost")
        run.reset_mock()
        Launcher.main({"Patch|Game|Component|url": client.display_name, "args": ("--offline",)})
        run.assert_called_once_with("--offline")
        assert refresh.call_count == 2
        gui.assert_not_called()


@pytest.mark.parametrize(("request_args", "callback_args", "client_argv"), [
    (["Standalone"], (), []),
    (["Standalone", "--", "--offline"], ("--offline",), ["--offline"]),
    (["Player One.apdemo"], ("Player One.apdemo",), []),
])
def test_spawned_client_does_not_inherit_launcher_arguments(monkeypatch, request_args, callback_args, client_argv):
    """Some APWorlds call parse_args() without arguments in their spawned client."""
    launcher_path = str(Path(Launcher.__file__).resolve())
    calls = []

    def run(*args):
        calls.append((args, sys.argv[1:]))

    client = Component("Standalone", func=run, component_type=Type.CLIENT,
                       file_identifier=SuffixIdentifier(".apdemo"))
    activation = Mock()
    monkeypatch.setitem(sys.modules, "LauncherActivation", activation)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock())
    monkeypatch.setattr(LauncherComponents, "components", [client])
    monkeypatch.setattr(sys, "argv", [launcher_path, *request_args])
    with patch("multiprocessing.set_start_method"), patch("Utils.init_logging"):
        runpy.run_path(launcher_path, run_name="__main__")

    assert calls == [(callback_args, client_argv)]
    activation.claim_or_forward.assert_not_called()


def test_protocol_hands_uri_to_chooser_without_leaking_it_to_spawned_clients(monkeypatch):
    uri = "archipelago://Alice:private-pass@localhost:4184?game=Demo"
    launcher_path = str(Path(Launcher.__file__).resolve())
    text = Component("Text Client", func=Mock())
    ui = Mock()
    ui.RandopolisLauncher.return_value.restart_requested = False
    activation = Mock()
    owner = activation.claim_or_forward.return_value
    process = Mock()
    process.join.side_effect = lambda: owner.close.assert_called_once_with()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "LauncherActivation", activation)
    monkeypatch.setitem(sys.modules, "LauncherUI", ui)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock())
    monkeypatch.setattr(LauncherComponents, "components", [text])
    monkeypatch.setattr(LauncherComponents, "processes", [process])
    monkeypatch.setattr(sys, "argv", [launcher_path, "--open-uri", uri])
    with (patch("multiprocessing.set_start_method"), patch("Utils.init_logging"), patch("os.chdir"),
          patch("subprocess.Popen") as restart):
        runpy.run_path(launcher_path, run_name="__main__")

    restart.assert_not_called()
    ui.RandopolisLauncher.assert_called_once_with([text], (uri,))
    process.join.assert_called_once_with()
    assert sys.argv == [launcher_path]
