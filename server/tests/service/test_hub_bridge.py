"""hub_bridge.py: the stdio bridge every MCP client runs for the RevitMCP service (#21, QA-1).

Claude Code could send the add-in's session as a bearer through a headersHelper; Codex cannot (it reads a bearer only
from an environment variable), so both run one local stdio server, `python -m cem_revit_mcp --transport bridge`, that
reads %LOCALAPPDATA%\\Cemengal\\RevitMCP\\session-token on each request and forwards tools/list and tools/call to the
service with the MCP SDK's own client. Run here against the real service on an ephemeral loopback port.
"""

import json
import socket

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from cem_mcp_service.hub_bridge import BridgeError
from cem_revit_mcp.hub_bridge import HubBridge
from cem_mcp_service.loopback_owner import ListenerNotOwned, LoopbackListenerOwner
from cem_revit_mcp.service import RevitMcpService

from .test_service import Revit, Service, text

pytestmark = pytest.mark.anyio


@pytest.fixture
def service():
    running = Service()
    yield running
    running.stop()


@pytest.fixture
def session_file(tmp_path):
    return tmp_path / "Cemengal" / "RevitMCP" / "session-token"


def bridge_to(service: Service, session_file) -> HubBridge:
    return HubBridge(f"{service.base}{RevitMcpService.MCP_PATH}", session_file)


def sign_in(session_file, token: str) -> None:
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.write_text(token + "\r\n", encoding="ascii")


async def through(bridge: HubBridge, action):
    async with create_connected_server_and_client_session(bridge.server) as client:
        await client.initialize()
        return await action(client)


async def list_error(bridge: HubBridge) -> str:
    """tools/list's error as the client reads it (the in-memory session wraps it in an exception group)."""
    try:
        await through(bridge, lambda c: c.list_tools())
    except Exception as error:
        return " | ".join(str(leaf) for leaf in HubBridge._leaves(error))
    raise AssertionError("tools/list did not fail")


# Where the bridge goes: the service only


def test_the_default_is_the_production_service_through_the_vpn():
    # CEMENGAL/CEM_Workspace#41: the NES service through CEM_APIProxy's Caddy VPN door; Cloudflare's public door never routes it.
    assert HubBridge.hub_url({}) == "https://vpn.cemengal.app/revit/mcp" == HubBridge.DEFAULT_URL
    assert HubBridge.hub_url({"CEM_REVITMCP_HUB_URL": ""}) == HubBridge.DEFAULT_URL


@pytest.mark.parametrize(
    "url",
    ["http://localhost:7445/revit/mcp", "http://127.0.0.1:7445/revit/mcp", "https://cemengal.app/revit/mcp", "https://staging.cemengal.app/revit/mcp"],
)
def test_https_anywhere_or_plain_http_on_this_machine_is_accepted(url):
    assert HubBridge.hub_url({"CEM_REVITMCP_HUB_URL": url}) == url


@pytest.mark.parametrize(
    "url",
    ["http://cemengal.app/revit/mcp", "http://nes:7445/revit/mcp", "http://10.0.0.5:7445/revit/mcp", "ftp://localhost/x",
     "https://user:pw@cemengal.app/revit/mcp", "localhost:7445", "http://localhost.evil.com/revit/mcp"],
)
def test_plain_http_off_this_machine_or_anything_else_is_refused(url):
    with pytest.raises(ValueError, match="CEM_REVITMCP_HUB_URL"):
        HubBridge.hub_url({"CEM_REVITMCP_HUB_URL": url})


# What a client sees through it


async def test_tools_list_is_the_callers_roles_through_the_bridge(service, session_file):
    sign_in(session_file, "tok-lector")
    names = {t.name for t in (await through(bridge_to(service, session_file), lambda c: c.list_tools())).tools}
    assert "get_warnings" in names and "set_element_parameters" not in names and "send_code_to_revit" not in names


async def test_a_call_reaches_the_signed_in_users_own_revit(service, session_file):
    sign_in(session_file, "tok-editor")
    revit = Revit(service, "tok-editor", "editor's")
    try:
        result = await through(bridge_to(service, session_file), lambda c: c.call_tool("get_warnings", {}))
        assert not result.isError and "editor's" in text(result)
        assert [c["method"] for c in revit.commands] == ["get_warnings"]
    finally:
        revit.close()


