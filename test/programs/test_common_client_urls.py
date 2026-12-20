"""Common client support for Randopolis room links."""

import argparse
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

import CommonClient


def test_text_client_url_argument_accepts_randopolis_and_decodes_credentials():
    args = argparse.Namespace(
        url="RaNdOpOlIs://Alice%20B:pass%2F@localhost:38281?game=Demo",
        connect=None,
        name=None,
        password=None,
    )

    result = CommonClient.handle_url_arg(args)

    assert result.url.scheme == "randopolis"
    assert result.connect == "Alice%20B:pass%2F@localhost:38281"
    assert result.name == "Alice B"
    assert result.password == "pass/"


@pytest.mark.parametrize("scheme", ["randopolis", "RANDOPOLIS", "ARCHIPELAGO"])
def test_server_loop_normalizes_custom_room_scheme_for_websockets(scheme, caplog):
    socket = _EmptySocket()
    ctx = SimpleNamespace(
        server=None,
        server_address=None,
        username=None,
        password=None,
        cancel_autoreconnect=Mock(return_value=False),
        _messagebox_connection_loss=None,
        max_size=1024,
        ui=None,
        current_reconnect_delay=0,
        starting_reconnect_delay=1,
        disconnected_intentionally=True,
        handle_connection_loss=Mock(),
        connection_closed=AsyncMock(),
        autoreconnect_task=None,
    )

    async def exercise():
        with patch.object(CommonClient.websockets, "connect", new=AsyncMock(return_value=socket)) as connect:
            with caplog.at_level("INFO", logger=CommonClient.logger.name):
                await CommonClient.server_loop(ctx, f"{scheme}://Alice:private-pass@localhost:38281")
        connect.assert_awaited_once_with("ws://Alice:private-pass@localhost:38281", port=38281,
                                         ping_timeout=None, ping_interval=None, ssl=None, max_size=1024)

    asyncio.run(exercise())
    assert ctx.server_address == "ws://Alice:private-pass@localhost:38281"
    assert ctx.username == "Alice" and ctx.password == "private-pass"
    assert "ws://localhost:38281" in caplog.text
    assert "private-pass" not in caplog.text
    ctx.handle_connection_loss.assert_not_called()


@pytest.mark.parametrize("host", ["[broken", "localhost:0", "localhost:65536", "host:", "host:invalid", ""])
def test_common_client_url_rejection_does_not_echo_credentials(host):
    class ErrorParser:
        def error(self, message):
            raise ValueError(message)

    args = argparse.Namespace(url=f"randopolis://Alice:private-pass@{host}", connect=None,
                              name=None, password=None)

    with pytest.raises(ValueError) as error:
        CommonClient.handle_url_arg(args, parser=ErrorParser())

    assert "private-pass" not in str(error.value)


class _EmptySocket:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration
