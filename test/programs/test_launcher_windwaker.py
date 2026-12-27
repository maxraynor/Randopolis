"""The Wind Waker patcher launches from isolated files without starting an executable."""

import hashlib
import io
import os
import sys
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml

import LauncherWindWaker
import LauncherWindWakerDownload
import Utils


def _patcher_layout(tmp_path, monkeypatch, *, bundled):
    user = tmp_path / "profile"
    installation = tmp_path / "installation"
    root = installation if bundled else user
    executable = root / "tools" / "WindWaker" / "The Wind Waker Archipelago Randomizer.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"isolated patcher fixture")
    profile = user / "WindWaker"
    profile.mkdir(parents=True)
    original_local_path = Utils.local_path

    def local_path(*parts):
        if parts[:2] == ("tools", "WindWaker"):
            return str(installation.joinpath(*parts))
        return original_local_path(*parts)

    monkeypatch.setattr(Utils, "local_path", local_path)
    monkeypatch.setattr(Utils, "user_path", lambda *parts: str(user.joinpath(*parts)))
    digest = hashlib.sha256(executable.read_bytes()).hexdigest().upper()
    monkeypatch.setattr(LauncherWindWaker, "_PATCHER_SHA256", digest)
    monkeypatch.setattr(LauncherWindWaker, "_patcher_process", None)
    process = Mock()
    process.poll.return_value = None
    popen = Mock(return_value=process)
    monkeypatch.setattr("subprocess.Popen", popen)
    monkeypatch.setattr(LauncherWindWakerDownload, "install_patcher", Mock(side_effect=AssertionError("offline")))
    return executable, profile, popen


@pytest.fixture
def patcher(tmp_path, monkeypatch):
    return _patcher_layout(tmp_path, monkeypatch, bundled=False)


@pytest.fixture
def bundled_patcher(tmp_path, monkeypatch):
    return _patcher_layout(tmp_path, monkeypatch, bundled=True)


def test_patcher_pin_is_the_reviewed_release():
    expected = "71ED5BC599B8EE71B55F770ABF445ACB79402E94125DDF454C0CB99578D27776"
    assert LauncherWindWaker._PATCHER_SHA256.upper() == expected


def test_bundled_patcher_runs_offline_with_separate_writable_profile(bundled_patcher, tmp_path):
    executable, profile, popen = bundled_patcher
    settings = profile / "settings.txt"
    settings.write_text("plando_file: old.aptww\nbase_file: original.iso\n", encoding="utf-8")
    models = profile / "models"
    models.mkdir()
    model = models / "custom.dat"
    model.write_bytes(b"user model")
    patch = tmp_path / "seed.aptww"
    patch.write_bytes(b"patch")

    LauncherWindWaker.launch_patcher()
    assert settings.read_text(encoding="utf-8") == "plando_file: old.aptww\nbase_file: original.iso\n"
    popen.return_value.poll.return_value = 0
    LauncherWindWaker.launch_patcher(str(patch))

    assert yaml.safe_load(settings.read_text(encoding="utf-8"))["base_file"] == "original.iso"
    assert Path(yaml.safe_load(settings.read_text(encoding="utf-8"))["plando_file"]) == patch.resolve()
    assert model.read_bytes() == b"user model"
    assert executable.read_bytes() == b"isolated patcher fixture"
    assert not (profile.parent / "tools").exists()
    assert popen.call_count == 2
    for args, kwargs in popen.call_args_list:
        assert args[0] == [str(executable)]
        assert Path(kwargs["cwd"]) == profile
        assert not kwargs.get("shell", False)


def test_corrupt_bundled_patcher_never_runs_or_changes_user_data(bundled_patcher, tmp_path):
    executable, profile, popen = bundled_patcher
    executable.write_bytes(b"corrupt bundled executable")
    settings = profile / "settings.txt"
    settings.write_bytes(b"plando_file: old.aptww\nbase_file: original.iso\n")
    models = profile / "models"
    models.mkdir()
    model = models / "custom.dat"
    model.write_bytes(b"user model")
    patch = tmp_path / "seed.aptww"
    patch.write_bytes(b"patch")
    before = settings.read_bytes()

    with pytest.raises(LauncherWindWaker.PatcherUnavailable):
        LauncherWindWaker.launch_patcher(str(patch))
    popen.assert_not_called()
    assert settings.read_bytes() == before
    assert model.read_bytes() == b"user model"


def test_bundled_patcher_is_preferred_without_overwriting_a_recovery_copy(bundled_patcher):
    executable, _, popen = bundled_patcher
    recovery = LauncherWindWaker.patcher_path()
    recovery.parent.mkdir(parents=True)
    recovery.write_bytes(executable.read_bytes())

    LauncherWindWaker.launch_patcher()

    assert popen.call_args.args[0] == [str(executable)]
    assert recovery.read_bytes() == executable.read_bytes()


