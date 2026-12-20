"""Game picker and in-window editor for the Randopolis launcher."""

from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
import webbrowser
from copy import deepcopy
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from textwrap import dedent
from urllib.parse import urlparse

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import ScreenManager
from kivy.utils import get_color_from_hex

import Utils
from LauncherCatalog import card_text, normalize
from LauncherGeneration import player_output_path
from LauncherUI import KioskAction, KioskButton
from Options import Choice, FreeText, NamedRange, OptionCounter, OptionList, OptionSet, Range, TextChoice, Toggle
from OptionsCreatorModel import (
    is_supported,
    make_payload,
    option_can_be_randomized,
    option_default,
    option_groups,
)
from worlds import AutoWorldRegister
from worlds.AutoWorld import World

# Use the actual APWorld icon when supplied. Other games get a pictogram, never a dependency on box art.
_GAME_ICONS = {
    "adventure": "castle", "ahit": "hat-fedora", "alttp": "sword", "apquest": "sword-cross",
    "aquaria": "fish", "blasphemous": "shield-cross-outline", "bomb_rush_cyberfunk": "skateboard",
    "bumpstik": "car-sports", "cccharles": "train", "celeste_open_world": "image-filter-hdr",
    "celeste64": "fruit-cherries", "checksfinder": "check-decagram-outline", "civ_6": "chess-knight",
    "cv64": "castle", "cvcotm": "moon-waning-crescent", "dark_souls_3": "campfire", "dlcquest": "cash",
    "doom_1993": "skull-outline", "doom_ii": "fire", "earthbound": "earth", "factorio": "cogs",
    "faxanadu": "tree-outline", "ff1": "diamond-stone", "ffmq": "crystal-ball", "gl": "axe",
    "heretic": "magic-staff", "hk": "bug-outline", "hylics2": "moon-waxing-crescent",
    "inscryption": "cards-outline", "jakanddaxter": "compass-outline", "kdl3": "star-four-points",
    "kh1": "heart-outline", "kh2": "key-variant", "ladx": "weather-night", "landstalker": "compass-rose",
    "lingo": "alphabetical", "lufia2ac": "treasure-chest", "marioland2": "circle-multiple-outline",
    "meritous": "diamond-outline", "messenger": "ninja", "mlss": "star-shooting-outline",
    "mm2": "robot-outline", "mm3": "robot", "mmbn3": "chip", "musedash": "music",
    "noita": "flask-outline", "oot": "music-clef-treble", "osrs": "pickaxe", "overcooked2": "chef-hat",
    "paint": "palette-outline", "pokemon_emerald": "diamond-stone", "pokemon_rb": "pokeball",
    "raft": "sail-boat", "ror2": "weather-pouring", "sa2b": "lightning-bolt",
    "satisfactory": "factory", "saving_princess": "crown-outline", "sc2": "rocket-launch", "shapez": "shape",
    "shivers": "ghost-outline", "shorthike": "hiking", "sm": "space-invaders", "sm64ex": "star-outline",
    "smw": "mushroom-outline", "smz3": "shield-sword-outline", "soe": "dog-side",
    "stardew_valley": "sprout-outline", "subnautica": "submarine", "terraria": "pine-tree",
    "timespinner": "timer-sand", "tloz": "shield-outline", "tunic": "fox", "tww": "sail-boat",
    "undertale": "heart", "v6": "swap-vertical", "wargroove": "sword-cross", "witness": "puzzle-outline",
    "yachtdice": "dice-multiple", "yoshisisland": "egg-outline", "yugioh06": "cards-playing-outline",
    "zillion": "satellite-variant",
}
_COLORS = ("#ffadcf", "#a58bff", "#83d0ff", "#ffd276", "#87e0c3", "#f7a878")


def _module(world):
    return world.__module__.split(".")[1] if "." in world.__module__ else world.__module__


def _search_key(text):
    return "".join(char for char in normalize(text) if char.isalnum())


def _option_name(name, option):
    return getattr(option, "display_name", None) or name.replace("_", " ").capitalize()


def _group_name(name):
    return {"Game Options": "Options du jeu", "Item & Location Options": "Objets et emplacements",
            "Advanced Options": "Options avancées"}.get(name, name)


def _label(option, value):
    if value == "random" and option_can_be_randomized(option):
        return "Aléatoire"
    if issubclass(option, Toggle):
        return "Oui" if value else "Non"
    if issubclass(option, Choice):
        code = option.options.get(value, value)
        if code in option.name_lookup:
            return str(option.get_option_name(code))
    if issubclass(option, NamedRange) and value in option.special_range_names:
        return value.replace("_", " ").title()
    if issubclass(option, (OptionCounter, OptionList, OptionSet)):
        return f"{len(value)} élément" + ("s" if len(value) > 1 else "")
    return str(value) or "Saisir un texte"


