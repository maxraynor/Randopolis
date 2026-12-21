#!/usr/bin/env python3
"""Live WebHost generation, room/check, and persistent-session smoke checks."""

import http.cookiejar
import json
import sqlite3
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, OpenerDirector, Request, build_opener

from websockets.sync.client import ClientConnection, connect

root = Path("/home/container")
state_path = root / ".pterodactyl-smoke-state.json"
http_port, room_port = (int(value) for value in sys.argv[2:4])
base = f"http://127.0.0.1:{http_port}"


def poll_open(opener: OpenerDirector, url: str, accept: Callable[[str, bytes], bool],
              timeout: float = 150) -> tuple[str, bytes]:
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=5) as response:
                body = response.read()
                if accept(response.geturl(), body):
                    return response.geturl(), body
        except (URLError, TimeoutError, OSError) as exc:
            last_error = exc
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {url}: {last_error}")


def connect_player() -> tuple[ClientConnection, dict[str, Any]]:
    # A restored room can display its previous port before the host is listening.
    # Retry only a refused socket. Protocol errors or an invalid save must fail immediately.
    deadline = time.monotonic() + 60
    while True:
        try:
            ws = connect(f"ws://127.0.0.1:{room_port}", open_timeout=15)
            break
        except ConnectionRefusedError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)
    room_info = json.loads(ws.recv(timeout=10))[0]
    ws.send(json.dumps([{"cmd": "GetDataPackage", "games": room_info["games"]}]))
    ws.recv(timeout=10)
    ws.send(json.dumps([{
        "cmd": "Connect", "game": "APQuest", "name": "Player1", "password": None,
        "uuid": "", "version": {"class": "Version", "major": 0, "minor": 6, "build": 0},
        "items_handling": 0, "tags": [], "slot_data": False,
    }]))
    response = json.loads(ws.recv(timeout=10))[0]
    if response.get("cmd") != "Connected":
        ws.close()
        raise AssertionError(f"Player connection failed: {response}")
    return ws, response