async def test_the_session_is_read_again_on_each_request(service, session_file):
    # A new sign-in in Revit takes effect at the next request, with no client restart.
    bridge = bridge_to(service, session_file)

    async def both(client):
        sign_in(session_file, "tok-lector")
        lector = {t.name for t in (await client.list_tools()).tools}
        sign_in(session_file, "tok-admin")
        admin = {t.name for t in (await client.list_tools()).tools}
        return lector, admin

    lector, admin = await through(bridge, both)
    assert "send_code_to_revit" not in lector and "send_code_to_revit" in admin


async def test_a_role_refusal_comes_back_as_the_services_tool_error(service, session_file):
    sign_in(session_file, "tok-editor")
    result = await through(bridge_to(service, session_file), lambda c: c.call_tool("send_code_to_revit", {"code": "x"}))
    assert result.isError and "admin" in text(result)


# Failures: clear, and never the token


@pytest.mark.parametrize("content", [None, "", "  \n"], ids=["missing", "empty", "blank"])
async def test_without_a_session_it_says_to_sign_in_with_cem_revitmcp_in_revit(service, session_file, content):
    if content is not None:
        session_file.parent.mkdir(parents=True)
        session_file.write_text(content, encoding="ascii")
    bridge = bridge_to(service, session_file)
    result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    assert result.isError and "CEM_RevitMCP" in text(result) and "sign in" in text(result)
    assert "CEM_RevitMCP" in await list_error(bridge)


async def test_a_token_the_service_refuses_says_sign_in_again_without_the_token(service, session_file):
    sign_in(session_file, "tok-expired-secret")
    bridge = bridge_to(service, session_file)
    result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    assert result.isError and "sign in again" in text(result) and "CEM_RevitMCP" in text(result)
    assert "tok-expired-secret" not in text(result)
    listed = await list_error(bridge)
    assert "sign in again" in listed and "tok-expired-secret" not in listed


async def test_cem_api_down_is_unavailable_not_sign_in_again(service, session_file):
    sign_in(session_file, "tok-editor")
    service.identity.down = True
    result = await through(bridge_to(service, session_file), lambda c: c.call_tool("get_warnings", {}))
    assert result.isError and "unavailable" in text(result) and "sign in" not in text(result)


async def test_a_service_that_is_not_running_is_named_without_the_token(session_file):
    sign_in(session_file, "tok-editor")
    service = Service()
    service.stop()  # nothing listens on its port any more
    result = await through(bridge_to(service, session_file), lambda c: c.call_tool("get_warnings", {}))
    # On plain http the owner check finds no listener, so the session is not even offered (SEC-4).
    assert result.isError and "nothing listens on this machine's port" in text(result) and service.base in text(result)
    assert "tok-editor" not in text(result)


async def test_an_https_service_that_is_not_running_is_named_without_the_token(session_file):
    sign_in(session_file, "tok-editor")
    bridge = HubBridge(f"https://127.0.0.1:{_free_port()}/revit/mcp", session_file, owner=Refusing())
    result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    assert result.isError and "not reachable" in text(result) and bridge.url in text(result)
    assert "tok-editor" not in text(result)


# SEC-4: on plain http, the session goes only to this Windows user's listener


class Refusing:
    """An owner check that refuses every port, and records which ones it was asked about."""

    def __init__(self):
        self.ports = []

    def require_current_user(self, port: int) -> None:
        self.ports.append(port)
        raise ListenerNotOwned(f"the listener on port {port} (process 4242) belongs to another Windows user (S-1-5-18)")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


async def test_a_plain_http_listener_of_another_user_never_receives_the_session(session_file):
    sign_in(session_file, "tok-editor-secret")
    with socket.socket() as squatter:  # what another user's process would be, listening on the service's port
        squatter.bind(("127.0.0.1", 0))
        squatter.listen()
        squatter.setblocking(False)
        port = squatter.getsockname()[1]
        owner = Refusing()
        bridge = HubBridge(f"http://localhost:{port}/revit/mcp", session_file, owner=owner)
        result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
        listed = await list_error(bridge)
        with pytest.raises(BlockingIOError):
            squatter.accept()  # nobody connected: nothing left this process
    assert owner.ports == [port, port]
    for said in (text(result), listed):
        assert "belongs to another Windows user" in said and "not sent" in said and bridge.url in said
        assert "tok-editor-secret" not in said


async def test_the_owner_check_runs_on_the_urls_port_or_80(session_file):
    sign_in(session_file, "tok-editor")
    owner = Refusing()
    await through(HubBridge("http://127.0.0.1/revit/mcp", session_file, owner=owner), lambda c: c.call_tool("x", {}))
    assert owner.ports == [80]


