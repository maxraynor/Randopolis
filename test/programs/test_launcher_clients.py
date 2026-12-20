"""Launcher routing must continue to work for clients registered by APWorlds."""

import runpy
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import Launcher
from worlds import LauncherComponents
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


def test_open_uri_argument_accepts_one_valid_link_without_normalizing_it():
    uri = "ARCHIPELAGO://Alice%20B:None@localhost:4184?game=Demo%202&room=local"

    assert Launcher._parse_open_uri_argument(("--OPEN-URI", uri)) == uri
    ipv6 = "archipelago://Alice:%22pass%22@[::1]:38281"
    assert Launcher._parse_open_uri_argument(("--open-uri", ipv6)) == ipv6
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
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock(update=check_directory))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(install_dir / filename))
    monkeypatch.setattr(sys, "argv", [launcher_path, "--open-uri", "archipelago://localhost:4184"])
    with pytest.raises(RuntimeError, match="ModuleUpdate stub reached"):
        runpy.run_path(launcher_path, run_name="__main__")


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
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock())
    monkeypatch.setattr(LauncherComponents, "components", [client])
    monkeypatch.setattr(sys, "argv", [launcher_path, *request_args])
    with patch("multiprocessing.set_start_method"), patch("Utils.init_logging"):
        runpy.run_path(launcher_path, run_name="__main__")

    assert calls == [(callback_args, client_argv)]


def test_protocol_hands_uri_to_chooser_without_leaking_it_to_spawned_clients(monkeypatch):
    uri = "archipelago://Alice:private-pass@localhost:4184?game=Demo"
    launcher_path = str(Path(Launcher.__file__).resolve())
    text = Component("Text Client", func=Mock())
    ui = Mock()
    monkeypatch.setitem(sys.modules, "LauncherUI", ui)
    monkeypatch.setitem(sys.modules, "ModuleUpdate", Mock())
    monkeypatch.setattr(LauncherComponents, "components", [text])
    monkeypatch.setattr(sys, "argv", [launcher_path, "--open-uri", uri])
    with patch("multiprocessing.set_start_method"), patch("Utils.init_logging"), patch("os.chdir"):
        runpy.run_path(launcher_path, run_name="__main__")

    ui.RandopolisLauncher.assert_called_once_with([text], (uri,))
    assert sys.argv == [launcher_path]
