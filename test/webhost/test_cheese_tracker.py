import html
import pickle
import re
import zlib
from uuid import uuid4

from flask import url_for
from pony.orm import db_session

from NetUtils import ClientStatus, Hint, HintStatus, NetworkSlot, SlotType
from Utils import restricted_dumps
from WebHostLib import cache
from WebHostLib.models import GameDataPackage, Room, Seed
from . import TestBase


def _text(markup: str) -> str:
    """Approximate scraper::ElementRef::text().collect() followed by the Rust parser's trim."""
    return html.unescape(re.sub(r"<[^>]*>", "", markup)).strip()


def _table_section(html_text: str, table_id: str, section: str, cell_tag: str) -> list[list[str]]:
    table_match = re.search(
        rf'<table\b(?=[^>]*\bid=["\']{re.escape(table_id)}["\'])[^>]*>(.*?)</table>',
        html_text,
        re.DOTALL,
    )
    if table_match is None:
        raise AssertionError(f"missing table #{table_id}")
    section_match = re.search(rf"<{section}\b[^>]*>(.*?)</{section}>", table_match.group(1), re.DOTALL)
    if section_match is None:
        raise AssertionError(f"missing {section} in #{table_id}")
    return [
        [_text(cell) for cell in re.findall(rf"<{cell_tag}\b[^>]*>(.*?)</{cell_tag}>", row, re.DOTALL)]
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", section_match.group(1), re.DOTALL)
    ]


class TestCheeseTracker(TestBase):
    def setUp(self) -> None:
        from WebHostLib import cache

        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.tracker = uuid4()
        owner = uuid4()
        game = "Cheese Tracker Regression Game"
        checksum = f"cheese-tracker-test-{self.tracker.hex}"
        packages = {
            "checksum": checksum,
            "item_name_to_id": {"Cross-game Item": 20},
            "location_name_to_id": {f"Check {player}": 100 + player for player in range(1, 6)},
        }
        slot_info = {
            player: NetworkSlot(f"Player {player}", game, SlotType.player)
            for player in range(1, 6)
        }
        locations = {
            player: {100 + player: (20, 2, 0)}
            for player in range(1, 6)
        }
        multidata = {
            "datapackage": {game: {"checksum": checksum}},
            "seed_name": "Cheese Tracker Regression Seed",
            "slot_info": slot_info,
            "slot_data": {player: {} for player in slot_info},
            "precollected_items": {player: [] for player in slot_info},
            "locations": locations,
        }
        multisave = restricted_dumps({
            "client_game_state": {
                (0, player): status for player, status in enumerate((
                    ClientStatus.CLIENT_UNKNOWN,
                    ClientStatus.CLIENT_CONNECTED,
                    ClientStatus.CLIENT_READY,
                    ClientStatus.CLIENT_PLAYING,
                    ClientStatus.CLIENT_GOAL,
                ), start=1)
            },
            "location_checks": {(0, player): {100 + player} for player in slot_info},
            "hints": {(0, 1): {Hint(2, 1, 101, 20, True, "Some Entrance", 0, HintStatus.HINT_PRIORITY)}},
        })
        multidata_bytes = b"\x03" + zlib.compress(pickle.dumps(multidata))
        with db_session:
            GameDataPackage(checksum=checksum, data=pickle.dumps(packages))
            seed = Seed(multidata=multidata_bytes, owner=owner)
            Room(seed=seed, owner=owner, tracker=self.tracker, multisave=multisave)

    def test_generic_tracker_keeps_cheese_parser_keys_and_values(self) -> None:
        with self.app.test_request_context():
            tracker_url = url_for("get_multiworld_tracker", tracker=self.tracker)
        response = self.client.get(tracker_url)

        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        checks_headers = _table_section(page, "checks-table", "thead", "th")[0]
        hints_headers = _table_section(page, "hints-table", "thead", "th")[0]
        self.assertEqual(checks_headers, ["#", "Name", "Game", "Status", "Checks", "%", "LastActivity"])
        self.assertEqual(hints_headers, ["Finder", "Receiver", "Item", "Location", "Game", "Entrance", "Found"])

        checks_rows = _table_section(page, "checks-table", "tbody", "td")
        self.assertEqual(len(checks_rows), 5)
        self.assertEqual([row[3] for row in checks_rows], [
            "Disconnected", "Connected", "Ready", "Playing", "Goal Completed",
        ])
        hint_rows = _table_section(page, "hints-table", "tbody", "td")
        self.assertEqual(hint_rows, [[
            "Player 1", "Player 2", "Cross-game Item", "Check 1", "Cheese Tracker Regression Game",
            "Some Entrance", "✔",
        ]])

        # French labels remain in metadata/search while scraper-visible text stays in the parser's English vocabulary.
        self.assertIn('aria-label="Nom"', page)
        self.assertIn('data-label="Découvreur"', page)
        self.assertRegex(page, r'data-search="En jeu"')
