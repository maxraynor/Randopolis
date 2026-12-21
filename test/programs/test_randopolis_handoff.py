from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import subprocess
import sys as python_sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import RandopolisHandoff as handoff  # noqa: N813
from RandopolisRelease import INSTALLER, Release, UpdateError


def _release(data: bytes) -> Release:
    return Release("V1.1.0-beta.2", "beta", len(data), hashlib.sha256(data).hexdigest())


def _stage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, data: bytes = b"verified setup") -> Path:
    temp_root = tmp_path / "user-temp"
    temp_root.mkdir()
    monkeypatch.setattr(handoff.tempfile, "gettempdir", lambda: str(temp_root))
    stage_dir = temp_root / "Randopolis-Update-test-unique"
    stage_dir.mkdir()
    installer = stage_dir / INSTALLER
    installer.write_bytes(data)
    return installer


@pytest.mark.skipif(os.name != "nt", reason="Windows frozen install identity")
def test_installed_requires_frozen_launcher_at_registered_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    launcher = tmp_path / "Programs" / "Randopolis" / "Randopolis.exe"
    launcher.parent.mkdir(parents=True)
    launcher.write_bytes(b"launcher")
    monkeypatch.setattr(handoff.sys, "frozen", True, raising=False)
    monkeypatch.setattr(handoff.sys, "executable", str(launcher), raising=False)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: launcher.parent)
    assert handoff.installed()

    other_launcher = tmp_path / "portable" / "Randopolis.exe"
    other_launcher.parent.mkdir()
    other_launcher.write_bytes(b"portable")
    monkeypatch.setattr(handoff.sys, "executable", str(other_launcher), raising=False)
    assert not handoff.installed()


def test_installed_rejects_source_mode_without_registry_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handoff.sys, "frozen", False, raising=False)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: pytest.fail("registry must not be queried"))
    assert not handoff.installed()


