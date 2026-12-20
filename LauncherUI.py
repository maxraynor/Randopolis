"""Randopolis kiosk. Only the interactive launcher imports this module."""

from __future__ import annotations

import logging
import os
import threading
import traceback
from collections.abc import Callable, Sequence
from functools import partial
from typing import TYPE_CHECKING, ClassVar

# kvui configures Kivy's input, frozen data paths and the ap: image loader before
# the first Kivy import. Worlds are loaded separately, after the splash is visible.
from kvui import ThemedApp

# isort: split
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Keyboard, Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex

import Utils
from Launcher import create_shortcut, launch
from LauncherCatalog import (
    LAUNCHER_TITLE,
    card_text,
    description,
    filter_components,
    read_preferences,
    serialize_filter,
    title,
)
from RandopolisUI import KioskButton, RandopolisWindow, artwork, gradient

if TYPE_CHECKING:
    from worlds.LauncherComponents import Component


_QUICK_CLIENTS = {
    "Text Client": "Discussion",
    "BizHawk Client": "Émulation",
    "SNI Client": "SNES",
    "APQuest Client": "Découverte",
}


class KioskAction(KioskButton):
    caption = StringProperty("")
    glyph = StringProperty("")
    variant = StringProperty("plain")
    active = BooleanProperty(False)
    visible = BooleanProperty(True)


class ToolCover(FloatLayout):
    picture = StringProperty("")
    art_right = NumericProperty(0)
    fade_width = NumericProperty(0)


class KioskEmptyState(BoxLayout):
    """Let touches reach the list when its empty state is hidden."""

    def on_touch_down(self, touch):
        # Kivy consumes touches inside disabled widgets even at zero opacity.
        if self.disabled or not self.opacity:
            return False
        return super().on_touch_down(touch)


class TitleBar(BoxLayout):
    """SDL2 uses this hit test for native window dragging and double-clicks."""

    def in_drag_area(self, x, y):
        app = App.get_running_app()
        if not app or not app.root or app._dialogs or Window.fullscreen or not app.window_controls:
            return False
        ids = app.root.ids
        if ids.window_buttons.collide_point(x, y):
            return False
        if not app.ready:
            return True
        if not ids.quick_search.disabled and ids.quick_search.collide_point(x, y):
            return False
        return app._button_at(self, x, y) is None


class ArtTile(KioskButton):
    caption = StringProperty("")
    subtitle = StringProperty("")
    accent = ListProperty([1, 1, 1, 1])
    picture = StringProperty("")
    action = StringProperty("")


