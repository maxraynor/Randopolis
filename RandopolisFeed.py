"""Secure, read-only discovery and download of Randopolis GitHub releases.

This module deliberately has no Kivy dependency.  Its public functions are
intended to run on a worker thread; callers can report progress and request
cancellation while an installer is being streamed.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from RandopolisRelease import (
    CURRENT_TAG,
    INSTALLER,
    MAX_PROOF,
    MAX_SIZE,
    RateLimitError,
    Release,
    UpdateError,
    channel_for,
    verify_proof,
    version_key,
)

_OWNER = "maxraynor"
_REPOSITORY = "Randopolis"
_API_ROOT = f"https://api.github.com/repos/{_OWNER}/{_REPOSITORY}/releases"
_API_VERSION = "2022-11-28"
_TIMEOUT_SECONDS = 8
_JSON_LIMIT = 4 * 1024 * 1024
_PAGE_SIZE = 100
_MAX_RELEASE_PAGES = 10
_CHUNK_SIZE = 64 * 1024
_RATE_LIMIT_FALLBACK_SECONDS = 60
_RATE_LIMIT_BODY_LIMIT = 4096
_RATE_LIMIT_BODY_MARKERS = (
    "secondary rate limit",
    "api rate limit exceeded",
    "abuse detection mechanism",
)
_SAFE_REDIRECT_HOSTS = frozenset(
    {
        "api.github.com",
        "github.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }
)


@dataclass(frozen=True)
class Candidate:
    """A release whose detached proof has already been checked."""

    release: Release
    proof: bytes


def _validate_https_url(url: str) -> None:
    """Reject non-HTTPS, credentialed, nonstandard-port, or foreign URLs."""
    try:
        parsed = urllib.parse.urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except (TypeError, ValueError):
        raise UpdateError("L'adresse du serveur GitHub est invalide.") from None

    if (
        parsed.scheme != "https"
        or hostname not in _SAFE_REDIRECT_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.fragment
    ):
        raise UpdateError("L'adresse du serveur GitHub est invalide.")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow only HTTPS redirects to the small set of GitHub download hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_https_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def _numeric_header(headers, name: str) -> int | None:
    """Read GitHub's nonnegative decimal seconds, timestamps and counts."""
    value = headers.get(name) if headers is not None else None
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or not value.isascii() or not value.isdecimal():
        return None
    # Twelve digits already exceed any useful reset timestamp. Bound the
    # integer conversion even for a malformed header containing many digits.
    digits = value.lstrip("0") or "0"
    return int(digits) if len(digits) <= 12 else 10**12


def _body_indicates_github_rate_limit(error: urllib.error.HTTPError) -> bool:
    """Inspect only a small JSON error body for GitHub's documented limit text."""
    try:
        body = error.read(_RATE_LIMIT_BODY_LIMIT)
        if not isinstance(body, bytes):
            return False
        data = json.loads(body.decode("utf-8"))
    except (OSError, EOFError, http.client.HTTPException, UnicodeDecodeError, ValueError, RecursionError):
        return False
    if not isinstance(data, dict) or not isinstance(data.get("message"), str):
        return False
    message = data["message"].casefold()
    return any(marker in message for marker in _RATE_LIMIT_BODY_MARKERS)


def _http_error(error: urllib.error.HTTPError) -> UpdateError:
    """Map GitHub HTTP statuses to safe, useful updater errors."""
    status = error.code
    if status in (403, 429):
        delay = _numeric_header(error.headers, "Retry-After")
        exhausted = _numeric_header(error.headers, "X-RateLimit-Remaining") == 0
        if status == 403 and delay is None and not exhausted and not _body_indicates_github_rate_limit(error):
            return UpdateError("GitHub a refusé l'accès aux versions Randopolis (HTTP 403).")
        if exhausted:
            reset = _numeric_header(error.headers, "X-RateLimit-Reset")
            if reset is not None:
                delay = max(delay or 0, reset - int(time.time()))
        return RateLimitError(delay or _RATE_LIMIT_FALLBACK_SECONDS)
    if status == 404:
        return UpdateError("GitHub ne trouve pas les versions Randopolis (HTTP 404).")
    if isinstance(status, int) and 500 <= status <= 599:
        return UpdateError(f"GitHub rencontre un problème temporaire (HTTP {status}). Réessayez plus tard.")
    return UpdateError(f"GitHub a refusé la vérification des versions Randopolis (HTTP {status}).")


def _request(url: str, accept: str):
    """Open a bounded-timeout request using only public GitHub endpoints."""
    _validate_https_url(url)
    headers = {
        "Accept": accept,
        "User-Agent": "Randopolis-Updater/1.0",
        "X-GitHub-Api-Version": _API_VERSION,
    }
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        response = _OPENER.open(request, timeout=_TIMEOUT_SECONDS)
        _validate_https_url(response.geturl())
        return response
    except urllib.error.HTTPError as error:
        try:
            raise _http_error(error) from None
        finally:
            with suppress(OSError):
                error.close()
    except (http.client.HTTPException, OSError, ValueError):
        raise UpdateError("Impossible de joindre les versions Randopolis sur GitHub.") from None


