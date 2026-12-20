"""Presentation widgets shared by the Archipelago graphical clients.

Imported by GameManager.build, after kvui has configured the Kivy providers.
Client processes and their protocol implementations remain independent.
"""

from __future__ import annotations

from inspect import getdoc

from kivy.app import App
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.modalview import ModalView
from kivymd.uix.button import MDButton, MDButtonText

import Utils
from RandopolisUI import KioskButton, gradient


def client_title(base_title: str) -> str:
    """Localize the stock window titles without changing custom client names."""
    if base_title == "Archipelago Client":
        return "Client Archipelago"
    if base_title == "Archipelago Text Client":
        return "Client texte"
    if base_title == "Archipelago Starcraft 2 Client":
        return "StarCraft II"
    if base_title == "APQuest for AP version":
        return "APQuest"
    if base_title.startswith("Archipelago ") and base_title.endswith(" Client"):
        return base_title[len("Archipelago "):-len(" Client")] or "Client"
    return base_title


class RPClientHeader(BoxLayout):
    caption = StringProperty("")
    connection = StringProperty("Hors ligne")
    active = BooleanProperty(False)
    progress = StringProperty("")

    def in_drag_area(self, x, y):
        return not Window.fullscreen and not self.ids.controls.collide_point(x, y)

    def update_status(self, ctx, checked, total):
        connected = bool(ctx.server)
        slot = ctx.slot if connected else None
        self.active = slot is not None
        if self.active:
            self.connection = str(ctx.player_names.get(slot) or ctx.auth or "Connecté")
        else:
            self.connection = "Identification…" if connected else "Hors ligne"
        self.progress = f"{checked} / {total} checks" if self.active and total else ""


class RPClientWelcome(FloatLayout):
    """Visible until the first log message, never inserted into clipboard/log data."""

    feed = ObjectProperty()
    fade = ObjectProperty()

    def __init__(self, **kwargs):
        super().__init__(fade=gradient("#211040", "#211040", "#211040ee", "#21104077", "#21104000",
                                       "#21104000", "#21104000", horizontal=True), **kwargs)


def action_button(caption: str, *, primary=False, button_type=MDButton, **kwargs):
    label = MDButtonText(text=caption, theme_text_color="Custom", theme_font_name="Custom", font_name="LexendMedium",
                         text_color="#170e2b" if primary else "#ffd678")
    return button_type(label, style="filled", theme_bg_color="Custom", md_bg_color="#ffd678" if primary else "#392552",
                       radius=dp(10), height=dp(42), pos_hint={"center_y": .5}, **kwargs)


_COMMAND_HELP = {
    "help": "Afficher l'aide complète du client.",
    "license": "Afficher les informations de licence.",
    "exit": "Fermer le client.",
    "connect": "Se connecter à un serveur.",
    "disconnect": "Se déconnecter du serveur.",
    "received": "Lister les objets reçus par ordre d'arrivée.",
    "missing": "Voir les emplacements restants.",
    "items": "Lister les objets du jeu.",
    "locations": "Lister les emplacements du jeu.",
    "item_groups": "Consulter les groupes d'objets.",
    "location_groups": "Consulter les groupes d'emplacements.",
    "ready": "Changer votre statut de préparation.",
}


class RPCommandChoice(KioskButton):
    command = StringProperty("")
    summary = StringProperty("")


class RPClientCommands(ModalView):
    """Offer the actual command registry, including commands supplied by APWorlds."""

    def __init__(self, processor, **kwargs):
        super().__init__(**kwargs)
        self.commands = {}
        for name, handler in getattr(processor, "commands", {}).items():
            summary = getdoc(handler) or ""
            if getattr(handler, "__module__", "") in {"CommonClient", "MultiServer", "__main__"}:
                summary = _COMMAND_HELP.get(name, summary)
            self.commands[getattr(processor, "marker", "/") + name] = summary
        self.commands.setdefault("/help", _COMMAND_HELP["help"])
        self.commands["!help"] = "Afficher l'aide du serveur une fois connecté."
        self.filter_commands("")

    def on_open(self):
        self.ids.search.focus = True

    def on_dismiss(self):
        self.ids.search.focus = False

    def choose_match(self):
        if len(self.ids.commands.children) == 1:
            self.select(self.ids.commands.children[0])

    def filter_commands(self, text):
        box = self.ids.commands
        box.clear_widgets()
        query = text.casefold().strip()
        for command, summary in self.commands.items():
            if query not in (command + " " + summary).casefold():
                continue
            box.add_widget(RPCommandChoice(command=command, summary=summary, on_release=self.select))
        self.ids.scroll.scroll_y = 1

    def select(self, row):
        app = App.get_running_app()
        self.dismiss(animation=False)
        if app.ctx.input_requests:
            return
        field = app.textinput
        field.text = row.command + " " + field.text.lstrip()
        field.cursor = field.get_cursor_from_index(len(field.text))
        field.focus = True


Builder.load_file(Utils.local_path("data", "randopolis_client.kv"), encoding="utf-8")
