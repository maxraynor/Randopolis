"""Exercise the image's copy routine on disposable directories, without Docker or a live server."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy.pterodactyl import sync_application as sync


class TestServerVolume(unittest.TestCase):
    def setUp(self) -> None:
        workdir = tempfile.TemporaryDirectory()
        self.addCleanup(workdir.cleanup)
        base = Path(workdir.name)
        self.image = base / "image"
        self.volume = base / "volume"
        self.manifest = base / "files.txt"
        self.image.mkdir()
        self.volume.mkdir()
        (self.image / ".randopolis-revision").write_text("current\n")
        (self.volume / ".randopolis-revision").write_text("previous\n")
        (self.image / "WebHost.py").write_text("current")
        (self.volume / "WebHost.py").write_text("previous")

    def install(self, *additional: str) -> None:
        self.manifest.write_text("\n".join([".randopolis-revision", "WebHost.py", *additional]))
        sync.sync_application(self.image, self.volume, self.manifest)

    def test_existing_data_is_preserved_and_update_is_repeatable(self) -> None:
        data = ["ap.db3", "uploads/seed.zip", "custom_worlds/demo.apworld", "config.yaml", "ptero_launcher.py"]
        for filename in data:
            path = self.volume / filename
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"keep")
        for _ in range(2):
            self.install()
            self.assertEqual((self.volume / "WebHost.py").read_text(), "current")
            self.assertEqual((self.volume / ".randopolis-revision").read_text(), "current\n")
            for filename in data:
                self.assertEqual((self.volume / filename).read_bytes(), b"keep")

    def test_invalid_manifest_is_rejected_before_copy(self) -> None:
        for invalid in ("../escape", "/absolute", "ap.db3", "ap.db3-wal", "custom_worlds/mod.apworld",
                        "config.yaml", "host.yaml", "uploads/data", "missing.py"):
            with self.subTest(path=invalid), self.assertRaises(RuntimeError):
                self.install(invalid)
            self.assertEqual((self.volume / "WebHost.py").read_text(), "previous")
            self.assertEqual((self.volume / ".randopolis-revision").read_text(), "previous\n")

    def test_failed_copy_keeps_old_marker_and_can_resume(self) -> None:
        with patch("deploy.pterodactyl.sync_application.shutil.copy2", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                self.install()
        self.assertEqual((self.volume / ".randopolis-revision").read_text(), "previous\n")
        self.assertEqual({p.name for p in self.volume.iterdir()}, {"WebHost.py", ".randopolis-revision"})
        self.install()
        self.assertEqual((self.volume / ".randopolis-revision").read_text(), "current\n")

    def test_symbolic_link_to_another_directory_aborts_upgrade(self) -> None:
        outside = self.volume.parent / "other"
        outside.mkdir()
        (self.image / "lib").mkdir()
        (self.image / "lib/module.py").write_text("new")
        try:
            (self.volume / "lib").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks are unavailable")
        with self.assertRaises(RuntimeError):
            self.install("lib/module.py")
        self.assertFalse((outside / "module.py").exists())
        self.assertEqual((self.volume / "WebHost.py").read_text(), "previous")
