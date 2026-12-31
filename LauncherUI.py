"""Randopolis kiosk. Only the interactive launcher imports this module."""

from __future__ import annotations

import logging
import os
import threading
import traceback
import webbrowser
from collections import deque
from collections.abc import Callable, Sequence
from functools import partial
from typing import TYPE_CHECKING, ClassVar

# kvui configures Kivy's input, frozen data paths and the ap: image loader before
# the first Kivy import. Worlds are loaded separately, after the splash is visible.
from kvui import ThemedApp

# isort: split
from kivy.animation import Animation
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
from Launcher import create_shortcut, handle_uri, launch, room_client_choices
from LauncherCatalog import (
    LAUNCHER_TITLE,
    card_text,
    description,
    double_click_hint,
    filter_components,
    read_preferences,
    serialize_filter,
    title,
)
from LauncherReleases import ReleaseController
from RandopolisUI import KioskButton, RandopolisWindow, artwork, gradient

if TYPE_CHECKING:
    from worlds.LauncherComponents import Component


_SHORT_DESCRIPTIONS = {
    "Text Client": "Discussion",
    "BizHawk Client": "Émulation",
    "SNI Client": "SNES",
    "APQuest Client": "Découverte",
}

_MAX_PENDING_ROOM_LINKS = 8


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


