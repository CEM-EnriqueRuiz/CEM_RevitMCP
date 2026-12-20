"""relay_connection.py: a tools/base.py Connection over the WebSocket a user's Revit keeps open to the service (#21).

The add-in answers the service's JSON-RPC requests exactly as its local socket answers connection.py's, so a tool behaves
the same through either: the result, or a RevitError with Revit's message. As locally, one call at a time per Revit and
120 s per call; a Revit that goes away fails its pending call at once instead of leaving it to time out.
"""

import asyncio
import json

import pytest

from cem_revit_mcp.connection import RevitError
from cem_revit_mcp.relay_connection import RelayConnection

pytestmark = pytest.mark.anyio


class FakeAddin:
    """The add-in's end: records each request; the test answers it."""

    def __init__(self):
        self.sent: list[dict] = []
        self.closed: tuple[int, str] | None = None
        self.arrived = asyncio.Event()

    async def send(self, text: str) -> None:
        self.sent.append(json.loads(text))
        self.arrived.set()

    async def close(self, code: int, reason: str) -> None:
        self.closed = (code, reason)


def relay(addin: FakeAddin) -> RelayConnection:
    return RelayConnection(addin.send, addin.close, user_id=7, token="t")


async def answer_when_asked(addin: FakeAddin, connection: RelayConnection, reply: dict) -> None:
    await addin.arrived.wait()
    addin.arrived.clear()
    request = addin.sent[-1]
    connection.deliver(json.dumps({"jsonrpc": "2.0", "id": request["id"], **reply}))


async def test_a_call_sends_a_json_rpc_request_with_no_auth_param_and_returns_the_result():
    addin = FakeAddin()
    connection = relay(addin)
    answered = asyncio.create_task(answer_when_asked(addin, connection, {"result": {"ok": 1}}))
    assert await connection.call("get_warnings", {"limit": 3}) == {"ok": 1}
    await answered
    request = addin.sent[0]
    assert (request["jsonrpc"], request["method"], request["params"]) == ("2.0", "get_warnings", {"limit": 3})
    assert "auth" not in request["params"]


async def test_a_revit_error_is_raised_with_its_message():
    addin = FakeAddin()
    connection = relay(addin)
    asyncio.create_task(answer_when_asked(addin, connection, {"error": {"code": -32000, "message": "No document"}}))
    with pytest.raises(RevitError, match="No document"):
        await connection.call("get_warnings")


async def test_calls_are_serialized_one_at_a_time():
    addin = FakeAddin()
    connection = relay(addin)
    first = asyncio.create_task(connection.call("a"))
    second = asyncio.create_task(connection.call("b"))
    await addin.arrived.wait()
    await asyncio.sleep(0.05)
    assert [r["method"] for r in addin.sent] == ["a"]
    addin.arrived.clear()
    connection.deliver(json.dumps({"jsonrpc": "2.0", "id": addin.sent[0]["id"], "result": 1}))
    await addin.arrived.wait()
    connection.deliver(json.dumps({"jsonrpc": "2.0", "id": addin.sent[1]["id"], "result": 2}))
    assert (await first, await second) == (1, 2)


async def test_an_answer_to_another_id_or_garbage_is_ignored():
    addin = FakeAddin()
    connection = relay(addin)

    async def noise_then_answer():
        await addin.arrived.wait()
        connection.deliver("not json")
        connection.deliver(json.dumps({"jsonrpc": "2.0", "id": "other", "result": "wrong"}))
        connection.deliver(json.dumps({"jsonrpc": "2.0", "id": addin.sent[0]["id"], "result": "right"}))

    asyncio.create_task(noise_then_answer())
    assert await connection.call("x") == "right"


async def test_a_revit_that_goes_away_fails_its_pending_call_at_once():
    addin = FakeAddin()
    connection = relay(addin)
    call = asyncio.create_task(connection.call("x"))
    await addin.arrived.wait()
    connection.disconnected()
    with pytest.raises(RevitError, match="disconnected"):
        await asyncio.wait_for(call, 2)
    with pytest.raises(RevitError, match="disconnected"):
        await connection.call("y")


async def test_a_call_times_out_after_its_limit(monkeypatch):
    monkeypatch.setattr(RelayConnection, "TIMEOUT_SECONDS", 0.1)
    connection = relay(FakeAddin())
    with pytest.raises(RevitError, match="timed out"):
        await connection.call("slow")


