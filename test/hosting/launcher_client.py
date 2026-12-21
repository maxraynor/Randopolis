"""Follow the two real links of a generated room through the launcher and the shared network client."""

import argparse
import asyncio
import html
import re
from time import sleep
from typing import Any
from urllib.parse import parse_qs

from werkzeug.test import Client

import Launcher
from CommonClient import CommonContext, handle_url_arg
from test.hosting.serve import WebHostServeGame


class QuestClient(CommonContext):
    """Provide the APQuest login without launching its game window. Keep the actual client protocol."""

    game = "APQuest"
    items_handling = 0b111

    def __init__(self) -> None:
        super().__init__()
        self.connected = asyncio.Event()
        self.updated = asyncio.Event()

    async def server_auth(self, password_requested: bool = False) -> None:
        await self.get_username()
        await self.send_connect()

    def on_package(self, cmd: str, args: dict[str, Any]) -> None:
        if cmd == "Connected":
            self.connected.set()
        elif cmd == "RoomUpdate" and args.get("checked_locations"):
            self.updated.set()


async def _check_link(uri: str, room: str, address: str, saved: int | None) -> int:
    normalized = Launcher._parse_open_uri_argument(["--open-uri", uri])
    assert normalized and normalized.startswith("archipelago://")
    clients, text_client = Launcher.handle_uri(normalized)
    assert text_client and any(c.game_name == "APQuest" for c in clients)
    args = handle_url_arg(argparse.Namespace(url=normalized, name=None, password=None))
    assert parse_qs(args.url.query)["room"] == [room] and args.name == "Player1"
    assert args.url.hostname in {"127.0.0.1", "localhost"} and args.connect.rsplit("@", 1)[-1] == address

    ctx = QuestClient()
    try:
        async with asyncio.timeout(30):
            await ctx.connect(args.connect)
            await ctx.connected.wait()
            assert ctx.slot == 1 and ctx.slot_info[ctx.slot].game == ctx.game
            if saved is not None:
                # A fresh context cannot replay the first client's local state.
                assert ctx.checked_locations == {saved} and saved not in ctx.missing_locations
                duplicate = await ctx.check_locations([saved])
                assert not duplicate
                return saved

            assert not ctx.checked_locations and ctx.missing_locations
            location = min(ctx.missing_locations)
            sent = await ctx.check_locations([location])
            assert sent == {location}
            await ctx.updated.wait()
            assert ctx.checked_locations == {location} and not ctx.pending_locations
            return location
    finally:
        await asyncio.wait_for(ctx.shutdown(), 15)


def verify_online_room(web: Client, room: str) -> None:
    saved: int | None = None
    for scheme in ("randopolis", "archipelago"):
        print(f"Testing {scheme} link in the WebHost-generated room")
        with WebHostServeGame(web, room) as host:
            response = web.get(f"/room/{room}")
            assert response.status_code == 200
            links = re.findall(fr'href="({scheme}://[^"]+)"', response.text)
            assert len(links) == 1, f"Expected one {scheme} link for the APQuest slot"
            saved = asyncio.run(_check_link(html.unescape(links[0]), room, host.address, saved))
            sleep(2)  # allow the host's periodic save to finish before /exit, see #5571
    print("Both launcher links and the saved check survived a room restart.")
