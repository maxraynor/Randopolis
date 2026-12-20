"""Safe inspection and staging for explicitly selected player option files.

This module intentionally leaves ``Generate.py`` and the user's YAML files
untouched.  Call :func:`staged_selection` for the duration of a generation
process; its arguments point only at a temporary copy of the selected inputs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlparse
from urllib.request import url2pathname

from yaml import safe_dump_all

import Utils

COMMENT_FILE_NAME = ".randopolis-launcher.json"
MAX_COMMENT_LENGTH = 2_000
MAX_COMMENT_FILE_SIZE = 4 * 1024 * 1024


@dataclass(frozen=True)
class PlayerFile:
    """One YAML option file and its non-random generation summary."""

    path: Path
    names: tuple[str, ...]
    games: tuple[str, ...]
    players: int
    error: str = ""
    _sha256: str = field(default="", repr=False)
    relative_path: str = ""


def _config_path(value: object, base: Path, *, local_only: bool = False) -> Path | None:
    """Match the generator's paths relative to player_files_path, including drive letters."""
    if not value:
        return None
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        parsed = urlparse(str(value))
        if parsed.scheme and parsed.scheme != "file":
            if local_only:
                raise ValueError("Pour utiliser une configuration distante, lancez la génération classique.")
            return None
        if parsed.scheme == "file":
            path = Path(url2pathname(parsed.path))
            if parsed.netloc and parsed.netloc != "localhost":
                path = Path(f"//{parsed.netloc}{path}")
        path = base / path
    return path.resolve()


def _reserved(generator: object, base: Path) -> set[Path]:
    paths = (_config_path(getattr(generator, key, None), base) for key in ("weights_file_path", "meta_file_path"))
    return {path for path in paths if path is not None}


def _player_directory(generator: object) -> Path:
    value = getattr(generator, "player_files_path", None)
    if not value:
        raise ValueError("Le dossier des joueurs doit être défini dans host.yaml.")
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = Path(Utils.user_path(str(path)))
    return path.resolve()


def player_output_path(generator: object, player: str) -> Path:
    """Default export destination. Never suggest the weights or meta file as a player's file."""
    base = _player_directory(generator)
    stem = Utils.get_file_safe_name(player).strip(" .") or "Joueur"
    if re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", stem):
        stem = "Joueur-" + stem
    path = base / (stem + ".yaml")
    reserved = _reserved(generator, base)
    while path in reserved:
        path = base / (path.stem + "-joueur.yaml")
    return path


def _choice_names(value: object, field_name: str) -> tuple[str, ...]:
    """List all viable string choices without making a weighted random pick."""
    if isinstance(value, str):
        if not value.strip():
            raise ValueError(f"le champ {field_name} est vide")
        return (value,)
    if isinstance(value, (list, tuple)):
        if not value or any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError(f"{field_name} doit contenir uniquement des chaînes non vides")
        return tuple(dict.fromkeys(value))
    if isinstance(value, Mapping):
        choices: list[str] = []
        for key, weight in value.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError(f"les choix de {field_name} doivent être des chaînes non vides")
            try:
                numeric_weight = int(weight)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"poids invalide dans {field_name} pour {key!r}") from exc
            if numeric_weight < 0:
                raise ValueError(f"poids négatif dans {field_name} pour {key!r}")
            if numeric_weight > 0:
                choices.append(key)
        if not choices:
            raise ValueError(f"aucun choix avec un poids positif dans {field_name}")
        return tuple(dict.fromkeys(choices))
    raise ValueError(f"{field_name} doit être une chaîne, une liste ou un mapping pondéré")