def test_the_timeout_is_the_local_sockets_120_seconds():
    assert RelayConnection.TIMEOUT_SECONDS == 120


# CEMENGAL/CEM_Workspace#59: each Revit names its session; its label comes in session/label notifications


def test_a_relay_keeps_its_session_id_and_starts_with_an_empty_label():
    connection = RelayConnection(FakeAddin().send, FakeAddin().close, user_id=7, token="t", session_id="a" * 32)
    assert connection.session_id == "a" * 32
    assert connection.label() == {"machine": None, "pid": None, "document": None}


def test_without_a_session_id_it_is_the_legacy_one():
    assert relay(FakeAddin()).session_id == RelayConnection.LEGACY_SESSION == "legacy"


async def test_a_label_notification_updates_the_label_and_never_answers_a_pending_call():
    addin = FakeAddin()
    connection = relay(addin)
    call = asyncio.create_task(connection.call("x"))
    await addin.arrived.wait()
    connection.deliver(json.dumps({"jsonrpc": "2.0", "method": "session/label", "params": {"machine": "PC-A", "pid": 42, "document": "Torre.rvt"}}))
    await asyncio.sleep(0.05)
    assert not call.done()
    assert connection.label() == {"machine": "PC-A", "pid": 42, "document": "Torre.rvt"}
    connection.deliver(json.dumps({"jsonrpc": "2.0", "id": addin.sent[0]["id"], "result": "done"}))
    assert await call == "done"


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"machine": "M" * 500, "pid": 1, "document": "D" * 500}, {"machine": "M" * RelayConnection.LABEL_MAX, "pid": 1, "document": "D" * RelayConnection.LABEL_MAX}),
        ({"machine": 5, "pid": "7", "document": ["x"]}, {"machine": None, "pid": None, "document": None}),
        ({"pid": True}, {"machine": None, "pid": None, "document": None}),
        ({"pid": -3}, {"machine": None, "pid": None, "document": None}),
        ("not an object", {"machine": None, "pid": None, "document": None}),
    ],
)
def test_a_label_keeps_only_capped_strings_and_a_positive_integer_pid(params, expected):
    connection = relay(FakeAddin())
    connection.deliver(json.dumps({"jsonrpc": "2.0", "method": "session/label", "params": params}))
    assert connection.label() == expected


def test_another_notification_is_ignored():
    connection = relay(FakeAddin())
    connection.deliver(json.dumps({"jsonrpc": "2.0", "method": "other", "params": {"machine": "PC"}}))
    assert connection.label()["machine"] is None


# #59 fix batch, QA-1: one rule for a session id, here, used by the service and the bridge


@pytest.mark.parametrize("value, ok", [
    ("a" * 32, True), ("0123456789abcdef" * 2, True), ("legacy", True),
    ("A" * 32, False), ("a" * 31, False), ("a" * 33, False), ("a" * 32 + "\n", False), ("", False), (None, False), (5, False),
])
def test_is_session_id_is_32_lowercase_hex_or_legacy(value, ok):
    assert RelayConnection.is_session_id(value) is ok


def test_the_service_and_the_bridge_use_the_relays_rule():
    # CEMENGAL/CEM_Workspace#68: the service and the bridge are the shared core's (cem_mcp_service), and Revit's relay is
    # the core's with Revit's profile. The one rule is still the relay's: no module of either package has its own copy.
    from cem_mcp_service import hub_bridge as core_bridge, relay_connection as core_relay, service as core_service
    from cem_revit_mcp import hub_bridge, service

    assert core_service.RelayConnection is core_relay.RelayConnection and core_bridge.RelayConnection is core_relay.RelayConnection
    assert service.RelayConnection is RelayConnection and issubclass(RelayConnection, core_relay.RelayConnection)
    assert RelayConnection.is_session_id.__func__ is core_relay.RelayConnection.is_session_id.__func__
    for owner in (service.RevitMcpService, hub_bridge.HubBridge, core_service.McpService, core_bridge.HubBridge):
        assert not hasattr(owner, "is_session_id")
    for module in (service, hub_bridge, core_service, core_bridge):
        assert "[0-9a-f]{32}" not in open(module.__file__, encoding="utf-8").read()
