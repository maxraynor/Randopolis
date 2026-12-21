import base64
import hashlib
import sys
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import RandopolisRelease
from deploy.windows import sign_release
from RandopolisRelease import INSTALLER, Release, UpdateError, authenticate, channel_for, verify_proof, version_key


@pytest.fixture
def signer(monkeypatch):
    private = Ed25519PrivateKey.generate()
    monkeypatch.setattr(RandopolisRelease, "_PIN", private.public_key().public_bytes_raw().hex())
    monkeypatch.setattr(RandopolisRelease, "CURRENT_TAG", "V1.0.0")
    return private


def _proof(key, body):
    return body + base64.b64encode(key.sign(body)) + b"\n"


def test_version_order():
    tags = ["V1.0.0", "V1.0.1-beta.1", "V1.0.1-beta.2", "V1.0.1-beta.10", "V1.0.1", "V1.2.0", "V1.10.0"]
    assert sorted(tags, key=version_key) == tags
    assert channel_for(tags[0]) == "stable"
    assert channel_for(tags[2]) == "beta"


@pytest.mark.parametrize("tag", [
    "1.1.0", "v1.1.0", "V01.01.01", "V1.1", "V1.1.0-beta.0", "V1.1.0-beta.01", "V1.0.0-rc.1",
    "V1.2.3\n", "V1.1.0/../evil", "V\uff11.2.3", "V1000000000.1.1", b"V1.2.3", None,
])
def test_reject_ambiguous_or_unusable_tags(tag):
    with pytest.raises(ValueError):
        version_key(tag)


def test_signature_binds_both_channel_and_github_tag(signer):
    release = Release("V1.0.1-beta.2", "beta", 3, hashlib.sha256(b"abc").hexdigest())
    proof = _proof(signer, release.message())
    assert verify_proof(proof, release.tag, release.channel) == release
    for tag, channel in [(release.tag, "stable"), ("V2.0.0", "stable"), ("V1.0.1-beta.3", "beta")]:
        with pytest.raises(UpdateError):
            verify_proof(proof, tag, channel)
    with pytest.raises(ValueError):
        replace(release, channel="stable").message()


@pytest.mark.parametrize("tag", ["V0.9.9", "V1.0.0", "V1.0.0-beta.99"])
def test_even_authentic_old_or_equal_release_is_refused(signer, tag):
    record = Release(tag, channel_for(tag), 100, "e" * 64)
    with pytest.raises(UpdateError):
        verify_proof(_proof(signer, record.message()), tag, record.channel)


def test_tampering_wrong_key_missing_proof_and_unpinned_build(signer, monkeypatch):
    release = Release("V1.1.0", "stable", 42, "a" * 64)
    message = release.message()
    proof = _proof(signer, message)
    assert verify_proof(proof, release.tag, "stable") == release
    for bad in [b"", proof[:-2], proof + b"\n", proof + b"\x00" * 5000,
                proof.replace(b"42", b"43", 1), proof.replace(b"a" * 64, b"b" * 64),
                _proof(Ed25519PrivateKey.generate(), message)]:
        with pytest.raises(UpdateError):
            verify_proof(bad, release.tag, "stable")
    monkeypatch.setattr(RandopolisRelease, "_PIN", "")
    with pytest.raises(UpdateError):
        verify_proof(proof, release.tag, "stable")


def test_valid_signature_on_wrong_format_is_still_refused(signer):
    message = Release("V1.1.0", "stable", 42, "a" * 64).message()
    for other in [message.replace(b"windows-x64", b"linux-amd64"), message.replace(b".exe", b".zip"),
                  message.replace(b"42", b"true"), message.replace(b"42", b"42.0"),
                  message.replace(b"42", b"0"), message.replace(b"42", b"2147483648"),
                  message.replace(b'"size":42', b'"size":42,"size":42'), b"[]\n"]:
        with pytest.raises(UpdateError):
            authenticate(_proof(signer, other), signer.public_key().public_bytes_raw())


def test_publisher_matches_compiled_version_and_never_overwrites(tmp_path, monkeypatch):
    tag = "V1.1.0"
    monkeypatch.setattr(sign_release, "_password", lambda: b"one-time test phrase")
    monkeypatch.setattr(sign_release.getpass, "getpass", lambda prompt: "one-time test phrase")
    monkeypatch.setattr(sign_release, "_installer_version", lambda path: tag)
    key = tmp_path / "test.rpkey"
    public = key.with_suffix(".pub")
    sign_release.create_key(key, False)
    assert key.read_bytes().startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----")
    with pytest.raises(ValueError):
        sign_release.create_key(key, False)
    installer = tmp_path / INSTALLER
    installer.write_bytes(b"synthetic release bytes")
    with pytest.raises(ValueError):
        sign_release.sign(installer, "V2.0.0", key)
    sign_release.sign(installer, tag, key)
    sign_release.verify(installer, tag, public)
    monkeypatch.setattr(RandopolisRelease, "_PIN", RandopolisRelease.read_public_key(public).hex())
    monkeypatch.setattr(RandopolisRelease, "CURRENT_TAG", "V1.1.0-beta.1")
    proof = (tmp_path / (INSTALLER + ".sig")).read_bytes()
    assert verify_proof(proof, tag, "stable") == sign_release.describe(installer, tag)
    with pytest.raises(FileExistsError):
        sign_release.sign(installer, tag, key)
    installer.write_bytes(b"synthetic release byteS")
    with pytest.raises(UpdateError):
        sign_release.verify(installer, tag, public)
    with pytest.raises(ValueError):
        RandopolisRelease.read_public_key(key)


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dev_key_is_protected_on_windows(tmp_path):
    pytest.importorskip("win32crypt")
    path = tmp_path / "local.rpkey"
    sign_release.create_key(path, True)
    private = sign_release._load_key(path)
    assert private.private_bytes_raw() not in path.read_bytes()
    assert private.public_key().public_bytes_raw() == RandopolisRelease.read_public_key(path.with_suffix(".pub"))
    path.write_bytes(path.read_bytes()[:36])
    with pytest.raises(ValueError, match="Windows"):
        sign_release._load_key(path)


@pytest.mark.skipif(sys.platform != "win32", reason="Uses Windows PE resources")
def test_publisher_rejects_non_pe_input(tmp_path):
    pytest.importorskip("win32api")
    path = tmp_path / INSTALLER
    path.write_bytes(b"not an executable")
    with pytest.raises(ValueError, match="version"):
        sign_release.describe(path, "V1.1.0")
