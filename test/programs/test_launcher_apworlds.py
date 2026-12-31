"""APWorld installation APIs operate on explicit paths without prompting per file."""

import json
import sys
import types
import zipfile
from functools import partial
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import worlds
from worlds import LauncherComponents


@pytest.fixture
def isolated_world_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(worlds, "user_folder", str(tmp_path / "installed"))
    Path(worlds.user_folder).mkdir()
    monkeypatch.setattr(worlds, "world_sources", [])
    monkeypatch.setattr(worlds, "apworld_module_specs", {})
    monkeypatch.setattr(worlds, "failed_world_loads", {})
    monkeypatch.setattr(worlds.AutoWorldRegister, "world_types", {})
    yield worlds
    for module_name in tuple(sys.modules):
        if module_name.startswith("worlds.unit_test_"):
            sys.modules.pop(module_name, None)


def make_apworld(path: Path, module_name: str, game: str, init: str = "", *, world_version: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "game": game,
        "version": 7,
        "compatible_version": 7,
    }
    if world_version:
        manifest["world_version"] = world_version
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{module_name}/__init__.py", init)
        archive.writestr(f"{module_name}/archipelago.json", json.dumps(manifest))
    return path


def world_class(game: str, name: str = "TestWorld") -> str:
    return (
        "from worlds.AutoWorld import World\n"
        f"class {name}(World):\n"
        f"    game = {game!r}\n"
        "    item_name_to_id = {}\n"
        "    location_name_to_id = {}\n"
    )


def test_install_batch_continues_after_invalid_archive(isolated_world_registry, tmp_path):
    invalid = tmp_path / "broken.apworld"
    invalid.write_bytes(b"not a zip")
    valid = make_apworld(
        tmp_path / "unit_test_valid.apworld", "unit_test_valid", "Installer Test Valid",
        world_class("Installer Test Valid"),
    )

    results = LauncherComponents.install_apworlds((str(invalid), str(valid)))

    assert [result.status for result in results] == ["failed", "installed"]
    assert "invalide" in results[0].message.lower()
    assert (Path(isolated_world_registry.user_folder) / valid.name).is_file()
    assert "Installer Test Valid" in isolated_world_registry.AutoWorldRegister.world_types


@pytest.mark.usefixtures("isolated_world_registry")
def test_new_apworld_client_is_available_without_restarting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Follow a custom client from its archive into both the catalog and the room chooser."""
    import Launcher
    from LauncherCatalog import filter_components

    registry = list(LauncherComponents.components)
    monkeypatch.setattr(LauncherComponents, "components", registry)
    game = "Installer Test Live"
    archive = make_apworld(
        tmp_path / "unit_test_live.apworld", "unit_test_live", game,
        world_class(game)
        + "from worlds.LauncherComponents import Component, Type, components\n"
        + "components.append(Component('Live Client', game_name=TestWorld.game, component_type=Type.CLIENT,\n"
        + "                            supports_uri=True, func=lambda uri: uri))\n",
    )
    link = "randopolis://Test:None@localhost:38281?game=Installer%20Test%20Live&room=local"
    normalized = Launcher._parse_open_uri_argument(["--open-uri", link])
    assert normalized is not None and normalized == link.replace("randopolis:", "archipelago:")
    assert Launcher.handle_uri(normalized)[0] == []
    assert not filter_components(registry, "CLIENT", game, [])

    result, = LauncherComponents.install_apworlds([str(archive)])
    assert result.status == "installed"
    custom, = filter_components(registry, "CLIENT", game, [])
    assert custom.display_name == "Live Client"
    assert custom.func is not None
    assert filter_components(registry, "favorites", "", ["Live Client"]) == [custom]
    for scheme in ("randopolis", "archipelago"):
        uri = Launcher._parse_open_uri_argument(["--open-uri", link.replace("randopolis:", scheme + ":")])
        assert uri is not None and uri == normalized
        clients, fallback = Launcher.handle_uri(uri)
        assert clients == [custom] and fallback.display_name == "Text Client"
        assert custom.func(uri) == normalized


@pytest.fixture
def future_tracker(isolated_world_registry, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Install a Tracker with a different package and a renamed callback in a submodule."""
    import Launcher

    text = LauncherComponents.Component("Text Client", func=Mock())
    game = LauncherComponents.Component("Game Client", func=Mock(), component_type=LauncherComponents.Type.CLIENT,
                                        supports_uri=True, game_name="Example Game")
    impostor = LauncherComponents.Component("Universal Tracker", func=Mock(),
                                            component_type=LauncherComponents.Type.CLIENT)
    registry = [text, game, impostor]
    monkeypatch.setattr(LauncherComponents, "components", registry)
    # Preserve any existing modules if the test runner has already imported them.
    for name in ("worlds.future_tracker", "worlds.future_tracker.client"):
        monkeypatch.setitem(sys.modules, name, None)
        sys.modules.pop(name)
    monkeypatch.setattr(worlds, "future_tracker", None, raising=False)

    assert Launcher.room_client_choices([text, game]) == [text, game]

    archive = make_apworld(
        tmp_path / "future_tracker.apworld", "future_tracker", "Universal Tracker",
        world_class("Universal Tracker")
        + "from worlds.LauncherComponents import Component, Type, components\n"
        + "from .client import connect_room\n"
        + "components.append(Component('Universal Tracker', func=connect_room, component_type=Type.CLIENT, "
        + "supports_uri=True, game_name='Example Game'))\n",
        world_version="99.0.0",
    )
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr(
            "future_tracker/client.py",
            "calls = []\n"
            "def connect_room(uri):\n"
            "    calls.append(uri)\n"
            "def auxiliary(uri):\n"
            "    raise AssertionError('unexpected launch')\n"
            "def no_arguments():\n"
            "    raise AssertionError('unexpected launch')\n"
            "def keyword_only(*, uri):\n"
            "    raise AssertionError('unexpected launch')\n",
        )
    result, = LauncherComponents.install_apworlds([str(archive)])
    assert result.status == "installed"
    assert worlds.AutoWorldRegister.world_types["Universal Tracker"].world_version == (99, 0, 0)
    tracker = registry[-1]
    module = sys.modules["worlds.future_tracker.client"]
    assert tracker.func is module.connect_room
    return text, game, impostor, tracker, module


