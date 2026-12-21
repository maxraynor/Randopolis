"""Version and trust boundary shared by the Windows kiosk and offline release tool."""

from __future__ import annotations

import base64
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

if sys.platform == "win32" and getattr(sys, "frozen", False):
    # cx_Freeze writes these constants at build time. Never load a verification
    # key from a release, a user preference, the working directory or the network.
    from BUILD_CONSTANTS import RANDOPOLIS_PIN as _PIN  # type: ignore[import-not-found]
    from BUILD_CONSTANTS import RANDOPOLIS_TAG as CURRENT_TAG
else:
    CURRENT_TAG = "V1.1.0-beta.2"
    _PIN = ""

INSTALLER = "Randopolis-Setup-win-x64.exe"
MAX_SIZE = 512 * 1024 * 1024
MAX_PROOF = 4096
_NUMBER = r"(0|[1-9][0-9]{0,8})"
_TAG = re.compile(rf"V{_NUMBER}\.{_NUMBER}\.{_NUMBER}(?:-beta\.([1-9][0-9]{{0,8}}))?")
_BAD_PROOF = "Signature absente ou invalide. Mise à jour bloquée."


class UpdateError(Exception):
    """A safe, user-facing explanation of why the update could not continue."""


class RateLimitError(UpdateError):
    """GitHub temporarily blocked update checks; ``retry_after`` is bounded seconds."""

    MAX_DELAY = 24 * 60 * 60

    def __init__(self, retry_after: int):
        if type(retry_after) is not int or retry_after < 1:
            raise ValueError("retry_after doit être un nombre positif de secondes.")
        self.retry_after = min(retry_after, self.MAX_DELAY)
        super().__init__(
            "GitHub limite temporairement les vérifications. "
            "Réessayez après le délai indiqué."
        )


def version_key(tag: str) -> tuple[int, ...]:
    """Sort beta.10 after beta.2, and the final version after every beta."""
    match = _TAG.fullmatch(tag) if isinstance(tag, str) else None
    if not match:
        raise ValueError("Tag attendu au format V1.2.3 ou V1.2.3-beta.1.")
    major, minor, patch, beta = match.groups()
    return int(major), int(minor), int(patch), int(beta is None), int(beta or 0)


def channel_for(tag: str) -> str:
    return "stable" if version_key(tag)[3] else "beta"


def read_public_key(path: Path) -> bytes:
    """Only accept the public file format, never the contents of a private key."""
    data = path.read_bytes()
    if not re.fullmatch(rb"ed25519 [0-9a-f]{64}\r?\n?", data):
        raise ValueError("Fichier de clé publique Randopolis incorrect.")
    return bytes.fromhex(data[8:].decode("ascii"))


@dataclass(frozen=True)
class Release:
    tag: str
    channel: str
    size: int
    sha256: str

    def message(self) -> bytes:
        """One strictly formatted UTF-8 line, including its terminating LF."""
        if self.channel != channel_for(self.tag):
            raise ValueError("Canal incompatible avec le tag.")
        if type(self.size) is not int or not 0 < self.size <= MAX_SIZE:
            raise ValueError("Taille de l'installeur incorrecte.")
        if not isinstance(self.sha256, str) or not re.fullmatch("[0-9a-f]{64}", self.sha256):
            raise ValueError("Empreinte SHA-256 incorrecte.")
        fields = {
            "format": "randopolis/windows-x64/v1",
            "file": INSTALLER,
            "tag": self.tag,
            "channel": self.channel,
            "size": self.size,
            "sha256": self.sha256,
        }
        return (json.dumps(fields, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def authenticate(proof: bytes, public_key: bytes) -> Release:
    """Verify exact bytes before parsing. The second line is a detached Ed25519 signature."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not isinstance(proof, bytes) or not 0 < len(proof) <= MAX_PROOF:
        raise UpdateError(_BAD_PROOF)
    try:
        line, encoded, end = proof.split(b"\n")
        signature = base64.b64decode(encoded, validate=True)
        if end or len(signature) != 64 or base64.b64encode(signature) != encoded:
            raise ValueError
        message = line + b"\n"
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
        data = json.loads(message)
        release = Release(data["tag"], data["channel"], data["size"], data["sha256"])
        # Also binds the file name, schema, product and platform, and rejects
        # ambiguous encodings such as repeated keys or extra unsigned fields.
        if message != release.message():
            raise ValueError
    except (InvalidSignature, ValueError, TypeError, KeyError, RecursionError) as error:
        raise UpdateError(_BAD_PROOF) from error
    return release


def verify_proof(proof: bytes, tag: str, channel: str) -> Release:
    """Verify an update against the key and version embedded in this specific build."""
    if not _PIN:
        raise UpdateError("Cette compilation ne contient pas de clé de mise à jour.")
    release = authenticate(proof, bytes.fromhex(_PIN))
    if (release.tag, release.channel) != (tag, channel):
        raise UpdateError("La signature ne correspond pas à la version ou au canal GitHub.")
    if version_key(release.tag) <= version_key(CURRENT_TAG):
        raise UpdateError("Cette version n'est pas plus récente que la version installée.")
    return release