@pytest.mark.skipif(os.name != "nt", reason="uses the native Windows registry API")
def test_registered_install_requires_exact_inno_appid_and_uninstaller(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_dir = tmp_path / "Programs" / "Randopolis"
    install_dir.mkdir(parents=True)
    (install_dir / "Randopolis.exe").write_bytes(b"launcher")
    (install_dir / "unins000.exe").write_bytes(b"uninstaller")

    class Key:
        def __enter__(self) -> Key:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    values = {
        "DisplayName": "Randopolis",
        "InstallLocation": str(install_dir) + "\\",
        "UninstallString": f'"{install_dir / "unins000.exe"}" /VERYSILENT',
    }

    class WinReg:
        HKEY_CURRENT_USER = object()
        KEY_READ = 0x20019
        KEY_WOW64_64KEY = 0x0100

        @staticmethod
        def OpenKey(root: object, key: str, _reserved: int, access: int) -> Key:  # noqa: N802
            assert root is WinReg.HKEY_CURRENT_USER
            assert key == handoff._UNINSTALL_KEY
            assert access == WinReg.KEY_READ | WinReg.KEY_WOW64_64KEY
            return Key()

        @staticmethod
        def QueryValueEx(_key: Key, value: str) -> tuple[str, int]:  # noqa: N802
            return values[value], 1

    monkeypatch.setitem(python_sys.modules, "winreg", WinReg)
    assert handoff._registered_install_dir() == install_dir.resolve()


def test_stage_path_is_limited_to_unique_temp_child(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    installer = _stage(monkeypatch, tmp_path)
    release = _release(installer.read_bytes())
    assert handoff._validate_staged_installer(installer, release) == installer.resolve()

    outside = tmp_path / "outside" / INSTALLER
    outside.parent.mkdir()
    outside.write_bytes(installer.read_bytes())
    with pytest.raises(UpdateError, match="dossier temporaire"):
        handoff._validate_staged_installer(outside, release)


@pytest.mark.skipif(os.name != "nt", reason="Windows executable sharing behavior")
def test_locked_installer_can_be_started_without_allowing_replacement(tmp_path: Path) -> None:
    executable = tmp_path / "python.exe"
    replacement = tmp_path / "replacement.exe"
    shutil.copyfile(python_sys.executable, executable)
    environment_config = Path(python_sys.executable).parents[1] / "pyvenv.cfg"
    if environment_config.is_file():
        shutil.copyfile(environment_config, tmp_path / "pyvenv.cfg")
    replacement.write_bytes(b"replacement")
    with handoff._locked_read(executable):
        with pytest.raises(PermissionError):
            executable.open("r+b")
        with pytest.raises(PermissionError):
            os.replace(replacement, executable)
        result = subprocess.run([str(executable), "-c", "pass"], check=False, timeout=15)
    assert result.returncode == 0


def test_launch_checks_digest_before_starting_inno(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    installer = _stage(monkeypatch, tmp_path, b"tampered setup")
    release = _release(b"verified setup")
    monkeypatch.setattr(handoff, "installed", lambda: True)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: tmp_path)
    monkeypatch.setattr(handoff, "_ensure_no_running_clients", lambda _path: None)
    monkeypatch.setattr(handoff, "_locked_read", lambda _path: contextlib.closing(installer.open("rb")))
    monkeypatch.setattr(handoff.subprocess, "Popen", lambda *_args, **_kwargs: pytest.fail("installer must not start"))

    with pytest.raises(UpdateError, match="ne correspond pas"):
        handoff.launch_installer(installer, release)


def test_launch_refuses_busy_install_processes_before_starting_inno(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installer = _stage(monkeypatch, tmp_path)
    release = _release(installer.read_bytes())
    monkeypatch.setattr(handoff, "installed", lambda: True)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: tmp_path)

    def reject_busy_processes(_path: Path) -> None:
        raise UpdateError("Fermez Randopolis avant la mise à jour.")

    monkeypatch.setattr(handoff, "_ensure_no_running_clients", reject_busy_processes)
    monkeypatch.setattr(handoff, "_locked_read", lambda _path: contextlib.closing(installer.open("rb")))
    monkeypatch.setattr(handoff.subprocess, "Popen", lambda *_args, **_kwargs: pytest.fail("installer must not start"))

    with pytest.raises(UpdateError, match="Fermez Randopolis"):
        handoff.launch_installer(installer, release)


def test_launch_uses_safe_flags_and_waits_for_inno_handshake(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installer = _stage(monkeypatch, tmp_path)
    release = _release(installer.read_bytes())
    install_dir = tmp_path / "installed"
    install_dir.mkdir()
    monkeypatch.setattr(handoff, "installed", lambda: True)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: install_dir)
    busy_checked: list[Path] = []
    monkeypatch.setattr(handoff, "_ensure_no_running_clients", busy_checked.append)
    monkeypatch.setattr(handoff.secrets, "token_hex", lambda _length: "a" * 32)

    lock_state = {"held": False}

    @contextlib.contextmanager
    def locked(path: Path):
        lock_state["held"] = True
        try:
            with path.open("rb") as stream:
                yield stream
        finally:
            lock_state["held"] = False

    monkeypatch.setattr(handoff, "_locked_read", locked)
    process_calls: list[tuple[list[str], dict[str, object]]] = []

    class Process:
        def poll(self) -> None:
            return None

    def start(args: list[str], **kwargs: object) -> Process:
        process_calls.append((args, kwargs))
        return Process()

    monkeypatch.setattr(handoff.subprocess, "Popen", start)
    markers: list[Path] = []

    def ready(_process: Process, marker: Path) -> None:
        assert lock_state["held"]
        assert busy_checked == [install_dir]
        marker.write_bytes(b"RANDOPOLIS-READY")
        markers.append(marker)

    monkeypatch.setattr(handoff, "_wait_for_setup_ready", ready)
    handoff.launch_installer(installer, release)

    assert len(process_calls) == 1
    args, kwargs = process_calls[0]
    assert args[0] == str(installer.resolve())
    assert {"/SILENT", "/NOCLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS", "/NORESTART", "/SP-"} <= set(args)
    assert f"/RANDOPOLISWAITPID={os.getpid()}" in args
    assert any(arg == f"/RANDOPOLISHANDOFF={'a' * 32}" for arg in args)
    assert kwargs["shell"] is False
    assert kwargs["close_fds"] is True
    assert not markers[0].exists()
    assert installer.exists()


def test_launch_fails_cleanly_if_inno_exits_before_ready(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    installer = _stage(monkeypatch, tmp_path)
    release = _release(installer.read_bytes())
    monkeypatch.setattr(handoff, "installed", lambda: True)
    monkeypatch.setattr(handoff, "_registered_install_dir", lambda: tmp_path)
    monkeypatch.setattr(handoff, "_ensure_no_running_clients", lambda _path: None)
    monkeypatch.setattr(handoff, "_locked_read", lambda _path: contextlib.closing(installer.open("rb")))

    class ExitedProcess:
        def poll(self) -> int:
            return 1

    monkeypatch.setattr(handoff.subprocess, "Popen", lambda *_args, **_kwargs: ExitedProcess())
    with pytest.raises(UpdateError, match="Randopolis reste ouvert"):
        handoff.launch_installer(installer, release)


def test_running_process_scan_matches_install_path_and_blocks_unreadable_targets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_dir = tmp_path / "installed"
    elsewhere = tmp_path / "other"
    install_dir.mkdir()
    elsewhere.mkdir()
    class NoSuchProcess(Exception):
        pass

    class AccessDenied(Exception):
        pass

    class Process:
        def __init__(self, process_id: int, name: str, image_path: Path | None, denied: bool = False) -> None:
            self.pid = process_id
            self.info = {"name": name}
            self.image_path = image_path
            self.denied = denied

        def exe(self) -> str:
            if self.denied:
                raise AccessDenied
            assert self.image_path is not None
            return str(self.image_path)

        def name(self) -> str:
            return self.info["name"]

    processes = [
        Process(100, "RandopolisClient.exe", install_dir / "RandopolisClient.exe"),
        Process(101, "sni.exe", install_dir / "SNI" / "sni.exe"),
        Process(102, "RandopolisServer.exe", elsewhere / "RandopolisServer.exe"),
        Process(103, "other.exe", elsewhere / "other.exe"),
        Process(104, "RandopolisTool.exe", None, denied=True),
        Process(105, "sni.exe", elsewhere / "sni.exe"),
    ]
    fake_psutil = SimpleNamespace(
        process_iter=lambda _attrs: iter(processes), NoSuchProcess=NoSuchProcess, AccessDenied=AccessDenied
    )
    monkeypatch.setitem(python_sys.modules, "psutil", fake_psutil)
    assert handoff._running_install_processes(install_dir, current_pid=1) == (
        "RandopolisClient.exe",
        "sni.exe",
        "RandopolisTool.exe",
    )


def test_inno_handoff_has_version_and_no_close_or_restart_policy() -> None:
    script = Path(__file__).parents[2] / "deploy" / "windows" / "randopolis.iss"
    text = script.read_text(encoding="utf-8")
    assert "VersionInfoProductTextVersion={#RandopolisTag}" in text
    assert "RestartApplications=no" in text
    assert "Check: IsHandoff" in text
    assert "WaitForSingleObject(HandoffProcess, 120000)" in text
    assert "SaveStringToFile(HandoffReadyFile, 'RANDOPOLIS-READY', False)" in text
