"""Choose a subset of the configured player files before launching Archipelago."""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import threading
from functools import partial
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

import Utils
from LauncherCatalog import normalize
from LauncherGeneration import PlayerFile, scan_players, staged_selection
from LauncherUI import KioskButton
from settings import get_settings
from worlds.LauncherComponents import get_exe


def create_view() -> PlayersView:
    return Builder.load_file(Utils.local_path("data", "launcher_players.kv"), encoding="utf-8")


class PlayerTile(KioskButton):
    """Reusable row shared by the library and the current selection."""

    entry = ObjectProperty(None, allownone=True)
    chosen = BooleanProperty(False)
    player = StringProperty("")
    game = StringProperty("")
    filename = StringProperty("")
    invalid = BooleanProperty(False)

    def on_release(self):
        App.get_running_app().tools["players"].toggle(self.entry)


class PlayerColumn(BoxLayout):
    chosen = BooleanProperty(False)
    count = NumericProperty(0)
    empty = StringProperty("")
    can_change = BooleanProperty(False)

    def bulk_action(self):
        view = App.get_running_app().tools["players"]
        if self.chosen:
            view.clear_selection()
        else:
            view.add_visible()


def _row(entry: PlayerFile, chosen: bool) -> dict:
    filename = entry.path.name
    player = filename if entry.error else ", ".join(entry.names) or filename
    game = "YAML invalide · Voir le détail" if entry.error else ", ".join(entry.games)
    if entry.players > 1:
        game = f"{entry.players} joueurs  ·  {game}"
    return {
        "entry": entry, "chosen": chosen, "player": player, "game": game or "Vérifier le fichier",
        "filename": filename, "invalid": bool(entry.error), "hint": filename,
    }


def _run_generator(files: tuple[PlayerFile, ...]) -> tuple[bool, str]:
    """Keep the private directory alive until the real generator has exited."""
    command = get_exe("Generate")
    if not command:
        raise RuntimeError("Le générateur Archipelago est introuvable.")
    with staged_selection(get_settings().generator, files) as args, tempfile.TemporaryFile() as log:
        process = subprocess.run(
            [*command, *args], check=False, input=b"\n", stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        log.seek(max(0, log.tell() - 8192))
        tail = log.read().decode("utf-8", errors="replace").strip()
    if process.returncode:
        return False, tail or f"Le générateur a renvoyé le code {process.returncode}."
    return True, tail


class PlayersView(BoxLayout):
    scanning = BooleanProperty(False)
    running = BooleanProperty(False)
    has_result = BooleanProperty(False)
    success = BooleanProperty(False)
    player_count = NumericProperty(0)

    def __init__(self, **kwargs):
        self.files: dict[Path, PlayerFile] = {}
        self.selected: dict[Path, PlayerFile] = {}
        self._matches: list[PlayerFile] = []
        self._log = ""
        super().__init__(**kwargs)

    @property
    def search(self):
        return self.ids.player_search

    def back(self):
        App.get_running_app().close_tool()

    def refresh(self):
        if self.scanning or self.running:
            return
        self.scanning = True
        threading.Thread(target=self._scan, name="ReadPlayerFiles", daemon=True).start()

    def _scan(self):
        try:
            files = scan_players(get_settings().generator)
        except Exception as exc:
            logging.exception("Could not read the configured player folder")
            Clock.schedule_once(partial(self._scanned, [], str(exc)))
        else:
            Clock.schedule_once(partial(self._scanned, files, ""))

    def _scanned(self, files, error, dt):
        app = App.get_running_app()
        if not app or app._stopped:
            return
        self.scanning = False
        self.files = {entry.path: entry for entry in files}
        removed = [path for path, entry in self.selected.items() if entry != self.files.get(path)]
        for path in removed:
            del self.selected[path]
        self.render()
        if error:
            app.show_error("Impossible de lire les YAML", error)
        elif removed:
            app.notify("Sélection mise à jour. Fichiers modifiés ou absents retirés.")

    def render(self, *, searching=False):
        if "available" not in self.ids:
            return
        app = App.get_running_app()
        if app.page == "players":
            app.clear_focus()
        available, chosen = self.ids.available, self.ids.chosen
        words = normalize(self.search.text).split()
        matches = []
        for path, entry in self.files.items():
            if path in self.selected:
                continue
            if words:
                fields = normalize(" ".join((path.name, *entry.names, *entry.games)))
                if not all(word in fields for word in words):
                    continue
            matches.append(entry)
        self._matches = matches
        available.count = len(matches)
        available.can_change = any(not item.error for item in matches)
        available.ids.rows.data = [_row(item, False) for item in matches]
        if searching:
            available.ids.rows.scroll_y = 1
        if not self.files:
            available.empty = "Aucun YAML dans le dossier des joueurs."
        elif words:
            available.empty = "Aucun autre YAML trouvé."
        else:
            available.empty = "Tous les YAML sont sélectionnés."
        chosen.count = len(self.selected)
        chosen.can_change = bool(self.selected)
        # Generate.py assigns player IDs in filename order, regardless of click order.
        chosen.ids.rows.data = [_row(item, True) for path, item in self.files.items() if path in self.selected]
        self.player_count = sum(item.players for item in self.selected.values())

    def toggle(self, entry):
        if self.running or self.scanning or not entry:
            return
        if entry.error:
            App.get_running_app().show_error(entry.path.name, entry.error)
            return
        if entry.path in self.selected:
            del self.selected[entry.path]
        else:
            self.selected[entry.path] = entry
        self.render()

    def add_visible(self):
        if not self.running and not self.scanning:
            self.selected.update((item.path, item) for item in self._matches if not item.error)
            self.render()

    def clear_selection(self):
        if not self.running and not self.scanning:
            self.selected.clear()
            self.render()

    def submit(self):
        first = next((entry for entry in self._matches if not entry.error), None)
        if first and self.search.text.strip():
            self.toggle(first)

    def show_actions(self):
        app = App.get_running_app()
        dialog = app.dialog("Génération classique",
                            "Ce mode utilise le dossier complet et la configuration de host.yaml. "
                            "La sélection affichée ici sera ignorée.")
        dialog.add_action("Générer avec tout le dossier", "console", partial(
            app.open_builtin, "Generate", standalone=True))

    def generate(self):
        if not self.selected or self.running or self.scanning:
            return
        self.running = True
        self.has_result = False
        # A non-daemon worker owns cleanup, even if the launcher closes mid-roll.
        threading.Thread(target=self._generate, args=(tuple(self.selected.values()),),
                         name="GenerateSelection", daemon=False).start()

    def _generate(self, files):
        try:
            success, log = _run_generator(files)
        except Exception as exc:
            logging.exception("Could not generate the selected multiworld")
            success, log = False, str(exc)
        Clock.schedule_once(partial(self._finished, success, log))

    def _finished(self, success, log, dt):
        app = App.get_running_app()
        if not app or app._stopped:
            return
        self.running = False
        self._log = log
        self.success = success
        self.has_result = True
        if app.page == "players" and not app._dialogs:
            self.show_result()
        else:
            app.notify("Seed générée !" if success else "Échec de la génération. Consultez le journal dans Générer.")

    def show_result(self):
        app = App.get_running_app()
        if self.success:
            dialog = app.dialog("Seed générée !", "La partie est prête dans le dossier des seeds.")
            dialog.add_action("Ouvrir le dossier des seeds", "folder-zip-outline", partial(app.open_folder, "output"))
            if self._log:
                dialog.add_action("Journal de génération", "console", partial(
                    app.show_error, "Journal de génération", self._log))
        else:
            app.show_error("Échec de la génération", self._log)
