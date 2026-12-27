"""French launcher labels and filtering without importing the launcher runtime."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from worlds.LauncherComponents import Component


LAUNCHER_TITLE = "Randopolis"
_ALL_TYPES = ("CLIENT", "TOOL", "ADJUSTER", "MISC")

_TITLES = {
    # Launcher utilities
    "Host": "Héberger une partie",
    "Generate": "Générer une seed",
    "Options Creator": "Options Creator",
    "Install APWorld": "Installer des APWorlds",
    "Text Client": "Client texte",
    "Open host.yaml": "Ouvrir host.yaml",
    "Open Patch": "Ouvrir un patch",
    "Generate Template Options": "Créer les modèles d'options",
    "Randopolis Website": "Site web Randopolis",
    "Randopolis Discord": "Discord Randopolis",
    "Browse Files": "Parcourir les fichiers",
    "Export Datapackage": "Exporter le datapackage",
    "Build APWorlds": "Créer des APWorlds",
    # Standard clients and adjusters. Keep game names recognizable and short.
    "LttP Adjuster": "Ajusteur A Link to the Past",
    "OoT Client": "Client Ocarina of Time",
    "OoT Adjuster": "Ajusteur Ocarina of Time",
    "Zelda 1 Client": "Client The Legend of Zelda",
    "ChecksFinder Client": "Client ChecksFinder",
    "Zillion Client": "Client Zillion",
    "MMBN3 Client": "Client Mega Man Battle Network 3",
    "Adventure Client": "Client Adventure",
    "A Hat in Time Client": "Client A Hat in Time",
    "BizHawk Client": "Client BizHawk",
    "Civ6 Client": "Client Civilization VI",
    "Factorio Client": "Client Factorio",
    "Gauntlet Legends Client": "Client Gauntlet Legends",
    "Jak and Daxter Client": "Client Jak and Daxter",
    "KH1 Client": "Client Kingdom Hearts",
    "KH2 Client": "Client Kingdom Hearts II",
    "Links Awakening DX Client": "Client Link's Awakening DX",
    "APQuest Client": "Client APQuest",
    "Saving Princess Client": "Client Saving Princess",
    "SNI Client": "Client SNI",
    "Starcraft 2 Client": "Client StarCraft II",
    "The Messenger": "Client The Messenger",
    "The Wind Waker Client": "Client The Wind Waker",
    "The Wind Waker Patcher": "Patcher The Wind Waker",
    "Undertale Client": "Client Undertale",
    "Wargroove Client": "Client Wargroove",
}

_DESCRIPTIONS = {
    "Host": "Héberger une seed en local ou en ligne.",
    "Generate": "Générer une seed multimonde à partir du dossier des joueurs.",
    "Options Creator": "Créer un fichier YAML pour choisir les options de son jeu.",
    "Install APWorld": "Sélectionner un ou plusieurs fichiers .apworld pour ajouter des jeux et des clients.",
    "Text Client": "Rejoindre le chat d'une partie et envoyer des commandes.",
    "SNI Client": "Connecter une Super Nintendo via Super Nintendo Interface.",
    "BizHawk Client": "Jouer à des jeux émulés avec BizHawk.",
    "The Messenger": "Installer ou mettre à jour le randomizer et lancer The Messenger.",
    "The Wind Waker Patcher": "Appliquer un patch .aptww à une ISO GameCube américaine avec le randomizer 2.6.0.",
    "Open host.yaml": "Ouvrir host.yaml pour modifier les paramètres de génération, les jeux et d'autres options.",
    "Open Patch": "Ouvrir un fichier de patch téléchargé depuis la page du salon ou fourni par l'hôte.",
    "Generate Template Options": "Créer les modèles YAML des jeux installés.",
    "Randopolis Website": "Ouvrir randopolis.fr dans le navigateur.",
    "Randopolis Discord": "Rejoindre la communauté sur Discord.",
    "Browse Files": "Ouvrir le dossier du lanceur et des fichiers de jeu.",
    "Export Datapackage": "Exporter les données d'objets et de lieux des jeux installés.",
    "Build APWorlds": "Créer des APWorlds à partir des dossiers de jeux du dépôt.",
}

_DIGIT_PARTS = re.compile(r"([0-9]+)")


def title(component: Component) -> str:
    """Return a French launcher label, keeping unknown component names unchanged."""
    return _TITLES.get(component.display_name, component.display_name)


def description(component: Component) -> str:
    """Return a translated built-in description or the component's own text."""
    return _DESCRIPTIONS.get(component.display_name, component.description) or ""


