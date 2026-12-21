"""Start a verified Randopolis setup and hand over the running launcher."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import BinaryIO

from RandopolisRelease import INSTALLER, Release, UpdateError

APP_ID = "{03D0CF1C-2BC3-4D7B-9E6E-A40E36A4EE10}"
APP_NAME = "Randopolis"
LAUNCHER_NAME = "Randopolis.exe"
UPDATE_STAGE_PREFIX = "Randopolis-Update-"
HANDOFF_MARKER_PREFIX = ".randopolis-handoff-"
HANDOFF_START_TIMEOUT = 90.0

_UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}_is1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(os.path.normpath(str(left))) == os.path.normcase(os.path.normpath(str(right)))


def _registered_install_dir() -> Path | None:
    """Return the native-view per-user Inno app directory, if it is valid."""
    if os.name != "nt":
        return None

    try:
        import winreg

        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _UNINSTALL_KEY, 0, access) as key:
            display_name, _ = winreg.QueryValueEx(key, "DisplayName")
            install_location, _ = winreg.QueryValueEx(key, "InstallLocation")
            uninstall_string, _ = winreg.QueryValueEx(key, "UninstallString")
    except (ImportError, OSError, TypeError, ValueError):
        return None

    if not isinstance(display_name, str) or display_name.strip().casefold() != APP_NAME.casefold():
        return None
    if not isinstance(install_location, str) or not install_location.strip():
        return None
    if not isinstance(uninstall_string, str) or not uninstall_string.strip():
        return None

    try:
        install_dir = Path(install_location).resolve(strict=True)
        if not install_dir.is_dir():
            return None

        # Inno writes an executable path first in UninstallString. It quotes
        # that path when it contains spaces, as this install location does.
        command = uninstall_string.strip()
        if command.startswith('"'):
            closing_quote = command.find('"', 1)
            if closing_quote < 0:
                return None
            uninstaller_text = command[1:closing_quote]
        else:
            uninstaller_text = command.split(None, 1)[0]
        uninstaller = Path(uninstaller_text).resolve(strict=True)
        if not _same_path(uninstaller.parent, install_dir):
            return None
        if not uninstaller.name.casefold().startswith("unins") or uninstaller.suffix.casefold() != ".exe":
            return None
        if not (install_dir / LAUNCHER_NAME).is_file():
            return None
        return install_dir
    except (OSError, RuntimeError, TypeError, ValueError):
        return None


def installed() -> bool:
    """Whether this is the Randopolis launcher in its registered Inno install."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    executable = getattr(sys, "executable", "")
    if not isinstance(executable, str) or Path(executable).name.casefold() != LAUNCHER_NAME.casefold():
        return False

    install_dir = _registered_install_dir()
    if install_dir is None:
        return False
    try:
        current_executable = Path(executable).resolve(strict=True)
        registered_executable = (install_dir / LAUNCHER_NAME).resolve(strict=True)
        return _same_path(current_executable, registered_executable)
    except (OSError, RuntimeError, ValueError):
        return False


def _running_install_processes(install_dir: Path, current_pid: int | None = None) -> tuple[str, ...]:
    """Find app processes by executable path; block unreadable matching images."""
    if current_pid is None:
        current_pid = os.getpid()

    import psutil

    busy: list[str] = []
    expected_sni = install_dir / "SNI" / "sni.exe"
    for process in psutil.process_iter(["pid", "name"]):
        try:
            if process.pid == current_pid:
                continue
            image_name = process.info.get("name") or process.name()
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            continue

        name = Path(image_name).name.casefold()
        is_launcher = name.startswith("randopolis") and name.endswith(".exe")
        is_sni = name == "sni.exe"
        if not is_launcher and not is_sni:
            continue

        try:
            executable = process.exe()
            if not executable:
                busy.append(image_name)
                continue
            image_path = Path(executable).resolve(strict=False)
        except psutil.NoSuchProcess:
            continue
        except (psutil.AccessDenied, OSError):
            # A matching image with an unreadable path cannot safely be ruled out.
            busy.append(image_name)
            continue
        except psutil.Error:
            busy.append(image_name)
            continue

        if is_launcher:
            is_from_install = _same_path(image_path.parent, install_dir)
        else:
            is_from_install = _same_path(image_path, expected_sni)
        if is_from_install:
            busy.append(image_name)
    return tuple(busy)


def _ensure_no_running_clients(install_dir: Path) -> None:
    import psutil

    try:
        busy = _running_install_processes(install_dir)
    except (OSError, psutil.Error) as exc:
        raise UpdateError(
            "Impossible de vérifier les clients, le serveur et le générateur Randopolis. "
            "Fermez-les puis réessayez."
        ) from exc
    if busy:
        raise UpdateError(
            "Un programme Randopolis est encore ouvert. Fermez les clients, les serveurs et les générateurs, "
            "puis réessayez."
        )


def check_idle() -> None:
    """Avoid downloading a complete installer while a game is in progress."""
    _ensure_no_running_clients(Path(sys.executable).resolve().parent)


