"""Exercise the path from GitHub metadata through a signed download, without executing a setup."""

import base64
import hashlib
import io
import json
import os
import tempfile
import threading

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import RandopolisFeed
import RandopolisHandoff
import RandopolisRelease
import RandopolisUpdater
from RandopolisRelease import INSTALLER, Release, UpdateError


@pytest.fixture
def publication(tmp_path, monkeypatch):
    private = Ed25519PrivateKey.generate()
    monkeypatch.setattr(RandopolisRelease, "_PIN", private.public_key().public_bytes_raw().hex())
    monkeypatch.setattr(RandopolisFeed, "CURRENT_TAG", "V1.0.0")
    monkeypatch.setattr(RandopolisRelease, "CURRENT_TAG", "V1.0.0")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    data = b"installer sample" * 8000
    release = Release("V1.1.0-beta.2", "beta", len(data), hashlib.sha256(data).hexdigest())
    payload = release.message()
    proof = payload + base64.b64encode(private.sign(payload)) + b"\n"
    assets = {INSTALLER: data, INSTALLER + ".sig": proof}
    base = f"https://github.com/maxraynor/Randopolis/releases/download/{release.tag}/"
    record = {
        "tag_name": release.tag, "draft": False, "prerelease": True,
        "assets": [{"name": name, "browser_download_url": base + name, "size": len(value), "state": "uploaded"}
                   for name, value in assets.items()],
    }

    def request(url, accept):
        if url.startswith("https://api.github.com/repos/maxraynor/Randopolis/releases?"):
            content = json.dumps([record]).encode()
        else:
            assert url.startswith(base)
            content = assets[url.removeprefix(base)]
        response = io.BytesIO(content)
        response.headers = {"Content-Length": str(len(content))}
        return response

    launched = []
    monkeypatch.setattr(RandopolisFeed, "_request", request)
    monkeypatch.setattr(RandopolisHandoff, "installed", lambda: True)
    monkeypatch.setattr(RandopolisHandoff, "check_idle", lambda: None)
    monkeypatch.setattr(RandopolisHandoff, "launch_installer", lambda path, version: launched.append((path, version)))
    candidate = RandopolisFeed.check("beta")
    assert candidate and candidate.release == release
    return candidate, assets, launched


def test_authenticated_handoff(publication, tmp_path):
    candidate, assets, launched = publication
    updates = []
    RandopolisUpdater.install(candidate, lambda n, total: updates.append((n, total)), threading.Event())
    assert len(launched) == 1
    path, release = launched[0]
    assert release == candidate.release
    assert path.parent.parent == tmp_path
    assert path.read_bytes() == assets[INSTALLER]
    assert updates[-1] == (release.size, release.size)
    assert updates.count(updates[-1]) == 1


def test_running_client_blocks_before_download(publication, tmp_path, monkeypatch):
    def reject():
        raise UpdateError("Un client est ouvert.")

    candidate, _, launched = publication
    monkeypatch.setattr(RandopolisHandoff, "check_idle", reject)
    monkeypatch.setattr(RandopolisFeed, "_request", lambda *_: pytest.fail("No download while busy"))
    with pytest.raises(UpdateError, match="client"):
        RandopolisUpdater.install(candidate, lambda *_: None, threading.Event())
    assert not launched
    assert not list(tmp_path.iterdir())


def test_cleanup_only_removes_stale_staged_installers(publication, tmp_path):
    prefix = RandopolisHandoff.UPDATE_STAGE_PREFIX
    stale = tmp_path / (prefix + "12345678")
    active = tmp_path / (prefix + "abcdefgh")
    other = tmp_path / "other-directory"
    for folder in (stale, active, other):
        folder.mkdir()
        (folder / INSTALLER).write_bytes(b"fixture")
    (stale / "keep.txt").write_text("unrelated", encoding="utf-8")
    for folder in (stale, other):
        os.utime(folder, (10, 10))
    assert RandopolisUpdater.installed()
    assert not (stale / INSTALLER).exists()
    assert (stale / "keep.txt").is_file()
    assert (active / INSTALLER).is_file()
    assert (other / INSTALLER).is_file()


@pytest.mark.parametrize("reason", ["portable", "busy", "corrupt", "cancel", "late-cancel", "rejected"])
def test_rejected_updates_leave_no_installer(publication, tmp_path, monkeypatch, reason):
    candidate, assets, launched = publication
    cancel = threading.Event()
    if reason == "portable":
        monkeypatch.setattr(RandopolisHandoff, "installed", lambda: False)
    elif reason == "busy":
        lock = threading.Lock()
        lock.acquire()
        monkeypatch.setattr(RandopolisUpdater, "_install_lock", lock)
    elif reason == "corrupt":
        assets[INSTALLER] = b"X" + assets[INSTALLER][1:]
    elif reason == "cancel":
        cancel.set()
    elif reason == "rejected":
        def busy(path, release):
            raise UpdateError("Un client est ouvert.")
        monkeypatch.setattr(RandopolisHandoff, "launch_installer", busy)

    def progress(downloaded, total):
        if reason == "late-cancel" and downloaded == total:
            cancel.set()

    with pytest.raises(UpdateError):
        RandopolisUpdater.install(candidate, progress, cancel)
    assert not launched
    assert not list(tmp_path.iterdir())