async def test_https_needs_no_owner_check(session_file):
    sign_in(session_file, "tok-editor")
    owner = Refusing()
    bridge = HubBridge(f"https://localhost:{_free_port()}/revit/mcp", session_file, owner=owner)
    await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    assert owner.ports == []


async def test_without_a_session_nothing_is_checked_or_sent(session_file):
    owner = Refusing()
    result = await through(HubBridge("http://localhost:7445/revit/mcp", session_file, owner=owner), lambda c: c.call_tool("x", {}))
    assert "CEM_RevitMCP" in text(result) and owner.ports == []


def test_the_bridge_checks_with_the_loopback_owner_by_default():
    assert HubBridge("http://localhost:7445/revit/mcp").owner is LoopbackListenerOwner


async def test_the_bridge_calls_itself_cem_revitmcp(service, session_file):
    async with create_connected_server_and_client_session(bridge_to(service, session_file).server) as client:
        assert (await client.initialize()).serverInfo.name == "cem-revitmcp"


# Several Revits per person (CEMENGAL/CEM_Workspace#59): the bridge is one MCP connection, so it holds the binding.
# revit_use_session checks the id against the service's revit_sessions and binds it; every later request carries it in
# X-Cem-Revit-Session. CEM_REVITMCP_SESSION binds at start. Each Revit keeps its own session file
# (session-token.<session id>) beside the shared one, and the bridge reads the newest.

S1, S2 = "a" * 32, "b" * 32


def own_session(session_file, session_id: str, token: str, age: float = 0.0) -> None:
    own = session_file.with_name(f"{session_file.name}.{session_id}")
    sign_in(own, token)
    if age:
        import os
        import time as clock

        then = clock.time() - age
        os.utime(own, (then, then))


async def test_revit_use_session_is_listed_beside_the_services_tools(service, session_file):
    sign_in(session_file, "tok-lector")
    names = {t.name for t in (await through(bridge_to(service, session_file), lambda c: c.list_tools())).tools}
    assert {"revit_use_session", "revit_sessions", "get_warnings"} <= names


async def test_binding_a_session_sends_every_later_call_to_it(service, session_file):
    sign_in(session_file, "tok-editor")
    first, second = Revit(service, "tok-editor", "first", session=S1), Revit(service, "tok-editor", "second", session=S2)
    bridge = bridge_to(service, session_file)
    try:
        async def bind_then_call(client):
            unbound = await client.call_tool("get_warnings", {})
            bound = await client.call_tool("revit_use_session", {"session": S2})
            called = await client.call_tool("get_warnings", {})
            listed = await client.call_tool("revit_sessions", {})
            return unbound, bound, called, listed

        unbound, bound, called, listed = await through(bridge, bind_then_call)
        assert unbound.isError and "revit_use_session" in text(unbound)
        assert not bound.isError and S2 in text(bound)
        assert "second" in text(called) and first.commands == []
        assert {s["id"]: s["bound"] for s in __import__("json").loads(text(listed))["sessions"]} == {S1: False, S2: True}
        assert bridge.bound == S2
    finally:
        first.close()
        second.close()


async def test_binding_an_id_that_is_not_one_of_the_callers_sessions_is_refused_and_keeps_the_binding(service, session_file):
    sign_in(session_file, "tok-editor")
    mine = Revit(service, "tok-editor", "mine", session=S1)
    theirs = Revit(service, "tok-editor-b", "theirs", session=S2)
    bridge = bridge_to(service, session_file)
    try:
        async def tries(client):
            ok = await client.call_tool("revit_use_session", {"session": S1})
            foreign = await client.call_tool("revit_use_session", {"session": S2})
            return ok, foreign

        ok, foreign = await through(bridge, tries)
        assert not ok.isError and foreign.isError and "revit_sessions" in text(foreign)
        assert bridge.bound == S1 and theirs.commands == []
    finally:
        mine.close()
        theirs.close()


@pytest.mark.parametrize("bad", [None, "", "x", "A" * 32, 5])
async def test_a_malformed_id_is_refused_without_asking_the_service(service, session_file, bad):
    sign_in(session_file, "tok-editor")
    bridge = bridge_to(service, session_file)
    forwarded = []
    real = bridge._forward

    async def recording(action, **kwargs):
        forwarded.append(kwargs)
        return await real(action, **kwargs)

    bridge._forward = recording
    result = await through(bridge, lambda c: c.call_tool("revit_use_session", {} if bad is None else {"session": bad}))
    # The client's own tools/list may be forwarded; the service's revit_sessions (forwarded unbound) never is.
    assert result.isError and bridge.bound is None and {"bound": None} not in forwarded


