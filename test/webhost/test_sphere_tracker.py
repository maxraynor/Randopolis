import pickle
import zlib
from uuid import uuid4

from flask import url_for
from pony.orm import db_session

from NetUtils import NetworkSlot, SlotType
from Utils import restricted_dumps
from WebHostLib import cache
from WebHostLib.models import GameDataPackage, Room, Seed
from . import TestBase


class TestSphereTracker(TestBase):
    finder_game = "Sphere Test Game A"
    receiver_game = "Sphere Test Game B"
    unknown_game = "Uncatalogued Sphere Test Game"
    finder_name = "Finder <img src=x onerror=alert(1)>"
    receiver_name = 'Receiver "quoted" <script>alert(1)</script>'

    def setUp(self) -> None:
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def create_room(self, location_count: int, *, checked=(), include_spheres: bool = True,
                    empty_spheres: bool = False, unknown_last: bool = False):
        """Create a real Room/Seed with small synthetic multidata for the sphere endpoint."""
        tracker = uuid4()
        owner = uuid4()
        suffix = tracker.hex
        packages = {
            self.finder_game: {
                "checksum": f"sphere-test-game-a-{suffix}",
                "item_name_to_id": {"Local Item": 10},
                "location_name_to_id": {
                    f"Checkpoint {location_id}": location_id
                    for location_id in range(1, location_count + 1)
                    if not (unknown_last and location_id == location_count)
                },
            },
            self.receiver_game: {
                "checksum": f"sphere-test-game-b-{suffix}",
                "item_name_to_id": {"Cross-game Item": 20},
                "location_name_to_id": {},
            },
        }
        locations = {
            location_id: (
                999 if unknown_last and location_id == location_count else 20,
                3 if unknown_last and location_id == location_count else 2,
                0,
            )
            for location_id in range(1, location_count + 1)
        }
        multidata = {
            "datapackage": {
                game: {"checksum": package["checksum"]} for game, package in packages.items()
            },
            "seed_name": "Sphere Regression Seed",
            "slot_info": {
                1: NetworkSlot(self.finder_name, self.finder_game, SlotType.player),
                2: NetworkSlot("Receiver Player", self.receiver_game, SlotType.player),
                3: NetworkSlot(self.receiver_name, self.unknown_game, SlotType.player),
            },
            "slot_data": {1: {}, 2: {}, 3: {}},
            "precollected_items": {1: [], 2: [], 3: []},
            "locations": {1: locations, 2: {}, 3: {}},
        }
        if include_spheres:
            multidata["spheres"] = [] if empty_spheres else [{1: set(locations)}]

        multidata_bytes = b"\x03" + zlib.compress(pickle.dumps(multidata))
        multisave = restricted_dumps({"location_checks": {(0, 1): set(checked)}})
        with db_session:
            for package in packages.values():
                GameDataPackage(checksum=package["checksum"], data=pickle.dumps(package))
            seed = Seed(multidata=multidata_bytes, owner=owner)
            room = Room(seed=seed, owner=owner, tracker=tracker, multisave=multisave)
        return tracker

    def data_url(self, tracker) -> str:
        with self.app.test_request_context():
            return url_for("get_multiworld_sphere_tracker_data", tracker=tracker)

    def page_url(self, tracker) -> str:
        with self.app.test_request_context():
            return url_for("get_multiworld_sphere_tracker", tracker=tracker)

    def test_data_endpoint_scales_and_keeps_cross_game_names_as_json(self) -> None:
        tracker = self.create_room(1001, checked=range(1, 1002), unknown_last=True)

        response = self.client.get(self.data_url(tracker))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/json")
        payload = response.get_json()
        self.assertTrue(payload["sphere_data_available"])
        self.assertEqual(len(payload["data"]), 1001)
        rows_by_location = {row[4]: row for row in payload["data"]}
        self.assertEqual(rows_by_location["Checkpoint 1"], [
            1, self.finder_name, "Receiver Player", "Cross-game Item", "Checkpoint 1", self.finder_game,
        ])
        self.assertEqual(rows_by_location["Emplacement inconnu (ID : 1001)"], [
            1, self.finder_name, self.receiver_name,
            f"Objet du jeu inconnu {self.unknown_game} (ID : 999)",
            "Emplacement inconnu (ID : 1001)", self.finder_game,
        ])

        # Player names remain JSON strings and are absent from the HTML shell, where they could be interpreted as markup.
        page = self.client.get(self.page_url(tracker))
        self.assertEqual(page.status_code, 200)
        page_html = page.get_data(as_text=True)
        self.assertIn('id="tracker-wrapper"', page_html)
        self.assertIn("data-data-url=", page_html)
        self.assertIn('id="checks-table"', page_html)
        self.assertIn('id="sphere-tracker-status"', page_html)
        self.assertNotIn(self.receiver_name, page_html)

    def test_legacy_seed_without_spheres_returns_empty_data(self) -> None:
        for include_spheres, empty_spheres in ((False, False), (True, True)):
            with self.subTest(include_spheres=include_spheres, empty_spheres=empty_spheres):
                tracker = self.create_room(
                    1, checked={1}, include_spheres=include_spheres, empty_spheres=empty_spheres,
                )
                response = self.client.get(self.data_url(tracker))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json(), {"data": [], "sphere_data_available": False})
                cache.clear()

    def test_etag_refreshes_when_room_multisave_changes(self) -> None:
        tracker = self.create_room(1, checked=())
        endpoint = self.data_url(tracker)

        initial = self.client.get(endpoint)
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial.get_json()["data"], [])
        initial_etag = initial.headers["ETag"]
        unchanged = self.client.get(endpoint, headers={"If-None-Match": initial_etag})
        self.assertEqual(unchanged.status_code, 304)

        with db_session:
            room = Room.get(tracker=tracker)
            room.multisave = restricted_dumps({"location_checks": {(0, 1): {1}}})

        refreshed = self.client.get(endpoint, headers={"If-None-Match": initial_etag})
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(len(refreshed.get_json()["data"]), 1)
        self.assertNotEqual(refreshed.headers["ETag"], initial_etag)

    def test_unknown_tracker_is_404_for_shell_and_data(self) -> None:
        tracker = uuid4()
        self.assertEqual(self.client.get(self.page_url(tracker)).status_code, 404)
        self.assertEqual(self.client.get(self.data_url(tracker)).status_code, 404)

    def test_compressed_data_keeps_its_validator_when_unchanged(self) -> None:
        tracker = self.create_room(20, checked=range(1, 21))
        endpoint = self.data_url(tracker)
        headers = {"Accept-Encoding": "gzip"}
        response = self.client.get(endpoint, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Encoding"], "gzip")
        headers["If-None-Match"] = response.headers["ETag"]
        unchanged = self.client.get(endpoint, headers=headers)
        self.assertEqual(unchanged.status_code, 304)
        self.assertEqual(unchanged.headers["ETag"], headers["If-None-Match"])
