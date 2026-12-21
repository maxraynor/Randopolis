"""Verify the exact four assets of a Randopolis release after their GitHub artifact round trip."""

import hashlib
import re
import sys
from pathlib import Path


def validate(folder: Path, version: str) -> None:
    if not re.fullmatch(r"(?:[Vv]?\d+\.\d+\.\d+|dev-[a-f0-9]{12})", version):
        raise ValueError("Invalid version")
    filenames = ["Randopolis-Setup-win-x64.exe", f"Randopolis-WebHost-{version}-pterodactyl-linux-amd64.tar.gz"]
    if {p.name for p in folder.iterdir()} != {name + ext for name in filenames for ext in ("", ".sha256")}:
        raise ValueError("Expected the Randopolis installer, WebHost image and their two checksums")
    for name in filenames:
        binary = folder / name
        checksum = folder / f"{name}.sha256"
        if not binary.is_file() or binary.is_symlink() or checksum.is_symlink() or not binary.stat().st_size:
            raise ValueError(f"Invalid file {name}")
        with binary.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum.read_text(encoding="utf-8").strip() != f"{digest}  {name}":
            raise ValueError(f"Checksum mismatch for {name}")
        print(f"OK  {name}  {digest}")


if __name__ == "__main__":
    validate(Path(sys.argv[1]), sys.argv[2])
