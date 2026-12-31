"""Plan and copy Archipelago data without replacing files or loading imported worlds."""

from __future__ import annotations

import os
import re
import shutil
import stat
import sys
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ImportKind = Literal["players", "output", "worlds"]
_KINDS: tuple[ImportKind, ...] = ("players", "output", "worlds")
_CONFIG_NAMES = {"weights", "meta", "host", "options", "_persistent_storage"}
_OUTPUT_SUFFIXES = {".zip", ".archipelago", ".apsave", ".multidata", ".multisave"}
_NOT_PATCHES = {
    ".apworld", ".app", ".apk", ".appx", ".appxbundle", ".application", ".appl", ".applescript", ".apex",
    ".apignore", ".apconfig", ".apsettings", ".aplog",
}


@dataclass(frozen=True)
class ImportFolders:
    players: Path
    output: Path
    worlds: Path


@dataclass(frozen=True)
class ImportItem:
    kind: ImportKind
    source: Path
    destination: Path
    source_stat: os.stat_result


@dataclass(frozen=True)
class ImportPlan:
    items: tuple[ImportItem, ...]
    skipped: int
    errors: tuple[str, ...]
    source: ImportFolders
    target: ImportFolders


@dataclass(frozen=True)
class ImportResult:
    copied: int
    skipped: int
    errors: tuple[str, ...]


def _absolute_folders(folders: ImportFolders) -> ImportFolders:
    paths = [Path(getattr(folders, kind)) for kind in _KINDS]
    if any(".." in path.parts for path in paths):
        raise ValueError("Les dossiers ne doivent pas contenir de « .. ».")
    return ImportFolders(*(Path(os.path.abspath(path)) for path in paths))


def _check_separate(source: ImportFolders, target: ImportFolders) -> None:
    paths = [getattr(folders, kind) for folders in (source, target) for kind in _KINDS]
    for index, first in enumerate(paths):
        first_parts = tuple(part.casefold() for part in first.parts)
        for second in paths[index + 1:]:
            second_parts = tuple(part.casefold() for part in second.parts)
            if first_parts == second_parts[:len(first_parts)] or second_parts == first_parts[:len(second_parts)]:
                raise ValueError("Les dossiers source et destination doivent être distincts et sans chevauchement.")


def _is_link(info: os.stat_result) -> bool:
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)))


def _lstat(path: Path) -> os.stat_result | None:
    """Inspect every existing component without following symlinks or junctions."""
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            return None
        if _is_link(info):
            raise ValueError(f"Lien ignoré : {component}")
    return info


def _eligible(kind: ImportKind, path: Path) -> bool:
    suffix = path.suffix.casefold()
    if kind == "players":
        return suffix in {".yaml", ".yml"} and path.stem.casefold() not in _CONFIG_NAMES
    if kind == "output":
        return (suffix in _OUTPUT_SUFFIXES or
                (bool(re.fullmatch(r"\.ap[a-z0-9]*", suffix)) and suffix not in _NOT_PATCHES))
    return suffix == ".apworld"


def _files(root: Path, kind: ImportKind, errors: list[str]) -> Iterator[tuple[Path, os.stat_result]]:
    try:
        info = _lstat(root)
        if info is None:
            # Archipelago creates some data directories only on first use.
            return
        if not stat.S_ISDIR(info.st_mode):
            raise OSError("ce chemin n’est pas un dossier")
        entries = sorted(root.iterdir(), key=lambda p: (p.name.casefold(), p.name))
    except (OSError, ValueError) as exc:
        errors.append(f"{root} : {exc}")
        return
    for path in entries:
        if path.name.startswith("."):
            continue
        try:
            info = path.lstat()
            if _is_link(info):
                raise ValueError(f"Lien ignoré : {path}")
            if getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2):
                continue
            if stat.S_ISDIR(info.st_mode):
                if kind != "worlds" and not (kind == "players" and path.name.casefold() == "templates"):
                    yield from _files(path, kind, errors)
            elif stat.S_ISREG(info.st_mode) and _eligible(kind, path):
                yield path, info
        except (OSError, ValueError) as exc:
            errors.append(f"{path} : {exc}")