@dataclass
class Draft:
    """Only keep data between visits, not the widget trees for all opened games."""

    world: type[World]
    player: str = ""
    group: str = ""
    query: str = ""
    scroll: float = 1
    previous: dict = field(default_factory=dict)

    def __post_init__(self):
        self.groups = option_groups(self.world)
        self.group = next(iter(self.groups), "")
        self.defaults = {name: option_default(opt) for group in self.groups.values()
                         for name, opt in group if is_supported(opt)}
        self.values = deepcopy(self.defaults)

    @property
    def changed(self):
        return bool(self.player or self.values != self.defaults)


class GameTile(KioskButton):
    game = StringProperty("")
    picture = StringProperty("")
    glyph = StringProperty("")
    accent = ListProperty([1, 1, 1, 1])
    badge = StringProperty("")
    external = BooleanProperty(False)
    custom = BooleanProperty(False)
    draft = BooleanProperty(False)

    def __init__(self, world, picture="", **kwargs):
        from worlds import user_folder

        slug = _module(world)
        self.world = world
        self.key = _search_key(world.game)
        self.aliases = [_search_key(slug), "".join(s[0] for s in re.findall(r"\w+", normalize(world.game)))]
        if slug in {"alttp", "ladx", "oot", "tloz", "tww"}:
            self.aliases.append("zelda" + self.key)
        custom = bool(user_folder and Path(world.__file__).is_relative_to(user_folder))
        external = isinstance(world.web.options_page, str)
        badge = "Site externe" if external else "APWorld ajouté" if custom else ""
        if not world.web.options_page:
            badge = "Sans éditeur"
        color = _COLORS[sum(map(ord, world.game)) % len(_COLORS)]
        super().__init__(game=world.game, picture=picture, external=external, custom=custom,
                         glyph=_GAME_ICONS.get(slug, "gamepad-variant-outline"),
                         accent=get_color_from_hex(color), badge=badge, **kwargs)

    def matches(self, query):
        return not query or query in self.key or any(query == alias or (len(query) >= 3 and query in alias)
                                                     for alias in self.aliases)


class GroupButton(KioskButton):
    caption = StringProperty("")
    count = NumericProperty(0)
    active = BooleanProperty(False)


class OptionRow(KioskButton):
    caption = StringProperty("")
    display = StringProperty("")
    symbol = StringProperty("")
    can_randomize = BooleanProperty(False)
    random = BooleanProperty(False)
    modified = BooleanProperty(False)
    supported = BooleanProperty(True)

    def __init__(self, editor, name, option, **kwargs):
        self.editor = editor
        self.name = name
        self.option = option
        supported = is_supported(option)
        super().__init__(caption=_option_name(name, option), supported=supported,
                         can_randomize=supported and option_can_be_randomized(option), **kwargs)
        self.update_value()

    def update_value(self):
        if not self.supported:
            self.display = "YAML manuel"
            self.symbol = "file-document-edit-outline"
            return
        data = self.editor.draft
        value = data.values[self.name]
        self.random = self.can_randomize and value == "random"
        self.modified = value != data.defaults[self.name]
        self.display = _label(self.option, value)
        if self.random:
            self.symbol = "dice-multiple"
        elif issubclass(self.option, Toggle):
            self.symbol = "toggle-switch" if value else "toggle-switch-off-outline"
        else:
            self.symbol = "chevron-down" if issubclass(self.option, Choice) else "pencil-outline"

    def set_value(self, value):
        self.editor.draft.values[self.name] = value
        self.update_value()

    def randomize(self):
        data = self.editor.draft
        if not self.random:
            data.previous[self.name] = data.values[self.name]
            self.set_value("random")
            return
        value = data.previous.pop(self.name, data.defaults[self.name])
        if value == "random":
            if issubclass(self.option, Choice):
                value = next(iter(self.option.name_lookup.values()))
            elif issubclass(self.option, Range):
                value = self.option.range_start
        self.set_value(value)

    def help(self):
        description = dedent(self.option.__doc__ or "").strip()
        app = App.get_running_app()
        if not self.supported:
            description = "Cette option doit être réglée manuellement dans le YAML.\n\n" + description
        dialog = app.dialog(self.caption, description or self.name)
        if self.supported and self.modified:
            dialog.add_action("Rétablir la valeur par défaut", "restore",
                              partial(self.set_value, deepcopy(self.editor.draft.defaults[self.name])))

    def edit(self):
        if not self.supported:
            self.help()
            return
        option = self.option
        draft = self.editor.draft
        value = draft.values[self.name]
        if issubclass(option, Toggle):
            self.set_value(not value if not self.random else True)
            return
        app = App.get_running_app()
        if issubclass(option, (OptionList, OptionSet, OptionCounter)):
            from LauncherOptions import CollectionDialog
            modal = CollectionDialog(option=option, name=self.name, world=draft.world,
                                     value=value, on_apply=self.set_value)
        else:
            modal = ValueDialog(self)
        app.present(modal)