def _validate_staged_installer(path: Path, release: Release, temp_root: Path | None = None) -> Path:
    try:
        candidate = Path(path)
        root = (temp_root or Path(tempfile.gettempdir())).resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        parent = resolved.parent
        if candidate.name.casefold() != INSTALLER.casefold():
            raise ValueError("unexpected installer name")
        if not resolved.is_file():
            raise ValueError("installer is not a regular file")
        if not parent.name.casefold().startswith(UPDATE_STAGE_PREFIX.casefold()):
            raise ValueError("installer is outside a unique update folder")
        if not _same_path(parent.parent, root):
            raise ValueError("installer is outside the user temporary directory")
        if not _same_path(candidate.absolute(), resolved):
            raise ValueError("installer path contains a link")
        if getattr(parent.stat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("installer folder is a reparse point")
        if getattr(resolved.stat(), "st_file_attributes", 0) & 0x400:
            raise ValueError("installer is a reparse point")

        size = release.size
        digest = release.sha256
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError("invalid release size")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise ValueError("invalid release digest")
        return resolved
    except (OSError, RuntimeError, TypeError, ValueError, AttributeError) as exc:
        raise UpdateError(
            "Le programme d'installation téléchargé n'est pas dans un dossier temporaire valide. "
            "Relancez la recherche de mise à jour."
        ) from exc


@contextmanager
def _locked_read(path: Path) -> Iterator[BinaryIO]:
    """Open a file read-only while denying replacement or mutation on Windows."""
    if os.name != "nt":
        raise OSError("Windows file locking is unavailable")

    import ctypes
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    )
    create_file.restype = ctypes.c_void_p
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (ctypes.c_void_p,)
    close_handle.restype = ctypes.c_int

    # FILE_SHARE_READ permits Setup to map the same image but denies new
    # writers and delete/rename handles until the startup handshake completes.
    handle = create_file(str(path), 0x80000000, 0x00000001, None, 3, 0x00000080, None)
    invalid_handle = ctypes.c_void_p(-1).value
    if handle in (None, invalid_handle):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close_handle(handle)
        raise

    with os.fdopen(fd, "rb", closefd=True) as stream:
        yield stream


def _verify_locked_installer(stream: BinaryIO, release: Release) -> None:
    if (os.fstat(stream.fileno()).st_size != release.size
            or hashlib.file_digest(stream, "sha256").hexdigest() != release.sha256):
        raise UpdateError(
            "Le programme d'installation a changé ou ne correspond pas à la version vérifiée. "
            "Relancez la recherche de mise à jour."
        )


def _wait_for_setup_ready(process: subprocess.Popen[bytes], marker: Path) -> None:
    deadline = time.monotonic() + HANDOFF_START_TIMEOUT
    while time.monotonic() < deadline:
        try:
            if marker.read_bytes() == b"RANDOPOLIS-READY":
                return
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise UpdateError(
                "Impossible de confirmer le démarrage du programme d'installation. Randopolis reste ouvert."
            ) from exc

        if process.poll() is not None:
            raise UpdateError(
                "Le programme d'installation n'a pas pu démarrer. Randopolis reste ouvert."
            )
        time.sleep(0.05)

    # No ready marker means Inno has not confirmed PrepareToInstall. Stop only
    # this newly launched setup. Its worker cannot proceed while the kiosk runs.
    try:
        process.kill()
        process.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise UpdateError(
        "Le programme d'installation de Randopolis ne répond pas. Randopolis reste ouvert."
    )


def launch_installer(path: Path, release: Release) -> None:
    """Start a verified installer and return once Inno has armed the handoff."""
    if not installed():
        raise UpdateError(
            "La mise à jour automatique est disponible uniquement depuis Randopolis installé pour Windows."
        )
    install_dir = _registered_install_dir()
    if install_dir is None:
        raise UpdateError(
            "L'installation Randopolis n'a pas pu être vérifiée. Redémarrez Randopolis puis réessayez."
        )

    installer = _validate_staged_installer(path, release)
    token = secrets.token_hex(16)
    marker = installer.parent / f"{HANDOFF_MARKER_PREFIX}{token}.ready"
    if marker.exists():
        raise UpdateError("Impossible de préparer le transfert vers le programme d'installation.")

    arguments = [
        str(installer),
        "/SILENT",
        "/SP-",
        "/NOCLOSEAPPLICATIONS",
        "/NORESTARTAPPLICATIONS",
        "/NORESTART",
        f"/RANDOPOLISHANDOFF={token}",
        f"/RANDOPOLISWAITPID={os.getpid()}",
    ]

    try:
        with _locked_read(installer) as stream:
            _verify_locked_installer(stream, release)
            _ensure_no_running_clients(install_dir)
            process = subprocess.Popen(
                arguments,
                cwd=str(installer.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                shell=False,
            )
            try:
                _wait_for_setup_ready(process, marker)
            finally:
                with suppress(OSError):
                    marker.unlink(missing_ok=True)
    except OSError as exc:
        raise UpdateError(
            "Impossible de démarrer le programme d'installation de Randopolis. "
            "Randopolis reste ouvert."
        ) from exc