def _read_world(path: Path) -> tuple[str, str]:
    # This reads the archive's metadata and never imports the candidate package.
    from worlds.LauncherComponents import _read_apworld

    name, container, _ = _read_apworld(path)
    if (not name or name.startswith(("_", ".")) or name.endswith((" ", "."))
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)
            or re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", name)):
        raise ValueError("nom de module APWorld invalide")
    return name, (container.game or "").casefold()


class _WorldInventory:
    """Track module and game conflicts without importing any candidate."""

    def __init__(self):
        import worlds

        self.modules = {source.name.casefold() for source in worlds.world_sources}
        self.modules.update(name.split(".", 2)[1].casefold() for name in tuple(sys.modules)
                            if name.startswith("worlds."))
        self.games = {game.casefold() for game in worlds.AutoWorldRegister.world_types}
        self.scanned = {world.__module__.split(".", 2)[1].casefold()
                        for world in worlds.AutoWorldRegister.world_types.values()
                        if world.__module__.startswith("worlds.")}
        # Reserve even built-in helpers that haven't been loaded yet.
        core = Path(worlds.local_folder)
        if core.is_dir():
            self.modules.update(entry.stem.casefold() for entry in core.iterdir())

    def reserve(self, name: str, game: str) -> None:
        self.modules.add(name.casefold())
        self.scanned.add(name.casefold())
        if game:
            self.games.add(game)

    def conflicts(self, name: str, game: str) -> bool:
        return name.casefold() in self.modules or game in self.games

    def refresh(self, root: Path) -> None:
        """Only read metadata for new files, including worlds added during the copy."""
        info = _lstat(root)
        if info is None:
            return
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("le dossier des APWorlds est inaccessible")
        for path in root.iterdir():
            if path.name.startswith(".") or path.suffix.casefold() != ".apworld":
                continue
            if path.stem.casefold() in self.scanned:
                continue
            self.reserve(path.stem, "")
            try:
                info = _lstat(path)
                if info and stat.S_ISREG(info.st_mode):
                    self.reserve(*_read_world(path))
            except Exception:
                # An unreadable installation still reserves its filename.
                continue


def plan_import(source: ImportFolders, target: ImportFolders) -> ImportPlan:
    """Inspect the source and destination. Planning never creates or changes files."""
    items: list[ImportItem] = []
    errors: list[str] = []
    skipped = 0
    try:
        source, target = _absolute_folders(source), _absolute_folders(target)
        _check_separate(source, target)
    except (OSError, ValueError) as exc:
        return ImportPlan((), 0, (str(exc),), source, target)

    destinations: set[Path] = set()
    inventory = None
    for kind in _KINDS:
        root, destination_root = getattr(source, kind), getattr(target, kind)
        for path, info in _files(root, kind, errors):
            destination = destination_root / path.relative_to(root)
            try:
                if kind == "worlds":
                    if inventory is None:
                        installed = _WorldInventory()
                        installed.refresh(destination_root)
                        inventory = installed
                    name, game = _read_world(path)
                    destination = destination_root / f"{name}.apworld"
                    if inventory.conflicts(name, game):
                        skipped += 1
                        continue
                if destination in destinations or _lstat(destination) is not None:
                    skipped += 1
                    continue
                if kind == "worlds":
                    inventory.reserve(name, game)
                destinations.add(destination)
                items.append(ImportItem(kind, path, destination, info))
            except Exception as exc:
                errors.append(f"{path} : {exc}")
    return ImportPlan(tuple(items), skipped, tuple(errors), source, target)