def _read_limited(response, limit: int) -> bytes:
    chunks: list[bytes] = []
    received = 0
    while True:
        try:
            chunk = response.read(min(_CHUNK_SIZE, limit - received + 1))
        except (OSError, EOFError, http.client.HTTPException):
            raise UpdateError("La réponse GitHub n'a pas pu être lue.") from None
        if not chunk:
            return b"".join(chunks)
        if not isinstance(chunk, bytes):
            raise UpdateError("La réponse GitHub a un format invalide.")
        received += len(chunk)
        if received > limit:
            raise UpdateError("La réponse GitHub dépasse la taille autorisée.")
        chunks.append(chunk)


def _content_length(response) -> int | None:
    headers = getattr(response, "headers", None)
    raw = headers.get("Content-Length") if headers is not None else None
    if raw is None:
        return None
    try:
        if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
            raise ValueError
        return int(raw)
    except ValueError:
        raise UpdateError("La taille annoncée par GitHub est invalide.") from None


def _json_request(url: str):
    try:
        with _request(url, "application/vnd.github+json") as response:
            declared_size = _content_length(response)
            if declared_size is not None and declared_size > _JSON_LIMIT:
                raise UpdateError("La réponse GitHub dépasse la taille autorisée.")
            raw = _read_limited(response, _JSON_LIMIT)
    except (OSError, EOFError, http.client.HTTPException):
        raise UpdateError("Impossible de consulter les versions Randopolis sur GitHub.") from None

    def reject_duplicate_keys(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("Clé JSON dupliquée.")
            value[key] = item
        return value

    def reject_constant(_value):
        raise ValueError("Constante JSON non standard.")

    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise UpdateError("GitHub a renvoyé des informations de version invalides.") from None


def _release_records(channel: str) -> list[dict]:
    if channel == "stable":
        record = _json_request(f"{_API_ROOT}/latest")
        if not isinstance(record, dict):
            raise UpdateError("GitHub a renvoyé une version stable invalide.")
        return [record]

    records: list[dict] = []
    for page in range(1, _MAX_RELEASE_PAGES + 2):
        url = f"{_API_ROOT}?per_page={_PAGE_SIZE}&page={page}"
        batch = _json_request(url)
        if not isinstance(batch, list) or len(batch) > _PAGE_SIZE:
            raise UpdateError("GitHub a renvoyé une liste de versions invalide.")
        if not all(isinstance(item, dict) for item in batch):
            raise UpdateError("GitHub a renvoyé une liste de versions invalide.")
        if page > _MAX_RELEASE_PAGES:
            if batch:
                raise UpdateError("La liste des versions Randopolis dépasse la limite autorisée.")
            return records
        records.extend(batch)
        if len(batch) < _PAGE_SIZE:
            return records

    raise UpdateError("La liste des versions Randopolis dépasse la limite autorisée.")


def _newer_releases(records: list[dict], channel: str) -> list[tuple[tuple[int, ...], dict, str]]:
    current_key = version_key(CURRENT_TAG)
    candidates: list[tuple[tuple[int, ...], dict, str]] = []
    for record in records:
        draft = record.get("draft")
        if type(draft) is not bool:
            raise UpdateError("GitHub a renvoyé des informations de publication invalides.")
        if draft:
            continue

        tag = record.get("tag_name")
        try:
            key = version_key(tag)
        except ValueError:
            if channel == "beta":
                continue
            raise UpdateError("GitHub a publié un tag de version invalide.") from None

        # Older and current releases need no signature asset.  This keeps
        # legacy releases such as V1.0.0 from blocking a newer valid update.
        if key <= current_key:
            continue

        actual_channel = channel_for(tag)
        prerelease = record.get("prerelease")
        if type(prerelease) is not bool or prerelease != (actual_channel == "beta"):
            raise UpdateError("Le canal GitHub ne correspond pas au tag de version.")
        if channel == "stable" and actual_channel != "stable":
            raise UpdateError("GitHub a renvoyé une version stable incohérente.")
        candidates.append((key, record, actual_channel))
    return candidates


def _expected_asset_url(tag: str, name: str) -> str:
    encoded_tag = urllib.parse.quote(tag, safe="")
    encoded_name = urllib.parse.quote(name, safe="")
    return f"https://github.com/{_OWNER}/{_REPOSITORY}/releases/download/{encoded_tag}/{encoded_name}"


def _asset_url(record: dict, name: str, maximum_size: int) -> tuple[str, int]:
    assets = record.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("La publication GitHub ne contient pas les fichiers attendus.")
    matches = [asset for asset in assets if isinstance(asset, dict) and asset.get("name") == name]
    if len(matches) != 1:
        raise UpdateError("La publication GitHub ne contient pas un fichier attendu unique.")

    asset = matches[0]
    size = asset.get("size")
    if type(size) is not int or size < 1 or size > maximum_size:
        raise UpdateError("La taille d'un fichier de publication est invalide.")
    if asset.get("state") != "uploaded":
        raise UpdateError("Un fichier de publication GitHub n'est pas disponible.")
    expected_url = _expected_asset_url(record["tag_name"], name)
    if asset.get("browser_download_url") != expected_url:
        raise UpdateError("L'adresse d'un fichier de publication GitHub est invalide.")
    return expected_url, size


def _download_bytes(url: str, maximum_size: int, expected_size: int) -> bytes:
    try:
        with _request(url, "application/octet-stream") as response:
            declared_size = _content_length(response)
            if declared_size is not None and declared_size != expected_size:
                raise UpdateError("La taille annoncée par GitHub ne correspond pas à la publication.")
            body = _read_limited(response, min(maximum_size, expected_size))
    except (OSError, EOFError, http.client.HTTPException):
        raise UpdateError("Impossible de télécharger un fichier de publication GitHub.") from None
    if len(body) != expected_size:
        raise UpdateError("La taille téléchargée ne correspond pas à la publication.")
    return body


def _candidate_from_record(record: dict, actual_channel: str) -> Candidate:
    tag = record["tag_name"]
    proof_name = f"{INSTALLER}.sig"
    proof_url, proof_size = _asset_url(record, proof_name, MAX_PROOF)
    _, installer_size = _asset_url(record, INSTALLER, MAX_SIZE)
    proof = _download_bytes(proof_url, MAX_PROOF, proof_size)
    release = verify_proof(proof, tag, actual_channel)

    if release.size != installer_size:
        raise UpdateError("La preuve ne correspond pas aux fichiers de publication GitHub.")
    return Candidate(release=release, proof=proof)


def check(channel: str) -> Candidate | None:
    """Return the newest verified release for ``stable`` or ``beta``."""
    if channel not in ("stable", "beta"):
        raise UpdateError("Canal de mise à jour invalide.")

    records = _release_records(channel)
    newer = _newer_releases(records, channel)
    if not newer:
        return None

    newer.sort(key=lambda item: item[0], reverse=True)
    newest_key = newer[0][0]
    top = [candidate for candidate in newer if candidate[0] == newest_key]
    if len(top) != 1:
        raise UpdateError("GitHub a publié plusieurs versions identiques.")

    # Validate only the highest version.  If it is incomplete or has a bad
    # proof, fail closed instead of silently falling back to an older release.
    _, record, actual_channel = top[0]
    return _candidate_from_record(record, actual_channel)


def _check_cancel(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise UpdateError("Téléchargement annulé.")


def download(
    candidate: Candidate,
    directory: Path,
    progress: Callable[[int, int], None],
    cancel: threading.Event,
) -> Path:
    """Report 100% exactly once, after size, hash and disk flush succeed."""
    _check_cancel(cancel)
    verified = verify_proof(candidate.proof, candidate.release.tag, candidate.release.channel)
    if verified != candidate.release:
        raise UpdateError("La version téléchargée ne correspond pas à sa preuve.")

    try:
        output_dir = Path(directory)
        if output_dir.is_symlink() or output_dir.is_junction() or not output_dir.is_dir():
            raise UpdateError("Le dossier de téléchargement doit déjà exister.")
        if next(output_dir.iterdir(), None) is not None:
            raise UpdateError("Le dossier de téléchargement doit être vide.")
    except (OSError, TypeError, ValueError):
        raise UpdateError("Le dossier de téléchargement est invalide.") from None

    url = _expected_asset_url(verified.tag, INSTALLER)
    output_path = output_dir / INSTALLER
    try:
        out = open(output_path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600))
    except OSError:
        raise UpdateError("Impossible de créer le fichier d'installation Randopolis.") from None

    succeeded = False
    try:
        with out:
            progress(0, verified.size)
            _check_cancel(cancel)
            digest = hashlib.sha256()
            received = 0
            with _request(url, "application/octet-stream") as response:
                declared_size = _content_length(response)
                if declared_size is not None and declared_size != verified.size:
                    raise UpdateError("La taille annoncée par GitHub ne correspond pas à la signature.")
                while True:
                    _check_cancel(cancel)
                    remaining = verified.size - received
                    chunk = response.read(min(_CHUNK_SIZE, remaining + 1))
                    if not chunk:
                        break
                    if len(chunk) > remaining:
                        raise UpdateError("Le fichier téléchargé dépasse la taille autorisée.")
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    if received < verified.size:
                        progress(received, verified.size)
            _check_cancel(cancel)

            if received != verified.size:
                raise UpdateError("Le fichier téléchargé est incomplet.")
            if digest.hexdigest() != verified.sha256:
                raise UpdateError("Le fichier téléchargé ne correspond pas à la signature.")
            out.flush()
            os.fsync(out.fileno())

        progress(received, verified.size)
        _check_cancel(cancel)
        succeeded = True
        return output_path
    except (OSError, EOFError, http.client.HTTPException):
        raise UpdateError("Le téléchargement de l'installateur Randopolis a échoué.") from None
    finally:
        if not succeeded:
            with suppress(OSError):
                output_path.unlink(missing_ok=True)

