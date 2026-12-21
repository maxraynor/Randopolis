"""Release checks and installation for the kiosk. Only the UI thread touches widgets."""

from __future__ import annotations

import logging
import math
import threading
import time
import webbrowser
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from RandopolisRelease import CURRENT_TAG, RateLimitError, UpdateError

if TYPE_CHECKING:
    from LauncherUI import RandopolisLauncher
    from RandopolisFeed import Candidate

RELEASES_URL = "https://github.com/maxraynor/Randopolis/releases"
RELEASE_CHANNELS = ("stable", "beta")
DEFAULT_RELEASE_CHANNEL = "stable"
_CHECK_INTERVAL = 180
_ERROR_INTERVAL = 15


@dataclass(frozen=True)
class _CheckResult:
    expires: float
    installed: bool
    candidate: Candidate | None
    error: str | None


def read_release_channel(preferences: object) -> str:
    """Return a valid persisted channel, defaulting safely to stable."""
    if not isinstance(preferences, Mapping):
        return DEFAULT_RELEASE_CHANNEL
    channel = preferences.get("release_channel", DEFAULT_RELEASE_CHANNEL)
    if isinstance(channel, str) and channel.casefold() in RELEASE_CHANNELS:
        return channel.casefold()
    return DEFAULT_RELEASE_CHANNEL


def save_release_channel(channel: str) -> None:
    """Persist the release channel beside the launcher's existing preferences."""
    normalized = channel.casefold() if isinstance(channel, str) else ""
    if normalized not in RELEASE_CHANNELS:
        raise ValueError(f"Canal de mise à jour invalide : {channel!r}")
    import Utils

    Utils.persistent_store("launcher", "release_channel", normalized)


def release_check_is_current(request_token: int, current_token: int,
                             request_channel: str, current_channel: str) -> bool:
    """Reject a late feed response after the channel or request has changed."""
    return request_token == current_token and request_channel == current_channel


def installation_consent_reason(*, consented: bool, installed: bool, candidate_is_current: bool) -> str | None:
    """Require an explicit install/restart choice for a still-current Windows candidate."""
    if not consented:
        return "Confirmez l'installation et le redémarrage de Randopolis pour continuer."
    if not installed:
        return "L'installation automatique est réservée à l'application Windows installée."
    if not candidate_is_current:
        return "Cette mise à jour n'est plus disponible dans cette session."
    return None


def installation_block_reason(
    *,
    ready: bool,
    installing_worlds: bool,
    generation_running: bool,
    generation_loading: bool,
    update_running: bool,
) -> str | None:
    """Explain why handing the app to the installer is unsafe right now."""
    if not ready:
        return "La bibliothèque termine son chargement. Vous pourrez installer la mise à jour ensuite."
    if installing_worlds:
        return "L'installation des APWorlds est en cours. Terminez-la avant de mettre Randopolis à jour."
    if generation_running:
        return "Une génération est en cours. Terminez-la avant de redémarrer Randopolis pour la mise à jour."
    if generation_loading:
        return "La liste des joueurs est en cours de chargement. Réessayez quand elle sera prête."
    if update_running:
        return "Une mise à jour de Randopolis est déjà en cours."
    return None