class ComponentTile(KioskButton):
    component = ObjectProperty()
    caption = StringProperty("")
    subtitle = StringProperty("")
    picture = StringProperty("")
    glyph = StringProperty("")
    accent = ListProperty([1, 1, 1, 1])
    compact = BooleanProperty(False)

    # A registered custom icon always takes precedence over these fallbacks.
    _kinds: ClassVar = {
        "CLIENT": ("gamepad-variant-outline", "#c5a4ff"),
        "TOOL": ("tools", "#85caff"),
        "ADJUSTER": ("tune-variant", "#ffa5d8"),
        "MISC": ("apps", "#f7c857"),
    }
    _icons: ClassVar = {
        "Text Client": ("console", "#f7c857"),
        "BizHawk Client": ("controller", "#b799ff"),
        "SNI Client": ("chip", "#89caff"),
        "APQuest Client": ("sword", "#ff9bcf"),
        "Host": ("broadcast", "#ffa5d8"),
        "Generate": ("dice-multiple", "#f7c857"),
        "Install APWorld": ("earth", "#ffa5d8"),
        "Open host.yaml": ("cog-outline", "#b799ff"),
        "Options Creator": ("file-document-edit-outline", "#89caff"),
        "Open Patch": ("puzzle-outline", "#c5a4ff"),
        "Browse Files": ("folder-open-outline", "#f7c857"),
        "Randopolis Website": ("web", "#89caff"),
        "Generate Template Options": ("file-multiple-outline", "#f7c857"),
        "Export Datapackage": ("file-export-outline", "#89caff"),
        "Build APWorlds": ("puzzle-plus-outline", "#c5a4ff"),
        "Adventure Client": ("castle", "#ffb772"),
        "ChecksFinder Client": ("check-decagram-outline", "#80e0bd"),
        "Civ6 Client": ("chess-knight", "#8bcaff"),
        "Factorio Client": ("cogs", "#ffb772"),
        "Gauntlet Legends Client": ("axe", "#ff9bcf"),
        "MMBN3 Client": ("robot-outline", "#8bcaff"),
        "OoT Client": ("shield-sword-outline", "#80e0bd"),
        "Starcraft 2 Client": ("rocket-launch", "#89caff"),
        "Undertale Client": ("heart-outline", "#ff9bcf"),
        "Wargroove Client": ("sword-cross", "#c5a4ff"),
        "Zelda 1 Client": ("shield-outline", "#80e0bd"),
    }

    def __init__(self, component: Component, compact: bool = False, **kwargs):
        from worlds.LauncherComponents import icon_paths

        name = component.display_name
        glyph, accent = self._icons.get(name, self._kinds.get(component.type, self._kinds["MISC"]))
        picture = icon_paths.get(component.icon, "") if component.icon != "icon" else ""
        caption, subtitle = card_text(component)
        if compact:
            subtitle = _QUICK_CLIENTS[name]
        super().__init__(component=component, caption=caption, subtitle=subtitle,
                         picture=picture or "", glyph=glyph, accent=get_color_from_hex(accent),
                         compact=compact, **kwargs)

    @staticmethod
    def is_double_click(previous, touch):
        if not Utils.is_windows or "button" not in touch.profile:
            return touch.is_double_tap

        # Respect Windows accessibility settings without changing Kivy's
        # double-tap threshold for the rest of the launcher or any APWorld.
        from ctypes import windll

        user32 = windll.user32
        start, x, y = previous
        return (0 <= (touch.time_start - start) * 1000 <= user32.GetDoubleClickTime()
                and abs(touch.x - x) * 2 <= user32.GetSystemMetrics(36)  # SM_CXDOUBLECLK
                and abs(touch.y - y) * 2 <= user32.GetSystemMetrics(37))  # SM_CYDOUBLECLK


class KioskDialog(ModalView):
    heading = StringProperty("")
    body = StringProperty("")

    def add_action(self, label: str, icon: str, callback: Callable[[], None]) -> None:
        def choose(button):
            self.dismiss(animation=False)
            callback()

        self.ids.actions.add_widget(KioskAction(caption=label, glyph=icon, variant="row", on_release=choose))


class KioskInput(TextInput):
    """Single-line field shared by the embedded tools."""


class SearchBox(TextInput):
    def keyboard_on_key_down(self, window, keycode, text, modifiers):
        if keycode[1] == "escape":
            self.text = ""
            self.focus = False
            return True
        if keycode[1] == "tab":
            self.focus = False
            return False
        return super().keyboard_on_key_down(window, keycode, text, modifiers)