def test_future_tracker_uses_native_room_link_once(future_tracker):
    import Launcher

    text, game, impostor, tracker, module = future_tracker
    link = "randopolis://Test%20Player:private-test-value@[::1]:38281?game=Example%20Game&room=%2f"
    native_link = "archipelago://Test%20Player:private-test-value@[::1]:38281?game=Example%20Game&room=%2f"
    assert Launcher.handle_uri(native_link) == ([game, tracker], text)
    assert Launcher.room_client_choices([text, game]) == [text, game, tracker]
    # The native URI route already included this client, so it must appear once.
    assert Launcher.room_client_choices([text, game, tracker]) == [text, game, tracker]
    assert module.calls == []

    # The browser route still passes the original native payload to the chooser.
    with patch.object(Launcher, "run_gui") as gui:
        Launcher.main({"Patch|Game|Component|url": link, "open_uri": True})
    gui.assert_called_once_with([text, game, tracker], (native_link,))
    # A positional link without a matching game retains its legacy direct route.
    unmatched_link = "archipelago://Test%20Player:private-test-value@localhost:38281?game=Unmatched"
    Launcher.main({"Patch|Game|Component|url": unmatched_link})
    text.func.assert_called_once_with(unmatched_link)
    text.func.reset_mock()
    tracker.run(native_link)
    assert module.calls == [native_link]
    text.func.assert_not_called()
    game.func.assert_not_called()
    impostor.func.assert_not_called()


