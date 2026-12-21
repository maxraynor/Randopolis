"""Standalone local browser regression checks for the Randopolis WebHost.

Run after installing the repository's WebHost dependencies, this file's pinned
requirements, and Chromium with ``python -m playwright install chromium``.
All fixture data and the SQLite database live in a temporary directory.
"""
from __future__ import annotations

import hashlib
import pickle
import secrets
import tempfile
import threading
import urllib.request
import zlib
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import uuid4

from flask.sessions import SecureCookieSessionInterface
from playwright.sync_api import Page, Route, expect, sync_playwright
from werkzeug.serving import make_server


DATATABLES_BASE = "https://cdn.datatables.net/v/dt/jq-3.3.1/dt-1.10.21/sc-2.0.2/sp-1.1.1/datatables.min"
DATATABLES_HASHES = {
    ".js": "b2a8f77635b5bb16dedf97c36db0a1c29a9a45a26621672358b48030343ccfd0",
    ".css": "51a35c5cdb5b9d85e9759b2be2d35c7c11418979d890fe422c2a4947d275348a",
}


def get_datatables_assets() -> dict[str, bytes]:
    """Only serve the two scripts/stylesheets from the pinned tablepage.html bundle."""
    assets = {}
    for extension, expected_hash in DATATABLES_HASHES.items():
        url = DATATABLES_BASE + extension
        request = urllib.request.Request(url, headers={"User-Agent": "Randopolis-Local-CI"})
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise AssertionError(f"Unexpected DataTables {extension} SHA-256")
        assets[url] = data
    return assets


def check_table(page: Page, selector: str, rows: int) -> None:
    table = page.locator(selector)
    expect(table.locator("thead")).to_be_visible()
    expect(table.locator("tbody tr")).to_have_count(rows)
    if page.viewport_size and page.viewport_size["width"] == 375:
        cells = table.locator("thead th, tbody tr:first-child td")
        assert cells.evaluate_all(
            "cells => cells.length > 0 && cells.every(c => getComputedStyle(c).whiteSpace === 'nowrap')"
        ), f"{selector} may break player names or headings across lines"
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), selector


def check_room(page: Page, base: str, room: str, games: tuple[str, str]) -> None:
    page.goto(f"{base}/room/{room}")
    check_table(page, "#slots-table", 2)
    expect(page.locator("#slots-table thead th")).to_have_text([
        "ID", "Nom", "Jeu", "Lien de téléchargement", "Page de suivi",
    ])
    for index, name in enumerate(("Fixture Player One", "Fixture Player Two")):
        row = page.locator("#slots-table tbody tr").nth(index)
        expect(row.locator(".room-player")).to_have_text(name)
        payload = f"{quote(name)}:None@127.0.0.1:38281?game={quote(games[index])}&room={room}"
        expect(row.locator(".room-player")).to_have_attribute("href", f"randopolis://{payload}")
        expect(row.locator(".room-archipelago")).to_have_attribute("href", f"archipelago://{payload}")
    if page.viewport_size and page.viewport_size["width"] == 375:
        assert page.locator(".room-table-scroll").evaluate("e => e.scrollWidth > e.clientWidth")


def check_trackers(page: Page, base: str, tracker: str) -> None:
    page.goto(f"{base}/tracker/{tracker}")
    check_table(page, "#checks-table.dataTable", 2)
    expect(page.locator("#checks-table tbody")).to_contain_text("Fixture Player One")
    expect(page.locator("#checks-table thead")).to_contain_text("Emplacements")
    expect(page.locator("#hints-table")).to_be_visible()
    page.locator("#checks-table tbody a").first.click()
    check_table(page, "#locations-table.dataTable", 620)
    expect(page.locator("#locations-table tbody")).to_contain_text("Fixture Check 619")

    page.goto(f"{base}/sphere_tracker/{tracker}")
    check_table(page, "#checks-table.dataTable", 50)
    rows = page.locator("#checks-table tbody tr")
    menu = page.locator("select[name='checks-table_length']")
    expect(menu.locator("option")).to_have_text(["50", "100", "200", "500"])
    for size in (100, 200, 500, 50):
        menu.select_option(str(size))
        expect(rows).to_have_count(size)
    location_header = page.get_by_role("columnheader", name="Emplacement")
    location_header.click()
    location_header.click()
    expect(rows.first).to_contain_text("Fixture Check 620")
    page.locator("#search").fill("Fixture Check 619")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("Fixture Check 619")


def check_content(page: Page, base: str) -> None:
    page.goto(base + "/user-content")
    expect(page.get_by_role("heading", name="Mon contenu")).to_be_visible()
    check_table(page, "#rooms-table", 1)
    check_table(page, "#seeds-table", 1)
    title = page.locator("#rooms-table tbody tr td:nth-child(3)").get_attribute("title")
    assert title and "Fixture Player One" in title
    expect(page.locator(".user-content-table-scroll")).to_have_count(2)


