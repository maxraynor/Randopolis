"""Verify the exact four assets of a Randopolis release after their GitHub artifact round trip."""

import hashlib
import os
import re
import sys
from pathlib import Path


def validate(folder: Path, version: str) -> dict[str, str]:
    if not re.fullmatch(r"(?:[Vv]?\d+\.\d+\.\d+|dev-[a-f0-9]{12})", version):
        raise ValueError("Invalid version")
    filenames = ["Randopolis-Setup-win-x64.exe", f"Randopolis-WebHost-{version}-pterodactyl-linux-amd64.tar.gz"]
    if {p.name for p in folder.iterdir()} != {name + ext for name in filenames for ext in ("", ".sha256")}:
        raise ValueError("Expected the Randopolis installer, WebHost image and their two checksums")
    verified = {}
    for name in filenames:
        binary = folder / name
        checksum = folder / f"{name}.sha256"
        if (not binary.is_file() or not binary.stat().st_size or not checksum.is_file()
                or binary.is_symlink() or checksum.is_symlink()):
            raise ValueError(f"Invalid file {name}")
        with binary.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum.read_text(encoding="utf-8").strip() != f"{digest}  {name}":
            raise ValueError(f"Checksum mismatch for {name}")
        verified[name] = digest
    return verified


if __name__ == "__main__":
    digests = validate(Path(sys.argv[1]), sys.argv[2])
    for filename, sha256 in digests.items():
        print(f"OK  {filename}  {sha256}")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf-8") as summary:
            print("### Paquets vérifiés après téléchargement\n", file=summary)
            for filename, sha256 in digests.items():
                print(f"- `{filename}`  \n  SHA-256 `{sha256}`", file=summary)
