#!/usr/bin/env python3
"""Copy only image-managed application files without following volume symlinks."""

import filecmp
import os
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath

source_root = Path("/app")
target_root = Path("/home/container")
manifest = Path("/opt/pterodactyl/app-files.txt")


def ensure_real_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        path.mkdir()
        info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"Refusing to follow non-directory or symlink in server volume: {path}")


def target_for(relative: str) -> Path:
    ensure_real_directory(target_root)
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or any(part in {".", ".."} for part in parts):
        raise RuntimeError(f"Invalid application manifest path: {relative!r}")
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


entries = []
with manifest.open(encoding="utf-8") as paths:
    for line in paths:
        relative = line.rstrip("\n")
        if not relative or relative == ".randopolis-revision":
            continue
        source = source_root / relative
        if not source.is_file():
            continue
        destination = target_for(relative)
        entries.append((source, destination))

updated = 0
for source, destination in entries:
    if destination.exists() and filecmp.cmp(source, destination, shallow=False):
        continue
    replace_file(source, destination)
    updated += 1

for extension in source_root.glob("_speedups.*.so"):
    destination = target_root / extension.name
    if destination.exists() and not destination.is_symlink() and destination.is_file():
        os.utime(destination, None)
revision = source_root / ".randopolis-revision"
replace_file(revision, target_for(revision.name))
print(f"[Randopolis] Installed revision {revision.read_text().strip()} ({updated} files updated).")
