#!/usr/bin/env python3
"""Copy only image-managed application files without following volume symlinks."""

import filecmp
import os
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath

# Keep user data safe even if a future image build accidentally includes a server directory.
PERSISTENT = {
    "ptero_launcher.py", "host.yaml", "config.yaml", "options.yaml", "_persistent_storage.yaml",
    "uploads", "custom_worlds", "Players", "logs", "output", "ap.db3",
}


def ensure_real_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        path.mkdir()
        info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"Refusing to follow non-directory or symlink in server volume: {path}")


def target_for(target_root: Path, relative: str) -> Path:
    ensure_real_directory(target_root)
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or any(part in {".", ".."} for part in parts):
        raise RuntimeError(f"Invalid application manifest path: {relative!r}")
    if parts[0] in PERSISTENT or parts[0].startswith("ap.db3-"):
        raise RuntimeError(f"Persistent data in application manifest: {relative!r}")
    parent = target_root
    for part in parts[:-1]:
        parent = parent / part
        ensure_real_directory(parent)
    destination = target_root.joinpath(*parts)
    try:
        info = destination.lstat()
    except FileNotFoundError:
        return destination
    if stat.S_ISLNK(info.st_mode):
        raise RuntimeError(f"Refusing to replace symlink in server volume: {destination}")
    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError(f"Refusing to replace non-file in server volume: {destination}")
    return destination


def replace_file(source: Path, destination: Path) -> None:
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".randopolis-", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def sync_application(source_root: Path, target_root: Path, manifest: Path) -> None:
    revision = source_root / ".randopolis-revision"
    marker = target_for(target_root, revision.name)
    version = revision.read_text(encoding="utf-8").strip()
    if not version:
        raise RuntimeError("Missing application revision")

    # Preflight the complete file list before replacing any existing content.
    entries = []
    for relative in manifest.read_text(encoding="utf-8").splitlines():
        if relative and relative != revision.name:
            destination = target_for(target_root, relative)
            source = source_root / relative
            if not source.is_file() or source.is_symlink():
                raise RuntimeError(f"Missing application file: {relative}")
            entries.append((source, destination))

    updated = 0
    for source, destination in entries:
        if destination.exists() and filecmp.cmp(source, destination, shallow=False):
            continue
        replace_file(source, destination)
        updated += 1

    # NetUtils uses mtime to determine whether the bundled extension requires a rebuild.
    for extension in source_root.glob("_speedups.*.so"):
        destination = target_root / extension.name
        if not destination.is_symlink() and destination.is_file():
            os.utime(destination, None)
    if not marker.exists() or not filecmp.cmp(revision, marker, shallow=False):
        replace_file(revision, marker)
    print(f"[Randopolis] Installed revision {version} ({updated} files updated).")


if __name__ == "__main__":
    sync_application(Path("/app"), Path("/home/container"), Path("/opt/pterodactyl/app-files.txt"))
