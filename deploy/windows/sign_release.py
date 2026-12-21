"""Offline publisher utility. Run with python -m deploy.windows.sign_release --help."""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import os
import sys
from pathlib import Path

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from RandopolisRelease import (
    INSTALLER,
    MAX_PROOF,
    MAX_SIZE,
    Release,
    UpdateError,
    authenticate,
    channel_for,
    read_public_key,
)

_REPO = Path(__file__).resolve().parents[2]
_LOCAL = b"Randopolis DEV DPAPI v1\n"


def _private_path(path: Path) -> Path:
    path = path.expanduser().resolve()
    if path.is_relative_to(_REPO) or path.suffix != ".rpkey":
        raise ValueError("Choisissez un fichier .rpkey en dehors du dépôt.")
    return path


def _password() -> bytes:
    if not sys.stdin.isatty():
        raise ValueError("Saisissez la phrase secrète dans un terminal interactif.")
    return getpass.getpass("Phrase secrète de la clé de signature : ").encode("utf-8")


def create_key(path: Path, local_test: bool) -> None:
    """Keep signing material outside the checkout, never in the build output."""
    path = _private_path(path)
    public = path.with_suffix(".pub")
    if public.exists() or path.exists():
        raise ValueError("Une clé existe déjà à cet emplacement.")
    key = Ed25519PrivateKey.generate()
    if local_test:
        import pywintypes
        import win32crypt
        # Current user only, no machine-wide protection. No interaction required for local QA.
        try:
            raw = key.private_bytes_raw()
            sealed = _LOCAL + win32crypt.CryptProtectData(raw, "Randopolis DEV", None, None, None, 1)
        except pywintypes.error as exc:
            raise ValueError("Impossible de protéger la clé de test sous ce compte Windows.") from exc
    else:
        password = _password()
        if len(password) < 16 or getpass.getpass("Confirmez la phrase : ").encode("utf-8") != password:
            raise ValueError("Utilisez une phrase longue et identique aux deux saisies (16 caractères minimum).")
        sealed = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                   serialization.BestAvailableEncryption(password))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as output:
        output.write(sealed)
    with public.open("xb") as output:
        output.write(b"ed25519 " + key.public_key().public_bytes_raw().hex().encode("ascii") + b"\n")
    sys.stdout.write(f"Clé publique à utiliser pour la compilation : {public}\n")


def _load_key(path: Path) -> Ed25519PrivateKey:
    data = _private_path(path).read_bytes()
    if data.startswith(_LOCAL):
        import pywintypes
        import win32crypt
        try:
            raw = win32crypt.CryptUnprotectData(data[len(_LOCAL):], None, None, None, 1)[1]
        except pywintypes.error as exc:
            raise ValueError("Clé de test illisible avec ce compte Windows.") from exc
        key = Ed25519PrivateKey.from_private_bytes(raw)
        sys.stderr.write("Clé locale de test. Ne diffusez pas ce paquet comme version officielle.\n")
    else:
        try:
            key = serialization.load_pem_private_key(data, password=_password())
        except (TypeError, ValueError, UnsupportedAlgorithm) as exc:
            raise ValueError("Format de clé chiffrée ou phrase secrète incorrecte.") from exc
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("Clé de signature Ed25519 requise.")
    if key.public_key().public_bytes_raw() != read_public_key(path.with_suffix(".pub")):
        raise ValueError("Les clés privée et publique ne correspondent pas.")
    return key


def _installer_version(path: Path) -> str:
    """Read version resources without running the installer."""
    import win32api
    try:
        language, page = win32api.GetFileVersionInfo(str(path), r"\VarFileInfo\Translation")[0]
        root = fr"\StringFileInfo\{language:04x}{page:04x}"
        product = win32api.GetFileVersionInfo(str(path), root + r"\ProductName")
        version = win32api.GetFileVersionInfo(str(path), root + r"\ProductVersion")
    except (win32api.error, IndexError, TypeError) as exc:
        raise ValueError("Impossible de lire la version Windows de cet installeur.") from exc
    if not product or product.strip() != "Randopolis" or not version:
        raise ValueError("Cet exécutable n'est pas un installeur Randopolis.")
    return version.strip()


def describe(path: Path, tag: str) -> Release:
    channel = channel_for(tag)
    if path.name != INSTALLER or not path.is_file() or path.is_symlink():
        raise ValueError(f"Fichier attendu : {INSTALLER}")
    if _installer_version(path) != tag:
        raise ValueError("Le tag demandé diffère de la version compilée dans l'installeur.")
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if not 0 < size <= MAX_SIZE:
            raise ValueError("Taille de l'installeur incorrecte.")
        return Release(tag, channel, size, hashlib.file_digest(stream, "sha256").hexdigest())


def sign(path: Path, tag: str, private: Path) -> None:
    release = describe(path, tag)
    key = _load_key(private)
    message = release.message()
    proof = message + base64.b64encode(key.sign(message)) + b"\n"
    if authenticate(proof, key.public_key().public_bytes_raw()) != release:
        raise UpdateError("Échec du contrôle de la signature.")
    with path.with_name(INSTALLER + ".sig").open("xb") as output:
        output.write(proof)


def verify(path: Path, tag: str, public: Path) -> None:
    with path.with_name(INSTALLER + ".sig").open("rb") as stream:
        verified = authenticate(stream.read(MAX_PROOF + 1), read_public_key(public))
    if verified != describe(path, tag):
        raise UpdateError("La signature ne correspond pas à cet installeur et à ce tag.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Signature locale des versions de Randopolis pour Windows x64.")
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="Créer une clé chiffrée hors du dépôt et son fichier .pub.")
    init.add_argument("--key", type=Path, required=True, help="Nouveau fichier privé .rpkey")
    init.add_argument("--local-test", action="store_true", help="Clé DEV liée au compte Windows de cette machine.")
    for action, help_text in (("sign", "Signer la version testée."),
                              ("verify", "Vérifier l'installeur et sa signature.")):
        command = commands.add_parser(action, help=help_text)
        command.add_argument("installer", type=Path)
        command.add_argument("--tag", required=True, help="Tag GitHub exact, par exemple V1.1.0 ou V1.1.0-beta.2")
        command.add_argument("--key" if action == "sign" else "--public", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "init":
            create_key(args.key, args.local_test)
        elif args.action == "sign":
            sign(args.installer, args.tag, args.key)
            sys.stdout.write(f"Signature créée pour {args.tag} : {INSTALLER}.sig\n")
        else:
            verify(args.installer, args.tag, args.public)
            sys.stdout.write(f"Version {args.tag} et installeur vérifiés.\n")
    except ImportError:
        parser.exit(1, "La signature locale demande Python sous Windows et pywin32.\n")
    except (OSError, ValueError, UpdateError) as error:
        parser.exit(1, f"Erreur : {error}\n")


if __name__ == "__main__":
    main()