def seed_room(opener: OpenerDirector, jar: http.cookiejar.CookieJar) -> None:
    boundary = "RandopolisPterodactylSmoke"
    yaml = b"name: Player1\ngame: APQuest\nAPQuest: {}\n"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"Player1.yaml\"\r\n"
            f"Content-Type: application/yaml\r\n\r\n").encode() + yaml + f"\r\n--{boundary}--\r\n".encode()
    request = Request(base + "/generate", data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    with opener.open(request, timeout=20) as response:
        location = response.geturl()
    if "/wait/" in location:
        location, _ = poll_open(opener, location, lambda url, _body: "/seed/" in url)
    if "/seed/" not in location:
        raise AssertionError(f"Generation did not reach a seed page: {location}")
    seed_id = location.rstrip("/").rsplit("/", 1)[-1]
    with opener.open(base + "/new_room/" + seed_id, timeout=15) as response:
        room_url = response.geturl()
    room_id = room_url.rstrip("/").rsplit("/", 1)[-1]
    room_path = "/room/" + room_id
    poll_open(opener, base + room_path,
              lambda _url, data: f"/connect 127.0.0.1:{room_port}".encode() in data)

    ws, connected = connect_player()
    if not connected.get("missing_locations"):
        ws.close()
        raise AssertionError("Generated APQuest room has no missing locations")
    checked = connected["missing_locations"][0]
    ws.send(json.dumps([{"cmd": "LocationChecks", "locations": [checked]}]))
    deadline = time.monotonic() + 15
    while True:
        messages = json.loads(ws.recv(timeout=max(0.1, deadline - time.monotonic())))
        if any(m.get("cmd") == "RoomUpdate" and checked in m.get("checked_locations", []) for m in messages):
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Room did not acknowledge the check")
    ws.close()
    ws, after_check = connect_player()
    ws.close()
    if checked not in after_check.get("checked_locations", []):
        raise AssertionError("Room did not persist the location check before shutdown")

    save_request = Request(base + room_path, data=urlencode({"cmd": "/save"}).encode())
    opener.open(save_request, timeout=10).close()
    deadline = time.monotonic() + 30
    while True:
        with sqlite3.connect("file:/home/container/ap.db3?mode=ro", uri=True) as db:
            saved = db.execute("SELECT multisave FROM Room").fetchone()[0]
        if saved:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("Room did not persist a SQLite multisave")
        time.sleep(0.3)

    cookie = "; ".join(f"{item.name}={item.value}" for item in jar)
    state = {"seed_id": seed_id, "room_id": room_id, "room_path": room_path,
             "checked_location": checked, "cookie": cookie}
    state_path.write_text(json.dumps(state), encoding="utf-8")
    print(f"generated seed={seed_id}, room={room_id}, persisted check={checked}", flush=True)


def verify_restart(opener: OpenerDirector) -> None:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    cookie_opener = build_opener()
    request = Request(base + "/user-content", headers={"Cookie": state["cookie"]})
    with cookie_opener.open(request, timeout=15) as response:
        content = response.read()
    if state["seed_id"].encode() not in content or state["room_id"].encode() not in content:
        raise AssertionError("User content page lost the persisted seed or room")
    if (root / "uploads" / "pterodactyl-user-file.txt").read_text(encoding="utf-8").strip() != "persist-user-content":
        raise AssertionError("User upload was not preserved")
    custom_file = root / "custom_worlds" / "pterodactyl-user-file.txt"
    if custom_file.read_text(encoding="utf-8").strip() != "persist-custom-world":
        raise AssertionError("Custom world data was not preserved")
    config = (root / "config.yaml").read_text(encoding="utf-8")
    if 'PTERODACTYL_UPGRADE_SENTINEL: "keep-this-config"' not in config:
        raise AssertionError("Mounted configuration was replaced during upgrade")
    for relative in ("WebHost.py", "Utils.py", "WebHostLib/templates/userContent.html"):
        if (root / relative).read_bytes() != (Path("/app") / relative).read_bytes():
            raise AssertionError(f"Persistent application file does not match the image: {relative}")

    room_url = base + state["room_path"]
    poll_open(opener, room_url,
              lambda _url, data: f"/connect 127.0.0.1:{room_port}".encode() in data)
    ws, connected = connect_player()
    ws.close()
    if state["checked_location"] not in connected.get("checked_locations", []):
        raise AssertionError("SQLite room save did not retain the checked location")
    print("seed, room, check, config, upload, custom data, and session survived restart/upgrade", flush=True)


def verify_preflight() -> None:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    database = root / "ap.db3"
    if not database.is_file() or database.stat().st_size == 0:
        raise AssertionError("V1 SQLite database is missing before upgrade")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        if db.execute("SELECT COUNT(*) FROM Seed").fetchone()[0] < 1:
            raise AssertionError("V1 database has no seeds before upgrade")
        room = db.execute("SELECT multisave FROM Room").fetchone()
        if room is None or not room[0]:
            raise AssertionError("V1 database has no room save before upgrade")
    if not (root / "uploads" / "pterodactyl-user-file.txt").is_file():
        raise AssertionError("V1 upload is missing before upgrade")
    if not (root / "custom_worlds" / "pterodactyl-user-file.txt").is_file():
        raise AssertionError("V1 custom data is missing before upgrade")
    config = (root / "config.yaml").read_text(encoding="utf-8")
    if 'PTERODACTYL_UPGRADE_SENTINEL: "keep-this-config"' not in config:
        raise AssertionError("V1 configuration is missing before upgrade")
    if not state["seed_id"] or not state["room_id"] or state["checked_location"] is None:
        raise AssertionError("V1 smoke state is incomplete before upgrade")
    print("V1 room, seed, SQLite save, config, and user data exist before migration", flush=True)


if len(sys.argv) != 4 or sys.argv[1] not in {"seed", "verify", "preflight"}:
    raise SystemExit("usage: exercise.py seed|verify|preflight HTTP_PORT ROOM_PORT")
jar = http.cookiejar.CookieJar()
opener = build_opener(HTTPCookieProcessor(jar))
if sys.argv[1] == "seed":
    poll_open(opener, base + "/", lambda _url, data: b"<html" in data.lower())
    seed_room(opener, jar)
elif sys.argv[1] == "verify":
    verify_restart(opener)
else:
    verify_preflight()