class ValueDialog(ModalView):
    """Edit a scalar without changing the draft until a value is chosen."""

    heading = StringProperty("")
    bounds = StringProperty("")
    numeric = BooleanProperty(False)
    editable = BooleanProperty(False)
    searchable = BooleanProperty(False)
    results = NumericProperty(0)
    error = StringProperty("")

    def __init__(self, row: OptionRow, **kwargs):
        self.row = row
        option = row.option
        value = row.editor.draft.values[row.name]
        self.choices = []
        if issubclass(option, Choice):
            self.choices = [(str(option.get_option_name(key)), name) for key, name in option.name_lookup.items()]
        elif issubclass(option, NamedRange):
            self.choices = [(key.replace("_", " ").title(), key) for key in option.special_range_names]
        numeric = issubclass(option, Range)
        super().__init__(heading=row.caption, numeric=numeric,
                         editable=numeric or issubclass(option, (FreeText, TextChoice)),
                         searchable=len(self.choices) > 10, **kwargs)
        if numeric:
            self.bounds = f"Entre {option.range_start} et {option.range_end}"
            slider = self.ids.range_slider
            slider.min, slider.max = option.range_start, option.range_end
            if issubclass(option, NamedRange):
                value = option.special_range_names.get(value, value)
            if not isinstance(value, int):
                value = option.range_start
            slider.value = max(slider.min, min(slider.max, value))
            self.ids.entry.text = str(int(slider.value))
            slider.bind(value=self._slide)
        elif self.editable:
            self.ids.entry.text = str(value)
        self.filter_choices("")

    def _slide(self, slider, value):
        self.ids.entry.text = str(int(value))
        self.error = ""

    def filter_choices(self, text):
        query = normalize(text.strip())
        box = self.ids.choices
        box.clear_widgets()
        current = self.row.editor.draft.values[self.row.name]
        for label, value in self.choices:
            if query not in normalize(label) and query not in str(value).casefold():
                continue
            active = current == value
            box.add_widget(KioskAction(caption=label, glyph="check" if active else "chevron-right",
                                       active=active, variant="row", on_release=partial(self.choose, value)))
        self.results = len(box.children)
        self.ids.list_scroll.scroll_y = 1

    def choose(self, value, *_):
        self.row.set_value(value)
        self.dismiss(animation=False)

    def apply_text(self):
        value = self.ids.entry.text
        if self.numeric:
            option = self.row.option
            try:
                value = int(value)
            except ValueError:
                self.error = "Saisissez un nombre entier."
                return
            if not option.range_start <= value <= option.range_end:
                self.error = "Valeur hors limites."
                return
        self.choose(value)


