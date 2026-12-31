"""Import only supported user data into isolated folders, without replacing anything."""

import json
import os
import shutil
import zipfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from LauncherImport import ImportFolders, copy_import, plan_import


def folders(base: Path) -> ImportFolders:
    result = ImportFolders(base / "Players", base / "output", base / "custom_worlds")
    for folder in (result.players, result.output, result.worlds):
        folder.mkdir(parents=True)
    return result


def put(path: Path, data: bytes = b"fixture") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def apworld(path: Path, module: str, game: str, init: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{module}/__init__.py", init)
        archive.writestr(f"{module}/archipelago.json", json.dumps({
            "game": game, "version": 7, "compatible_version": 7,
        }))
    return path


def test_import_copies_only_supported_files_and_preserves_sources(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    marker = tmp_path / "plugin-ran"
    files = {
        ("players", "friends/Élodie.YML"): b"name: Elodie\ngame: Example\n",
        ("players", "Draft.yaml"): b"game: [unfinished",
        ("output", "past/seed.archipelago"): b"multidata",
        ("output", "past/seed.apsave"): b"save",
        ("output", "past/player.aptww"): b"patch",
        ("output", "other/Player.AP"): b"player data",
        ("output", "other/game.apcustom7"): b"community patch",
        ("output", "old.multidata"): b"old data",
        ("output", "old.multisave"): b"old save",
        ("output", "seed.zip"): b"archive",
    }
    for (kind, relative), data in files.items():
        put(getattr(source, kind) / relative, data)
    for relative in ("Templates/example.yaml", "nested/Templates/example.yml", ".hidden/player.yaml",
                     ".secret.yaml", "weights.yaml", "Meta.YML", "host.yaml", "_persistent_storage.yaml", "notes.txt"):
        put(source.players / relative)
    for relative in ("program.exe", "rom.sfc", "settings.yaml", "server.log", "bad.apworld",
                     "app.apk", "app.application"):
        put(source.output / relative)
    put(source.worlds / "nested" / "nested_world.apworld")
    put(source.worlds / "readme.txt")
    world = apworld(source.worlds / "bundle_unit_import.apworld", "unit_import", "Import Test Game",
                    f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\n")
    original_world = world.read_bytes()

    plan = plan_import(source, target)
    assert not plan.errors
    assert plan.skipped == 0
    expected = {(kind, relative) for kind, relative in files}
    expected.add(("worlds", "unit_import.apworld"))
    assert {(item.kind, item.destination.relative_to(getattr(target, item.kind)).as_posix())
            for item in plan.items} == expected
    assert not marker.exists()

    progress = []
    result = copy_import(plan, lambda done, total: progress.append((done, total)))
    assert (result.copied, result.skipped, result.errors) == (len(expected), 0, ())
    assert progress and progress[-1] == (len(expected), len(expected))
    assert all(0 <= done <= total == len(expected) for done, total in progress)
    assert [done for done, _ in progress] == sorted(done for done, _ in progress)
    for (kind, relative), data in files.items():
        assert (getattr(source, kind) / relative).read_bytes() == data
        assert (getattr(target, kind) / relative).read_bytes() == data
    assert world.read_bytes() == original_world
    assert (target.worlds / "unit_import.apworld").read_bytes() == original_world
    assert not marker.exists()
    assert not (target.worlds / "nested").exists()

    again = plan_import(source, target)
    assert not again.items
    assert again.skipped == len(expected)
    assert not again.errors
    repeated = copy_import(again)
    assert (repeated.copied, repeated.skipped, repeated.errors) == (0, len(expected), ())


def test_existing_data_and_world_module_aliases_are_never_replaced(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.players / "same.yaml", b"incoming player")
    put(target.players / "same.yaml", b"existing player")
    put(source.output / "same.zip", b"incoming output")
    put(target.output / "same.zip", b"existing output")
    incoming = apworld(source.worlds / "new_unit_alias.apworld", "unit_alias", "New Game")
    existing = apworld(target.worlds / "old_unit_alias.apworld", "unit_alias", "Old Game")
    original_world = existing.read_bytes()
    put(source.players / "unique.yml", b"unique")

    plan = plan_import(source, target)
    result = copy_import(plan)
    assert (result.copied, result.skipped, result.errors) == (1, 3, ())
    assert (target.players / "same.yaml").read_bytes() == b"existing player"
    assert (target.output / "same.zip").read_bytes() == b"existing output"
    assert existing.read_bytes() == original_world
    assert incoming.exists()
    assert not (target.worlds / "unit_alias.apworld").exists()


def test_core_module_and_game_cannot_be_shadowed_by_an_import(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    apworld(source.worlds / "apquest.apworld", "apquest", "Different Game")
    apworld(source.worlds / "other_module.apworld", "other_module", "APQuest")
    result = copy_import(plan_import(source, target))
    assert (result.copied, result.skipped, result.errors) == (0, 2, ())
    assert not list(target.worlds.iterdir())


def test_legacy_apworld_without_manifest_uses_the_launcher_compatibility_rules(tmp_path):
    import worlds

    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    legacy = source.worlds / "unit_legacy.apworld"
    with zipfile.ZipFile(legacy, "w") as archive:
        archive.writestr("unit_legacy/__init__.py", 'raise AssertionError("not during the import")')
    result = copy_import(plan_import(source, target))
    if worlds.version_tuple < (0, 7, 0):
        assert (result.copied, result.errors) == (1, ())
        assert (target.worlds / legacy.name).read_bytes() == legacy.read_bytes()
    else:
        assert result.copied == 0 and result.errors


def test_destination_created_after_planning_is_preserved(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.players / "race.yaml", b"incoming")
    put(source.players / "other.yaml", b"other")
    plan = plan_import(source, target)
    put(target.players / "race.yaml", b"created after planning")

    result = copy_import(plan)
    assert (result.copied, result.skipped, result.errors) == (1, 1, ())
    assert (target.players / "race.yaml").read_bytes() == b"created after planning"
    assert (source.players / "race.yaml").read_bytes() == b"incoming"
    assert (target.players / "other.yaml").read_bytes() == b"other"


def test_changed_source_requires_new_preview(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    file = put(source.output / "save.apsave", b"first state")
    plan = plan_import(source, target)
    file.write_bytes(b"second state")
    result = copy_import(plan)
    assert result.copied == 0 and result.errors
    assert not (target.output / file.name).exists()
    assert copy_import(plan_import(source, target)).copied == 1
    assert (target.output / file.name).read_bytes() == b"second state"


def test_destination_created_at_publication_is_preserved(tmp_path, monkeypatch):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.players / "race.yaml", b"incoming")
    plan = plan_import(source, target)
    destination = target.players / "race.yaml"
    publish_name = "rename" if os.name == "nt" else "link"
    publish = getattr(os, publish_name)

    def competing_publish(temporary, final, *args, **kwargs):
        assert Path(final) == destination
        destination.write_bytes(b"created during publication")
        return publish(temporary, final, *args, **kwargs)

    monkeypatch.setattr(os, publish_name, competing_publish)
    result = copy_import(plan)
    assert (result.copied, result.skipped, result.errors) == (0, 1, ())
    assert destination.read_bytes() == b"created during publication"
    assert set(target.players.iterdir()) == {destination}


def test_partial_write_failure_cleans_temporary_file_and_continues(tmp_path, monkeypatch):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.players / "first.yaml", b"first content")
    put(source.players / "second.yaml", b"second content")
    plan = plan_import(source, target)
    copy = shutil.copyfileobj
    calls = 0

    def fail_first_write(input_file, output_file, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            output_file.write(input_file.read(3))
            raise OSError("disque plein")
        return copy(input_file, output_file, *args, **kwargs)

    monkeypatch.setattr(shutil, "copyfileobj", fail_first_write)
    result = copy_import(plan)
    assert result.copied == 1
    assert len(result.errors) == 1
    assert set(target.players.iterdir()) == {target.players / "second.yaml"}
    assert (target.players / "second.yaml").read_bytes() == b"second content"
    assert (source.players / "first.yaml").read_bytes() == b"first content"


def test_world_is_revalidated_and_new_game_conflicts_are_preserved(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    apworld(source.worlds / "candidate_world.apworld", "candidate_world", "Same Game")
    damaged = apworld(source.worlds / "damaged_world.apworld", "damaged_world", "Other Game")
    plan = plan_import(source, target)
    existing = apworld(target.worlds / "alias_existing_world.apworld", "existing_world", "Same Game")
    original = existing.read_bytes()
    damaged.write_bytes(b"broken after planning")

    result = copy_import(plan)
    assert result.copied == 0
    assert result.skipped == 1
    assert len(result.errors) == 1
    assert existing.read_bytes() == original
    assert set(target.worlds.iterdir()) == {existing}


def test_world_conflict_installed_during_copy_is_preserved(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    apworld(source.worlds / "a_world.apworld", "a_world", "First Game")
    apworld(source.worlds / "z_world.apworld", "z_world", "Later Game")
    plan = plan_import(source, target)
    installed = target.worlds / "alias_existing_world.apworld"
    original = None

    def install_competing_world(done, total):
        nonlocal original
        if done == 1:
            apworld(installed, "existing_world", "Later Game")
            original = installed.read_bytes()

    result = copy_import(plan, install_competing_world)
    assert (result.copied, result.skipped, result.errors) == (1, 1, ())
    assert installed.read_bytes() == original
    assert not (target.worlds / "z_world.apworld").exists()


def test_absent_destination_folders_are_created_only_when_copying(tmp_path):
    source = folders(tmp_path / "source")
    target = ImportFolders(tmp_path / "new" / "Players", tmp_path / "new" / "output", tmp_path / "new" / "worlds")
    put(source.players / "team" / "player.yaml", b"player")
    apworld(source.worlds / "unit_new_world.apworld", "unit_new_world", "New Test Game")

    plan = plan_import(source, target)
    assert not (tmp_path / "new").exists()
    result = copy_import(plan)
    assert (result.copied, result.skipped, result.errors) == (2, 0, ())
    assert (target.players / "team" / "player.yaml").read_bytes() == b"player"
    assert (target.worlds / "unit_new_world.apworld").is_file()
    assert not target.output.exists()


def test_invalid_world_and_disappearing_source_do_not_stop_other_copies(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.worlds / "broken.apworld", b"not a zip")
    vanished = put(source.players / "vanished.yaml", b"gone later")
    put(source.players / "safe.yaml", b"safe")

    plan = plan_import(source, target)
    assert plan.errors
    vanished.unlink()
    result = copy_import(plan)
    assert result.copied == 1
    assert len(result.errors) >= 2
    assert (target.players / "safe.yaml").read_bytes() == b"safe"
    assert not (target.players / "vanished.yaml").exists()
    assert not tuple(target.worlds.iterdir())
    assert set(target.players.iterdir()) == {target.players / "safe.yaml"}


@pytest.mark.parametrize("blocked", [False, True])
def test_missing_or_unusable_folder_does_not_prevent_other_categories(tmp_path, blocked):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    source.players.rmdir()
    if blocked:
        source.players.write_bytes(b"not a directory")
    put(source.output / "seed.archipelago", b"seed")

    plan = plan_import(source, target)
    assert bool(plan.errors) == blocked
    result = copy_import(plan)
    assert result.copied == 1
    assert result.errors == plan.errors
    assert (target.output / "seed.archipelago").read_bytes() == b"seed"


@pytest.mark.parametrize("overlap", ["same", "nested", "cross_category"])
def test_overlapping_roots_cannot_copy_into_source(tmp_path, overlap):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    original = put(source.players / "player.yaml", b"original")
    if overlap == "same":
        target = ImportFolders(source.players, target.output, target.worlds)
    elif overlap == "nested":
        target = ImportFolders(source.players / "nested", target.output, target.worlds)
    else:
        target = ImportFolders(target.players, source.players / "nested", target.worlds)
        put(source.output / "seed.archipelago", b"seed")

    plan = plan_import(source, target)
    result = copy_import(plan)
    assert result.errors
    assert original.read_bytes() == b"original"
    assert set(source.players.iterdir()) == {original}


def make_symlink(link: Path, destination: Path, *, directory: bool = False) -> None:
    try:
        link.symlink_to(destination, target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Les liens symboliques sont indisponibles : {exc}")


@contextmanager
def directory_link(link: Path, destination: Path):
    """Use a Windows junction when symbolic links require administrator privileges."""
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(destination), str(link))
    else:
        make_symlink(link, destination, directory=True)
    try:
        yield
    finally:
        if os.name == "nt":
            link.rmdir()  # Remove only the junction itself.
        else:
            link.unlink()


def test_linked_source_directory_does_not_import_external_files(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    outside = tmp_path / "outside"
    secret = put(outside / "secret.yaml", b"private")
    put(source.players / "safe.yaml", b"safe")

    with directory_link(source.players / "linked", outside):
        result = copy_import(plan_import(source, target))
    assert result.copied == 1
    assert (target.players / "safe.yaml").read_bytes() == b"safe"
    assert not (target.players / "linked").exists()
    assert secret.read_bytes() == b"private"


def test_destination_parent_redirected_after_planning_is_never_followed(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    put(source.players / "nested" / "player.yaml", b"incoming")
    outside = tmp_path / "outside"
    outside.mkdir()
    plan = plan_import(source, target)
    with directory_link(target.players / "nested", outside):
        result = copy_import(plan)
    assert result.copied == 0
    assert result.errors
    assert not tuple(outside.iterdir())
    assert (source.players / "nested" / "player.yaml").read_bytes() == b"incoming"


def test_source_replaced_by_symlink_after_planning_is_never_read(tmp_path):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    incoming = put(source.players / "player.yaml", b"original")
    secret = put(tmp_path / "outside" / "secret.yaml", b"private")
    plan = plan_import(source, target)
    incoming.unlink()
    make_symlink(incoming, secret)

    result = copy_import(plan)
    assert result.copied == 0
    assert result.errors
    assert not (target.players / "player.yaml").exists()
    assert secret.read_bytes() == b"private"


def test_windows_reparse_file_is_rejected_after_planning(tmp_path, monkeypatch):
    source, target = folders(tmp_path / "source"), folders(tmp_path / "target")
    incoming = put(source.players / "player.yaml", b"original")
    plan = plan_import(source, target)
    lstat = Path.lstat

    def reparse_lstat(path):
        info = lstat(path)
        if path == incoming:
            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
        return info

    monkeypatch.setattr(Path, "lstat", reparse_lstat)
    result = copy_import(plan)
    assert result.copied == 0
    assert result.errors
    assert not (target.players / "player.yaml").exists()
