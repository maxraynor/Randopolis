"""Use the selected Archipelago tree and the actual Randopolis user folders."""

import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

import LauncherImportPaths as paths
from LauncherImport import ImportFolders


def test_autodetect_skips_stale_installations_and_never_creates_directories(tmp_path, monkeypatch):
    root = tmp_path / "Archipelago"
    monkeypatch.setattr(paths, "_installations", lambda: iter((tmp_path / "old", root)))
    assert paths.find_archipelago() is None
    assert not list(tmp_path.iterdir())
    (root / "output").mkdir(parents=True)
    assert paths.find_archipelago() == root
    assert paths.source_folders(root) == ImportFolders(root / "Players", root / "output", root / "custom_worlds")
    assert list(root.iterdir()) == [root / "output"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Inno Setup registry")
@pytest.mark.parametrize("suffix", ["}_is1", "_is1"])
def test_registry_install_location_supports_both_archipelago_ids(tmp_path, monkeypatch, suffix):
    import winreg

    def open_key(hive, key, _reserved, view):
        if (hive != winreg.HKEY_LOCAL_MACHINE or not view & winreg.KEY_WOW64_32KEY
                or not key.endswith("{918BA46A-FAB8-460C-9DFF-AE691E1C865B}" + suffix)):
            raise FileNotFoundError
        return nullcontext("archive")

    (tmp_path / "Players").mkdir()
    monkeypatch.setattr(winreg, "OpenKey", open_key)
    monkeypatch.setattr(winreg, "QueryValueEx", lambda *_: (str(tmp_path), winreg.REG_SZ))
    assert paths.find_archipelago() == tmp_path


def test_source_config_is_read_only_and_cannot_redirect_scan_outside_selection(tmp_path):
    config = tmp_path / "host.yaml"
    config.write_text("generator:\n  player_files_path: Mes joueurs/Équipe\n"
                      "general_options:\n  output_path: Archives\n", encoding="utf-8")
    contents = config.read_bytes()
    assert paths.source_folders(tmp_path) == ImportFolders(
        tmp_path / "Mes joueurs/Équipe", tmp_path / "Archives", tmp_path / "custom_worlds")
    assert config.read_bytes() == contents
    assert list(tmp_path.iterdir()) == [config]

    for data in ("generator:\n  player_files_path: ../private\ngeneral_options:\n  output_path: .\n",
                 "generator: [invalid"):
        config.write_text(data, encoding="utf-8")
        folders = paths.source_folders(tmp_path)
        assert folders.players == tmp_path / "Players"
        assert folders.output == tmp_path / "output"


def test_only_separate_profiles_use_worlds_instead_of_custom_worlds(tmp_path):
    profile = tmp_path / "worlds"
    profile.mkdir()
    assert paths.source_folders(tmp_path).worlds == profile
    (profile / "__init__.py").touch()
    assert paths.source_folders(tmp_path).worlds == tmp_path / "custom_worlds"


def test_import_targets_follow_launcher_settings_and_active_world_folder(tmp_path, monkeypatch):
    import settings
    import worlds

    players = tmp_path / "joueurs"
    output = tmp_path / "parties"
    config = SimpleNamespace(generator=SimpleNamespace(player_files_path=str(players)),
                             general_options=SimpleNamespace(output_path=str(output)))
    monkeypatch.setattr(settings, "get_settings", lambda: config)
    monkeypatch.setattr(worlds, "user_folder", str(tmp_path / "worlds"))
    assert paths.target_folders() == ImportFolders(players, output, tmp_path / "worlds")
    assert not list(tmp_path.iterdir())
