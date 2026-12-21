"""Install an explicitly accepted update on the kiosk's worker thread."""

from __future__ import annotations

import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

import RandopolisFeed
import RandopolisHandoff
from RandopolisRelease import INSTALLER, UpdateError

_install_lock = threading.Lock()


def installed() -> bool:
    if not RandopolisHandoff.installed():
        return False
    _expire_downloads()
    return True


def _discard(folder: Path) -> None:
    # Never recursively remove a temp directory, even if a download was interrupted.
    with suppress(OSError):
        if folder.is_symlink() or folder.is_junction():
            return
        (folder / INSTALLER).unlink(missing_ok=True)
        folder.rmdir()


def _expire_downloads() -> None:
    # Inno still needs its source file when the old kiosk exits. Remove only
    # previous staging files, after giving the installer ample time to finish.
    cutoff = time.time() - 24 * 3600
    with suppress(OSError):
        for folder in Path(tempfile.gettempdir()).glob(RandopolisHandoff.UPDATE_STAGE_PREFIX + "????????"):
            with suppress(OSError):
                if folder.lstat().st_mtime < cutoff:
                    _discard(folder)


def install(candidate: RandopolisFeed.Candidate, progress: Callable[[int, int], None],
            cancel: threading.Event) -> None:
    """Return only once Inno has accepted the handoff and the kiosk can exit."""
    if not _install_lock.acquire(blocking=False):
        raise UpdateError("Une mise à jour est déjà en cours.")
    folder = None
    try:
        if not installed():
            raise UpdateError("Installez d'abord Randopolis avec l'assistant Windows.")
        if cancel.is_set():
            raise UpdateError("Téléchargement annulé.")
        RandopolisHandoff.check_idle()
        folder = Path(tempfile.mkdtemp(prefix=RandopolisHandoff.UPDATE_STAGE_PREFIX)).resolve(strict=True)
        path = RandopolisFeed.download(candidate, folder, progress, cancel)
        if path != folder / INSTALLER:
            raise UpdateError("Emplacement de l'installeur incorrect.")
        if cancel.is_set():
            raise UpdateError("Téléchargement annulé.")
        # Handoff checks the exact file again under a Windows read lock.
        RandopolisHandoff.launch_installer(path, candidate.release)
        folder = None
    except OSError as error:
        raise UpdateError("Impossible de préparer la mise à jour. Vérifiez l'espace disque et réessayez.") from error
    finally:
        if folder is not None:
            _discard(folder)
        _install_lock.release()
