"""Choose a subset of the configured player files before launching Archipelago."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

import Utils
from LauncherCatalog import normalize
from LauncherGeneration import (
    MAX_COMMENT_LENGTH,
    PlayerFile,
    generation_order,
    load_comments,
    save_comments,
    scan_players,
    staged_selection,
)
from LauncherProgress import STEPS, is_unbeatable, run_generator
from LauncherUI import KioskAction, KioskButton
from settings import get_settings
from worlds.LauncherComponents import get_exe


def create_view() -> PlayersView:
    return Builder.load_file(Utils.local_path("data", "launcher_players.kv"), encoding="utf-8")


class CommentEditor(BoxLayout):
    limit = MAX_COMMENT_LENGTH
    error = StringProperty("")


class PlayerTile(KioskButton):
    """Selectable YAML row or collapsible folder row in the library tree."""

    entry = ObjectProperty(None, allownone=True)
    chosen = BooleanProperty(False)
    player = StringProperty("")
    game = StringProperty("")
    filename = StringProperty("")
    invalid = BooleanProperty(False)
    is_folder = BooleanProperty(False)
    folder_path = StringProperty("")
    depth = NumericProperty(0)
    expanded = BooleanProperty(False)
    comment = StringProperty("")

    def on_release(self):
        view = App.get_running_app().tools["players"]
        if self.is_folder:
            view.toggle_folder(self.folder_path)
        else:
            view.toggle(self.entry)

    def secondary_action(self):
        view = App.get_running_app().tools["players"]
        if self.is_folder:
            view.add_visible(self.folder_path)
        else:
            view.edit_comment(self.entry)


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


def _row(entry: PlayerFile, chosen: bool, comment: str = "", depth: int = 0) -> dict:
    filename = entry.path.name
    player = filename if entry.error else ", ".join(entry.names) or filename
    game = "YAML invalide · Voir le détail" if entry.error else ", ".join(entry.games)
    if entry.players > 1:
        game = f"{entry.players} joueurs  ·  {game}"
    return {
        "entry": entry, "chosen": chosen, "player": player, "game": game or "Vérifier le fichier",
        "filename": entry.relative_path or filename, "invalid": bool(entry.error),
        "hint": entry.relative_path or filename, "is_folder": False, "depth": depth,
        "comment": next((line.strip() for line in comment.splitlines() if line.strip()), ""),
        "folder_path": "", "expanded": False,
    }


def _folder_row(path: str, depth: int, count: int, expanded: bool) -> dict:
    label = Path(path).name
    return {
        "entry": None, "chosen": False, "player": label, "game": f"{count} YAML",
        "filename": path, "invalid": False, "hint": f"{'Réduire' if expanded else 'Développer'} {path}",
        "is_folder": True, "folder_path": path, "depth": depth, "expanded": expanded,
        "comment": "", "height": dp(52),
    }


def _run_generator(files: tuple[PlayerFile, ...] | None, on_step: Callable[[int, str], None]) -> tuple[bool, str]:
    """Keep the private directory alive until the real generator has exited."""
    command = get_exe("Generate")
    if not command:
        raise RuntimeError("Le générateur Archipelago est introuvable.")
    if files is None:
        return run_generator(command, on_step)
    with staged_selection(get_settings().generator, files) as args:
        return run_generator([*command, *args], on_step)


class PlayersView(BoxLayout):
    scanning = BooleanProperty(False)
    running = BooleanProperty(False)
    step = NumericProperty(1)
    step_count = len(STEPS)
    step_label = StringProperty("")
    has_result = BooleanProperty(False)
    success = BooleanProperty(False)
    player_count = NumericProperty(0)
    comments_enabled = BooleanProperty(True)

    def __init__(self, **kwargs):
        self.files: dict[Path, PlayerFile] = {}
        self.selected: dict[Path, PlayerFile] = {}
        self._matches: list[PlayerFile] = []
        self.comments: dict[str, str] = {}
        self.comment_error = ""
        self._collapsed_dirs: set[str] = set()
        self._collapsed_search: set[str] = set()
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
        generator = get_settings().generator
        try:
            files = scan_players(generator)
        except Exception as exc:
            logging.exception("Could not read the configured player folder")
            Clock.schedule_once(partial(self._scanned, [], {}, str(exc)))
        else:
            try:
                comments = load_comments(generator)
                error = ""
            except Exception as exc:
                logging.exception("Could not read launcher YAML comments")
                comments = {}
                error = str(exc)
            Clock.schedule_once(partial(self._scanned, files, comments, error))

    def _scanned(self, files, comments, error, dt):
        app = App.get_running_app()
        if not app or app._stopped:
            return
        self.scanning = False
        self.files = {entry.path: entry for entry in files}
        self.comments = comments
        self.comment_error = error
        self.comments_enabled = not error
        removed = [path for path, entry in self.selected.items() if entry != self.files.get(path)]
        for path in removed:
            del self.selected[path]
        directories = {
            "/".join(Path(entry.relative_path).parts[:index])
            for entry in files
            for index in range(1, len(Path(entry.relative_path).parts))
        }
        self._collapsed_dirs.intersection_update(directories)
        self.render()
        if error:
            app.show_error("Impossible de lire les YAML ou leurs commentaires", error)
        elif removed:
            app.notify("Sélection mise à jour. Fichiers modifiés ou absents retirés.")

    def render(self, *, searching=False):
        if "available" not in self.ids:
            return
        app = App.get_running_app()
        if app.page == "players" and not self.search.focus:
            app.clear_focus()
        available, chosen = self.ids.available, self.ids.chosen
        words = normalize(self.search.text).split()
        matches = []
        for path, entry in self.files.items():
            if path in self.selected:
                continue
            if words:
                relative_path = entry.relative_path or path.name
                fields = normalize(" ".join((relative_path, path.name, *entry.names, *entry.games,
                                              self.comments.get(relative_path, ""))))
                if not all(word in fields for word in words):
                    continue
            matches.append(entry)
        self._matches = matches
        available.count = len(matches)
        available.can_change = any(not item.error for item in matches)
        if searching:
            self._collapsed_search.clear()
            available.ids.rows.scroll_y = 1
        available.ids.rows.data = self._library_rows(matches, words)
        if not self.files:
            available.empty = "Aucun YAML dans le dossier des joueurs."
        elif words:
            available.empty = "Aucun YAML ou commentaire ne correspond."
        else:
            available.empty = "Tous les YAML sont sélectionnés."
        chosen.count = len(self.selected)
        chosen.can_change = bool(self.selected)
        # Generate.py assigns player IDs in filename order, regardless of click order.
        chosen.ids.rows.data = [
            _row(item, True, self.comments.get(item.relative_path, ""))
            for item, _ in generation_order(list(self.selected.values()))
        ]
        self.player_count = sum(item.players for item in self.selected.values())

    def _library_rows(self, matches: list[PlayerFile], words: list[str]) -> list[dict]:
        """Flatten matching files into a tree view while honoring collapsed folders."""
        if not matches:
            return []
        collapsed = self._collapsed_search if words else self._collapsed_dirs
        root = {"directories": {}, "files": []}
        for entry in matches:
            relative = entry.relative_path or entry.path.name
            parts = Path(relative).parts
            parent = root
            prefix: list[str] = []
            for part in parts[:-1]:
                prefix.append(part)
                parent = parent["directories"].setdefault(
                    part, {"path": "/".join(prefix), "directories": {}, "files": [], "count": 0},
                )
                parent["count"] += 1
            parent["files"].append(entry)

        rows: list[dict] = []

        def append_children(node: dict, depth: int = 0) -> None:
            folders = sorted(node["directories"], key=lambda key: (key.casefold(), key))
            for name in folders:
                folder = node["directories"][name]
                path = folder["path"]
                expanded = path not in collapsed
                rows.append(_folder_row(path, depth, folder["count"], expanded))
                if expanded:
                    append_children(folder, depth + 1)
            rows.extend(
                _row(entry, False, self.comments.get(entry.relative_path, ""), depth)
                for entry in sorted(node["files"], key=lambda item: (item.path.name.casefold(), item.path.name))
            )

        append_children(root)
        return rows

    def toggle_folder(self, path: str):
        if self.running or self.scanning:
            return
        collapsed = self._collapsed_search if self.search.text.strip() else self._collapsed_dirs
        if path in collapsed:
            collapsed.remove(path)
        else:
            collapsed.add(path)
        self.render()

    def edit_comment(self, entry: PlayerFile):
        if not entry or self.running or self.scanning:
            return
        if not self.comments_enabled:
            App.get_running_app().show_error("Commentaires indisponibles", self.comment_error)
            return
        app = App.get_running_app()
        relative = entry.relative_path or entry.path.name
        existing = self.comments.get(relative, "")
        dialog = app.dialog("Commentaire du YAML", relative)
        editor = CommentEditor()
        field = editor.ids.comment_field
        field.text = existing
        dialog.ids.contents.add_widget(editor, index=1)

        def save(button, *, remove=False):
            comment = "" if remove else field.text.replace("\r\n", "\n").replace("\r", "\n").strip()
            if len(comment) > MAX_COMMENT_LENGTH:
                editor.error = f"Le commentaire dépasse la limite de {MAX_COMMENT_LENGTH} caractères."
                return
            try:
                # Keep notes added to other files since the last scan.
                generator = get_settings().generator
                updated = load_comments(generator)
                if comment:
                    updated[relative] = comment
                else:
                    updated.pop(relative, None)
                save_comments(generator, updated)
            except Exception:
                logging.exception("Could not save launcher YAML comment")
                editor.error = "Écriture impossible. Vérifiez le dossier des joueurs."
                return
            dialog.dismiss(animation=False)
            self.comments = updated
            self.render()
            app.notify("Commentaire enregistré." if comment else "Commentaire supprimé.")

        dialog.ids.actions.add_widget(KioskAction(caption="Enregistrer", glyph="content-save-outline",
                                                   variant="row", on_release=save))
        if existing:
            dialog.ids.actions.add_widget(KioskAction(caption="Supprimer le commentaire", glyph="delete-outline",
                                                       variant="row", on_release=partial(save, remove=True)))
        field.focus = True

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

    def add_visible(self, folder=""):
        if not self.running and not self.scanning:
            available = {item.path: item for item in self._matches
                         if not item.error and (not folder or item.relative_path.startswith(folder + "/"))}
            if not available:
                App.get_running_app().notify("Ce dossier ne contient aucun YAML valide pour cette recherche.")
                return
            self.selected.update(available)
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
                            "Ce mode utilise les fichiers à la racine du dossier des joueurs et les réglages "
                            "de host.yaml. Il ignore les sous-dossiers et la sélection affichée ici.")
        dialog.add_action("Générer dans Randopolis", "dice-multiple", partial(self.generate, classic=True))
        dialog.add_action("Ouvrir le générateur en console", "console",
                          partial(app.open_builtin, "Generate", standalone=True))

    def generate(self, *, classic=False):
        if self.running or self.scanning or (not classic and not self.selected):
            return
        self.running = True
        self.has_result = False
        self._show_step(1, "")
        files = None if classic else tuple(self.selected.values())
        # A non-daemon worker owns cleanup, even if the launcher closes mid-roll.
        threading.Thread(target=self._generate, args=(files,), name="GenerateSelection", daemon=False).start()

    def _show_step(self, number, detail, dt=0):
        app = App.get_running_app()
        if not app or app._stopped or not self.running:
            return
        self.step = number
        self.step_label = STEPS[number - 1] + (f"  ·  {detail}" if detail else "")
        app.generation_status = f"Seed  {number}/{len(STEPS)}"

    def _generate(self, files):
        def update(number: int, detail: str):
            Clock.schedule_once(partial(self._show_step, number, detail))

        try:
            success, log = _run_generator(files, update)
        except Exception as exc:
            logging.exception("Could not generate the selected multiworld")
            success, log = False, str(exc)
        Clock.schedule_once(partial(self._finished, success, log))

    def _finished(self, success, log, dt):
        app = App.get_running_app()
        if not app or app._stopped:
            return
        app.generation_status = ""
        self.running = False
        self._log = log
        self.success = success
        self.has_result = True
        if app.page == "players" and not app._dialogs:
            self.show_result()
        elif not success and is_unbeatable(log):
            app.notify("Seed impossible à terminer. Consultez le résultat dans Générer.")
        else:
            app.notify("Seed générée !" if success else "Échec de la génération. Consultez le journal dans Générer.")

    def show_result(self):
        app = App.get_running_app()
        if self.success:
            dialog = app.dialog("Seed générée !", "La partie est prête dans le dossier des seeds.")
            dialog.add_action("Ouvrir le dossier des seeds", "folder-zip-outline", partial(app.open_folder, "output"))
        elif is_unbeatable(self._log):
            dialog = app.dialog("Seed impossible à terminer",
                                "Archipelago a détecté un objectif inaccessible. La génération s'est arrêtée "
                                "sans créer d'archive. Vous pouvez ajuster les options ou réessayer.")
            dialog.add_action("Revenir à la sélection", "arrow-left")
        else:
            app.show_error("Échec de la génération", self._log)
            return
        if self._log:
            dialog.add_action("Journal de génération", "console", partial(
                app.show_error, "Journal de génération", self._log))
