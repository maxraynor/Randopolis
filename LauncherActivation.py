"""Single-instance handoff for Randopolis browser activations on Windows."""

from __future__ import annotations

import ctypes
import hashlib
import os
import struct
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from ctypes import wintypes
from functools import cache

if os.name == "nt":
    import _winapi as win

_MAGIC = b"RPA1"
_HEADER = struct.Struct("!4sI")
# A Windows command line is at most 32,767 UTF-16 code units. Allow UTF-8 expansion.
_MAX_URI_BYTES = 3 * 32768
_MAX_PACKET_BYTES = _HEADER.size + _MAX_URI_BYTES
_MAX_PENDING = 32
_TIMEOUT_MS = 2000
_PIPE_PREFIX = r"\\.\pipe\RandopolisActivation-"
_PIPE_REJECT_REMOTE_CLIENTS = 0x8
_SECURITY_IDENTIFICATION = 0x00110000  # SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION


@cache
def _native():
    """Load Win32 functions lazily so other platforms can still import the launcher."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    dword_p = ctypes.POINTER(wintypes.DWORD)
    kernel32.GetNamedPipeServerProcessId.argtypes = (wintypes.HANDLE, dword_p)
    kernel32.GetNamedPipeClientProcessId.argtypes = (wintypes.HANDLE, dword_p)
    kernel32.ProcessIdToSessionId.argtypes = (wintypes.DWORD, dword_p)
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, dword_p)
    kernel32.DisconnectNamedPipe.argtypes = (wintypes.HANDLE,)
    kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
    advapi32.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE))
    advapi32.GetTokenInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, dword_p)
    advapi32.GetLengthSid.argtypes = (ctypes.c_void_p,)
    return kernel32, advapi32


class _SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = (("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD))


class _TOKEN_USER(ctypes.Structure):
    _fields_ = (("User", _SID_AND_ATTRIBUTES),)


def _process_info(process_id: int) -> tuple[bytes, int, str]:
    kernel32, advapi32 = _native()
    process = win.OpenProcess(0x1000, False, process_id)  # PROCESS_QUERY_LIMITED_INFORMATION
    token = wintypes.HANDLE()
    try:
        if not advapi32.OpenProcessToken(process, 0x0008, ctypes.byref(token)):
            raise ctypes.WinError(ctypes.get_last_error())
        required = wintypes.DWORD()
        advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(required))  # TokenUser
        if not required.value:
            raise ctypes.WinError(ctypes.get_last_error())
        buffer = ctypes.create_string_buffer(required.value)
        if not advapi32.GetTokenInformation(token, 1, buffer, required, ctypes.byref(required)):
            raise ctypes.WinError(ctypes.get_last_error())
        user = ctypes.cast(buffer, ctypes.POINTER(_TOKEN_USER)).contents
        sid = ctypes.string_at(user.User.Sid, advapi32.GetLengthSid(user.User.Sid))

        session = wintypes.DWORD()
        if not kernel32.ProcessIdToSessionId(process_id, ctypes.byref(session)):
            raise ctypes.WinError(ctypes.get_last_error())
        image_buffer = ctypes.create_unicode_buffer(32768)
        image_length = wintypes.DWORD(len(image_buffer))
        if not kernel32.QueryFullProcessImageNameW(process, 0, image_buffer, ctypes.byref(image_length)):
            raise ctypes.WinError(ctypes.get_last_error())
        return sid, session.value, os.path.normcase(os.path.realpath(image_buffer.value))
    finally:
        if token:
            win.CloseHandle(token.value)
        win.CloseHandle(process)


@cache
def _own_identity() -> tuple[bytes, int, str]:
    return _process_info(os.getpid())


def _installation_directory() -> str:
    path = sys.executable if getattr(sys, "frozen", False) else __file__
    return os.path.normcase(os.path.dirname(os.path.realpath(path)))


def _pipe_name() -> str:
    sid, session, _ = _own_identity()
    scope = b"\0".join((sid, str(session).encode("ascii"), _installation_directory().encode("utf-8")))
    return _PIPE_PREFIX + hashlib.sha256(scope).hexdigest()[:32]


def _verify_peer(pipe: int, *, server: bool) -> int:
    """Check both ends of a local pipe before sending a link or accepting a request."""
    kernel32, _ = _native()
    pid = wintypes.DWORD()
    get_id = kernel32.GetNamedPipeServerProcessId if server else kernel32.GetNamedPipeClientProcessId
    if not get_id(pipe, ctypes.byref(pid)):
        raise ctypes.WinError(ctypes.get_last_error())
    sid, session, executable = _process_info(pid.value)
    own_sid, own_session, own_executable = _own_identity()
    if getattr(sys, "frozen", False):
        directory, name = os.path.split(executable)
        trusted = directory == _installation_directory() and name in ("randopolis.exe", "randopolislauncherdebug.exe")
    else:
        trusted = executable == own_executable
    if not trusted or (sid, session) != (own_sid, own_session):
        raise OSError("Unrecognized Randopolis activation peer")
    return pid.value


def _complete(operation, *, stop: int = 0, timeout: int = _TIMEOUT_MS) -> int:
    """Wait for a single overlapped operation, interruptible on kiosk shutdown."""
    handles = [operation.event, stop] if stop else [operation.event]
    try:
        if win.WaitForMultipleObjects(handles, False, timeout) != win.WAIT_OBJECT_0:
            operation.cancel()
    except BaseException:
        operation.cancel()
        raise
    finally:
        length, error = operation.GetOverlappedResult(True)
    if error:
        raise ctypes.WinError(error)
    return length


def _read(pipe: int, size: int, stop: int = 0) -> bytes:
    operation, _ = win.ReadFile(pipe, size, overlapped=True)
    _complete(operation, stop=stop)
    return operation.getbuffer()


def _write(pipe: int, data: bytes, stop: int = 0) -> None:
    operation, _ = win.WriteFile(pipe, data, overlapped=True)
    if _complete(operation, stop=stop) != len(data):
        raise OSError("Partial Randopolis activation message")


def _open_client_pipe(name: str) -> int:
    deadline = time.monotonic() + _TIMEOUT_MS / 1000
    while time.monotonic() < deadline:
        try:
            win.WaitNamedPipe(name, 100)
            return win.CreateFile(name, win.GENERIC_READ | win.GENERIC_WRITE, 0, 0, win.OPEN_EXISTING,
                                  win.FILE_FLAG_OVERLAPPED | _SECURITY_IDENTIFICATION, 0)
        except OSError as error:
            if error.winerror not in (win.ERROR_PIPE_BUSY, win.ERROR_NO_DATA, win.ERROR_SEM_TIMEOUT):
                raise
    raise OSError("Randopolis is not responding")


def _send_packet(name: str, packet: bytes) -> None:
    pipe = _open_client_pipe(name)
    try:
        owner = _verify_peer(pipe, server=True)
        ctypes.windll.user32.AllowSetForegroundWindow(wintypes.DWORD(owner))
        _write(pipe, packet)
        reply = _read(pipe, 1)
        # Once the sender has read the reply, the owner can disconnect safely.
        _write(pipe, b"\x02")
        if reply != b"\x01":
            raise OSError("The Randopolis activation owner rejected the message")
    finally:
        win.CloseHandle(pipe)


class Activation:
    """One local receiver. Buffer startup requests only until the Kivy clock is available."""

    def __init__(self, pipe: int, validate: Callable[[str], bool]):
        self._validate = validate
        self._lock = threading.Lock()
        self._pending: deque[str | None] = deque()
        self._callback: Callable[[str | None], None] | None = None
        self._closed = False
        kernel32, _ = _native()
        self._stop = kernel32.CreateEventW(None, True, False, None)
        if not self._stop:
            raise ctypes.WinError(ctypes.get_last_error())
        self._thread = threading.Thread(target=self._serve, args=(pipe,), name="RandopolisActivation", daemon=True)
        try:
            self._thread.start()
        except RuntimeError:
            win.CloseHandle(self._stop)
            raise

    def bind(self, callback: Callable[[str | None], None]) -> None:
        """Submit pre-start links first. New arrivals queue until this drain completes."""
        while True:
            with self._lock:
                if self._closed or self._callback is not None:
                    raise RuntimeError("Cannot bind this activation receiver")
                if not self._pending:
                    self._callback = callback
                    return
                uri = self._pending.popleft()
            callback(uri)

    def _accept(self, packet: bytes) -> bool:
        if len(packet) < _HEADER.size:
            return False
        magic, size = _HEADER.unpack_from(packet)
        payload = packet[_HEADER.size:]
        if magic != _MAGIC or size != len(payload):
            return False
        try:
            uri = payload.decode("utf-8") if payload else None
        except UnicodeDecodeError:
            return False
        if uri is not None and ("\0" in uri or not self._validate(uri)):
            return False
        with self._lock:
            if self._closed or len(self._pending) >= _MAX_PENDING:
                return False
            callback = self._callback
            if callback is None:
                self._pending.append(uri)
                return True
        try:
            callback(uri)
        except Exception:
            # Reject the request without exposing its credentials in an exception message.
            return False
        return True

    def _serve(self, pipe: int) -> None:
        kernel32, _ = _native()
        try:
            while not self._closed:
                try:
                    pending = win.ConnectNamedPipe(pipe, overlapped=True)
                    _complete(pending, stop=self._stop, timeout=win.INFINITE)
                    _verify_peer(pipe, server=False)
                    accepted = self._accept(_read(pipe, _MAX_PACKET_BYTES, self._stop))
                    _write(pipe, b"\x01" if accepted else b"\x00", self._stop)
                    _read(pipe, 1, self._stop)  # Receipt before DisconnectNamedPipe discards unread data.
                except OSError as error:
                    # An interrupted sender must not prevent later activations.
                    if error.winerror == 6:  # ERROR_INVALID_HANDLE
                        break
                finally:
                    kernel32.DisconnectNamedPipe(pipe)
        finally:
            win.CloseHandle(pipe)
            with self._lock:
                self._closed = True
                win.CloseHandle(self._stop)

    def close(self) -> None:
        """Release ownership before the launcher waits for any still-running clients."""
        kernel32, _ = _native()
        with self._lock:
            if not self._closed:
                self._closed = True
                self._pending.clear()
                self._callback = None
                kernel32.SetEvent(self._stop)
        if threading.current_thread() is not self._thread:
            self._thread.join()


def claim_or_forward(uri: str | None, validate: Callable[[str], bool]) -> Activation | None:
    """Return a new owner or forward to the existing one and return None."""
    if os.name != "nt":
        raise OSError("Activation handoff is only available on Windows")
    name = _pipe_name()
    flags = win.PIPE_ACCESS_DUPLEX | win.FILE_FLAG_FIRST_PIPE_INSTANCE | win.FILE_FLAG_OVERLAPPED
    mode = win.PIPE_TYPE_MESSAGE | win.PIPE_READMODE_MESSAGE | win.PIPE_WAIT | _PIPE_REJECT_REMOTE_CLIENTS
    try:
        pipe = win.CreateNamedPipe(name, flags, mode, 1, 16, _MAX_PACKET_BYTES, 0, 0)
    except OSError as error:
        if error.winerror not in (win.ERROR_ACCESS_DENIED, win.ERROR_PIPE_BUSY):
            raise
    else:
        try:
            return Activation(pipe, validate)
        except BaseException:
            win.CloseHandle(pipe)
            raise

    try:
        payload = uri.encode("utf-8") if uri is not None else b""
    except UnicodeEncodeError:
        raise OSError("Invalid activation URI") from None
    if len(payload) > _MAX_URI_BYTES:
        raise OSError("Activation URI too large")
    _send_packet(name, _HEADER.pack(_MAGIC, len(payload)) + payload)
    return None