def _inspect_file(path: Path, allow_quantity: bool, relative_path: str = "") -> PlayerFile:
    digest = ""
    names: list[str] = []
    games: list[str] = []
    try:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        documents = Utils.parse_yamls(data.decode("utf-8-sig"))
        players = 0
        valid_documents = 0

        for document_index, document in enumerate(documents, start=1):
            # Generate.py ignores empty YAML documents, including trailing `---`.
            if document is None:
                continue
            if not isinstance(document, Mapping):
                raise ValueError(f"document {document_index}: chaque document doit être un mapping YAML")

            game_choices = _choice_names(document.get("game"), "game")
            games.extend(game for game in game_choices if game not in games)

            if "name" not in document:
                name_choices = (path.stem,)
            else:
                name_choices = _choice_names(document.get("name"), "name")
            names.extend(name for name in name_choices if name not in names)

            quantity = document.get("quantity", 1)
            # Generate.py accepts YAML booleans as Python ints (True is one,
            # False is zero), but range() rejects floats even when integral.
            if isinstance(quantity, bool):
                quantity = int(quantity)
            if not isinstance(quantity, int) or quantity < 1:
                raise ValueError(f"document {document_index}: quantity doit être un entier positif")
            if quantity > 1 and not allow_quantity:
                raise ValueError(
                    f"document {document_index}: quantity={quantity} est désactivé dans la configuration"
                )
            players += quantity
            valid_documents += 1

        if valid_documents == 0:
            raise ValueError("le fichier ne contient aucun document YAML non vide")
        return PlayerFile(path, tuple(names), tuple(games), players, "", digest, relative_path)
    except Exception as exc:
        # A bad file remains visible to the UI with a reason, but cannot be staged.
        message = " ".join(str(exc).split()) or exc.__class__.__name__
        return PlayerFile(path, tuple(names), tuple(games), 0, message[:500], digest, relative_path)