def _validate_item(item: ImportItem, source: ImportFolders, target: ImportFolders) -> None:
    if item.kind not in _KINDS:
        raise ValueError("catégorie d’import inconnue")
    root = getattr(source, item.kind)
    relative = item.source.relative_to(root)
    if (not relative.parts or any(part.startswith(".") for part in relative.parts)
            or (item.kind == "players" and any(part.casefold() == "templates" for part in relative.parts[:-1]))
            or (item.kind == "worlds" and len(relative.parts) != 1) or not _eligible(item.kind, item.source)):
        raise ValueError("chemin source invalide")
    destination_root = getattr(target, item.kind)
    if item.kind == "worlds":
        if item.destination.parent != destination_root or item.destination.suffix.casefold() != ".apworld":
            raise ValueError("destination APWorld invalide")
    elif item.destination != destination_root / relative:
        raise ValueError("destination invalide")


def _copy_file(item: ImportItem, inventory: _WorldInventory | None) -> bool:
    """Copy to a sibling temporary file and publish without replacing an existing file."""
    destination = item.destination
    if _lstat(destination) is not None:
        return False
    before = _lstat(item.source)
    if before is None or not stat.S_ISREG(before.st_mode):
        raise OSError("fichier source absent ou inaccessible")
    if (not os.path.samestat(item.source_stat, before) or item.source_stat.st_size != before.st_size
            or item.source_stat.st_mtime_ns != before.st_mtime_ns):
        raise OSError("le fichier a changé depuis l’aperçu. Relancez l’import.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _lstat(destination.parent)
    prefix = f".{destination.stem}." if item.kind == "worlds" else ".import-"
    suffix = ".apworld" if item.kind == "worlds" else ".tmp"
    fd, filename = tempfile.mkstemp(dir=destination.parent, prefix=prefix, suffix=suffix)
    temporary = Path(filename)
    try:
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(fd, "wb") as output, os.fdopen(os.open(item.source, flags), "rb") as source:
            opened = os.fstat(source.fileno())
            if _is_link(opened) or not os.path.samestat(before, opened):
                raise OSError("le fichier source a changé")
            shutil.copyfileobj(source, output)
            after = os.fstat(source.fileno())
            if (opened.st_size, opened.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise OSError("le fichier source a changé pendant la copie")
        if item.kind == "worlds":
            name, game = _read_world(temporary)
            if name.casefold() != destination.stem.casefold():
                raise ValueError("le module APWorld a changé")
            assert inventory is not None
            inventory.refresh(destination.parent)
            if inventory.conflicts(name, game):
                return False
        if _lstat(destination) is not None:
            return False
        try:
            if os.name == "nt":
                os.rename(temporary, destination)  # Windows rename never replaces a file.
            else:
                os.link(temporary, destination)  # Atomic, and fails if the destination exists.
        except FileExistsError:
            return False
        if item.kind == "worlds":
            inventory.reserve(name, game)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def copy_import(plan: ImportPlan, progress: Callable[[int, int], None] | None = None) -> ImportResult:
    """Copy only planned files, rechecking paths and APWorld conflicts before publishing."""
    if not plan.items:
        return ImportResult(0, plan.skipped, plan.errors)
    copied, skipped = 0, plan.skipped
    errors = list(plan.errors)
    try:
        source, target = _absolute_folders(plan.source), _absolute_folders(plan.target)
        _check_separate(source, target)
    except (OSError, ValueError) as exc:
        return ImportResult(0, skipped, tuple(errors + [str(exc)]))
    inventory = None
    for index, item in enumerate(plan.items, 1):
        try:
            _validate_item(item, source, target)
            if item.kind == "worlds" and inventory is None:
                inventory = _WorldInventory()
            if _copy_file(item, inventory):
                copied += 1
            else:
                skipped += 1
        except Exception as exc:
            errors.append(f"{item.source} : {exc}")
        if progress:
            progress(index, len(plan.items))
    return ImportResult(copied, skipped, tuple(errors))