class RandopolisLauncher(RandopolisWindow, ThemedApp):
    title = LAUNCHER_TITLE
    icon = artwork("mark.png")
    version = Utils.__version__

    ready = BooleanProperty(False)
    loading_error = StringProperty("")
    page = StringProperty("home")
    category = StringProperty("all")
    favorites = ListProperty([])
    world_count = NumericProperty(0)
    failure_count = NumericProperty(0)
    match_count = NumericProperty(0)
    margin = NumericProperty(36)
    compact = BooleanProperty(False)
    small = BooleanProperty(False)
    dense = BooleanProperty(False)
    notice = StringProperty("")

    def __init__(self, launch_components: list[Component] | None = None, args: Sequence[str] = ()):
        super().__init__()
        self.launch_components = launch_components
        self.launch_args = args
        self._cards: dict[Component, ComponentTile] = {}
        self._dialogs: ModalView | None = None
        self.tools = {}
        self._history = []
        self._focused: KioskButton | None = None
        self._client_click: tuple[float, float, float] | None = None
        self._hovered: KioskButton | None = None
        self._show_hint = Clock.create_trigger(self._show_tooltip, .5)
        self._reset_notice = Clock.create_trigger(self._hide_notice, 3)
        self._rebuild_catalog = Clock.create_trigger(self._show_results)
        self._stopped = False

    def build(self):
        self.prepare_window()
        self.set_colors()
        self.hero_fade = gradient("#211040", "#211040ff", "#211040de", "#21104066", "#21104000",
                                  "#21104000", "#21104000", "#21104000", horizontal=True)
        self.hero_edge = gradient("#21104000", "#21104027", "#211040ab", "#211040ff", horizontal=True)
        self.tile_fade = gradient("#17083600", "#17083600", "#13062c16", "#120725aa", "#100823f1", "#0d061cff")
        self.backdrop = gradient("#100b1f", "#1a1031")
        return Builder.load_file(Utils.local_path("data", "launcher.kv"), encoding="utf-8")

    def on_start(self):
        super().on_start()
        Window.bind(on_drop_file=self._drop_file, on_key_down=self._key_down,
                    on_textinput=self._type_to_search, mouse_pos=self._mouse_move, on_cursor_leave=self._leave)
        self._integrate_titlebar(self.root.ids.navigation)
        if not Window.fullscreen:
            Window.maximize()
        threading.Thread(target=self._load_worlds, name="WorldLoading").start()

    def resize(self, width, height):
        # On ultrawide displays keep artwork, search and actions grouped in the
        # middle. Only the native window controls stay at the screen edge.
        content_width = max(dp(1660), min(dp(2160), height * 1.5))
        self.margin = round(max(dp(20), width * .042, (width - content_width) / 2))
        self.small = width < dp(930)
        self.compact = width < dp(1160)
        self.dense = self.compact or height < dp(875)

    def _load_worlds(self):
        try:
            import worlds  # noqa: F401
            prefs = Utils.persistent_load().get("launcher", {})
            category, favorites = read_preferences(prefs)
        except (Exception, SystemExit):
            logging.exception("Failed to load launcher components")
            Clock.schedule_once(partial(self._loading_failed, traceback.format_exc()))
        else:
            Clock.schedule_once(partial(self._finish_loading, category, favorites))

    def _loading_failed(self, error, dt):
        if not self._stopped:
            self.loading_error = error

    def _finish_loading(self, category, favorites, dt):
        if self._stopped:
            return
        self.category = category if category != "favorites" else "all"
        self.favorites = favorites
        self.ready = True
        self.refresh_components()
        self.root.remove_widget(self.root.ids.splash)
        if category == "favorites":
            self.navigate("favorites")
        if self.launch_components:
            dialog = self.dialog("Rejoindre une partie", "Choisissez le client à utiliser pour cette connexion.")
            for component in self.launch_components:
                dialog.add_action(title(component), "gamepad-variant-outline",
                                  partial(self.open_component, component, *self.launch_args))
            self.launch_args = ()
            self.launch_components = None

    def refresh_components(self):
        """Re-read the live registry; APWorlds can register components after startup."""
        if not self.ready or self._stopped:
            return
        from worlds import AutoWorldRegister, failed_world_loads
        from worlds.LauncherComponents import components

        self.world_count = len(AutoWorldRegister.world_types)
        self.failure_count = len(failed_world_loads)
        self._leave()
        self._set_focus(None)
        self._cards.clear()
        clients = self.root.ids.clients
        clients.clear_widgets()
        for name in _QUICK_CLIENTS:
            component = next((c for c in components if c.display_name == name and c.type == "CLIENT"), None)
            if component:
                clients.add_widget(ComponentTile(component, compact=True))
        if "creator" in self.tools:
            self.tools["creator"].refresh_games()
        if self.page in ("library", "favorites"):
            self._rebuild_catalog()

    @property
    def search_box(self):
        tool = self.tools.get(self.page)
        return tool.search if tool else self.root.ids.search

    def clear_focus(self):
        self._set_focus(None)
        self._leave()

    def open_tool(self, name):
        if self.page == name:
            return
        self.clear_focus()
        self.search_box.focus = False
        if name not in self.tools:
            if name == "creator":
                from LauncherCreator import create_view
            else:
                from LauncherPlayers import create_view
            view = create_view()
            screen = Screen(name=name)
            screen.add_widget(view)
            self.root.ids.pages.add_widget(screen)
            self.tools[name] = view
        self._history.append(self.page)
        self.page = name
        if name == "creator":
            self.tools[name].refresh_games()
        else:
            self.tools[name].refresh()

    def close_tool(self):
        self.clear_focus()
        self.search_box.focus = False
        self.page = self._history.pop() if self._history else "home"
        if self.page == "players":
            self.tools["players"].refresh()
        elif self.page in ("library", "favorites"):
            self._rebuild_catalog()

    def on_page(self, instance, page):
        pages = self.root.ids.pages
        pages.current = "library" if page == "favorites" else page
        pages.transition.stop()

    def navigate(self, page: str, category: str | None = None):
        self.clear_focus()
        self._history.clear()
        self.search_box.focus = False
        if self.page == "creator":
            self.tools["creator"].leave()
        self.root.ids.search.text = ""
        if category:
            self.category = category
        self.page = page
        if page == "home":
            self.root.ids.home_scroll.scroll_y = 1
        else:
            self._rebuild_catalog()

    def select_category(self, category):
        self.category = category
        self._set_focus(None)
        self._rebuild_catalog()

    def search(self, query):
        if self.ready and self.page not in self.tools:
            if query and self.page == "home":
                self.page = "library"
                self.category = "all"
            if self.page != "home":
                self._rebuild_catalog()

    def _show_results(self, dt):
        if self.page not in ("library", "favorites") or self._stopped:
            return
        from worlds.LauncherComponents import components

        ids = self.root.ids
        category = "favorites" if self.page == "favorites" else self.category
        results = filter_components(components, category, ids.search.text, self.favorites)
        self._leave()
        self.match_count = len(results)
        ids.results.clear_widgets()
        for component in results:
            if component not in self._cards:
                self._cards[component] = ComponentTile(component)
            ids.results.add_widget(self._cards[component])
        ids.library_scroll.scroll_y = 1
        self._set_focus(None)

    def submit_search(self):
        if self.page == "home" or not self.root.ids.search.text.strip():
            return
        self._rebuild_catalog.cancel()
        self._show_results(0)
        if self.match_count:
            self.open_component(self.root.ids.results.children[-1].component)

    def toggle_favorite(self, component):
        self._client_click = None
        name = component.display_name
        if name in self.favorites:
            self.favorites.remove(name)
        else:
            self.favorites.append(name)
        if self.page == "favorites":
            self._rebuild_catalog()

    def activate_tile(self, tile: ComponentTile):
        """Select a client on the first click and launch it on the second."""
        touch = tile.last_touch
        previous = self._client_click
        self._client_click = None
        # ButtonBehavior keeps last_touch even when activated by the keyboard.
        if tile.component.type == "CLIENT" and touch is not None and touch.grab_current == tile:
            if "button" in touch.profile and touch.button != "left":
                return
            if self._focused != tile or previous is None or not tile.is_double_click(previous, touch):
                self._set_focus(tile, scroll=False)
                self._client_click = (touch.time_start, touch.x, touch.y)
                return
        self.open_component(tile.component)

    def open_builtin(self, name, *, standalone=False):
        from worlds.LauncherComponents import components
        component = next((c for c in components if c.display_name == name and c.type != "HIDDEN"), None)
        if component:
            self.open_component(component, standalone=standalone)
        else:
            self.notify("Ce composant est indisponible.")

    def open_component(self, component: Component, *args: str, standalone=False):
        from worlds.LauncherComponents import components, get_exe

        try:
            if not args and not standalone and not component.func:
                if component.script_name == "OptionsCreator":
                    self.open_tool("creator")
                    return
                if component.script_name == "Generate":
                    self.open_tool("players")
                    return
            if component.func:
                before = tuple(components)
                component.func(*args)
                if component.display_name == "Install APWorld" or tuple(components) != before:
                    self.refresh_components()
            else:
                exe = get_exe(component)
                if not exe:
                    raise RuntimeError("Ce composant ne fournit aucune commande de lancement.")
                terminal = launch([*exe, *args], component.cli)
                if component.cli and not terminal:
                    self.notify("Lancement en arrière-plan")
                else:
                    self.notify("Ouverture de « " + title(component) + " »")
        except Exception as exc:
            logging.exception("Could not start %s", component.display_name)
            self.dialog("Ouverture impossible", str(exc))

    def _drop_file(self, window, filename, *position):
        if not self.ready or self._dialogs:
            return
        from worlds.LauncherComponents import identify

        path, component = identify(os.fsdecode(filename))
        if path and component:
            self.open_component(component, path)
        else:
            self.notify("Aucun composant ne reconnaît ce fichier.")

    def open_folder(self, kind):
        from settings import get_settings
        from worlds import user_folder
        from worlds.LauncherComponents import open_folder
        try:
            if kind == "players":
                path = get_settings().generator.player_files_path
            elif kind == "worlds":
                path = user_folder
            elif kind == "output":
                path = get_settings().general_options.output_path
            else:
                path = Utils.user_path()
            if not path:
                raise OSError("Ce dossier est inaccessible.")
            os.makedirs(path, exist_ok=True)
            open_folder(str(path))
        except Exception as exc:
            self.dialog("Dossier inaccessible", str(exc))

    def show_files(self):
        dialog = self.dialog("Mes fichiers")
        for label, icon, key in (("Fichiers des joueurs", "account-group-outline", "players"),
                                 ("Seeds générées", "folder-zip-outline", "output"),
                                 ("Mondes personnalisés", "earth", "worlds"),
                                 ("Dossier Archipelago", "folder-outline", "base")):
            dialog.add_action(label, icon, partial(self.open_folder, key))

    def show_details(self, component):
        dialog = self.dialog(title(component), description(component))
        dialog.add_action("Lancer", "play", partial(self.open_component, component))
        dialog.add_action("Créer un raccourci sur le bureau", "laptop", partial(self._shortcut, component))

    def _shortcut(self, component):
        try:
            create_shortcut(component)
        except Exception as exc:
            self.dialog("Raccourci indisponible", str(exc))
        else:
            self.notify("Raccourci créé sur le bureau.")

    def show_failures(self):
        from worlds import failed_world_loads
        dialog = self.dialog("Mondes non chargés", "Sélectionnez un monde pour consulter son erreur.")
        for name, reason in failed_world_loads.items():
            dialog.add_action(name, "alert-outline", partial(self.show_error, name, reason))

    def show_error(self, name, reason):
        dialog = self.dialog(name, reason)
        dialog.add_action("Copier le diagnostic", "content-copy", partial(self.copy_error, reason))

    def copy_error(self, reason):
        Clipboard.copy(reason)
        self.notify("Diagnostic copié.")

    def dialog(self, heading, body=""):
        return self.present(KioskDialog(heading=heading, body=body))

    def present(self, dialog):
        self.clear_focus()
        self.search_box.focus = False
        if self.page == "creator":
            self.tools["creator"].ids.player.focus = False
        self._dialogs = dialog
        dialog.bind(on_dismiss=self._on_dismiss)
        dialog.open()
        return dialog

    def _on_dismiss(self, dialog):
        for widget in dialog.walk(restrict=True):
            if isinstance(widget, TextInput) and widget.focus:
                widget.focus = False
        if self._dialogs is not dialog:
            return
        self._dialogs = None
        self._set_focus(None)
        self._leave()

    def notify(self, text):
        self.notice = text
        self._reset_notice.cancel()
        self._reset_notice()

    def _hide_notice(self, dt):
        self.notice = ""

    def _targets(self):
        container = self._dialogs or (self.root if self.ready else self.root.ids.splash)
        return [w for w in container.walk(restrict=True) if isinstance(w, KioskButton)
                and not w.disabled and w.opacity and w.width > 0 and w.height > 0]

    def _set_focus(self, button, *, scroll=True):
        self._client_click = None
        if self._focused:
            self._focused.key_focus = False
        self._focused = button
        if button:
            button.key_focus = True
            if not scroll:
                return
            parent = button.parent
            while parent and parent != Window:
                if isinstance(parent, ScrollView):
                    parent.scroll_to(button, animate=False)
                    break
                parent = parent.parent

    def _type_to_search(self, window, text):
        # SDL delivers composed characters here, including accents and the first keystroke.
        if not self.ready or self._dialogs or not text.strip() or not text.isprintable():
            return False
        if self.search_box.focus or (self.page == "creator" and self.tools["creator"].ids.player.focus):
            return False
        self.clear_focus()
        self.search_box.focus = True
        self.search_box.insert_text(text)
        return True

    def _key_down(self, window, key, scancode, text, modifiers):
        keys = Keyboard.keycodes
        if key == keys["f11"]:
            self.fullscreen()
            return True
        if not self.ready and not self.loading_error:
            return False
        if self._dialogs and not isinstance(self._dialogs, KioskDialog):
            return False
        search = self.search_box
        if not self._dialogs:
            if key in (ord("k"), ord("f")) and ("ctrl" in modifiers or "meta" in modifiers):
                self._set_focus(None)
                search.focus = True
                search.select_all()
                return True
            if self.page == "creator" and self.tools["creator"].ids.player.focus:
                return False
            if search.focus:
                if key == 27:
                    search.text = ""
                    search.focus = False
                    return True
                return False
            if key == 27:
                if search.text:
                    search.text = ""
                elif self.page in self.tools:
                    self.tools[self.page].back()
                elif Window.fullscreen:
                    self.fullscreen()
                elif self.page != "home":
                    self.navigate("home")
                return True
        if key in (13, 32, keys["numpadenter"]) and self._focused:
            self._focused.trigger_action(duration=0)
            return True
        if key not in (9, keys["left"], keys["right"], keys["up"], keys["down"]):
            return False
        buttons = self._targets()
        if not buttons:
            return False
        if key == 9:
            step = -1 if "shift" in modifiers else 1
        else:
            # Direction keys traverse the tiles, skipping secondary controls inside each one.
            buttons = [b for b in buttons if not isinstance(b.parent, ComponentTile)]
            step = -1 if key in (keys["left"], keys["up"]) else 1
            if key in (keys["up"], keys["down"]) and self._focused:
                step *= getattr(self._focused.parent, "cols", None) or 1
        if self._focused not in buttons:
            self._set_focus(buttons[0 if step > 0 else -1])
        else:
            self._set_focus(buttons[(buttons.index(self._focused) + step) % len(buttons)])
        return True

    def _button_at(self, widget, x, y):
        # Descend only into the pointed branch, respecting ScrollView clipping.
        if widget.disabled or not widget.opacity or not widget.collide_point(x, y):
            return None
        pos = widget.to_local(x, y)
        for child in widget.children:
            hit = self._button_at(child, *pos)
            if hit is not None:
                return hit
        if isinstance(widget, KioskButton):
            return widget
        return None

    def _mouse_move(self, window, pos):
        if self._stopped or not self.root:
            return
        button = self._button_at(self._dialogs or self.root, *pos)
        if button is self._hovered:
            return
        self._leave()
        if button:
            button.hovered = True
            self._hovered = button
            Window.set_system_cursor("hand")
            if button.hint and not self._dialogs:
                self._show_hint()

    def _show_tooltip(self, dt):
        if self._hovered:
            x, y = self._hovered.to_window(*self._hovered.center)
            tip = self.root.ids.tooltip
            tip.text = self._hovered.hint
            tip.texture_update()
            tip.center_x = min(max(x, tip.width / 2 + dp(8)), self.root.width - tip.width / 2 - dp(8))
            tip.y = y - dp(62) if y > dp(75) else y + dp(25)

    def _leave(self, *_):
        if self._hovered:
            self._show_hint.cancel()
            self.root.ids.tooltip.text = ""
            self._hovered.hovered = False
            self._hovered = None
            Window.set_system_cursor("arrow")

    def on_stop(self):
        self._stopped = True
        self._show_hint.cancel()
        self._reset_notice.cancel()
        self._rebuild_catalog.cancel()
        Window.unbind(on_drop_file=self._drop_file, on_key_down=self._key_down,
                      on_textinput=self._type_to_search, mouse_pos=self._mouse_move, on_cursor_leave=self._leave)
        if self.ready:
            try:
                Utils.persistent_store("launcher", "favorites", list(self.favorites))
                category = "favorites" if self.page == "favorites" else self.category
                Utils.persistent_store("launcher", "filter", serialize_filter(category))
            except OSError:
                logging.exception("Could not save launcher preferences")
        super().on_stop()