def main() -> None:
    from NetUtils import NetworkSlot, SlotType
    from Utils import restricted_dumps
    from WebHostLib import app, cache, register
    from WebHostLib.models import GameDataPackage, Room, Seed, Slot, db
    from pony.orm import db_session

    with tempfile.TemporaryDirectory(prefix="randopolis-browser-") as temp:
        scratch = Path(temp)
        datatables_assets = get_datatables_assets()
        app.config.update(TESTING=True, DEBUG=False, SELFHOST=False, SELFGEN=False, SELFLAUNCH=False,
                          HOST_ADDRESS="127.0.0.1", SECRET_KEY=secrets.token_hex(32),
                          PONY={"provider": "sqlite", "filename": str(scratch / "fixture.db3"), "create_db": True})
        # Initialize WebHost routes/database directly to avoid WebHost.py's interactive
        # ModuleUpdate dependency bootstrap. CI installs repository dependencies first.
        register()
        cache.init_app(app)
        db.bind(**app.config["PONY"])
        db.generate_mapping(create_tables=True)
        cache.clear()

        tracker, owner = uuid4(), uuid4()
        game, receiver_game = "Browser Fixture Game", "Browser Receiver Game"
        count = 620
        checksum = "browser-fixture-v1"
        package = {
            "checksum": checksum,
            "item_name_to_id": {"Fixture Item": 10},
            "location_name_to_id": {f"Fixture Check {i:03d}": i for i in range(1, count + 1)},
        }
        receiver_package = {"checksum": "browser-receiver-v1", "item_name_to_id": {"Other Item": 20},
                            "location_name_to_id": {}}
        multidata = {
            "datapackage": {game: {"checksum": checksum}, receiver_game: {"checksum": "browser-receiver-v1"}},
            "seed_name": "Browser Fixture Seed",
            "slot_info": {1: NetworkSlot("Fixture Player One", game, SlotType.player),
                          2: NetworkSlot("Fixture Player Two", receiver_game, SlotType.player)},
            "slot_data": {1: {}, 2: {}}, "precollected_items": {1: [], 2: []},
            "locations": {1: {i: (20, 2, 0) for i in range(1, count + 1)}, 2: {}},
            "spheres": [{1: set(range(1, count + 1))}],
        }
        with db_session:
            GameDataPackage(checksum=checksum, data=pickle.dumps(package))
            GameDataPackage(checksum="browser-receiver-v1", data=pickle.dumps(receiver_package))
            seed = Seed(multidata=b"\x03" + zlib.compress(pickle.dumps(multidata)), owner=owner)
            Slot(seed=seed, player_id=1, player_name="Fixture Player One", game=game)
            Slot(seed=seed, player_id=2, player_name="Fixture Player Two", game=receiver_game)
            room = Room(seed=seed, owner=owner, tracker=tracker, last_port=38281,
                        multisave=restricted_dumps({"location_checks": {(0, 1): set(range(1, count + 1))}}))
            room_id = room.id

        server = make_server("127.0.0.1", 0, app)
        base = f"http://127.0.0.1:{server.server_port}"

        def serve() -> None:
            try:
                server.serve_forever()
            finally:
                # Pony pools connections per thread. Release SQLite before deleting the Windows fixture.
                db.disconnect()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            def local_only(route: Route) -> None:
                url = route.request.url
                if url in datatables_assets:
                    mime = "text/css" if url.endswith(".css") else "application/javascript"
                    route.fulfill(status=200, content_type=mime, body=datatables_assets[url])
                elif urlsplit(url).netloc == urlsplit(base).netloc:
                    route.continue_()
                else:
                    route.abort()

            # Sign a fresh owner session locally, without reading any user cookie.
            with app.test_request_context():
                from flask import session
                session["_id"] = owner
                assert isinstance(app.session_interface, SecureCookieSessionInterface)
                signer = app.session_interface.get_signing_serializer(app)
                assert signer is not None
                session_cookie = signer.dumps(dict(session))
            suuid = app.jinja_env.filters["suuid"]
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                for width in (1280, 375):
                    context = browser.new_context(viewport={"width": width, "height": 900})
                    context.route("**/*", local_only)
                    page = context.new_page()
                    errors: list[str] = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    check_room(page, base, suuid(room_id), (game, receiver_game))
                    check_trackers(page, base, suuid(tracker))
                    context.add_cookies([{"name": app.config["SESSION_COOKIE_NAME"],
                                          "value": session_cookie, "url": base}])
                    check_content(page, base)
                    assert not errors, errors
                    context.close()
                    print(f"PASS ({width}px) room, links, multiworld, player, sphere tracker and user content")
                browser.close()
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
            db.disconnect()
            cache.clear()


if __name__ == "__main__":
    main()
