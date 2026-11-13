"""French presentation translations for shared WebHost option labels."""

from __future__ import annotations

from textwrap import dedent
from typing import Any


def _key(value: str) -> str:
    return " ".join(value.split()).casefold()


OPTION_LABELS = {
    "accessibility": "Accessibilité",
    "progression balancing": "Équilibrage de progression",
    "progression_balancing": "Équilibrage de progression",
    "local items": "Objets locaux",
    "local_items": "Objets locaux",
    "non-local items": "Objets hors de leur monde d’origine",
    "non_local_items": "Objets hors de leur monde d’origine",
    "start inventory": "Inventaire de départ",
    "start_inventory": "Inventaire de départ",
    "start inventory from pool": "Inventaire de départ issu de la réserve",
    "start_inventory_from_pool": "Inventaire de départ issu de la réserve",
    "start hints": "Indices de départ",
    "start_hints": "Indices de départ",
    "start location hints": "Indices sur les emplacements de départ",
    "start_location_hints": "Indices sur les emplacements de départ",
    "excluded locations": "Emplacements exclus",
    "exclude locations": "Emplacements exclus",
    "exclude_locations": "Emplacements exclus",
    "priority locations": "Emplacements prioritaires",
    "priority_locations": "Emplacements prioritaires",
    "item links": "Liens d’objets",
    "item_links": "Liens d’objets",
    "plando items": "Placement manuel d’objets",
    "plando_items": "Placement manuel d’objets",
    "death link": "Lien de mort",
    "death_link": "Lien de mort",
}

GROUP_LABELS = {
    "game options": "Options du jeu",
    "item & location options": "Options des objets et emplacements",
}

VALUE_LABELS = {
    "yes": "Oui",
    "no": "Non",
    "true": "Oui",
    "false": "Non",
    "full": "Complet",
    "minimal": "Minimal",
    "items": "Objets",
    "random": "Aléatoire",
    "random (low)": "Aléatoire (plutôt faible)",
    "random (middle)": "Aléatoire (moyen)",
    "random (high)": "Aléatoire (plutôt élevé)",
    "random-low": "Aléatoire (plutôt faible)",
    "random-middle": "Aléatoire (moyen)",
    "random-high": "Aléatoire (plutôt élevé)",
    "default": "Par défaut",
    "custom": "Personnalisé",
    "disabled": "Désactivé",
    "normal": "Normal",
    "extreme": "Extrême",
}

CONTENT_LABELS = {
    "everything": "Tout",
    "everywhere": "Partout",
}

HELP_TRANSLATIONS = {
    _key("Set rules for reachability of your items/locations."): (
        "Définit les règles d’accessibilité de vos objets et de vos emplacements."
    ),
    _key(
        """Set rules for reachability of your items/locations.

        **Full:** ensure everything can be reached and acquired.

        **Minimal:** ensure what is needed to reach your goal can be acquired."""
    ): (
        """Définit les règles d’accessibilité de vos objets et de vos emplacements.

        **Complet :** garantit que tout peut être atteint et obtenu.

        **Minimal :** garantit que les objets nécessaires pour atteindre votre objectif peuvent être obtenus."""
    ),
    _key(
        """Set rules for reachability of your items/locations.

        **Full:** ensure everything can be reached and acquired.

        **Minimal:** ensure what is needed to reach your goal can be acquired.

        **Items:** ensure all logically relevant items can be acquired. Some items, such as keys, may be self-locking,
        and some locations may be inaccessible."""
    ): (
        """Définit les règles d’accessibilité de vos objets et de vos emplacements.

        **Complet :** garantit que tout peut être atteint et obtenu.

        **Minimal :** garantit que les objets nécessaires pour atteindre votre objectif peuvent être obtenus.

        **Objets :** garantit que tous les objets nécessaires à la logique du jeu peuvent être obtenus. Certains
        objets, comme des clés, peuvent être enfermés derrière eux-mêmes, et certains emplacements peuvent rester
        inaccessibles."""
    ),
    _key(
        """A system that can move progression earlier, to try and prevent the player from getting stuck and bored early.

        A lower setting means more getting stuck. A higher setting means less getting stuck."""
    ): (
        """Système qui peut placer plus tôt les objets de progression afin d’éviter au joueur de rester bloqué
        ou de s’ennuyer au début.

        Une valeur basse augmente le risque de blocage. Une valeur élevée le réduit."""
    ),
    _key("Forces these items to be in their native world."): (
        "Force ces objets à rester dans leur monde d’origine."
    ),
    _key("Forces these items to be outside their native world."): (
        "Force ces objets à apparaître hors de leur monde d’origine."
    ),
    _key("Start with the specified amount of these items. Example: {Bomb: 1, Arrow: 3}"): (
        "Commencez avec la quantité indiquée de ces objets. Exemple : {Bomb: 1, Arrow: 3}."
    ),
    _key(
        """Start with the specified amount of these items and don't place them in the world.
        Example: {Bomb: 1, Arrow: 3}

        The game decides what the replacement items will be."""
    ): (
        """Commencez avec la quantité indiquée de ces objets, qui ne seront pas placés dans le monde. Exemple :
        {Bomb: 1, Arrow: 3}.

        Le jeu choisit les objets qui les remplaceront."""
    ),
    _key("Start with these item's locations prefilled into the ``!hint`` command."): (
        "Les emplacements de ces objets sont ajoutés aux indices de départ de la commande ``!hint``."
    ),
    _key("Start with these locations and their item prefilled into the ``!hint`` command."): (
        (
            "Les emplacements sélectionnés et les objets qui s’y trouvent sont ajoutés aux indices de départ "
            "de la commande ``!hint``."
        )
    ),
    _key("Prevent these locations from having an important item."): (
        "Empêche qu’un objet important soit placé à ces emplacements."
    ),
    _key("Prevent these locations from having an unimportant item."): (
        "Empêche qu’un objet sans importance soit placé à ces emplacements."
    ),
    _key("When you die, everyone who enabled death link dies. Of course, the reverse is true too."): (
        "À votre mort, tous les joueurs ayant activé le lien de mort meurent aussi. Et inversement."
    ),
    _key("Share part of your item pool with other players."): (
        "Partage une partie de votre réserve d’objets avec d’autres joueurs."
    ),
    _key("Generic items plando."): "Placement manuel générique d’objets.",
}


def fr_option(value: Any) -> Any:
    """Translate a shared option label; leave unknown game labels untouched."""
    if not isinstance(value, str):
        return value
    key = _key(value)
    return OPTION_LABELS.get(key, value)


def fr_group(value: Any) -> Any:
    """Translate standard option groups, preserving world-defined group names."""
    if not isinstance(value, str):
        return value
    return GROUP_LABELS.get(_key(value), value)


def fr_value(value: Any) -> Any:
    """Translate common presentation values without changing their form values."""
    if not isinstance(value, str):
        return value
    return VALUE_LABELS.get(_key(value), value)


def fr_help(value: Any) -> Any:
    """Translate shared Options.py help strings when a known French equivalent exists."""
    if not isinstance(value, str):
        return value
    return HELP_TRANSLATIONS.get(_key(dedent(value).strip()), value)


def fr_content_label(value: Any) -> Any:
    """Translate the two generic item/location group labels, not game content names."""
    if not isinstance(value, str):
        return value
    return CONTENT_LABELS.get(_key(value), value)
