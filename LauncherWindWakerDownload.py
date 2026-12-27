"""Install the pinned Wind Waker patcher without executing it."""

from __future__ import annotations

import hashlib
import http.client
import os
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from LauncherWindWaker import _PATCHER_NAME, _PATCHER_SHA256, patcher_path

_URL = ("https://nightly.link/tanjo3/wwrando/actions/runs/51728635413/"
        "wwrando_ap-2.6.0-windows.zip")
_ARCHIVE_LENGTH = 76168411
_ARCHIVE_SHA256 = "6f697fd0f62e51f21605f03c14cb4a206a5540cdd4b5756b61726a6b6b3945fe"
_MAX_PATCHER_LENGTH = 100 * 1024 * 1024
_CHUNK = 1024 * 1024
_OFFLINE_HINT = " Vous pouvez importer le ZIP 2.6.0 officiel depuis un fichier local."


def _copy_archive(source: BinaryIO, destination: BinaryIO, progress: Callable[[int], None] | None = None) -> None:
    digest = hashlib.sha256()
    length = 0
    while chunk := source.read(min(_CHUNK, _ARCHIVE_LENGTH - length + 1)):
        length += len(chunk)
        if length > _ARCHIVE_LENGTH:
            break
        digest.update(chunk)
        destination.write(chunk)
        if progress:
            progress(length * 100 // _ARCHIVE_LENGTH)
    if length != _ARCHIVE_LENGTH or digest.hexdigest() != _ARCHIVE_SHA256:
        raise RuntimeError("Le ZIP Wind Waker ne correspond pas à la version 2.6.0 vérifiée." + _OFFLINE_HINT)
    destination.seek(0)


def _install_verified(archive: BinaryIO) -> None:
    target = patcher_path()
    temporary: str | None = None
    try:
        with zipfile.ZipFile(archive) as bundle:
            entry = bundle.getinfo(_PATCHER_NAME)
            if entry.is_dir() or not 0 < entry.file_size <= _MAX_PATCHER_LENGTH:
                raise ValueError("Invalid patcher size")
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(entry) as source, tempfile.NamedTemporaryFile(
                dir=target.parent, prefix=".windwaker-", suffix=".tmp", delete=False
            ) as output:
                temporary = output.name
                digest = hashlib.sha256()
                length = 0
                while chunk := source.read(_CHUNK):
                    length += len(chunk)
                    if length > _MAX_PATCHER_LENGTH:
                        raise ValueError("Invalid patcher size")
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())
            if length != entry.file_size or digest.hexdigest() != _PATCHER_SHA256.lower():
                raise ValueError("Invalid patcher hash")
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def install_patcher(archive: str | None = None, *, progress: Callable[[int], None] | None = None) -> None:
    """Download the reviewed ZIP or import it locally, then atomically install its EXE."""
    try:
        with tempfile.TemporaryFile() as verified:
            if archive is None:
                try:
                    request = urllib.request.Request(_URL, headers={"User-Agent": "Randopolis"})
                    with urllib.request.urlopen(request, timeout=30) as source:
                        _copy_archive(source, verified, progress)
                except (OSError, urllib.error.URLError, http.client.HTTPException, ValueError):
                    raise RuntimeError("Impossible de télécharger le patcher Wind Waker." + _OFFLINE_HINT) from None
            else:
                try:
                    with Path(archive).open("rb") as source:
                        _copy_archive(source, verified)
                except OSError:
                    raise RuntimeError("Impossible de lire le ZIP Wind Waker local." + _OFFLINE_HINT) from None
            _install_verified(verified)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, NotImplementedError):
        raise RuntimeError("Impossible d'installer le patcher Wind Waker vérifié. "
                           "Vérifiez les droits d'accès et fermez le patcher s'il est ouvert.") from None
