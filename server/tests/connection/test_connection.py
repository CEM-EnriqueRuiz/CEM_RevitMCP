"""The socket client's target and framing (CEM_RevitMCP box: decisions/0021-loopback-only-socket.md).

The Revit plugin binds SocketService.BindAddress = IPAddress.Loopback (127.0.0.1 only), so the client connects to
127.0.0.1 explicitly, never 'localhost'. As the TS ConnectionManager/SocketClient did: a new socket per call, calls
serialized by one global lock, a 5 s connect timeout, and the answer buffered until it parses as JSON. Ported from the
TS tests/utils/connection.test.ts, plus the behaviours that file left to the code.
"""

import asyncio
import socket

import pytest

from cem_revit_mcp.connection import REVIT_HOST, REVIT_PORT, RevitConnection, RevitTokenFile

from .fake_revit import FakeRevit

TOKEN = "c" * 64

pytestmark = pytest.mark.anyio


@pytest.fixture
def token_file(tmp_path):
    path = tmp_path / "token"
    path.write_text(TOKEN)
    return path


def test_pins_the_client_to_ipv4_loopback_127_0_0_1_8080_not_localhost():
    assert REVIT_HOST == "127.0.0.1"
    assert REVIT_PORT == 8080
    connection = RevitConnection()
    assert (connection.host, connection.port) == ("127.0.0.1", 8080)


def test_the_connect_timeout_is_5_s():
    assert RevitConnection.CONNECT_TIMEOUT == 5


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


async def test_reaches_a_listener_bound_only_to_127_0_0_1_8080(tmp_path, monkeypatch):
    if not _port_free(REVIT_PORT):
        pytest.skip("port 8080 busy (e.g. the real plugin is running); nothing to assert against")
    # Every request carries the listener's token (0022); point the default token file at a scratch one.
    folder = tmp_path / "Cemengal" / "RevitMCP"
    folder.mkdir(parents=True)
    (folder / "token").write_text(TOKEN)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    async with FakeRevit(TOKEN, port=REVIT_PORT):
        result = await RevitConnection().call("where", {})
    assert result == {"method": "where", "localAddress": "127.0.0.1"}


async def test_with_revit_closed_the_error_names_the_port_and_the_button_to_press(token_file):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # nothing listens here once closed
    with pytest.raises(Exception) as error:
        await RevitConnection("127.0.0.1", port, RevitTokenFile(token_file)).call("say_hello", {})
    # As the other programs' local entries (CEMENGAL/CEM_Workspace#76): what could not be reached, and what to do.
    assert str(error.value) == (
        f"Cannot reach Revit at 127.0.0.1:{port}. In Revit, with a model open, press CEM_RevitMCP (Cemengal tab, panel CEM_AI)."
    )


async def test_buffers_an_answer_split_across_writes_until_it_parses(token_file):
    async with FakeRevit(TOKEN, chunks=7) as fake:
        result = await RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file)).call("unicode", {})
    assert result["text"].startswith("Revisión ñ € 漢字 ")
    assert len(result["text"]) == len("Revisión ñ € 漢字 ") + 200_000


async def test_a_new_socket_per_call_and_calls_serialized_by_one_global_lock(token_file):
    async with FakeRevit(TOKEN, delay=0.05) as fake:
        connections = [RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file)) for _ in range(2)]
        await asyncio.gather(*(connections[i % 2].call("first", {"i": i}) for i in range(6)))
    assert fake.connections == 6
    assert fake.most_open == 1  # never two Revit calls at once, even from two connection objects


async def test_a_socket_closed_before_the_answer_fails_at_once_and_names_the_command(token_file):
    async with FakeRevit(TOKEN, close=True) as fake:
        with pytest.raises(Exception) as error:
            await RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file)).call("say_hello", {})
    assert "say_hello" in str(error.value)
    assert len(fake.requests) == 1


async def test_a_revit_error_is_raised_with_its_message_and_not_retried(token_file):
    async with FakeRevit(TOKEN, error=(-32603, "Level 9 not found")) as fake:
        with pytest.raises(Exception) as error:
            await RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file)).call("create_level", {})
    assert str(error.value) == "Level 9 not found"
    assert len(fake.requests) == 1


async def test_a_revit_error_without_a_message_is_an_unknown_error(token_file):
    async with FakeRevit(TOKEN, error=(-32603, "")) as fake:
        with pytest.raises(Exception) as error:
            await RevitConnection("127.0.0.1", fake.port, RevitTokenFile(token_file)).call("create_level", {})
    assert str(error.value) == "Unknown error from Revit"