def double_click_hint(component: Component) -> str:
    """Only these tiles need a second pointer click. APWorld patchers can also be tools."""
    if component.type == "CLIENT":
        return "Double-cliquez pour lancer ce client"
    if component.type == "ADJUSTER":
        return "Double-cliquez pour ouvrir cet ajusteur"
    if component.display_name in ("Randopolis Website", "Randopolis Discord"):
        return "Double-cliquez pour ouvrir ce lien"
    if component.display_name == "Open Patch":
        return "Double-cliquez pour ouvrir un patch"
    if re.search(r"\bpatcher\b", component.display_name, re.IGNORECASE) or component.display_name.endswith("Patcher"):
        return "Double-cliquez pour lancer ce patcher"
    return ""


def card_text(component: Component) -> tuple[str, str]:
    """Keep the game name prominent and reserve the second line for its role."""
    label = title(component)
    if component.display_name == "The Wind Waker Patcher":
        return "The Wind Waker", "Patcher 2.6.0"
    if component.display_name in _TITLES:
        if label.startswith("Client ") and component.display_name != "Text Client":
            return label.removeprefix("Client "), "Client de jeu"
        if label.startswith("Ajusteur "):
            return label.removeprefix("Ajusteur "), "Ajusteur"
    return label, description(component)


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def _natural_sort_key(text: str) -> tuple[tuple[int, str | int], ...]:
    return tuple(
        (1, int(part)) if part.isdigit() else (0, part)
        for part in _DIGIT_PARTS.split(normalize(text))
    )


def filter_components(
    components: Iterable[Component],
    category: str,
    query: str,
    favorites: Sequence[str],
) -> list[Component]:
    """Filter visible components by category and accent-insensitive search."""
    query_key = normalize(query.strip())
    matches = []
    for component in components:
        if component.type == "HIDDEN":
            continue
        if category == "favorites":
            if component.display_name not in favorites:
                continue
        elif category != "all" and component.type != category:
            continue
        if query_key:
            fields = (title(component), component.display_name, component.game_name or "", description(component))
            if not any(query_key in normalize(value) for value in fields):
                continue
        matches.append(component)

    return sorted(matches, key=lambda component: _natural_sort_key(title(component)))


def read_preferences(data: Mapping) -> tuple[str, list[str]]:
    """Read the launcher's existing persisted filter and favorite names safely."""
    if not isinstance(data, Mapping):
        return "all", []

    stored_favorites = data.get("favorites", ())
    if isinstance(stored_favorites, str):
        favorite_values = (stored_favorites,)
    elif isinstance(stored_favorites, Sequence):
        favorite_values = stored_favorites
    else:
        favorite_values = ()
    # Migrate only the discontinued built-in links. Unavailable APWorlds can come back later.
    renamed = {"Archipelago Website": "Randopolis Website", "Discord Server": "Randopolis Discord"}
    favorites = list(dict.fromkeys(
        renamed.get(value, value) for value in favorite_values
        if isinstance(value, str) and value and value != "Unrated/18+ Discord Server"
    ))

    current = data.get("filter", "")
    if isinstance(current, str):
        current = current.strip()
        if current.casefold() == "favorites":
            return "favorites", favorites
        if current.upper() in _ALL_TYPES:
            return current.upper(), favorites
    # The legacy comma-separated list represents all types. Unknown filters
    # also fall back to the full catalog, so no installed tools disappear.
    return "all", favorites


def serialize_filter(category: str) -> str:
    """Encode a category using the launcher preference format already on disk."""
    if category == "all":
        return ", ".join(_ALL_TYPES)
    if category not in (*_ALL_TYPES, "favorites"):
        raise ValueError(f"Unsupported launcher category: {category!r}")
    return category