def test_ignore_stale_or_incompatible_tracker_components(future_tracker):
    import Launcher

    text, game, _, tracker, module = future_tracker
    native_link = "archipelago://Test:None@localhost:38281?game=Example%20Game"
    with patch.object(tracker, "type", LauncherComponents.Type.TOOL):
        assert Launcher.room_client_choices([text, game]) == [text, game]
    foreign = types.ModuleType("worlds.future_tracker_extra")
    exec("def connect_room(uri): pass", vars(foreign))
    with (
        patch.dict(sys.modules, {"worlds.future_tracker_extra": foreign}),
        patch.object(tracker, "func", foreign.connect_room),
    ):
        assert Launcher.room_client_choices([text, game]) == [text, game]
    with patch.dict(worlds.AutoWorldRegister.world_types, clear=True):
        assert Launcher.room_client_choices([text, game]) == [text, game]
    with patch.dict(sys.modules, {"worlds.future_tracker": None}):
        assert Launcher.room_client_choices([text, game]) == [text, game]
    replacement = types.ModuleType("worlds.future_tracker.client")
    with patch.dict(sys.modules, {"worlds.future_tracker.client": replacement}):
        assert Launcher.room_client_choices([text, game]) == [text, game]
    for callback in (module.no_arguments, module.keyword_only):
        with patch.object(tracker, "func", callback):
            assert Launcher.room_client_choices([text, game]) == [text, game]
            assert Launcher.handle_uri(native_link) == ([game, tracker], text)

    # A new display name is fine when the component identifies itself by game.
    with (
        patch.object(tracker, "display_name", "Renamed Tracker"),
        patch.object(tracker, "game_name", "Universal Tracker"),
        patch.object(tracker, "func", partial(module.connect_room)),
    ):
        assert Launcher.room_client_choices([text, game]) == [text, game, tracker]

    # The same package can also register tools which should never receive a room link.
    registry = LauncherComponents.components
    auxiliary = LauncherComponents.Component("Auxiliary", func=module.auxiliary,
                                              component_type=LauncherComponents.Type.CLIENT)
    registry.insert(0, auxiliary)
    assert Launcher.room_client_choices([text, game]) == [text, game, tracker]
    registry.remove(tracker)
    assert Launcher.room_client_choices([text, game]) == [text, game]


def test_install_batch_loads_selected_import_dependencies_first(isolated_world_registry, tmp_path):
    dependency = make_apworld(
        tmp_path / "unit_test_dependency.apworld", "unit_test_dependency", "Installer Test Dependency",
        world_class("Installer Test Dependency") + "DEPENDENCY_TOKEN = 'ready'\n",
    )
    dependent = make_apworld(
        tmp_path / "unit_test_dependent.apworld", "unit_test_dependent", "Installer Test Dependent",
        "from worlds.unit_test_dependency import DEPENDENCY_TOKEN\n"
        "from worlds.AutoWorld import World\n"
        "class DependentWorld(World):\n"
        "    game = 'Installer Test Dependent'\n"
        "    item_name_to_id = {}\n"
        "    location_name_to_id = {}\n"
        "    token = DEPENDENCY_TOKEN\n",
    )

    progress = []

    def observe(index, filename):
        progress.append((index, filename, "worlds.unit_test_dependency" in sys.modules))

    results = list(LauncherComponents.iter_install_apworlds((str(dependent), str(dependency)), on_progress=observe))

    assert progress == [(1, dependent.name, False), (2, dependency.name, True)]
    assert {Path(result.path).name: result.status for result in results} == {
        dependent.name: "installed", dependency.name: "installed",
    }
    assert sys.modules["worlds.unit_test_dependent"].DependentWorld.token == "ready"


def test_install_batch_skips_duplicate_module_and_updates_loaded_user_archive(isolated_world_registry, tmp_path):
    first = make_apworld(
        tmp_path / "first" / "unit_test_duplicate.apworld", "unit_test_duplicate", "Installer Test Duplicate",
        world_class("Installer Test Duplicate") + "VERSION_MARKER = 'first'\n",
    )
    duplicate = make_apworld(
        tmp_path / "second" / "unit_test_duplicate.apworld", "unit_test_duplicate", "Installer Test Other",
        world_class("Installer Test Other", "OtherWorld") + "VERSION_MARKER = 'second'\n",
    )

    results = LauncherComponents.install_apworlds((str(first), str(duplicate)))
    target = Path(isolated_world_registry.user_folder) / first.name

    assert {Path(result.path).parent.name: result.status for result in results} == {
        "first": "installed", "second": "skipped",
    }
    with zipfile.ZipFile(target) as archive:
        assert b"first" in archive.read("unit_test_duplicate/__init__.py")

    replacement = make_apworld(
        tmp_path / "replacement" / "unit_test_duplicate.apworld", "unit_test_duplicate",
        "Installer Test Duplicate", world_class("Installer Test Duplicate") + "VERSION_MARKER = 'replacement'\n",
    )
    result = LauncherComponents.install_apworlds((str(replacement),))[0]

    assert result.status == "restart_required"
    with zipfile.ZipFile(target) as archive:
        assert b"replacement" in archive.read("unit_test_duplicate/__init__.py")


def test_choose_apworlds_returns_multi_picker_selection(monkeypatch):
    expected = ("first.apworld", "second.apworld")
    monkeypatch.setattr(LauncherComponents, "open_filenames", lambda *_args: expected)

    assert LauncherComponents.choose_apworlds() == expected


