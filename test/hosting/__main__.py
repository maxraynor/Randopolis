"""Exercise generated and uploaded rooms in a disposable checkout with a temporary database."""

import logging
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from typing import Any

from werkzeug.test import Client as FlaskClient

from test.hosting.client import Client
from test.hosting.generate import generate_local
from test.hosting.serve import LocalServeGame, WebHostServeGame
from test.hosting.webhost import (create_room, get_app, get_multidata_for_room, set_multidata_for_room, start_room,
                                  stop_autogen, stop_autohost, upload_multidata, generate_remote)
from test.hosting.world import copy as copy_world, delete as delete_world

failure = False
fail_fast = True


def assert_true(condition: Any, msg: str = "") -> None:
    global failure
    if not condition:
        failure = True
        msg = f": {msg}" if msg else ""
        raise AssertionError(f"Assertion failed{msg}")


def assert_equal(first: Any, second: Any, msg: str = "") -> None:
    global failure
    if first != second:
        failure = True
        msg = f": {msg}" if msg else ""
        raise AssertionError(f"Assertion failed: {first} == {second}{msg}")


if fail_fast:
    expect_true = assert_true
    expect_equal = assert_equal
else:
    def expect_true(condition: Any, msg: str = "") -> None:
        global failure
        if not condition:
            failure = True
            tb = "".join(traceback.format_stack()[:-1])
            msg = f": {msg}" if msg else ""
            logging.error(f"Expectation failed{msg}\n{tb}")

    def expect_equal(first: Any, second: Any, msg: str = "") -> None:
        global failure
        if first != second:
            failure = True
            tb = "".join(traceback.format_stack()[:-1])
            msg = f": {msg}" if msg else ""
            logging.error(f"Expectation failed {first} == {second}{msg}\n{tb}")


def check_packages(packages: dict[str, Any], games: set[str], server: str) -> None:
    expect_equal(set(packages), games, f"Unexpected games in {server} data package")
    for game, package in packages.items():
        for key in ("item_name_groups", "location_name_groups"):
            expect_true(key not in package, f"Unexpected {key} in {server} data for {game}")


def check_progress(client: Client, expected: set[int], collect: bool, server: str) -> set[int]:
    """A save with the right number of checks but the wrong location IDs is still broken."""
    assert_equal(len(client.checked_locations), len(expected), f"Incorrect check count on {server}")
    assert_equal(set(client.checked_locations), expected, f"Incorrect saved checks on {server}")
    assert_true(expected.isdisjoint(client.missing_locations), f"Saved check still missing on {server}")
    if not collect:
        return expected
    location = min(client.missing_locations)
    client.collect([location])
    return expected | {location}


def verify_recovery(web: FlaskClient, room: str, game: str, expected: set[int]) -> None:
    """A room that fails to load must retain the exact checks once its multidata is restored."""
    old_data = get_multidata_for_room(web, room)
    print(f"Simulating a failed multidata load for {room}")
    set_multidata_for_room(web, room, bytes([0]))
    try:
        start_room(web, room, timeout=7)
    except TimeoutError:
        pass
    else:
        assert_true(False, "Room started with damaged multidata")
    finally:
        set_multidata_for_room(web, room, old_data)
    with WebHostServeGame(web, room) as host:
        sleep(.1)
        with Client(host.address, game, "Player1") as client:
            assert_equal(len(expected), 2)
            check_progress(client, expected, False, "restored WebHost")
            print("Save file recovered with both expected checks.")
        sleep(2)  # work around issue #5571


if __name__ == "__main__":
    import sys
    import warnings

    warnings.simplefilter("ignore", ResourceWarning)
    warnings.simplefilter("ignore", UserWarning)
    warnings.simplefilter("ignore", DeprecationWarning)

    with TemporaryDirectory() as tempdir:
        empty_file = str(Path(tempdir) / "empty")
        open(empty_file, "w").close()
        sys.argv += ["--config_override", empty_file]  # tests #5541
        multis = [["APQuest"], ["Temp World"], ["APQuest", "Temp World"]]
        data_paths: list[Path] = []
        rooms: list[str] = []

        copy_world("APQuest", "Temp World")
        try:
            for n, games in enumerate(multis, 1):
                print(f"Generating [{n}] {', '.join(games)} offline")
                multidata = generate_local(games, tempdir)
                print(f"Generated [{n}] {', '.join(games)} as {multidata}\n")
                data_paths.append(multidata)
        finally:
            delete_world("Temp World")

        webapp = get_app(tempdir)
        webhost_client = webapp.test_client()

        for n, multidata in enumerate(data_paths, 1):
            assert_true(multidata.is_file(), f"Missing generated archive for seed {n}")
            seed = upload_multidata(webhost_client, multidata)
            print(f"Uploaded [{n}] {multidata} as {seed}\n")
            room = create_room(webhost_client, seed)
            print(f"Started [{n}] {seed} as {room}\n")
            rooms.append(room)

        # Generate 1 extra game on WebHost
        from WebHostLib.autolauncher import autogen
        try:
            print("Generating APQuest online")
            autogen(webapp.config)
            sleep(5)  # until we have lazy loading of worlds, wait here for the process to start up
            seed = generate_remote(webhost_client, ["APQuest"])
        finally:
            stop_autogen()
        online_room = create_room(webhost_client, seed)

        print("Starting autohost")
        from WebHostLib.autolauncher import autohost
        try:
            autohost(webapp.config)

            # Exercise the WebHost-only seed separately. It has no local multidata file.
            from test.hosting.launcher_client import verify_online_room
            verify_online_room(webhost_client, online_room)

            saved: dict[str, set[int]] = {}
            for n, (multidata, room, games) in enumerate(zip(data_paths, rooms, multis, strict=True), 1):
                game = games[0]
                involved_games = {"Archipelago", *games}
                expected: set[int] = set()
                for count in range(3):
                    # Read only on the last iteration to verify the result after Ctrl+C.
                    print(f"\nTesting [{n}] {game} in {multidata} on customserver with {count} items collected")
                    with WebHostServeGame(webhost_client, room) as host:
                        sleep(.1)  # wait for the server to fully start
                        previous_address = host.address
                        with Client(host.address, game, "Player1") as client:
                            web_packages = client.games_packages
                            web_checks = check_progress(client, expected, count < 2, "WebHost")
                            if count == 1:
                                sleep(1)  # allow the host to receive the check
                                stop_autohost(True)  # simulate Ctrl+C
                                sleep(3)
                                autohost(webapp.config)
                                sleep(1)
                        sleep(2)  # work around issue #5571

                    try:
                        with Client(previous_address, game, "Player1"):
                            assert_true(False, "Server did not shut down")
                    except ConnectionError:
                        pass

                    check_packages(web_packages, involved_games, "WebHost")
                    print(f"\nTesting [{n}] {game} in {multidata} on MultiServer with {count} items collected")
                    with LocalServeGame(multidata) as local, Client(local.address, game, "Player1") as client:
                        local_packages = client.games_packages
                        local_checks = check_progress(client, expected, count < 2, "MultiServer")

                    check_packages(local_packages, involved_games, "MultiServer")
                    expect_equal(local_packages, web_packages, "WebHost data package differs from MultiServer")
                    assert_equal(local_checks, web_checks, "The servers disagree about the next check")
                    expected = web_checks
                saved[room] = expected

            sleep(5.5)  # make sure all tasks actually stopped
            verify_recovery(webhost_client, rooms[-1], multis[-1][0], saved[rooms[-1]])

        finally:
            print("Stopping autohost")
            stop_autohost(False)

    if failure:
        print("Some tests failed")
        exit(1)
    exit(0)