def test_corrupt_installation_uses_only_a_verified_recovery_copy(bundled_patcher):
    executable, _, popen = bundled_patcher
    recovery = LauncherWindWaker.patcher_path()
    recovery.parent.mkdir(parents=True)
    recovery.write_bytes(executable.read_bytes())
    executable.write_bytes(b"invalid")

    LauncherWindWaker.launch_patcher()

    assert popen.call_args.args[0] == [str(recovery)]
    assert executable.read_bytes() == b"invalid"


def test_patch_updates_only_plando_and_launches_in_profile(patcher, tmp_path):
    executable, profile, popen = patcher
    settings = profile / "settings.txt"
    settings.write_text(
        "# Keep my preferences\n"
        "plando_file: 'old.aptww'\n"
        "base_file: 'D:/Games/Original.iso'\n"
        "output_dir: 'D:/Randomized games'\n"
        "custom: {enabled: true, value: 42}\n",
        encoding="utf-8",
    )
    patch = tmp_path / "partie d'Élise # 🌊.APTWW"
    patch.write_bytes(b"test patch")

    LauncherWindWaker.launch_patcher(str(patch))

    config = yaml.safe_load(settings.read_text(encoding="utf-8"))
    assert Path(config.pop("plando_file")) == patch.resolve()
    assert config == {
        "base_file": "D:/Games/Original.iso",
        "output_dir": "D:/Randomized games",
        "custom": {"enabled": True, "value": 42},
    }
    assert "# Keep my preferences" in settings.read_text(encoding="utf-8")
    assert (profile / "models").is_dir()
    popen.assert_called_once()
    args, kwargs = popen.call_args
    assert [str(arg) for arg in args[0]] == [str(executable)]
    assert Path(kwargs["cwd"]) == profile
    assert not kwargs.get("shell", False)


def test_first_patch_creates_settings_and_no_patch_preserves_them(patcher, tmp_path):
    _, profile, popen = patcher
    patch = tmp_path / "first.aptww"
    patch.write_bytes(b"patch")
    LauncherWindWaker.launch_patcher(str(patch))
    settings = profile / "settings.txt"
    assert Path(yaml.safe_load(settings.read_text(encoding="utf-8"))["plando_file"]) == patch.resolve()
    before = settings.read_bytes()

    popen.return_value.poll.return_value = 0
    LauncherWindWaker.launch_patcher()
    assert settings.read_bytes() == before
    assert popen.call_count == 2


def test_open_without_a_patch_does_not_create_settings(patcher):
    _, profile, popen = patcher
    LauncherWindWaker.launch_patcher()
    assert not (profile / "settings.txt").exists()
    popen.assert_called_once()


@pytest.mark.parametrize("problem", ["missing", "wrong_extension", "directory"])
def test_invalid_patch_never_changes_settings_or_launches(patcher, tmp_path, problem):
    _, profile, popen = patcher
    settings = profile / "settings.txt"
    before = b"plando_file: 'old.aptww'\nbase_file: 'original.iso'\n"
    settings.write_bytes(before)
    patch = tmp_path / ("wrong.zip" if problem == "wrong_extension" else "broken.aptww")
    if problem == "wrong_extension":
        patch.write_bytes(b"wrong")
    elif problem == "directory":
        patch.mkdir()
    with pytest.raises(RuntimeError):
        LauncherWindWaker.launch_patcher(str(patch))
    assert settings.read_bytes() == before
    popen.assert_not_called()


@pytest.mark.parametrize("problem", ["missing", "tampered"])
def test_untrusted_or_missing_executable_never_changes_settings_or_launches(patcher, tmp_path, problem):
    executable, profile, popen = patcher
    if problem == "missing":
        executable.unlink()
    else:
        executable.write_bytes(b"unexpected replacement")
    settings = profile / "settings.txt"
    before = b"base_file: 'original.iso'\n"
    settings.write_bytes(before)
    patch = tmp_path / "seed.aptww"
    patch.write_bytes(b"patch")
    with pytest.raises(LauncherWindWaker.PatcherUnavailable):
        LauncherWindWaker.launch_patcher(str(patch))
    assert settings.read_bytes() == before
    popen.assert_not_called()


@pytest.mark.parametrize("contents", [
    "[unterminated", "- list\n- values\n", "plando_file: [broken\n", "plando_file: a\nplando_file: b\n",
])
def test_invalid_settings_are_left_untouched(patcher, tmp_path, contents):
    _, profile, popen = patcher
    settings = profile / "settings.txt"
    settings.write_text(contents, encoding="utf-8")
    before = settings.read_bytes()
    patch = tmp_path / "seed.aptww"
    patch.write_bytes(b"patch")
    with pytest.raises(RuntimeError):
        LauncherWindWaker.launch_patcher(str(patch))
    assert settings.read_bytes() == before
    popen.assert_not_called()


def test_spawn_error_is_reported_and_a_retry_can_launch(patcher):
    _, profile, popen = patcher
    popen.side_effect = OSError("access denied")
    with pytest.raises(RuntimeError, match="démarrer"):
        LauncherWindWaker.launch_patcher()
    assert not (profile / "settings.txt").exists()
    popen.side_effect = None
    LauncherWindWaker.launch_patcher()
    assert popen.call_count == 2