class CreatorView(ScreenManager):
    mode = StringProperty("all")
    game_count = NumericProperty(0)
    added_count = NumericProperty(0)
    draft_count = NumericProperty(0)
    game = StringProperty("")
    group_label = StringProperty("")
    option_count = NumericProperty(0)
    saving = BooleanProperty(False)

    def __init__(self, **kwargs):
        self.drafts: dict[str, Draft] = {}
        self.draft: Draft | None = None
        self.tiles: dict[str, GameTile] = {}
        self._rows: dict[str, OptionRow] = {}
        self._render_games = Clock.create_trigger(self.render_games)
        self._render_options = Clock.create_trigger(self.render_options)
        self._game_scroll = 1
        self._last_player = ""
        super().__init__(**kwargs)

    @property
    def search(self):
        return self.ids.game_search if self.current == "picker" else self.ids.option_search

    def blur(self):
        self.search.focus = False
        self.ids.player.focus = False
        app = App.get_running_app()
        app.clear_focus()

    def refresh_games(self):
        from worlds.LauncherComponents import components, icon_paths

        if self.current == "picker" and not self._render_games.is_triggered:
            self._game_scroll = self.ids.game_scroll.scroll_y
        pictures = {}
        for component in components:
            if component.type != "CLIENT" or component.icon == "icon":
                continue
            picture = icon_paths.get(component.icon)
            if picture:
                pictures[component.game_name or card_text(component)[0]] = picture

        current = {name: w for name, w in AutoWorldRegister.world_types.items() if not w.hidden}
        for name in set(self.tiles).difference(current):
            del self.tiles[name]
        for name in sorted(current, key=normalize):
            world = current[name]
            if name in self.tiles and self.tiles[name].world is world:
                continue
            self.tiles[name] = GameTile(world, pictures.get(name, ""), on_release=self._game_pressed)
        self.added_count = sum(t.custom for t in self.tiles.values())
        self.refresh_badges()
        self._render_games()

    def refresh_badges(self):
        for name, tile in self.tiles.items():
            tile.draft = name in self.drafts and self.drafts[name].changed
        self.draft_count = sum(t.draft for t in self.tiles.values())
        if (self.mode == "drafts" and not self.draft_count) or (self.mode == "added" and not self.added_count):
            self.mode = "all"

    def filter_games(self, mode=None):
        if mode:
            self.mode = mode
        self._game_scroll = 1
        self._render_games()

    def render_games(self, dt):
        query = _search_key(self.ids.game_search.text)
        grid = self.ids.games
        grid.clear_widgets()
        for name in sorted(self.tiles, key=normalize):
            tile = self.tiles[name]
            if (self.mode == "added" and not tile.custom) or (self.mode == "drafts" and not tile.draft):
                continue
            if tile.matches(query):
                grid.add_widget(tile)
        self.game_count = len(grid.children)
        self.ids.game_scroll.scroll_y = self._game_scroll

    def submit(self):
        if self.current == "picker":
            self._render_games.cancel()
            self.render_games(0)
            if self.game_count:
                self._game_pressed(self.ids.games.children[-1])
        else:
            self._render_options.cancel()
            self.render_options(0)
            if self.option_count == 1:
                self.ids.options.children[0].edit()

    def _game_pressed(self, tile):
        self.open_world(tile.world)

    def open_world(self, world):
        self.blur()
        app = App.get_running_app()
        page = world.web.options_page
        if not page:
            app.dialog(world.game, "Ce monde ne propose pas de page de réglages.")
            return
        if isinstance(page, str):
            url = page if urlparse(page).scheme else "https://archipelago.gg/" + page.lstrip("/")
            target = urlparse(url)
            if target.scheme not in ("http", "https") or not target.netloc:
                app.dialog(world.game, "Le lien fourni par ce monde est invalide.")
                return
            popup = app.dialog(world.game, f"Ce monde utilise un éditeur externe sur {target.hostname}.")
            popup.add_action("Ouvrir dans le navigateur", "open-in-new", partial(webbrowser.open, url))
            return
        try:
            if world.game not in self.drafts or self.drafts[world.game].world is not world:
                self.drafts[world.game] = Draft(world, player=self._last_player)
            self.draft = draft = self.drafts[world.game]
        except Exception as exc:
            logging.exception("Cannot read options for %s", world.game)
            app.dialog("Options indisponibles", str(exc))
            return

        self._game_scroll = self.ids.game_scroll.scroll_y
        self._rows.clear()
        self.game = world.game
        self.current = "form"
        self.transition.stop()
        self.ids.player.text = draft.player
        self.ids.option_search.text = draft.query
        self.ids.groups.clear_widgets()
        for name, options in draft.groups.items():
            button = GroupButton(caption=_group_name(name), count=len(options), hint=_group_name(name))
            button.bind(on_release=partial(self.select_group, name))
            self.ids.groups.add_widget(button)
        self.ids.group_scroll.scroll_y = 1
        self._render_options()

    def select_group(self, name, *_):
        self.blur()
        self.draft.group = name
        self.draft.scroll = 1
        self.ids.option_search.text = ""
        self._render_options()

    def choose_group(self):
        popup = App.get_running_app().dialog("Catégories")
        for group in self.draft.groups:
            popup.add_action(_group_name(group), "chevron-right", partial(self.select_group, group))

    def search_options(self, text):
        if self.current == "form" and self.draft and text != self.draft.query:
            self.draft.query = text
            self.draft.scroll = 1
            self._render_options()

    def render_options(self, dt):
        if self.current != "form":
            return
        draft = self.draft
        query = _search_key(draft.query)
        self.group_label = "Résultats" if query else _group_name(draft.group)
        for group, button in zip(draft.groups, reversed(self.ids.groups.children), strict=True):
            button.active = not query and group == draft.group
        grid = self.ids.options
        grid.clear_widgets()
        try:
            for group, options in draft.groups.items():
                if not query and group != draft.group:
                    continue
                for name, opt in options:
                    if query and query not in _search_key(name) and query not in _search_key(_option_name(name, opt)):
                        continue
                    if name not in self._rows:
                        self._rows[name] = OptionRow(self, name, opt)
                    grid.add_widget(self._rows[name])
        except Exception as exc:
            logging.exception("Could not display options for %s", self.game)
            App.get_running_app().dialog("Affichage des options impossible", str(exc))
        self.option_count = len(grid.children)
        self.ids.option_scroll.scroll_y = draft.scroll

    def player_changed(self, text):
        if self.draft and self.current == "form":
            self.draft.player = text
            self._last_player = text

    def leave(self):
        if self.current == "form":
            self.back()
        else:
            self.blur()
            self._game_scroll = self.ids.game_scroll.scroll_y

    def back(self):
        self.blur()
        if self.current == "form":
            self.draft.scroll = self.ids.option_scroll.scroll_y
            self._render_options.cancel()
            self.ids.options.clear_widgets()
            self._rows.clear()
            self.refresh_badges()
            self.current = "picker"
            self.transition.stop()
            self._render_games()
        else:
            self._game_scroll = self.ids.game_scroll.scroll_y
            App.get_running_app().close_tool()

    def reset(self):
        popup = App.get_running_app().dialog("Réinitialiser les options",
                                            f"Rétablir les réglages par défaut pour {self.game} ?")
        popup.add_action("Réinitialiser", "restore", self._reset)
        popup.add_action("Annuler", "close", lambda: None)

    def _reset(self):
        self.draft.values = deepcopy(self.draft.defaults)
        self.draft.previous.clear()
        for row in self._rows.values():
            row.update_value()

    def export(self):
        from settings import get_settings

        self.blur()
        app = App.get_running_app()
        player = self.ids.player.text.strip()
        if not 1 <= len(player) <= 16:
            app.notify("Le nom du joueur doit contenir entre 1 et 16 caractères.")
            self.ids.player.focus = True
            return
        try:
            target = player_output_path(get_settings().generator, player)
            payload = make_payload(player, self.game, self.draft.values)
            contents = Utils.dump(payload, sort_keys=False, allow_unicode=True)
        except Exception as exc:
            app.dialog("Export impossible", str(exc))
            return
        destination = f"{self.game}  ·  {target.name}\n\nDossier utilisé par Générer\n{target.parent}"
        popup = app.dialog("Exporter le YAML", destination)
        popup.add_action("Enregistrer dans le dossier joueurs", "folder-download-outline",
                         partial(self.save_yaml, target, contents))
        popup.add_action("Enregistrer sous…", "file-export-outline", partial(self.save_as, target.name, contents))

    def save_as(self, filename, contents):
        if self.saving:
            return

        def pick_file():
            try:
                result = Utils.save_filename("Exporter le YAML", [("YAML", [".yaml", ".yml"])], filename)
            except Exception as exc:
                Clock.schedule_once(partial(self._save_chosen, None, contents, str(exc)))
            else:
                Clock.schedule_once(partial(self._save_chosen, result, contents, ""))

        self.saving = True
        threading.Thread(target=pick_file, name="SaveOptions", daemon=True).start()

    def _save_chosen(self, result, contents, error, dt):
        self.saving = False
        if error:
            App.get_running_app().dialog("Export impossible", error)
        elif result:
            path = Path(result)
            if path.suffix.casefold() not in {".yaml", ".yml"}:
                path = Path(result + ".yaml")
            self.save_yaml(path, contents)

    def save_yaml(self, target: Path, contents: str, replace=False):
        app = App.get_running_app()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if replace:
                # A failed write must leave the player's old YAML intact.
                handle = tempfile.NamedTemporaryFile("w", dir=target.parent, encoding="utf-8", delete=False)
                try:
                    with handle:
                        handle.write(contents)
                    os.replace(handle.name, target)
                finally:
                    Path(handle.name).unlink(missing_ok=True)
            else:
                with target.open("x", encoding="utf-8") as handle:
                    handle.write(contents)
        except FileExistsError:
            popup = app.dialog("Remplacer le fichier ?", f"Un fichier existe déjà à cet emplacement.\n\n{target}")
            popup.add_action("Remplacer le YAML", "file-replace-outline",
                             partial(self.save_yaml, target, contents, True))
            popup.add_action("Annuler", "close", lambda: None)
        except OSError as exc:
            app.dialog("Export impossible", str(exc))
        else:
            app.notify(f"Fichier enregistré  ·  {target.name}")


def create_view() -> CreatorView:
    return Builder.load_file(Utils.local_path("data", "launcher_creator.kv"), encoding="utf-8")
