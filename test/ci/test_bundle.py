import hashlib
import tempfile
import unittest
from pathlib import Path

from .bundle import validate


class TestBundle(unittest.TestCase):
    def test_assets_and_digests_must_match_the_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("Randopolis-Setup-win-x64.exe", "Randopolis-WebHost-V1.2.3-pterodactyl-linux-amd64.tar.gz"):
                data = name.encode()
                (folder / name).write_bytes(data)
                (folder / (name + ".sha256")).write_text(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
            verified = validate(folder, "V1.2.3")
            self.assertEqual(len(verified), 2)
            for name, digest in verified.items():
                self.assertEqual(digest, hashlib.sha256(name.encode()).hexdigest())
            with self.assertRaises(ValueError):
                validate(folder, "V1.2.4")
            extra = folder / "Setup Archipelago.exe"
            extra.touch()
            with self.assertRaises(ValueError):
                validate(folder, "V1.2.3")
            extra.unlink()
            (folder / "Randopolis-Setup-win-x64.exe").write_bytes(b"unexpected change")
            with self.assertRaises(ValueError):
                validate(folder, "V1.2.3")
