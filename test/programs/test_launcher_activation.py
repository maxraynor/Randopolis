"""Windows process-level checks for the Randopolis kiosk activation pipe."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import LauncherActivation as launcher_activation

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the activation handoff uses Windows named pipes")


def _validate(uri: str) -> bool:
    return uri.startswith(("randopolis://", "archipelago://"))


def _isolate_pipe(monkeypatch, tmp_path: Path) -> str:
    # Each test gets a different installation identity, so it cannot collide
    # with a real Randopolis profile or a separate pytest worker.
    install_marker = tmp_path / "isolated-install" / "LauncherActivation.py"
    monkeypatch.setattr(launcher_activation, "__file__", str(install_marker))
    return str(install_marker)


def _send_from_child(install_marker: str, uri: str | None) -> None:
    root = Path(__file__).resolve().parents[2]
    child_script = """
import sys
import LauncherActivation as api
api.__file__ = sys.argv[1]
uri = None if sys.argv[2] == '<focus>' else sys.argv[2]
result = api.claim_or_forward(uri, lambda value: value.startswith(('randopolis://', 'archipelago://')))
if result is not None:
    result.close()
    raise SystemExit('unexpected second owner')
print('forwarded')
"""
    env = dict(os.environ, PYTHONPATH=str(root))
    completed = subprocess.run(
        [sys.executable, "-c", child_script, install_marker, uri if uri is not None else "<focus>"],
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=8,
    )
    assert completed.stdout.strip() == "forwarded"


def test_forwards_from_another_process_and_drains_startup_links_in_order(monkeypatch, tmp_path):
    install_marker = _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward("randopolis://initial-room", _validate)
    assert owner is not None
    received: list[str | None] = []
    try:
        _send_from_child(install_marker, "archipelago://room-one")
        _send_from_child(install_marker, None)
        _send_from_child(install_marker, "randopolis://room-two")
        owner.bind(received.append)
        assert received == ["archipelago://room-one", None, "randopolis://room-two"]
    finally:
        owner.close()


def test_concurrent_forwarding_preserves_each_activation(monkeypatch, tmp_path):
    _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward(None, _validate)
    assert owner is not None
    received: list[str | None] = []
    uris = [f"randopolis://room-{index}" for index in range(12)]
    all_received = threading.Event()

    def receive(uri):
        received.append(uri)
        if len(received) == len(uris):
            all_received.set()

    owner.bind(receive)
    try:
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda uri: launcher_activation.claim_or_forward(uri, _validate), uris))
        assert results == [None] * len(uris)
        assert all_received.wait(2)
        assert sorted(received) == sorted(uris)
    finally:
        owner.close()


def test_rejects_invalid_wire_and_uri_messages_without_delivering_them(monkeypatch, tmp_path):
    _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward(None, _validate)
    assert owner is not None
    received: list[str | None] = []
    owner.bind(received.append)
    name = launcher_activation._pipe_name()
    try:
        invalid_uri = b"https://example.invalid/room"
        packet = launcher_activation._HEADER.pack(launcher_activation._MAGIC, len(invalid_uri)) + invalid_uri
        with pytest.raises(OSError, match="rejected"):
            launcher_activation._send_packet(name, packet)

        malformed = b"NOPE" + launcher_activation._HEADER.pack(launcher_activation._MAGIC, 0)[4:]
        with pytest.raises(OSError, match="rejected"):
            launcher_activation._send_packet(name, malformed)
        assert received == []
    finally:
        owner.close()


def test_pending_queue_is_bounded_and_reports_rejection(monkeypatch, tmp_path):
    _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward(None, _validate)
    assert owner is not None
    try:
        for index in range(launcher_activation._MAX_PENDING):
            assert launcher_activation.claim_or_forward(f"randopolis://queued-{index}", _validate) is None
        with pytest.raises(OSError, match="rejected"):
            launcher_activation.claim_or_forward("randopolis://overflow", _validate)
    finally:
        owner.close()


def test_close_releases_owner_and_allows_restart(monkeypatch, tmp_path):
    _isolate_pipe(monkeypatch, tmp_path)
    first = launcher_activation.claim_or_forward(None, _validate)
    assert first is not None
    first.close()
    first.close()

    restarted = launcher_activation.claim_or_forward(None, _validate)
    assert restarted is not None
    restarted.close()


def test_exiting_sender_does_not_hold_the_next_link_or_shutdown(monkeypatch, tmp_path):
    import _winapi

    _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward(None, _validate)
    assert owner is not None
    name = launcher_activation._pipe_name()
    received = []
    try:
        _winapi.CloseHandle(launcher_activation._open_client_pipe(name))
        owner.bind(received.append)
        uri = "archipelago://%C3%89lise:None@[::1]:4184?game=Demo%202&room=X"
        assert launcher_activation.claim_or_forward(uri, _validate) is None
        assert received == [uri]
        # A connected sender that never sends its message must not block close().
        idle = launcher_activation._open_client_pipe(name)
        try:
            owner.close()
        finally:
            _winapi.CloseHandle(idle)
    finally:
        owner.close()


def test_untrusted_listener_never_receives_the_uri(monkeypatch, tmp_path):
    _isolate_pipe(monkeypatch, tmp_path)
    owner = launcher_activation.claim_or_forward(None, _validate)
    assert owner is not None
    received = []
    owner.bind(received.append)
    sid, session, image = launcher_activation._own_identity()
    monkeypatch.setattr(launcher_activation, "_process_info", lambda pid: (sid, session + 1, image))
    try:
        with pytest.raises(OSError) as exc:
            launcher_activation.claim_or_forward("randopolis://Alice:private-pass@localhost", _validate)
        assert "private-pass" not in str(exc.value)
        assert not received
    finally:
        owner.close()
