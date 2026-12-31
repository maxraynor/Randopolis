"""Kiosk workflow for importing files from an Archipelago installation."""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from functools import partial
from pathlib import Path

from kivy.clock import Clock
from kivy.factory import Factory

import Utils


class ImportController:
    def __init__(self, app):
        self.app = app
        self.root: Path | None = None
        self.plan = None
        self.result = None

    def _blocked(self):
        app = self.app
        players = app.tools.get("players")
        if not app.ready or app._stopped:
            return "La bibliothèque termine son chargement."
        if app._import_busy or app._installing_worlds:
            return "Une installation ou un import est déjà en cours."
        if players and (players.running or players.scanning):
            return "Terminez la génération ou le chargement des joueurs avant d’importer."
        if app.update_state in ("downloading", "canceling", "preparing"):
            return "Une mise à jour est en cours. Réessayez ensuite."
        return ""

    def open(self):
        if self.app._dialogs or self.app._stopped:
            return
        self.root = self.plan = self.result = None
        self.scan()

    def _busy_dialog(self, heading, body):
        self.app._import_busy = True
        dialog = self.app.dialog(heading, body)
        dialog.busy = True
        return dialog

    def choose_folder(self):
        if self.app._dialogs or self.app._stopped:
            return
        if reason := self._blocked():
            self.app.dialog("Import indisponible", reason)
            return
        self.app._import_busy = True
        try:
            selected = Utils.open_directory("Choisir le dossier Archipelago", str(self.root) if self.root else "")
        except Exception as exc:
            logging.exception("Could not choose an Archipelago folder")
            error = str(exc) or "Impossible d’ouvrir le sélecteur de dossiers."
            selected = None
        else:
            error = ""
        finally:
            self.app._import_busy = False
        if self.app._stopped:
            return
        if error:
            dialog = self.app.dialog("Dossier inaccessible", error)
            dialog.add_action("Réessayer", "folder-open-outline", self.choose_folder)
        elif selected:
            self.scan(Path(selected).absolute())
        elif self.plan is not None:
            self.preview()
        else:
            self._choose_prompt()

    def scan(self, root: Path | None = None):
        if self.app._dialogs or self.app._stopped:
            return
        if reason := self._blocked():
            self.app.dialog("Import indisponible", reason)
            return
        dialog = self._busy_dialog("Importer depuis Archipelago", "Recherche des fichiers à importer…")

        def scan_files():
            selected, plan, error = root, None, ""
            try:
                from LauncherImport import plan_import
                from LauncherImportPaths import find_archipelago, source_folders, target_folders

                if selected is None:
                    selected = find_archipelago()
                if selected is not None:
                    plan = plan_import(source_folders(selected), target_folders())
            except Exception as exc:
                logging.exception("Could not scan an Archipelago installation")
                error = str(exc) or "Impossible de lire les dossiers Archipelago."
            Clock.schedule_once(partial(self._scanned, dialog, selected, plan, error))

        try:
            threading.Thread(target=scan_files, name="ArchipelagoImportScan", daemon=True).start()
        except RuntimeError as exc:
            self._scanned(dialog, root, None, str(exc), 0)

    def _scanned(self, dialog, root, plan, error, dt):
        self.app._import_busy = False
        if self.app._stopped or self.app._dialogs is not dialog:
            return
        dialog.dismiss(animation=False)
        self.root, self.plan = root, plan
        self.result = None
        if error:
            dialog = self.app.dialog("Recherche impossible", f"{root or 'Archipelago'}\n\n{error}")
            dialog.add_action("Choisir un autre dossier", "folder-open-outline", self.choose_folder)
            dialog.add_action("Fermer", "close")
        elif plan is None:
            self._choose_prompt()
        else:
            self.preview()

    def _choose_prompt(self):
        dialog = self.app.dialog(
            "Importer depuis Archipelago",
            "Choisissez un dossier Archipelago pour rechercher ses YAML, seeds, sauvegardes, patchs et APWorlds.",
        )
        dialog.add_action("Choisir un dossier", "folder-open-outline", self.choose_folder)
        dialog.add_action("Annuler", "close")

    def preview(self):
        if self.plan is None:
            self._choose_prompt()
            return
        counts = Counter(item.kind for item in self.plan.items)
        summary = Factory.ImportSummary()
        locations = [str(self.root)]
        for kind, label, icon, default in (
            ("players", "YAML des joueurs", "account-group-outline", "Players"),
            ("output", "Seeds, sauvegardes et patchs", "folder-zip-outline", "output"),
            ("worlds", "APWorlds personnalisés", "earth", "custom_worlds"),
        ):
            row = Factory.ImportCategory()
            row.caption, row.glyph, row.count = label, icon, counts[kind]
            summary.ids.categories.add_widget(row)
            path = getattr(self.plan.source, kind)
            if path != self.root / default:
                locations.append(f"{label} · {path.relative_to(self.root)}")

        lines = ["Les originaux et les fichiers existants seront conservés." if self.plan.items
                 else "Aucun nouveau fichier à importer dans ce dossier."]
        if self.plan.skipped == 1:
            lines.append("1 fichier déjà présent ou en conflit sera ignoré.")
        elif self.plan.skipped:
            lines.append(f"{self.plan.skipped} fichiers déjà présents ou en conflit seront ignorés.")
        if counts["worlds"]:
            lines.append("Au redémarrage, Randopolis exécutera le code des APWorlds importés. "
                         "Vérifiez que leur source est fiable.")
        summary.ids.summary.text = "\n".join(lines)
        dialog = self.app.dialog("Aperçu de l’import", "\n".join(locations))
        dialog.ids.contents.add_widget(summary, index=1)
        if self.plan.items:
            dialog.add_action("Importer", "download-outline", self.confirm, primary=True)
        dialog.add_action("Choisir un autre dossier", "folder-open-outline", self.choose_folder)
        if self.plan.errors:
            dialog.add_action("Voir les erreurs", "alert-outline", partial(self._details, self.plan.errors, self.preview))
        dialog.add_action("Annuler", "close")

    def confirm(self):
        if self.app._dialogs or self.app._stopped or not self.plan or not self.plan.items:
            return
        if reason := self._blocked():
            self.app.dialog("Import indisponible", reason)
            return
        plan = self.plan
        dialog = self._busy_dialog("Import des fichiers", f"Copie en cours… 0 / {len(plan.items)}")
        last_update = 0.0

        def progress(done, total):
            nonlocal last_update
            now = time.monotonic()
            if done == total or now - last_update >= .1:
                last_update = now
                Clock.schedule_once(partial(self._progress, dialog, done, total))

        def copy_files():
            try:
                from LauncherImport import copy_import

                result, error = copy_import(plan, progress), ""
            except Exception as exc:
                logging.exception("Could not complete the Archipelago import")
                result, error = None, str(exc) or "La copie n’a pas pu être terminée."
            Clock.schedule_once(partial(self._copied, dialog, result, error))

        try:
            # Keep ownership of any in-flight writes even if the process is stopped externally.
            threading.Thread(target=copy_files, name="ArchipelagoImportCopy", daemon=False).start()
        except RuntimeError as exc:
            self._copied(dialog, None, str(exc), 0)

    def _progress(self, dialog, done, total, dt):
        if not self.app._stopped and self.app._dialogs is dialog and self.app._import_busy:
            dialog.body = f"Copie en cours… {done} / {total}"

    def _copied(self, dialog, result, error, dt):
        self.app._import_busy = False
        if self.app._stopped or self.app._dialogs is not dialog:
            return
        dialog.dismiss(animation=False)
        self.plan = None
        self.result = result
        if error:
            dialog = self.app.dialog("Import interrompu", "Certains fichiers ont peut-être été copiés.\n\n" + error)
            dialog.add_action("Fermer", "close")
            return
        self.show_result()

    def show_result(self):
        result = self.result
        if result is None:
            return
        plural = "s" if result.copied > 1 else ""
        body = f"{result.copied} fichier{plural} copié{plural}"
        if result.skipped:
            body += f" · {result.skipped} ignoré{'s' if result.skipped > 1 else ''}"
        if result.errors:
            body += f" · {len(result.errors)} erreur{'s' if len(result.errors) > 1 else ''}"
        if result.copied:
            body += "\n\nVoulez-vous redémarrer Randopolis maintenant ?"
        dialog = self.app.dialog("Import terminé", body)
        if result.copied:
            dialog.add_action("Redémarrer Randopolis", "restart", self.restart, primary=True)
        if result.errors:
            dialog.add_action("Voir les erreurs", "alert-outline", partial(self._details, result.errors, self.show_result))
        dialog.add_action("Plus tard" if result.copied else "Fermer", "close")
        if result.copied and self.app.page == "players":
            dialog.bind(on_dismiss=self._after_result)

    def _after_result(self, dialog):
        # A truthy return value here would veto the dialog's dismissal.
        Clock.schedule_once(self._refresh_players)

    def _refresh_players(self, dt):
        app = self.app
        if app._stopped or app.restart_requested or app.page != "players":
            return
        if app._dialogs:
            # Wait for the queued room link or diagnostics to close.
            app._dialogs.bind(on_dismiss=self._after_result)
            return
        players = app.tools.get("players")
        if players and not players.running and not players.scanning:
            players.refresh()

    def restart(self):
        if not self.result or not self.result.copied or self.app._stopped:
            return
        if reason := self._blocked():
            self.app.dialog("Redémarrage indisponible", reason)
            return
        self.app.restart_requested = True
        self.app.stop()

    def _details(self, errors, back):
        report = "\n\n".join(errors)
        shown = "\n\n".join(errors[:8])
        if len(errors) > 8:
            shown += f"\n\n{len(errors) - 8} autres erreurs. Copiez le diagnostic pour les consulter."
        dialog = self.app.dialog("Erreurs d’import", shown)

        def copy_and_return():
            self.app.copy_error(report)
            back()

        dialog.add_action("Copier le diagnostic", "content-copy", copy_and_return)
        dialog.add_action("Retour", "arrow-left", back)