def _within(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def _eligible_relative(path: Path) -> bool:
    """Reject hidden/template paths from both discovery and forged stage requests."""
    return (_visible_directory(path.parent) and not path.name.startswith(".")
            and path.suffix.lower() in {".yaml", ".yml"})


def _visible_directory(path: Path) -> bool:
    return all(not part.startswith(".") and part.casefold() != "templates" for part in path.parts)


def scan_players(generator: object) -> list[PlayerFile]:
    """Recursively list safe YAML player files without rolling any choices.

    Hidden paths, built-in Templates folders, reserved weights/meta files, and
    links or junctions resolving outside the configured player directory are
    omitted. A resolved-directory set prevents link loops and duplicate scans.
    """
    base = _player_directory(generator)
    if not base.is_dir():
        return []

    reserved = _reserved(generator, base)
    allow_quantity = bool(getattr(generator, "allow_quantity", False))
    results: list[PlayerFile] = []
    visited_directories: set[Path] = set()
    visited_files: set[Path] = set()

    def scan_directory(directory: Path) -> None:
        try:
            resolved_directory = directory.resolve(strict=True)
            if not _within(resolved_directory, base) or resolved_directory in visited_directories:
                return
            if not _visible_directory(resolved_directory.relative_to(base)):
                return
            visited_directories.add(resolved_directory)
            entries = sorted(directory.iterdir(), key=lambda entry: (entry.name.casefold(), entry.name))
        except (OSError, RuntimeError):
            return

        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                resolved = entry.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if not _within(resolved, base):
                continue

            if resolved.is_dir():
                if entry.name.casefold() == "templates":
                    continue
                scan_directory(resolved)
                continue
            try:
                target_relative = resolved.relative_to(base)
                entry_relative = entry.relative_to(base)
            except ValueError:
                continue
            if (resolved in visited_files or resolved in reserved or not resolved.is_file()
                    or not _eligible_relative(entry_relative) or not _eligible_relative(target_relative)):
                continue

            visited_files.add(resolved)
            relative_path = target_relative.as_posix()
            results.append(_inspect_file(resolved, allow_quantity, relative_path))

    scan_directory(base)
    results.sort(key=lambda player: (player.relative_path.casefold(), player.relative_path))
    return results


def _comment_key(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("chemin de commentaire invalide")
    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if (posix.is_absolute() or windows.is_absolute() or windows.drive or posix.as_posix() != value
            or any(part in {"", ".", ".."} for part in posix.parts)):
        raise ValueError("chemin de commentaire invalide")
    relative = Path(*posix.parts)
    if not _eligible_relative(relative):
        raise ValueError("chemin de commentaire invalide")
    return value


def load_comments(generator: object) -> dict[str, str]:
    """Read plain-text comments from a hidden launcher sidecar, never a YAML file."""
    metadata = _player_directory(generator) / COMMENT_FILE_NAME
    try:
        if metadata.is_symlink() or metadata.is_junction():
            raise ValueError("Le fichier de commentaires du lanceur ne doit pas être un lien.")
        with metadata.open("rb") as source:
            data = source.read(MAX_COMMENT_FILE_SIZE + 1)
    except FileNotFoundError:
        return {}
    if len(data) > MAX_COMMENT_FILE_SIZE:
        raise ValueError("Le fichier de commentaires du lanceur est trop volumineux.")
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Le fichier de commentaires du lanceur est illisible.") from exc
    if not isinstance(document, dict) or type(document.get("version")) is not int or document["version"] != 1:
        raise ValueError("Le format du fichier de commentaires du lanceur n'est pas reconnu.")
    comments = document.get("comments")
    if not isinstance(comments, dict):
        raise ValueError("Le fichier de commentaires du lanceur est invalide.")

    validated: dict[str, str] = {}
    for path, comment in comments.items():
        key = _comment_key(path)
        if not isinstance(comment, str) or len(comment) > MAX_COMMENT_LENGTH:
            raise ValueError("Un commentaire du lanceur est invalide ou trop long.")
        cleaned = _clean_comment(comment)
        if cleaned:
            validated[key] = cleaned
    return validated


def _clean_comment(comment: str) -> str:
    normalized = comment.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "".join(character for character in normalized if character in "\n\t" or ord(character) >= 32)
    return normalized[:MAX_COMMENT_LENGTH].strip()


def save_comments(generator: object, comments: Mapping[str, str]) -> None:
    """Atomically save validated comments without changing player YAML inputs."""
    base = _player_directory(generator)
    if not base.is_dir():
        raise ValueError("Le dossier des joueurs est inaccessible.")

    validated: dict[str, str] = {}
    for path, comment in comments.items():
        key = _comment_key(path)
        if not isinstance(comment, str) or len(comment) > MAX_COMMENT_LENGTH:
            raise ValueError("Un commentaire doit être du texte de 2 000 caractères maximum.")
        cleaned = _clean_comment(comment)
        if cleaned:
            validated[key] = cleaned

    destination = base / COMMENT_FILE_NAME
    if not validated:
        destination.unlink(missing_ok=True)
        return

    payload = json.dumps({"version": 1, "comments": validated}, ensure_ascii=False, indent=2) + "\n"
    if len(payload.encode("utf-8")) > MAX_COMMENT_FILE_SIZE:
        raise ValueError("Le fichier de commentaires du lanceur dépasserait sa taille maximale.")
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", prefix=".randopolis-comments-",
            suffix=".tmp", dir=base, delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _copy_config(value: object, base: Path, config_dir: Path, name: str) -> Path:
    source = _config_path(value, base, local_only=True)
    destination = config_dir / name
    if source and source.is_file():
        destination.write_bytes(source.read_bytes())
    # An explicit missing path prevents Generate.py from falling back to another
    # relative host.yaml default in its working directory.
    return destination.resolve()


def generation_order(selected: Sequence[PlayerFile]) -> list[tuple[PlayerFile, str]]:
    """Keep original basenames where possible and show the same order as Generate.py."""
    counts = Counter(item.path.name.casefold() for item in selected)
    used = {item.path.name.casefold() for item in selected if counts[item.path.name.casefold()] == 1}
    order = []
    next_number: Counter[str] = Counter()
    for item in sorted(selected, key=lambda entry: (entry.relative_path.casefold(), entry.relative_path)):
        original = item.path.name
        if counts[original.casefold()] == 1:
            order.append((item, original))
            continue

        key = original.casefold()
        while True:
            next_number[key] += 1
            candidate = f"{item.path.stem[:80]}--{next_number[key]:04d}{item.path.suffix}"
            if candidate.casefold() not in used:
                break
        used.add(candidate.casefold())
        order.append((item, candidate))
    return sorted(order, key=lambda pair: pair[1].casefold())


def _write_staged_player(source_data: bytes, item: PlayerFile, destination: Path, *, renamed: bool) -> None:
    if not renamed:
        destination.write_bytes(source_data)
        return

    documents = list(Utils.parse_yamls(source_data.decode("utf-8-sig")))
    if all(doc is None or "name" in doc for doc in documents):
        destination.write_bytes(source_data)
        return
    preserved_name = item.path.stem
    staged_documents = []
    for parsed_document in documents:
        staged_document = parsed_document
        if isinstance(parsed_document, Mapping) and "name" not in parsed_document:
            staged_document = dict(parsed_document)
            staged_document["name"] = preserved_name
        staged_documents.append(staged_document)
    rendered = safe_dump_all(staged_documents, allow_unicode=True, sort_keys=False)
    destination.write_text(rendered, encoding="utf-8", newline="\n")


@contextmanager
def staged_selection(generator: object, selected: Sequence[PlayerFile]) -> Iterator[list[str]]:
    """Yield Generate.py CLI arguments for a validated temporary selection.

    Only the selected YAML files and configured weights/meta files are copied.
    The original inputs are hashed and re-read to reject removed, moved, invalid,
    or modified selections. The temporary directory is always removed on exit.
    """
    if not selected:
        raise ValueError("Sélectionnez au moins un fichier joueur valide.")

    base = _player_directory(generator)
    if not base.is_dir():
        raise ValueError("Le dossier des joueurs est inaccessible.")

    seen: set[Path] = set()
    reserved = _reserved(generator, base)
    allow_quantity = bool(getattr(generator, "allow_quantity", False))
    for item in selected:
        if not isinstance(item, PlayerFile):
            raise ValueError("La sélection contient une entrée inconnue. Actualisez la liste.")
        label = item.path.name
        try:
            path = Path(item.path).resolve(strict=True)
        except (OSError, RuntimeError, TypeError, ValueError):
            raise ValueError(f"Le fichier sélectionné a été supprimé : {label}") from None
        try:
            relative = path.relative_to(base)
        except ValueError:
            relative = None
        if (relative is None or path != item.path or not _eligible_relative(relative)):
            raise ValueError(f"Le fichier sélectionné est hors du dossier de joueurs : {path}")
        if path in seen:
            raise ValueError(f"Le même fichier a été sélectionné plusieurs fois : {path.name}")
        seen.add(path)

        if path in reserved:
            raise ValueError(f"Le fichier sélectionné est un fichier poids/méta réservé : {path.name}")
        if item.error or item.players < 1:
            raise ValueError(f"Fichier joueur invalide ({path.name}). {item.error}")
        relative_path = relative.as_posix()
        if item.relative_path and item.relative_path != relative_path:
            raise ValueError(f"Le chemin de {path.name} a changé. Actualisez la liste.")

    player_count = sum(item.players for item in selected)
    with tempfile.TemporaryDirectory(prefix="randopolis-selected-players-") as temp_name:
        root = Path(temp_name)
        staged_players = root / "players"
        config_dir = root / "config"
        staged_players.mkdir()
        config_dir.mkdir()

        for item, name in generation_order(selected):
            destination = staged_players / name
            source_data = item.path.read_bytes()
            if not item._sha256 or hashlib.sha256(source_data).hexdigest() != item._sha256:
                raise ValueError(f"Le fichier {item.path.name} a changé. Actualisez la liste.")
            _write_staged_player(source_data, item, destination, renamed=name != item.path.name)
            current = _inspect_file(destination, allow_quantity)
            if current.error:
                raise ValueError(f"Fichier joueur invalide ({item.path.name}). {current.error}")
            if current.players != item.players or current.names != item.names or current.games != item.games:
                raise ValueError(f"Le fichier {item.path.name} a changé. Actualisez la liste.")

        weights_file = _copy_config(
            getattr(generator, "weights_file_path", None), base, config_dir, "weights.yaml"
        )
        meta_file = _copy_config(
            getattr(generator, "meta_file_path", None), base, config_dir, "meta.yaml"
        )

        arguments = [
            "--player_files_path", str(staged_players.resolve()),
            "--multi", str(player_count),
            "--weights_file_path", str(weights_file),
            "--meta_file_path", str(meta_file),
        ]
        if allow_quantity:
            arguments.append("--allow_quantity")
        yield arguments