async def test_a_bound_session_that_is_gone_says_so_and_never_falls_to_another(service, session_file):
    sign_in(session_file, "tok-editor")
    stays = Revit(service, "tok-editor", "stays", session=S2)
    bridge = HubBridge(f"{service.base}{RevitMcpService.MCP_PATH}", session_file, bound=S1)
    try:
        result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
        assert result.isError and S1 in text(result) and "not connected" in text(result)
        assert stays.commands == []
    finally:
        stays.close()


def test_cem_revitmcp_session_binds_at_start():
    assert HubBridge.from_env({"CEM_REVITMCP_SESSION": S1}).bound == S1
    assert HubBridge.from_env({"CEM_REVITMCP_SESSION": " "}).bound is None
    assert HubBridge.from_env({}).bound is None


@pytest.mark.parametrize("bad", ["x", "A" * 32, "a" * 31, "a b"])
def test_a_malformed_cem_revitmcp_session_is_refused_at_start(bad):
    with pytest.raises(ValueError, match="CEM_REVITMCP_SESSION"):
        HubBridge.from_env({"CEM_REVITMCP_SESSION": bad})


async def test_the_bridge_reads_the_newest_session_file_of_any_revit(service, session_file):
    # Revit B signed in last and closed: its files are gone, Revit A's own file is still there.
    own_session(session_file, S1, "tok-editor", age=60)
    own_session(session_file, S2, "tok-admin")
    names = {t.name for t in (await through(bridge_to(service, session_file), lambda c: c.list_tools())).tools}
    assert "send_code_to_revit" in names  # tok-admin, the newest


async def test_with_only_a_revits_own_session_file_the_bridge_still_reaches_the_service(service, session_file):
    own_session(session_file, S1, "tok-editor")
    revit = Revit(service, "tok-editor", "only", session=S1)
    try:
        result = await through(bridge_to(service, session_file), lambda c: c.call_tool("get_warnings", {}))
        assert "only" in text(result)
    finally:
        revit.close()


async def test_temp_files_and_other_names_beside_it_are_never_read(service, session_file):
    sign_in(session_file.with_name(f"session-token.{S1}.0123.tmp"), "tok-admin")
    sign_in(session_file.with_name("session-token.notanid"), "tok-admin")
    bridge = bridge_to(service, session_file)
    result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    assert result.isError and "CEM_RevitMCP" in text(result)


# #59 fix batch: two Revits of one Windows user may be signed in as different CEM accounts. A bound connection uses its
# session's own file, so the binding is never sent with the other account's token; the newest file only when it is gone.


async def test_a_bound_bridge_uses_its_sessions_own_token_not_the_newest(service, session_file):
    own_session(session_file, S1, "tok-editor", age=60)
    own_session(session_file, S2, "tok-editor-b")  # another account, signed in later
    mine = Revit(service, "tok-editor", "mine", session=S1)
    theirs = Revit(service, "tok-editor-b", "theirs", session=S2)
    try:
        bridge = HubBridge(f"{service.base}{RevitMcpService.MCP_PATH}", session_file, bound=S1)
        result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
        assert not result.isError and "mine" in text(result) and theirs.commands == []
    finally:
        mine.close()
        theirs.close()


async def test_binding_a_session_checks_it_with_that_sessions_own_token(service, session_file):
    own_session(session_file, S1, "tok-editor", age=60)
    own_session(session_file, S2, "tok-editor-b")
    mine = Revit(service, "tok-editor", "mine", session=S1)
    try:
        bridge = bridge_to(service, session_file)
        result = await through(bridge, lambda c: c.call_tool("revit_use_session", {"session": S1}))
        assert not result.isError and bridge.bound == S1
    finally:
        mine.close()


async def test_a_bound_bridge_whose_own_file_is_gone_falls_back_to_the_newest(service, session_file):
    own_session(session_file, S2, "tok-editor")
    revit = Revit(service, "tok-editor", "only", session=S1)
    try:
        bridge = HubBridge(f"{service.base}{RevitMcpService.MCP_PATH}", session_file, bound=S1)
        result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
        assert "only" in text(result)
    finally:
        revit.close()


def test_cem_revitmcp_session_accepts_legacy_and_its_words_say_so():
    # Doc drift: the words said "32 lowercase hex" while "legacy" (an add-in from before #59) is accepted too.
    assert HubBridge.session_from_env({"CEM_REVITMCP_SESSION": "legacy"}) == "legacy"
    assert "legacy" in HubBridge.session_from_env.__doc__
    with pytest.raises(ValueError, match="legacy"):
        HubBridge.session_from_env({"CEM_REVITMCP_SESSION": "x"})


