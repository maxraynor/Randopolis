"""Locate the Archipelago data to preview and the launcher's active destinations."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path

from LauncherImport import ImportFolders


def _installations() -> Iterator[Path]:
    if sys.platform == "win32":
        import winreg

        # Some Archipelago Inno installers included an extra closing brace in AppId.
        key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{918BA46A-FAB8-460C-9DFF-AE691E1C865B}"
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                for suffix in ("}_is1", "_is1"):
                    try:
                        with winreg.OpenKey(hive, key + suffix, 0, winreg.KEY_READ | view) as entry:
                            location, _ = winreg.QueryValueEx(entry, "InstallLocation")
                    except OSError:
                        continue
                    if isinstance(location, str) and location:
                        yield Path(location)

    for variable, folder in (("PROGRAMDATA", "Archipelago"), ("LOCALAPPDATA", "Programs/Archipelago")):
        if base := os.environ.get(variable):
            yield Path(base) / folder


def find_archipelago() -> Path | None:
    for root in _installations():
        if root.is_absolute() and any((root / name).is_dir() for name in ("Players", "output", "custom_worlds")):
            return root
    return None


def source_folders(root: Path) -> ImportFolders:
    """Only take data from the selected tree. Never load another installation as our settings."""
    import yaml

    root = root.absolute()
    if any(path.is_symlink() or path.is_junction() for path in (root, *root.parents)):
        raise ValueError("Choisissez le dossier Archipelago directement, sans lien ni jonction.")
    if not root.is_dir():
        raise ValueError("Le dossier Archipelago est introuvable.")

    config = {}
    for filename in ("options.yaml", "host.yaml"):
        path = root / filename
        if not path.is_symlink() and path.is_file():
            try:
                # Never report a parser exception containing excerpts of private settings.
                if path.stat().st_size <= 1024 * 1024:
                    value = yaml.safe_load(path.read_bytes())
                    if isinstance(value, dict):
                        config = value
            except (OSError, yaml.YAMLError, ValueError, RecursionError):
                pass
            break

    def folder(section: str, key: str, default: str) -> Path:
        options = config.get(section)
        name = options.get(key) if isinstance(options, dict) else None
        if isinstance(name, str) and name and "\0" not in name:
            candidate = root / name
            # Keep links visible for the importer's own checks. Resolving them
            # here would let a foreign config redirect the scan outside root.
            if candidate != root and candidate.is_relative_to(root) and ".." not in candidate.parts:
                return candidate
        return root / default

    worlds = root / "custom_worlds"
    # A separate Archipelago user profile stores .apworlds in worlds/. Never
    # use a Python package here, that would pick up the built-in worlds.
    profile = root / "worlds"
    if (not worlds.exists() and not profile.is_symlink() and not profile.is_junction()
            and profile.is_dir() and not any(profile.glob("__init__.py*"))):
        worlds = profile
    return ImportFolders(folder("generator", "player_files_path", "Players"),
                         folder("general_options", "output_path", "output"), worlds)


def target_folders() -> ImportFolders:
    from settings import get_settings
    from worlds import user_folder

    if not user_folder:
        raise OSError("Le dossier des mondes personnalisés de Randopolis est inaccessible.")
    settings = get_settings()
    # Settings resolves both UserFolderPath values relative to Utils.user_path.
    return ImportFolders(Path(settings.generator.player_files_path), Path(settings.general_options.output_path),
                         Path(user_folder))