def test_running_patcher_prevents_settings_from_being_changed(patcher, tmp_path):
    _, profile, popen = patcher
    first = tmp_path / "first.aptww"
    second = tmp_path / "second.aptww"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    LauncherWindWaker.launch_patcher(str(first))
    settings = profile / "settings.txt"
    before = settings.read_bytes()
    with pytest.raises(RuntimeError):
        LauncherWindWaker.launch_patcher(str(second))
    assert settings.read_bytes() == before
    popen.assert_called_once()


@pytest.mark.skipif(os.name != "nt", reason="the bundled patcher is Windows-only")
def test_launcher_routes_wind_waker_patch_to_patcher_without_hiding_client(patcher, tmp_path, monkeypatch):
    from worlds import LauncherComponents

    if "worlds.tww" not in sys.modules:
        pytest.skip("The Wind Waker world is excluded by the test world filter")

    registry = LauncherComponents.components
    patcher, = [component for component in registry if component.display_name == "The Wind Waker Patcher"]
    client, = [component for component in registry if component.display_name == "The Wind Waker Client"]
    assert patcher.type == LauncherComponents.Type.TOOL
    assert client.type == LauncherComponents.Type.CLIENT
    assert registry.index(patcher) < registry.index(client)
    patch = tmp_path / "seed.APTWW"
    patch.write_bytes(b"patch")
    assert LauncherComponents.identify(str(patch)) == (str(patch), patcher)

    launch = Mock()
    monkeypatch.setattr(LauncherWindWaker, "launch_patcher", launch)
    monkeypatch.setattr(LauncherComponents, "open_filename", Mock(return_value=str(patch)))
    LauncherComponents.open_patch()
    launch.assert_called_once_with(str(patch))


def _zip_bytes(name, payload):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, payload)
    return output.getvalue()


@pytest.fixture
def download_case(tmp_path, monkeypatch):
    download = LauncherWindWakerDownload
    target = tmp_path / "tools" / "WindWaker" / "The Wind Waker Archipelago Randomizer.exe"
    monkeypatch.setattr(Utils, "user_path", lambda *parts: str(tmp_path.joinpath(*parts)))
    payload = b"verified patcher fixture"
    data = _zip_bytes(target.name, payload)
    monkeypatch.setattr(download, "_PATCHER_SHA256", hashlib.sha256(payload).hexdigest().upper())
    monkeypatch.setattr(download, "_ARCHIVE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(download, "_ARCHIVE_LENGTH", len(data))
    # All tests must explicitly provide a fake response for online installation.
    network = Mock(side_effect=AssertionError("Unexpected network access"))
    monkeypatch.setattr("urllib.request.urlopen", network)
    return download, target, payload, data, network


@pytest.mark.parametrize("online", [False, True])
def test_install_verified_archive_from_file_or_mocked_download(download_case, tmp_path, online):
    download, target, payload, data, network = download_case
    archive = tmp_path / "release.zip"
    archive.write_bytes(data)
    if online:
        network.side_effect = None
        network.return_value = io.BytesIO(data)
    download.install_patcher(None if online else str(archive))
    assert target.read_bytes() == payload
    assert network.call_count == int(online)


@pytest.mark.parametrize("problem", ["size", "archive_hash", "bad_zip", "member_path", "executable_hash"])
def test_untrusted_archive_never_replaces_existing_patcher(download_case, tmp_path, monkeypatch, problem):
    download, target, _, data, network = download_case
    target.parent.mkdir(parents=True)
    target.write_bytes(b"previous installation")
    if problem == "size":
        data = data[:-1]
    elif problem == "archive_hash":
        data = data[:-1] + bytes([data[-1] ^ 1])
    elif problem == "bad_zip":
        data = b"not a zip archive"
    elif problem == "member_path":
        data = _zip_bytes("../" + target.name, b"verified patcher fixture")
    else:
        data = _zip_bytes(target.name, b"tampered executable")
    if problem not in ("size", "archive_hash"):
        # A trusted archive hash alone must not bypass archive/member checks.
        monkeypatch.setattr(download, "_ARCHIVE_SHA256", hashlib.sha256(data).hexdigest())
        monkeypatch.setattr(download, "_ARCHIVE_LENGTH", len(data))
    archive = tmp_path / "bad.zip"
    archive.write_bytes(data)
    with pytest.raises(RuntimeError):
        download.install_patcher(str(archive))
    assert target.read_bytes() == b"previous installation"
    assert not (target.parent.parent / target.name).exists()
    network.assert_not_called()


def test_download_failure_preserves_existing_patcher(download_case):
    download, target, _, _, network = download_case
    target.parent.mkdir(parents=True)
    target.write_bytes(b"previous installation")
    network.side_effect = urllib.error.URLError("offline")
    with pytest.raises(RuntimeError):
        download.install_patcher()
    assert target.read_bytes() == b"previous installation"
