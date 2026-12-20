"""Safe inspection and staging for explicitly selected player option files.

This module intentionally leaves ``Generate.py`` and the user's YAML files
untouched.  Call :func:`staged_selection` for the duration of a generation
process; its arguments point only at a temporary copy of the selected inputs.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import Utils


@dataclass(frozen=True)
class PlayerFile:
    """One direct YAML option file and its non-random generation summary."""

    path: Path
    names: tuple[str, ...]
    games: tuple[str, ...]
    players: int
    error: str = ""
    _sha256: str = field(default="", repr=False)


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


def _inspect_file(path: Path, allow_quantity: bool) -> PlayerFile:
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
        return PlayerFile(path, tuple(names), tuple(games), players, "", digest)
    except Exception as exc:
        # A bad file remains visible to the UI with a reason, but cannot be staged.
        message = " ".join(str(exc).split()) or exc.__class__.__name__
        return PlayerFile(path, tuple(names), tuple(games), 0, message[:500], digest)


def scan_players(generator: object) -> list[PlayerFile]:
    """Return direct-child YAML player files, sorted by filename, without rolling.

    Reserved weights/meta files are omitted. Subdirectories (including the
    built-in ``Templates`` directory) are never traversed.
    """
    base = _player_directory(generator)
    if not base.exists():
        return []

    reserved = _reserved(generator, base)
    allow_quantity = bool(getattr(generator, "allow_quantity", False))
    results: list[PlayerFile] = []
    for entry in base.iterdir():
        if entry.name.startswith(".") or entry.suffix.lower() not in {".yaml", ".yml"}:
            continue
        try:
            resolved = entry.resolve(strict=True)
            # Generate scans one folder level; reject links that escape it.
            if resolved != entry or not resolved.is_file() or resolved in reserved:
                continue
            results.append(_inspect_file(resolved, allow_quantity))
        except (OSError, RuntimeError):
            # Preserve a visible error entry for a direct YAML file that cannot be read.
            results.append(PlayerFile(entry.absolute(), (), (), 0, "fichier inaccessible"))

    results.sort(key=lambda player: (player.path.name.casefold(), player.path.name))
    return results


def _copy_config(value: object, base: Path, config_dir: Path, name: str) -> Path:
    source = _config_path(value, base, local_only=True)
    destination = config_dir / name
    if source and source.is_file():
        destination.write_bytes(source.read_bytes())
    # An explicit missing path prevents Generate.py from falling back to another
    # relative host.yaml default in its working directory.
    return destination.resolve()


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
        if (path.parent != base or path != item.path or path.name.startswith(".")
                or path.suffix.lower() not in {".yaml", ".yml"}):
            raise ValueError(f"Le fichier sélectionné est hors du dossier de joueurs : {path}")
        if path in seen:
            raise ValueError(f"Le même fichier a été sélectionné plusieurs fois : {path.name}")
        seen.add(path)

        if path in reserved:
            raise ValueError(f"Le fichier sélectionné est un fichier poids/méta réservé : {path.name}")
        if item.error or item.players < 1:
            raise ValueError(f"Fichier joueur invalide ({path.name}). {item.error}")

    player_count = sum(item.players for item in selected)
    with tempfile.TemporaryDirectory(prefix="randopolis-selected-players-") as temp_name:
        root = Path(temp_name)
        staged_players = root / "players"
        config_dir = root / "config"
        staged_players.mkdir()
        config_dir.mkdir()

        for item in selected:
            destination = staged_players / item.path.name
            destination.write_bytes(item.path.read_bytes())
            current = _inspect_file(destination, allow_quantity)
            if current.error:
                raise ValueError(f"Fichier joueur invalide ({item.path.name}). {current.error}")
            if (not item._sha256 or current._sha256 != item._sha256 or current.players != item.players
                    or current.names != item.names or current.games != item.games):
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
