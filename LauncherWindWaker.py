"""Launch the bundled or recovered Wind Waker Archipelago patcher."""

from __future__ import annotations

import codecs
import hashlib
import locale
import os
import subprocess
import tempfile
import threading
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode

import Utils

_PATCHER_NAME = "The Wind Waker Archipelago Randomizer.exe"
_PATCHER_SHA256 = "71ED5BC599B8EE71B55F770ABF445ACB79402E94125DDF454C0CB99578D27776"
_patcher_process: subprocess.Popen | None = None
_launch_lock = threading.Lock()


class PatcherUnavailable(RuntimeError):
    """The Wind Waker patcher needs to be restored or repaired."""


def patcher_path() -> Path:
    """Return the writable destination for a recovered patcher."""
    return Path(Utils.user_path("tools", "WindWaker", _PATCHER_NAME)).absolute()


def _verified_patcher() -> Path:
    """Prefer the bundled executable, falling back to a verified recovery copy."""
    bundled = Path(Utils.local_path("tools", "WindWaker", _PATCHER_NAME)).absolute()
    for executable in dict.fromkeys((bundled, patcher_path())):
        try:
            with executable.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest().upper()
        except OSError:
            continue
        if digest == _PATCHER_SHA256:
            return executable
    raise PatcherUnavailable(
        "Le patcher Wind Waker 2.6.0 est absent, inaccessible ou invalide. "
        "Réinstallez Randopolis ou utilisez la récupération dans Bibliothèque > Outils."
    )


def _settings_with_patch(text: str, patch: Path) -> str:
    """Change only the patch value, preserving the upstream settings verbatim."""
    try:
        root = yaml.compose(text, Loader=yaml.BaseLoader)
    except yaml.YAMLError as exc:
        raise RuntimeError("Le fichier settings.txt de Wind Waker contient un YAML invalide.") from exc
    if not isinstance(root, MappingNode):
        raise RuntimeError("Le fichier settings.txt de Wind Waker doit contenir une table YAML.")

    keys = [key.value for key, _ in root.value if isinstance(key, ScalarNode)]
    if len(keys) != len(root.value) or len(set(keys)) != len(keys):
        raise RuntimeError("Le fichier settings.txt de Wind Waker contient des clés invalides ou répétées.")

    # Double-quoted YAML escapes also work with the patcher's ruamel.yaml.
    value = yaml.safe_dump(patch.as_posix(), default_style='"', allow_unicode=False, width=10**9).strip()
    for key, node in root.value:
        if key.value != "plando_file":
            continue
        start, end = node.start_mark.index, node.end_mark.index
        original = text[start:end]
        if (not isinstance(node, ScalarNode) or node.style in ("|", ">") or start < key.end_mark.index
                or original.startswith(("&", "!", "*"))):
            raise RuntimeError("La valeur plando_file de settings.txt ne peut pas être modifiée en toute sécurité.")
        replacement = (" " if start == end else "") + value
        return text[:start] + replacement + text[end:]

    entry = f"plando_file: {value}"
    if root.flow_style:
        start = root.start_mark.index
        if text[start:start + 1] != "{":
            raise RuntimeError("La structure de settings.txt de Wind Waker est incompatible.")
        return text[:start + 1] + entry + (", " if root.value else "") + text[start + 1:]
    first = root.value[0][0]
    start = first.start_mark.index
    line_start = text.rfind("\n", 0, start) + 1
    indent = text[line_start:start]
    if indent.strip():
        raise RuntimeError("La structure de settings.txt de Wind Waker ne peut pas être modifiée en toute sécurité.")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text[:start] + entry + newline + indent + text[start:]


def _prime_settings(settings: Path, patch: Path) -> None:
    """Replace settings atomically after validating the existing document."""
    temporary: str | None = None
    try:
        data = settings.read_bytes() if settings.exists() else b"plando_file:\n"
        # The upstream GUI uses the system text encoding for settings.txt.
        encoding = "utf-8-sig" if data.startswith(codecs.BOM_UTF8) else locale.getencoding()
        result = _settings_with_patch(data.decode(encoding), patch)
        with tempfile.NamedTemporaryFile(dir=settings.parent, prefix=".settings-", delete=False) as stream:
            temporary = stream.name
            stream.write(result.encode(encoding))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, settings)
        temporary = None
    except (OSError, UnicodeError) as exc:
        raise RuntimeError("Impossible de préparer settings.txt de Wind Waker. "
                           "Vérifiez son encodage et les droits d'accès au dossier.") from exc
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def launch_patcher(patch: str | None = None) -> None:
    """Open the verified patcher GUI, optionally preselecting a .aptww file."""
    global _patcher_process  # noqa: PLW0603 - one patcher uses the shared settings file at a time
    with _launch_lock:
        if _patcher_process is not None and _patcher_process.poll() is None:
            raise RuntimeError("Le patcher Wind Waker est déjà ouvert.")

        executable = _verified_patcher()

        patch_path = None
        if patch is not None:
            try:
                patch_path = Path(patch).resolve(strict=True)
                if Path(patch).suffix.casefold() != ".aptww" or not patch_path.is_file():
                    raise ValueError
            except (OSError, ValueError, RuntimeError) as exc:
                raise RuntimeError("Sélectionnez un fichier de patch Wind Waker .aptww existant.") from exc

        try:
            working_dir = Path(Utils.user_path("WindWaker")).resolve()
            (working_dir / "models").mkdir(parents=True, exist_ok=True)
            if patch_path is not None:
                _prime_settings(working_dir / "settings.txt", patch_path)
            _patcher_process = subprocess.Popen([str(executable)], cwd=str(working_dir), shell=False)
        except OSError as exc:
            raise RuntimeError("Impossible de démarrer le patcher Wind Waker. "
                               "Vérifiez les droits d'accès au dossier.") from exc
