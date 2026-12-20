"""Launcher routing must continue to work for clients registered by APWorlds."""

from unittest.mock import Mock, patch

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
