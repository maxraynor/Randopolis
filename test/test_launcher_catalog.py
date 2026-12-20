from __future__ import annotations

import os
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from types import SimpleNamespace

import pytest

from LauncherCatalog import (
    card_text,
    description,
    filter_components,
    read_preferences,
    serialize_filter,
    title,
)


class ComponentType(StrEnum):
    CLIENT = "CLIENT"
    TOOL = "TOOL"
    MISC = "MISC"
    HIDDEN = "HIDDEN"


def make_component(name: str, component_type: ComponentType = ComponentType.CLIENT, **kwargs):
    component_description = kwargs.pop("description", "Original description")
    return SimpleNamespace(display_name=name, type=component_type, description=component_description,
                           game_name=kwargs.pop("game_name", None), **kwargs)


def test_builtin_labels_and_unknown_custom_components():
    host = make_component(
        "Host",
        ComponentType.MISC,
        description="Host a generated multiworld on your computer.",
    )
    oot = make_component("OoT Client")
    custom = make_component("Custom Client 7", description="Description fournie par le monde.")

    assert title(host) == "Héberger une partie"
    assert description(host) == "Héberger une seed en local ou en ligne."
    assert title(oot) == "Client Ocarina of Time"
    assert card_text(oot) == ("Ocarina of Time", "Client de jeu")
    assert card_text(make_component("OoT Adjuster")) == ("Ocarina of Time", "Ajusteur")
    assert title(custom) == "Custom Client 7"
    assert card_text(custom) == ("Custom Client 7", "Description fournie par le monde.")
    assert description(custom) == "Description fournie par le monde."
    options = make_component("Options Creator", ComponentType.TOOL)
    assert filter_components([host, options], "all", "yaml", []) == [options]
    assert filter_components([host, options], "all", "heberger", []) == [host]
    assert filter_components([host, options], "all", "en ligne", []) == [host]


def test_filter_combines_category_search_favorites_and_hidden_exclusion():
    french_title_match = make_component("OoT Client", game_name="The Legend of Zelda")
    original_name_match = make_component("OoT Client", game_name="Ocarina of Time")
    game_name_match = make_component("Custom Client", game_name="La Légende du Café")
    favorite_tool = make_component("Favorite Tool", ComponentType.TOOL)
    hidden_favorite = make_component("Secret Client", ComponentType.HIDDEN, game_name="Ocarina of Time")
    components = [french_title_match, original_name_match, game_name_match, favorite_tool, hidden_favorite]

    assert filter_components(components, "CLIENT", "ocarína", []) == [
        french_title_match,
        original_name_match,
    ]
    assert filter_components(components, "favorites", "café", ["Custom Client", "Secret Client"]) == [
        game_name_match,
    ]
    assert favorite_tool in filter_components(components, "all", "", [])
    assert hidden_favorite not in filter_components(components, "all", "", [])


def test_filter_keeps_distinct_equal_names_and_sorts_titles_naturally():
    duplicate_one = make_component("Twin Client")
    duplicate_two = make_component("Twin Client")
    game_10 = make_component("Game 10 Client")
    game_2 = make_component("Game 2 Client")

    results = filter_components(
        [game_10, duplicate_one, game_2, duplicate_two],
        "all",
        "",
        ["Twin Client"],
    )

    assert results == [game_2, game_10, duplicate_one, duplicate_two]
    assert len({id(component) for component in results}) == 4


def test_preferences_read_legacy_all_favorites_and_obsolete_values():
    assert read_preferences({}) == ("all", [])
    assert read_preferences(
        {
            "filter": "MISC, CLIENT, TOOL, ADJUSTER",
            "favorites": ["Installed World", "Removed World", "Installed World"],
        }
    ) == ("all", ["Installed World", "Removed World"])
    assert read_preferences({"filter": "favorites", "favorites": ["Missing World"]}) == (
        "favorites",
        ["Missing World"],
    )
    assert read_preferences({"filter": "client"}) == ("CLIENT", [])
    assert read_preferences({"filter": "old-category", "favorites": None}) == ("all", [])
    assert read_preferences({"filter": ["bad"], "favorites": "Legacy Favorite"}) == (
        "all",
        ["Legacy Favorite"],
    )


def test_filter_serialization_uses_legacy_combined_all_value():
    assert serialize_filter("all") == "CLIENT, TOOL, ADJUSTER, MISC"
    assert serialize_filter("favorites") == "favorites"
    assert serialize_filter("ADJUSTER") == "ADJUSTER"
    with pytest.raises(ValueError):
        serialize_filter("unknown")


def test_community_favorites_are_migrated_without_duplicate_or_retired_cards():
    _, favorites = read_preferences({"favorites": [
        "Discord Server", "Unrated/18+ Discord Server", "Third Party Client", "Archipelago Website",
        "Randopolis Discord",
    ]})
    assert favorites == ["Randopolis Discord", "Third Party Client", "Randopolis Website"]


def test_community_cards_open_randopolis(monkeypatch):
    from worlds import LauncherComponents

    opened = []
    monkeypatch.setattr(LauncherComponents.webbrowser, "open", opened.append)
    cards = filter_components(LauncherComponents.components, "MISC", "randopolis", [])
    assert [title(card) for card in cards] == ["Discord Randopolis", "Site web Randopolis"]
    for card in cards:
        card.run()
    assert opened == ["https://discord.com/invite/SM95hX9v5z", "https://randopolis.fr/"]
    assert not filter_components(LauncherComponents.components, "MISC", "After Dark", [])


def test_import_does_not_load_kivy_or_worlds():
    module_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(module_dir)
    code = (
        "import sys, LauncherCatalog; "
        "assert not any(name == 'worlds' or name.startswith('worlds.') for name in sys.modules); "
        "assert not any(name == 'kivy' or name.startswith('kivy.') for name in sys.modules)"
    )

    subprocess.run([sys.executable, "-c", code], cwd=module_dir, env=env, check=True)