class ReleaseController:
    version = CURRENT_TAG

    def __init__(self, app: RandopolisLauncher):
        self.app = app
        self.dialog = None
        self.candidate: Candidate | None = None
        self._request = 0
        self._checking = False
        self._results: dict[str, _CheckResult] = {}
        self._limited_until = 0.0
        self._wait_until = 0.0
        self._timer = None
        self._cancel: threading.Event | None = None
        self._handoff_ready = threading.Event()

    def start(self):
        import Utils

        preferences = Utils.persistent_load().get("launcher")
        self.app.release_channel = read_release_channel(preferences)
        if isinstance(preferences, Mapping):
            retry_at = preferences.get("release_retry_at")
            now = time.time()
            # Only the server-requested pause survives a restart. Unsigned local
            # preferences must never be treated as an authenticated release.
            if type(retry_at) in (int, float) and now < retry_at <= now + RateLimitError.MAX_DELAY + 1:
                self._limited_until = time.monotonic() + (retry_at - now)
        self.check(automatic=True)

    def stop(self):
        self._request += 1
        self._stop_timer()
        if self._cancel:
            self._cancel.set()
        self._handoff_ready.set()

    def _stop_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _tick(self, *_):
        self.app.update_wait = max(0, math.ceil(self._wait_until - time.monotonic()))
        if not self.app.update_wait:
            self._stop_timer()
            if self._limited_until and self._wait_until == self._limited_until:
                self._limited_until = 0.0
                self.app.update_state = "ready"
                self.app.update_message = "Vous pouvez relancer la vérification."
        elif self.dialog and self._timer is None:
            from kivy.clock import Clock

            self._timer = Clock.schedule_interval(self._tick, 1)

    def _status(self, state: str, message: str, *, wait_until: float = 0.0):
        self._wait_until = wait_until
        self.app.update_message = message
        self.app.update_state = state
        self._tick()
        if self.dialog:
            self.dialog.busy = self._cancel is not None

    def open(self):
        from kivy.factory import Factory

        if self.app._dialogs or self.app._stopped:
            return
        version = f"Randopolis {self.version}    ·    Archipelago {self.app.version}"
        self.dialog = self.app.dialog("Mises à jour", version)
        self.dialog.ids.actions.add_widget(Factory.ReleaseControls())
        self.dialog.bind(on_dismiss=self._dismissed)
        self._tick()
        if self.app.update_state in ("idle", "manual"):
            self.check()

    def _dismissed(self, dialog):
        self._stop_timer()
        self.dialog = None

    def change_channel(self, channel):
        if self._cancel or self.app._stopped or channel == self.app.release_channel:
            return
        try:
            save_release_channel(channel)
        except OSError:
            self._status("error", "Impossible d'enregistrer ce canal. Vérifiez vos préférences.")
            return
        self.app.release_channel = channel
        self.check()

    def _show_limit(self):
        self.candidate = None
        self.app.update_installable = False
        self._status("error", "Limite de requêtes GitHub atteinte sur les deux canaux.",
                     wait_until=self._limited_until)

    def _rate_limited(self, error: RateLimitError):
        import Utils

        self._limited_until = time.monotonic() + error.retry_after
        self._results.clear()
        try:
            Utils.persistent_store("launcher", "release_retry_at", math.ceil(time.time() + error.retry_after))
        except OSError:
            logging.warning("Could not save GitHub's retry deadline", exc_info=True)
        self._show_limit()

    def check(self, *, automatic=False):
        from kivy.clock import Clock

        # All entries and completions run on the UI thread, including startup,
        # keyboard shortcuts, reopening the dialog and changing channels.
        if self._cancel or self.app._stopped or self._checking:
            return
        channel = self.app.release_channel
        now = time.monotonic()
        if self._limited_until > now:
            self._show_limit()
            return
        result = self._results.get(channel)
        if result and result.expires > now:
            self._show_result(result)
            return
        self._checking = True
        self._request += 1
        token = self._request
        self.candidate = None
        self.app.update_installable = False
        self._status("checking", "Recherche des mises à jour…")

        def worker():
            candidate = None
            installed = False
            error = None
            try:
                import RandopolisFeed
                import RandopolisUpdater

                installed = RandopolisUpdater.installed()
                if installed or not automatic:
                    candidate = RandopolisFeed.check(channel)
            except UpdateError as exc:
                error = exc
            except Exception:
                logging.exception("Could not check Randopolis releases")
                error = UpdateError("Vérification impossible. Vérifiez votre connexion, puis réessayez.")
            Clock.schedule_once(partial(self._checked, token, channel, automatic, installed, candidate, error))

        threading.Thread(target=worker, name="RandopolisReleaseCheck", daemon=True).start()

    def _checked(self, token, channel, automatic, installed, candidate, error, dt):
        if self.app._stopped or token != self._request:
            return
        self._checking = False
        if isinstance(error, RateLimitError):
            # GitHub's limit applies even when the channel has changed meanwhile.
            self._rate_limited(error)
            return
        if automatic and not installed and error is None:
            if self.dialog:
                self.check()  # The user opened the panel during the startup probe.
            else:
                self._status("manual", "Vérifier les versions de Randopolis")
            return
        expires = time.monotonic() + (_ERROR_INTERVAL if error else _CHECK_INTERVAL)
        result = _CheckResult(expires, installed, candidate, str(error) if error else None)
        self._results[channel] = result
        if release_check_is_current(token, self._request, channel, self.app.release_channel):
            self._show_result(result)
        else:
            # Coalesce all intermediate clicks into the last selected channel.
            self.check()

    def _show_result(self, result: _CheckResult):
        candidate = self.candidate = result.candidate
        self.app.update_installable = bool(candidate and result.installed)
        if result.error:
            self._status("error", result.error, wait_until=result.expires)
        elif candidate:
            size = f"{candidate.release.size / (1024 * 1024):.1f}".replace(".", ",")
            message = f"Randopolis {candidate.release.tag}\n{size} Mo à télécharger"
            if not result.installed:
                message = (f"Randopolis {candidate.release.tag} disponible  ·  {size} Mo"
                           "\nEn mode portable, utilisez l'installeur sur GitHub.")
            self._status("available", message, wait_until=0 if result.installed else result.expires)
        else:
            self._status("current", "Aucune version plus récente sur ce canal.", wait_until=result.expires)

    def open_page(self):
        if self._cancel:
            return
        try:
            if webbrowser.open(RELEASES_URL):
                return
        except (OSError, webbrowser.Error):
            logging.exception("Could not open Randopolis releases")
        self._status("error", f"Navigateur indisponible. Ouvrez cette adresse\n{RELEASES_URL}",
                     wait_until=self._wait_until)

    def install(self, *, consented=False):
        from kivy.clock import Clock

        app = self.app
        candidate = self.candidate
        players = app.tools.get("players")
        if self._cancel or app._stopped or not self.dialog or self.dialog is not app._dialogs:
            return
        reason = installation_consent_reason(
            consented=consented,
            installed=app.update_installable,
            candidate_is_current=candidate is not None and app.update_state == "available",
        ) or installation_block_reason(
            ready=app.ready, installing_worlds=app._installing_worlds,
            generation_running=bool(players and players.running),
            generation_loading=bool(players and players.scanning),
            update_running=self._cancel is not None,
        )
        if reason:
            self._status("error", reason)
            return

        cancel = self._cancel = threading.Event()
        self._handoff_ready.clear()
        app.update_progress = 0
        self._status("downloading", "Téléchargement de Randopolis…")
        last_percent = -1

        def progress(received, total):
            nonlocal last_percent
            percent = received * 100 // total
            if percent == last_percent:
                return
            last_percent = percent
            Clock.schedule_once(partial(self._progress, cancel, percent))
            # At 100% the file has been flushed and verified. Do not start Inno
            # while the user can still press Cancel, or if the UI is unresponsive.
            if percent == 100 and not self._handoff_ready.wait(timeout=5):
                cancel.set()

        def worker():
            error = None
            try:
                import RandopolisUpdater

                RandopolisUpdater.install(candidate, progress, cancel)
            except UpdateError as exc:
                error = exc
            except Exception:
                logging.exception("Could not update Randopolis")
                error = "Installation impossible. Vérifiez votre connexion et réessayez."
            Clock.schedule_once(partial(self._finished, cancel, error))

        threading.Thread(target=worker, name="RandopolisUpdateInstall", daemon=True).start()

    def cancel(self):
        if self._cancel and self.app.update_state == "downloading":
            self._cancel.set()
            self._status("canceling", "Annulation du téléchargement…")

    def _progress(self, cancel, percent, dt):
        if self._cancel is not cancel:
            return
        if self.app._stopped or cancel.is_set():
            self._handoff_ready.set()
            return
        self.app.update_progress = percent / 100
        if percent == 100:
            self._status("preparing", "Fichier vérifié. Préparation de l'installation…")
            self._handoff_ready.set()
        else:
            self._status("downloading", f"Téléchargement de Randopolis…  {percent} %")

    def _finished(self, cancel, error, dt):
        if self._cancel is not cancel or self.app._stopped:
            return
        self._cancel = None
        if not error:
            # Inno has confirmed the exact installation and is waiting for us.
            self.app.stop()
        elif isinstance(error, RateLimitError):
            self._rate_limited(error)
        elif cancel.is_set():
            self._status("available", f"Téléchargement annulé. {self.candidate.release.tag} reste disponible.")
        else:
            self._status("error", str(error))
