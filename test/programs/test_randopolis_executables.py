"""Windows executable naming must stay aligned across freezing and launch routing."""

import sys
from unittest.mock import patch

import pytest

from worlds import LauncherComponents
from worlds.LauncherComponents import (
    WINDOWS_EXECUTABLE_NAMES,
    Component,
    frozen_name_for_platform,
    get_exe,
    has_renamed_windows_executable,
)

EXPECTED_WINDOWS_EXECUTABLE_NAMES = {
    "ArchipelagoServer": "RandopolisServer",
    "ArchipelagoGenerate": "RandopolisGenerate",
    "ArchipelagoOptionsCreator": "RandopolisOptionsCreator",
    "ArchipelagoTextClient": "RandopolisTextClient",
    "ArchipelagoLttPAdjuster": "RandopolisLttPAdjuster",
    "ArchipelagoOoTClient": "RandopolisOoTClient",
    "ArchipelagoOoTAdjuster": "RandopolisOoTAdjuster",
    "ArchipelagoZelda1Client": "RandopolisZelda1Client",
    "ArchipelagoChecksFinderClient": "RandopolisChecksFinderClient",
    "ArchipelagoZillionClient": "RandopolisZillionClient",
    "ArchipelagoMMBN3Client": "RandopolisMMBN3Client",
    "ArchipelagoAdventureClient": "RandopolisAdventureClient",
    "ArchipelagoAHITClient": "RandopolisAHITClient",
    "ArchipelagoSNIClient": "RandopolisSNIClient",
    "ArchipelagoBizHawkClient": "RandopolisBizHawkClient",
    "ArchipelagoUndertaleClient": "RandopolisUndertaleClient",
}


def test_windows_builtin_executable_mapping_is_explicit_and_complete():
    assert WINDOWS_EXECUTABLE_NAMES == EXPECTED_WINDOWS_EXECUTABLE_NAMES
    assert len(set(WINDOWS_EXECUTABLE_NAMES.values())) == 16


@pytest.mark.parametrize(("legacy_name", "windows_name"), EXPECTED_WINDOWS_EXECUTABLE_NAMES.items())
def test_windows_name_mapping_is_shared_with_runtime_and_leaves_other_platforms_alone(legacy_name, windows_name):
    component = Component("Built-in", "BuiltIn", legacy_name)

    assert frozen_name_for_platform(component, windows=True) == windows_name
    assert frozen_name_for_platform(component, windows=False) == legacy_name
    assert has_renamed_windows_executable(component)

    with (
        patch.object(LauncherComponents, "is_windows", True),
        patch.object(LauncherComponents, "is_frozen", lambda: True),
        patch.object(LauncherComponents, "local_path", lambda name: name),
        patch.object(LauncherComponents, "components", [component]),
    ):
        for selector in (legacy_name, windows_name, legacy_name.removeprefix("Archipelago")):
            assert get_exe(f"{selector}.exe") == [f"{windows_name}.exe"]
            assert get_exe(selector.upper()) == [f"{windows_name}.exe"]


def test_host_and_legacy_server_selectors_resolve_to_the_renamed_server(monkeypatch):
    server = next(c for c in LauncherComponents.components if c.script_name == "MultiServer")
    monkeypatch.setattr(LauncherComponents, "is_windows", True)
    monkeypatch.setattr(LauncherComponents, "is_frozen", lambda: True)
    monkeypatch.setattr(LauncherComponents, "local_path", lambda name: name)

    for selector in ("Host", "Server", "MultiServer", "ArchipelagoServer.exe", "RandopolisServer.exe"):
        assert get_exe(selector) == ["RandopolisServer.exe"]

    assert get_exe(server) == ["RandopolisServer.exe"]


def test_source_and_non_windows_invocations_keep_their_existing_targets(monkeypatch):
    server = next(c for c in LauncherComponents.components if c.script_name == "MultiServer")
    monkeypatch.setattr(LauncherComponents, "local_path", lambda name: name)
    monkeypatch.setattr(LauncherComponents, "is_windows", True)
    monkeypatch.setattr(LauncherComponents, "is_frozen", lambda: False)
    for selector in ("ArchipelagoServer.exe", "RandopolisServer.exe"):
        assert get_exe(selector) == [sys.executable, "MultiServer.py"]

    monkeypatch.setattr(LauncherComponents, "is_windows", False)
    monkeypatch.setattr(LauncherComponents, "is_frozen", lambda: True)
    assert get_exe(server) == ["ArchipelagoServer"]


def test_custom_component_names_are_not_rebranded_or_misdirected(monkeypatch):
    server = next(c for c in LauncherComponents.components if c.script_name == "MultiServer")
    custom_by_script = Component("Custom Client", "RandopolisServer")
    custom_by_frozen_name = Component("Custom Frozen", "WorldClient", "RandopolisServer")
    custom_apworld = Component("APWorld Client", "WorldClient", "ArchipelagoWorldClient")

    assert frozen_name_for_platform(custom_apworld, windows=True) == "ArchipelagoWorldClient"
    assert not has_renamed_windows_executable(custom_apworld)

    monkeypatch.setattr(LauncherComponents, "is_windows", True)
    monkeypatch.setattr(LauncherComponents, "is_frozen", lambda: True)
    monkeypatch.setattr(LauncherComponents, "local_path", lambda name: name)
    with patch.object(LauncherComponents, "components", [server, custom_by_script]):
        # Exact script/frozen names take priority over a built-in's mapped output name.
        assert get_exe("RandopolisServer.exe") == ["ArchipelagoRandopolisServer.exe"]

    with patch.object(LauncherComponents, "components", [server, custom_by_frozen_name]):
        assert get_exe("RandopolisServer") == ["RandopolisServer.exe"]

    with patch.object(LauncherComponents, "components", [custom_apworld]):
        assert get_exe("ArchipelagoWorldClient.exe") == ["ArchipelagoWorldClient.exe"]
        assert get_exe("RandopolisWorldClient.exe") is None