class WorldSplash(FloatLayout):
    """Render the latest import on the UI thread, even when imports arrive in bursts."""

    angle = NumericProperty(0)
    fraction = NumericProperty(0)
    current = StringProperty("")
    counter = StringProperty("")
    latest = None

    def observe(self, record):
        # A logging filter runs on the importer thread. Don't touch Kivy there.
        if progress := getattr(record, "world_progress", None):
            self.latest = progress
        return True

    def start(self):
        self._timer = Clock.schedule_interval(self._animate, 0)

    def _animate(self, dt):
        self.angle = (self.angle + 100 * dt) % 360
        if self.latest:
            index, total, name = self.latest
            self.current = name
            self.counter = f"{index} / {total}"
            self.fraction += (index / total - self.fraction) * min(1, dt * 12)

    def finish(self, *, failed=False):
        self._timer.cancel()
        if failed:
            self.current = self.counter = ""
            return
        self.current = "Bibliothèque prête"
        self.fraction = 1
        if self.latest:
            self.counter = f"{self.latest[1]} / {self.latest[1]}"
        fade = Animation(opacity=0, duration=.22, t="in_quad")
        fade.bind(on_complete=lambda *_: self.parent.remove_widget(self) if self.parent else None)
        fade.start(self)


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

    @staticmethod
    def _content(component: Component):
        from worlds.LauncherComponents import icon_paths

        picture = icon_paths.get(component.icon, "") if component.icon != "icon" else ""
        return component.display_name, component.type, component.description, picture

    def is_current(self) -> bool:
        return self._original_content == self._content(self.component)

    def __init__(self, component: Component, compact: bool = False, **kwargs):
        self._original_content = self._content(component)
        name, kind, _, picture = self._original_content
        glyph, accent = self._icons.get(name, self._kinds.get(kind, self._kinds["MISC"]))
        caption, subtitle = card_text(component)
        if compact:
            subtitle = _SHORT_DESCRIPTIONS.get(name, subtitle)
        hint = double_click_hint(component)
        self.double_click = bool(hint)
        super().__init__(component=component, caption=caption, subtitle=subtitle,
                         picture=picture or "", glyph=glyph, accent=get_color_from_hex(accent),
                         compact=compact, hint=hint, **kwargs)

    def set_compact(self, compact: bool):
        if self.compact != compact:
            self.compact = compact
            subtitle = card_text(self.component)[1]
            self.subtitle = _SHORT_DESCRIPTIONS.get(self.component.display_name, subtitle) if compact else subtitle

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
    busy = BooleanProperty(False)

    def add_action(self, label: str, icon: str, callback: Callable[[], None] | None = None,
                   *, primary: bool = False) -> None:
        def choose(button):
            self.dismiss(animation=False)
            if callback:
                callback()

        button = KioskAction(caption=label, glyph=icon, variant="row", on_release=choose)
        if primary:
            button.selected = True
        self.ids.actions.add_widget(button)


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
    generation_status = StringProperty("")
    release_channel = StringProperty("stable")
    update_state = StringProperty("idle")
    update_message = StringProperty("")
    update_wait = NumericProperty(0)
    update_progress = NumericProperty(0)
    update_installable = BooleanProperty(False)

    def __init__(self, launch_components: list[Component] | None = None, args: Sequence[str] = ()):
        super().__init__()
        self.launch_components = launch_components
        self.launch_args = args
        self._cards: dict[Component, ComponentTile] = {}
        self._dialogs: ModalView | None = None
        self.tools = {}
        self._history = []
        self._focused: KioskButton | None = None
        self._pending_click: tuple[float, float, float] | None = None
        self._hovered: KioskButton | None = None
        self._show_hint = Clock.create_trigger(self._show_tooltip, .5)
        self._reset_notice = Clock.create_trigger(self._hide_notice, 3)
        self._rebuild_catalog = Clock.create_trigger(self._show_results)
        self._dropped_worlds: list[str] = []
        self._collect_drops = Clock.create_trigger(self._install_drops, .12)
        self._installing_worlds = False
        self._import_busy = False
        self._import_controller = None
        self.restart_requested = False
        self._stopped = False
        self.updates = ReleaseController(self)
        # Room links contain join credentials. Keep them only in memory and never
        # place their contents in a dialog or log message.
        self._room_link_queue: deque[str] = deque()
        self._active_room_uri: str | None = None
        self._room_link_dialog: KioskDialog | None = None
        self._show_room_link = Clock.create_trigger(self._show_pending_room_link)

    def build(self):
        self.prepare_window()
        self.set_colors()
        self.hero_fade = gradient("#211040", "#211040ff", "#211040de", "#21104066", "#21104000",
                                  "#21104000", "#21104000", "#21104000", horizontal=True)
        self.hero_edge = gradient("#21104000", "#21104027", "#211040ab", "#211040ff", horizontal=True)
        self.tile_fade = gradient("#17083600", "#17083600", "#13062c16", "#120725aa", "#100823f1", "#0d061cff")
        self.backdrop = gradient("#100b1f", "#1a1031")
        # Fade the wide skyline at its edges, keeping the illustration's native aspect ratio.
        self.sky_fade = gradient("#110a21", "#110a21aa", "#110a2133", "#110a2100",
                                 "#110a2100", "#110a2100", "#110a2144", "#110a21")
        self.sky_sides = gradient("#110a21", "#110a21de", "#110a21bd", "#110a21ab",
                                  "#110a2199", "#110a2155", "#110a2100", "#110a2100",
                                  "#110a2100", "#110a2100", "#110a2100", "#110a21", horizontal=True)
        return Builder.load_file(Utils.local_path("data", "launcher.kv"), encoding="utf-8")

    def on_start(self):
        super().on_start()
        Window.bind(on_drop_file=self._drop_file, on_key_down=self._key_down,
                    on_textinput=self._type_to_search, mouse_pos=self._mouse_move, on_cursor_leave=self._leave,
                    on_request_close=self._request_close)
        self._integrate_titlebar(self.root.ids.navigation)
        if not Window.fullscreen:
            Window.maximize()
        splash = self.root.ids.splash
        splash.start()
        threading.Thread(target=self._load_worlds, args=(splash.observe,), name="WorldLoading").start()

    def resize(self, width, height):
        # On ultrawide displays keep artwork, search and actions grouped in the
        # middle. Only the native window controls stay at the screen edge.
        content_width = max(dp(1660), min(dp(2160), height * 1.5))
        self.margin = round(max(dp(20), width * .042, (width - content_width) / 2))
        self.small = width < dp(930)
        self.compact = width < dp(1160)
        self.dense = self.compact or height < dp(875)

    def _load_worlds(self, observe):
        logger = logging.getLogger("Worlds")
        logger.addFilter(observe)
        try:
            import worlds  # noqa: F401
            prefs = Utils.persistent_load().get("launcher", {})
            category, favorites = read_preferences(prefs)
        except (Exception, SystemExit):
            logging.exception("Failed to load launcher components")
            Clock.schedule_once(partial(self._loading_failed, traceback.format_exc()))
        else:
            Clock.schedule_once(partial(self._finish_loading, category, favorites))
        finally:
            logger.removeFilter(observe)

    def _loading_failed(self, error, dt):
        if not self._stopped:
            self._room_link_queue.clear()
            self._active_room_uri = None
            self._show_room_link.cancel()
            self.loading_error = error
            self.root.ids.splash.finish(failed=True)

    def _finish_loading(self, category, favorites, dt):
        if self._stopped:
            return
        self.category = category if category != "favorites" else "all"
        self.favorites = favorites
        self.ready = True
        self.refresh_components()
        self.root.ids.splash.finish()
        if category == "favorites":
            self.navigate("favorites")
        if self.launch_components:
            self._present_room_chooser(self.launch_components, self.launch_args)
            self.launch_args = ()
            self.launch_components = None
        self._show_room_link()
        self.updates.start()

    def _present_room_chooser(self, components: Sequence[Component], args: Sequence[str]):
        # A second click may already be buffered while the initial link loads the worlds.
        self._active_room_uri = args[0] if args else None
        if self._active_room_uri in self._room_link_queue:
            self._room_link_queue.remove(self._active_room_uri)
        dialog = self.dialog("Rejoindre une partie", self._room_link_body())
        self._room_link_dialog = dialog
        for component in room_client_choices(components):
            dialog.add_action(title(component), "gamepad-variant-outline",
                              partial(self.open_component, component, *args))

    def receive_room_link(self, uri: str | None) -> None:
        """Queue a validated room URI for the next safe kiosk dialog opportunity.

        The IPC owner calls this on the Kivy thread. None means a focus-only
        wake-up; native window activation is handled by the IPC owner.
        """
        if self._stopped or self.loading_error:
            return
        if uri is not None:
            if uri == self._active_room_uri or uri in self._room_link_queue:
                return
            if len(self._room_link_queue) >= _MAX_PENDING_ROOM_LINKS:
                self.notify("Trop de liens de partie sont déjà en attente.")
                return
            self._room_link_queue.append(uri)
            if self._room_link_dialog:
                self._room_link_dialog.body = self._room_link_body()
        self._show_room_link()

    def _room_link_body(self) -> str:
        count = len(self._room_link_queue)
        if not count:
            return "Choisissez le client à utiliser pour cette connexion."
        waiting = "Un autre lien" if count == 1 else f"{count} autres liens"
        return f"Choisissez votre client. {waiting} en attente."

    def _show_pending_room_link(self, dt):
        if (self._stopped or not self.ready or self.loading_error or self._installing_worlds or self._import_busy
                or self._dialogs or not self._room_link_queue):
            return

        uri = self._room_link_queue.popleft()
        client_components, text_client_component = handle_uri(uri)
        components = [component for component in (text_client_component, *client_components)
                      if component is not None]
        if components:
            self._present_room_chooser(components, (uri,))
        else:
            self.notify("Aucun client n'est disponible pour ce lien.")
            self._show_room_link()

    def refresh_components(self):
        """Re-read the live registry; APWorlds can register components after startup."""
        if not self.ready or self._stopped or self._installing_worlds:
            return
        from worlds import AutoWorldRegister, failed_world_loads
        from worlds.LauncherComponents import components

        self.world_count = len(AutoWorldRegister.world_types)
        self.failure_count = len(failed_world_loads)
        self._leave()
        self._set_focus(None)
        self.root.ids.results.clear_widgets()
        self.root.ids.home_favorites.clear_widgets()
        # APWorlds can add, remove or change components and icon registrations.
        self._cards = {c: tile for c in components if (tile := self._cards.get(c)) and tile.is_current()}
        if self.page == "home":
            self._show_home_favorites()
        if "creator" in self.tools:
            self.tools["creator"].refresh_games()
        if self.page in ("library", "favorites"):
            self._rebuild_catalog()

    def _show_home_favorites(self):
        from worlds.LauncherComponents import components

        matches = filter_components(components, "favorites", "", self.favorites)
        self._sync_tiles(self.root.ids.home_favorites, matches, compact=True)

    def _sync_tiles(self, grid, matches: Sequence[Component], *, compact: bool = False):
        """Share each tile and its loaded icon between the two mutually exclusive screens."""
        wanted = set(matches)
        for tile in grid.children[:]:
            if tile.component not in wanted:
                grid.remove_widget(tile)
        # All filters share the same sort order. Kivy stores children in reverse.
        for index, component in enumerate(reversed(matches)):
            if component not in self._cards:
                self._cards[component] = ComponentTile(component, compact=compact)
            tile = self._cards[component]
            if tile.parent != grid:
                if tile.parent is not None:
                    tile.parent.remove_widget(tile)
                tile.set_compact(compact)
                grid.add_widget(tile, index=index)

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
        if page == "home":
            self._show_home_favorites()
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

    def _show_results(self, dt, *, reset_scroll=True):
        if self.page not in ("library", "favorites") or self._stopped or self._installing_worlds:
            return
        from worlds.LauncherComponents import components

        ids = self.root.ids
        category = "favorites" if self.page == "favorites" else self.category
        results = filter_components(components, category, ids.search.text, self.favorites)
        self._leave()
        self.match_count = len(results)
        self._sync_tiles(ids.results, results)
        if reset_scroll:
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
        self._pending_click = None
        name = component.display_name
        if name in self.favorites:
            self.favorites.remove(name)
        else:
            self.favorites.append(name)
        if self.page == "home":
            self.clear_focus()
            self._show_home_favorites()
        elif self.page == "favorites":
            self._show_results(0, reset_scroll=False)

    def _accept_click(self, button: KioskButton, double: bool) -> bool:
        """Select on first click without scrolling the button away from the pointer."""
        touch = button.last_touch
        previous = self._pending_click
        self._pending_click = None
        # ButtonBehavior keeps last_touch even when activated by the keyboard.
        if not double or touch is None or touch.grab_current != button:
            return True
        if "button" in touch.profile and touch.button != "left":
            return False
        if self._focused == button and previous and ComponentTile.is_double_click(previous, touch):
            return True
        self._set_focus(button, scroll=False)
        self._pending_click = (touch.time_start, touch.x, touch.y)
        return False

    def activate_tile(self, tile: ComponentTile):
        if self._accept_click(tile, tile.double_click):
            self.open_component(tile.component)

    def activate_patch(self, button: KioskAction):
        if self._accept_click(button, True):
            self.open_builtin("Open Patch")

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
            if component.display_name == "Install APWorld":
                from worlds.LauncherComponents import choose_apworlds
                self._install_worlds(args or choose_apworlds())
                return
            if not args and not standalone and not component.func:
                if component.script_name == "MultiServer" and component.display_name == "Host":
                    dialog = self.dialog("Héberger une partie", "Démarrez un serveur sur cet ordinateur "
                                         "ou ouvrez randopolis.fr pour y envoyer votre seed.")
                    dialog.add_action("En local", "laptop", partial(self.open_component, component, standalone=True))
                    dialog.add_action("Sur Randopolis", "open-in-new", self._open_uploads)
                    return
                if component.script_name == "OptionsCreator":
                    self.open_tool("creator")
                    return
                if component.script_name == "Generate":
                    self.open_tool("players")
                    return
            if component.func:
                before = tuple(components)
                component.func(*args)
                if tuple(components) != before:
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

    def _offer_wind_waker(self, patch, error):
        message = error + (
            "\n\nVous pouvez aussi importer le ZIP Windows d'origine ou le télécharger "
            "depuis GitHub via nightly.link (73 Mo).")
        dialog = self.dialog("The Wind Waker · Patcher 2.6.0", message)
        dialog.add_action("Télécharger et ouvrir", "download", partial(self.open_wind_waker, patch, install=True))

        def choose_zip():
            try:
                archive = Utils.open_filename("Choisir wwrando_ap-2.6.0-windows.zip", (("Archive ZIP", [".zip"]),))
            except Exception as exc:
                self.dialog("Archive inaccessible", str(exc))
                return
            if archive:
                self.open_wind_waker(patch, install=True, archive=archive)

        dialog.add_action("Importer le ZIP et ouvrir", "folder-open-outline", choose_zip)

    def open_wind_waker(self, patch=None, *, install=False, archive=None):
        from LauncherWindWaker import PatcherUnavailable, launch_patcher
        from LauncherWindWakerDownload import install_patcher

        body = "Téléchargement du patcher…" if install and not archive else "Vérification du patcher…"
        dialog = self.present(KioskDialog(heading="The Wind Waker · Patcher 2.6.0", busy=True, body=body))

        def finish(error, repair, dt):
            if self._stopped or self._dialogs is not dialog:
                return
            dialog.dismiss(animation=False)
            if repair:
                self._offer_wind_waker(patch, error)
            elif error:
                self.dialog("Ouverture impossible", error)
            else:
                self.notify("Ouverture du patcher The Wind Waker")

        def display_progress(percent, dt):
            if self._dialogs is dialog and not self._stopped:
                dialog.body = f"Téléchargement du patcher… {percent} %" if percent < 100 else "Vérification du patcher…"

        def prepare():
            installing = install
            try:
                if install:
                    if archive:
                        install_patcher(archive)
                    else:
                        install_patcher(progress=lambda value: Clock.schedule_once(partial(display_progress, value)))
                    installing = False
                if not self._stopped:
                    launch_patcher(patch)
            except Exception as exc:
                Clock.schedule_once(partial(finish, str(exc), installing or isinstance(exc, PatcherUnavailable)))
            else:
                Clock.schedule_once(partial(finish, None, False))

        try:
            threading.Thread(target=prepare, name="WindWaker", daemon=True).start()
        except RuntimeError as exc:
            finish(str(exc), False, 0)

    def _open_uploads(self):
        url = "https://randopolis.fr/uploads"
        try:
            if webbrowser.open(url):
                return
        except (OSError, webbrowser.Error):
            logging.exception("Could not open Randopolis in the browser")
        dialog = self.dialog("Navigateur indisponible", f"Ouvrez cette adresse dans votre navigateur :\n{url}")
        dialog.add_action("Copier le lien", "content-copy", partial(Clipboard.copy, url))

    def _drop_file(self, window, filename, *position):
        if not self.ready or self._dialogs or self._import_busy:
            return
        from worlds.LauncherComponents import identify

        filename = os.fsdecode(filename)
        if filename.lower().endswith(".apworld"):
            # SDL sends one event per file even for a single drop.
            self._dropped_worlds.append(filename)
            self._collect_drops.cancel()
            self._collect_drops()
            return
        path, component = identify(filename)
        if path and component:
            self.open_component(component, path)
        else:
            self.notify("Aucun composant ne reconnaît ce fichier.")

    def _install_drops(self, dt):
        if not self._dialogs and not self._import_busy:
            paths, self._dropped_worlds = self._dropped_worlds, []
            self._install_worlds(paths)

    def _install_worlds(self, paths: Sequence[str]):
        from worlds.LauncherComponents import iter_install_apworlds

        if not paths or self._dialogs or self._installing_worlds or self._import_busy or self._stopped:
            return
        dialog = self.present(KioskDialog(heading="Installation des APWorlds", busy=True,
                                          body="Vérification des fichiers…"))
        self._installing_worlds = True

        def display_progress(index, name, dt):
            if not self._stopped and self._dialogs is dialog and dialog.busy:
                dialog.body = f"{index} / {len(paths)}    {name}"

        def progress(index: int, name: str):
            Clock.schedule_once(partial(display_progress, index, name))

        def install():
            # As at startup, use a single importer outside Kivy's event loop.
            # Do not publish a partially registered catalog to the UI.
            try:
                results = list(iter_install_apworlds(paths, on_progress=progress))
            except (Exception, SystemExit) as exc:
                logging.exception("Could not finish installing APWorlds")
                Clock.schedule_once(partial(finish, [], str(exc)))
            else:
                Clock.schedule_once(partial(finish, results, None))

        def finish(results, error, dt):
            self._installing_worlds = False
            if self._stopped:
                return
            if error is not None or any(result.status in ("installed", "failed") for result in results):
                self.refresh_components()
            dialog.busy = False
            if error is not None:
                dialog.heading = "Installation interrompue"
                dialog.body = error
                return
            if len(results) == 1 and results[0].status == "installed":
                dialog.dismiss(animation=False)
                self.notify(results[0].message)
                return
            dialog.heading = "Installation des APWorlds terminée"
            labels = {"installed": "Chargés", "restart_required": "Redémarrage requis",
                      "skipped": "Ignorés", "failed": "Échecs"}
            counts = {key: sum(r.status == key for r in results) for key in labels}
            summary = "   ·   ".join(f"{labels[key]} : {count}" for key, count in counts.items() if count)
            details = [f"{os.path.basename(r.path)}\n{r.message}" for r in results if r.status != "installed"]
            dialog.body = "\n\n".join([summary, *details[:12]])
            if len(details) > 12:
                dialog.body += "\n\nLes 12 premiers messages sont affichés."
                report = "\n\n".join([summary, *details])
                dialog.add_action("Copier le bilan complet", "content-copy", partial(self.copy_error, report))
            dialog.add_action("Fermer", "close")

        try:
            threading.Thread(target=install, name="APWorldInstall", daemon=False).start()
        except RuntimeError as exc:
            finish([], str(exc), 0)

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
        dialog.add_action("Importer depuis Archipelago", "download-outline", self.show_import)
        for label, icon, key in (("Fichiers des joueurs", "account-group-outline", "players"),
                                 ("Seeds générées", "folder-zip-outline", "output"),
                                 ("Mondes personnalisés", "earth", "worlds"),
                                 ("Dossier Randopolis", "folder-outline", "base")):
            dialog.add_action(label, icon, partial(self.open_folder, key))

    def show_import(self):
        if self._import_controller is None:
            from LauncherImportUI import ImportController

            self._import_controller = ImportController(self)
        self._import_controller.open()

    def _request_close(self, *_):
        if self._import_busy:
            self.notify("L’import est en cours. Attendez la fin avant de fermer Randopolis.")
            return True
        return False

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
        if dialog is self._room_link_dialog:
            self._room_link_dialog = None
            self._active_room_uri = None
        self._set_focus(None)
        self._leave()
        if self._dropped_worlds and not self._stopped:
            self._collect_drops()
        if self._room_link_queue and not self._stopped:
            self._show_room_link()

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
        self._pending_click = None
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
        if self._dialogs and any(isinstance(w, TextInput) and w.focus for w in self._dialogs.walk(restrict=True)):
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
        self.updates.stop()
        self._room_link_queue.clear()
        self._active_room_uri = None
        self._room_link_dialog = None
        self._show_room_link.cancel()
        self._collect_drops.cancel()
        if self.root and not self.ready and not self.loading_error:
            self.root.ids.splash.finish(failed=True)
        self._show_hint.cancel()
        self._reset_notice.cancel()
        self._rebuild_catalog.cancel()
        Window.unbind(on_drop_file=self._drop_file, on_key_down=self._key_down,
                      on_textinput=self._type_to_search, mouse_pos=self._mouse_move, on_cursor_leave=self._leave,
                      on_request_close=self._request_close)
        if self.ready:
            try:
                Utils.persistent_store("launcher", "favorites", list(self.favorites))
                category = "favorites" if self.page == "favorites" else self.category
                Utils.persistent_store("launcher", "filter", serialize_filter(category))
            except OSError:
                logging.exception("Could not save launcher preferences")
        super().on_stop()