# The session of one service never goes to the other (CEMENGAL/CEM_Workspace#68)
#
# The add-in's sign-in writes which «Servicio» it was for beside the session (service.json, #47). The shared session
# (session-token) is sent only to that service; a Revit's own copy (session-token.<session id>) is not judged by it; and
# without a valid service.json the session goes as it always did. Revit's two services: «NES», the default address
# through the VPN, and «Este equipo», this machine at Revit's port 7445.

LOCAL_URL = "http://localhost:7445/revit/mcp"


def choose(session_file, content: str) -> None:
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.with_name("service.json").write_text(content, encoding="utf-8")


@pytest.mark.parametrize(
    "saved_for, url",
    [("nes", LOCAL_URL), ("nes", "http://127.0.0.1:7445/revit/mcp"), ("local", HubBridge.DEFAULT_URL)],
    ids=["nes-session-to-this-machine", "nes-session-to-127", "local-session-to-nes"],
)
async def test_the_shared_session_of_one_service_is_never_sent_to_the_other(session_file, saved_for, url):
    sign_in(session_file, "tok-editor-secret")
    choose(session_file, json.dumps({"service": saved_for}))
    owner = Refusing()
    bridge = HubBridge(url, session_file, owner=owner)
    result = await through(bridge, lambda c: c.call_tool("get_warnings", {}))
    listed = await list_error(bridge)
    assert owner.ports == []  # refused before the listener is even looked at: nothing left this process
    for said in (text(result), listed):
        assert "was not sent" in said and "«Servicio»" in said and bridge.url in said
        assert "tok-editor-secret" not in said
    assert result.isError


@pytest.mark.parametrize("saved_for, url", [("local", LOCAL_URL), ("nes", HubBridge.DEFAULT_URL)], ids=["local", "nes"])
def test_the_shared_session_goes_to_the_service_it_was_signed_in_to(session_file, saved_for, url):
    sign_in(session_file, "tok-editor")
    choose(session_file, json.dumps({"service": saved_for}))
    assert HubBridge(url, session_file)._session_token() == "tok-editor"


@pytest.mark.parametrize(
    "content",
    [None, "", "not json", '{"service":"other"}', '{"service":"nes","more":1}', '["nes"]', '{"service":"nes","service":"local"}'],
    ids=["no-file", "empty", "not-json", "unknown-service", "another-key", "not-an-object", "twice"],
)
def test_without_a_valid_service_json_the_shared_session_goes_as_it_always_did(session_file, content):
    sign_in(session_file, "tok-editor")
    if content is not None:
        choose(session_file, content)
    for url in (LOCAL_URL, HubBridge.DEFAULT_URL):
        assert HubBridge(url, session_file)._session_token() == "tok-editor"


def test_a_revits_own_copy_is_not_judged_by_service_json(session_file):
    # The copy is for the service that Revit is attached to, and service.json may have changed since.
    choose(session_file, json.dumps({"service": "nes"}))
    own_session(session_file, S1, "tok-own")
    assert HubBridge(LOCAL_URL, session_file)._session_token() == "tok-own"  # the newest file, and the only one
    sign_in(session_file, "tok-shared")
    own_session(session_file, S1, "tok-own", age=60)
    assert HubBridge(LOCAL_URL, session_file)._session_token(S1) == "tok-own"  # a bound bridge: that Revit's own
    with pytest.raises(BridgeError):
        HubBridge(LOCAL_URL, session_file)._session_token()  # unbound, the shared one is the newest: refused


async def test_a_session_for_this_service_reaches_the_owner_check_and_no_further_than_the_rule_allows(session_file):
    sign_in(session_file, "tok-editor")
    choose(session_file, json.dumps({"service": "local"}))
    owner = Refusing()
    await through(HubBridge(LOCAL_URL, session_file, owner=owner), lambda c: c.call_tool("get_warnings", {}))
    assert owner.ports == [7445]


async def test_an_address_that_is_neither_service_is_not_judged(service, session_file):
    # A test's address, or another port of this machine: nothing says which service it is, as before #68.
    sign_in(session_file, "tok-lector")
    choose(session_file, json.dumps({"service": "nes"}))
    listed = await through(bridge_to(service, session_file), lambda c: c.list_tools())
    assert "revit_sessions" in [t.name for t in listed.tools]