def test_open_filenames_uses_tk_multi_select_without_showing_a_real_window(monkeypatch):
    import Utils

    root = Mock()
    tk = types.ModuleType("tkinter")
    tk.Tk = Mock(return_value=root)
    tk.TclError = RuntimeError
    dialog = types.ModuleType("tkinter.filedialog")
    dialog.askopenfilenames = Mock(return_value=("one.apworld", "two.apworld"))
    tk.filedialog = dialog
    monkeypatch.setitem(sys.modules, "tkinter", tk)
    monkeypatch.setitem(sys.modules, "tkinter.filedialog", dialog)
    monkeypatch.setattr(Utils, "is_linux", False)
    monkeypatch.setattr(Utils, "is_macos", False)
    monkeypatch.setattr(Utils, "is_kivy_running", lambda: False)

    selected = Utils.open_filenames("Install APWorlds", (("APWorlds", (".apworld",)),))

    assert selected == ("one.apworld", "two.apworld")
    dialog.askopenfilenames.assert_called_once()
    root.withdraw.assert_called_once()
    root.destroy.assert_called_once()


def test_open_filenames_uses_linux_native_multiple_picker(monkeypatch):
    import Utils

    completed = Mock(stdout="one.apworld\ntwo.apworld\n")
    run = Mock(return_value=completed)
    monkeypatch.setattr(Utils, "is_linux", True)
    monkeypatch.setattr(Utils, "which", lambda command: "kdialog" if command == "kdialog" else None)
    monkeypatch.setattr(Utils.subprocess, "run", run)
    monkeypatch.setattr(Utils, "env_cleared_lib_path", lambda: {})

    selected = Utils.open_filenames("Install APWorlds", (("APWorlds", (".apworld",)),))

    assert selected == ("one.apworld", "two.apworld")
    assert "--multiple" in run.call_args.args[0]
    assert "--separate-output" in run.call_args.args[0]


def test_install_batch_accepts_legacy_pure_client_archive_and_survives_system_exit(isolated_world_registry, tmp_path):
    interrupted = make_apworld(
        tmp_path / "unit_test_system_exit.apworld", "unit_test_system_exit", "System Exit Tool",
        "raise SystemExit(7)\n",
    )
    legacy = tmp_path / "unit_test_legacy.apworld"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(legacy, "w") as archive:
        archive.writestr("unit_test_legacy/__init__.py", "LEGACY_TOOL_LOADED = True\n")

    results = LauncherComponents.install_apworlds((str(interrupted), str(legacy)))

    assert {Path(result.path).name: result.status for result in results} == {
        interrupted.name: "failed", legacy.name: "installed",
    }
    assert sys.modules["worlds.unit_test_legacy"].LEGACY_TOOL_LOADED is True
    assert not (Path(isolated_world_registry.user_folder) / interrupted.name).exists()
    assert "worlds.unit_test_system_exit" not in isolated_world_registry.apworld_module_specs


def test_unknown_target_is_not_overwritten(isolated_world_registry, tmp_path):
    original = Path(isolated_world_registry.user_folder) / "unit_test_unknown.apworld"
    original.write_bytes(b"existing file")
    candidate = make_apworld(tmp_path / original.name, original.stem, "New game")
    result, = LauncherComponents.install_apworlds([str(candidate)])
    assert result.status == "failed"
    assert original.read_bytes() == b"existing file"


def test_same_version_skipped_and_incompatible_archive_rejected(isolated_world_registry, tmp_path):
    candidate = make_apworld(tmp_path / "unit_test_same.apworld", "unit_test_same", "Same version")
    assert LauncherComponents.install_apworlds([str(candidate)])[0].status == "installed"
    assert LauncherComponents.install_apworlds([str(candidate)])[0].status == "skipped"
    future = tmp_path / "unit_test_future.apworld"
    with zipfile.ZipFile(future, "w") as archive:
        archive.writestr("unit_test_future/__init__.py", "")
        archive.writestr("unit_test_future/archipelago.json", json.dumps({
            "version": 7, "compatible_version": 7, "game": "Future", "minimum_ap_version": "99.0.0",
        }))
    assert LauncherComponents.install_apworlds([str(future)])[0].status == "failed"
    assert not (Path(isolated_world_registry.user_folder) / future.name).exists()
