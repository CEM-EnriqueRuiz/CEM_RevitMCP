"""Revit's profile says what the Revit service said before the shared core (CEMENGAL/CEM_Workspace#68), byte for byte.

The service, the relay and the bridge moved to cem_mcp_service, which names no software and composes every sentence
from a SoftwareProfile's words (cem_mcp_service/texts.py). An add-in, a client and a skill of the day before read the
same names and the same sentences, so each is pinned here against the literal the code held at a88e092: the routes,
the port, the header, the refusal, the two session tools and their descriptions, the variables, the files, the close
codes, the logger names, and every message that names Revit or its CEM_RevitMCP button.
"""

from pathlib import Path

from cem_mcp_service.texts import Texts

from cem_revit_mcp.cem_api_identity import CemApiIdentity
from cem_revit_mcp.connection import RevitError, RevitTokenFile
from cem_revit_mcp.hub_bridge import HubBridge
from cem_revit_mcp.profile import REVIT
from cem_revit_mcp.relay_connection import RelayConnection
from cem_revit_mcp.server import RevitMcpServer
from cem_revit_mcp.service import CallLog, RevitMcpService, ServiceGuard

T = Texts(REVIT)
ID = "a" * 32


def test_the_services_names_are_the_ones_before_the_core():
    assert RevitMcpService.DEFAULT_PORT == 7445
    assert (RevitMcpService.MCP_PATH, RevitMcpService.CONNECT_PATH) == ("/revit/mcp", "/revit/connect")
    assert RevitMcpService.SESSION_HEADER == "x-cem-revit-session"
    assert RevitMcpService.LEGACY_SESSION == "legacy"
    assert (RevitMcpService.MAX_SESSIONS, REVIT.max_sessions, RevitMcpService(identity=None).registry.max_sessions) == (8, 8, 8)
    assert (
        RevitMcpService.CLOSE_BAD_SESSION, RevitMcpService.CLOSE_SIGN_IN, RevitMcpService.CLOSE_REPLACED,
        RevitMcpService.CLOSE_TOO_MANY, RevitMcpService.CLOSE_UNAVAILABLE,
    ) == (4400, 4401, 4409, 4429, 4503)
    assert REVIT.realm == 'Bearer realm="cem-revitmcp"'
    assert REVIT.vpn_only == {"code": "revitmcp_vpn_only", "detail": "The RevitMCP service is reached through the VPN only"}
    assert ServiceGuard.CLOUDFLARE == ("cf-", "cdn-loop")
    assert RevitMcpServer.NAME == "cem-revitmcp"


def test_the_loggers_keep_their_names():
    assert CallLog.LOGGER == "cem_revit_mcp.service"
    assert CemApiIdentity.LOGGER == "cem_revit_mcp.cem_api_identity"


def test_the_relay_is_one_call_at_a_time_120_seconds_and_uvicorns_message_size():
    assert RelayConnection.TIMEOUT_SECONDS == 120 and RelayConnection.CONCURRENT_CALLS == 1
    assert REVIT.max_message_bytes == 16777216  # uvicorn's ws_max_size default, what the service took before
    assert (RelayConnection.LEGACY_SESSION, RelayConnection.LABEL_METHOD, RelayConnection.LABEL_MAX) == ("legacy", "session/label", 200)


def test_the_bridges_names_are_the_ones_before_the_core():
    assert HubBridge.NAME == "cem-revitmcp"
    assert HubBridge.DEFAULT_URL == "https://vpn.cemengal.app/revit/mcp"
    assert (HubBridge.URL_ENV, HubBridge.SESSION_ENV) == ("CEM_REVITMCP_HUB_URL", "CEM_REVITMCP_SESSION")
    assert (HubBridge.SESSION_TOKEN, HubBridge.SESSION_HEADER, HubBridge.USE_SESSION) == ("session-token", "X-Cem-Revit-Session", "revit_use_session")
    assert HubBridge.THIS_MACHINE == ("localhost", "127.0.0.1")
    assert (HubBridge.TIMEOUT.connect, HubBridge.TIMEOUT.read) == (30.0, 180.0)


def test_the_session_files_are_beside_the_sockets_token(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:\\Users\\someone\\AppData\\Local")
    folder = Path("C:\\Users\\someone\\AppData\\Local", "Cemengal", "RevitMCP")
    assert RevitTokenFile.default_path() == folder / "token"
    assert HubBridge("https://localhost/revit/mcp").session_file == folder / "session-token"


def test_the_two_session_tools_are_published_as_before():
    service = RevitMcpService(identity=None)
    tool = service.server.SESSIONS_TOOL
    assert tool.name == "revit_sessions"
    assert tool.description == (
        "CEMENGAL TOOL (RevitMCP sessions, read-only) — the Revits you have connected to the RevitMCP service, one per "
        "Revit window you signed in with CEM_RevitMCP: id, machine, Revit process id, active document, and which one "
        "this connection is bound to. With several, bind one with revit_use_session before any other call."
    )
    assert tool.inputSchema == {"type": "object", "properties": {}, "additionalProperties": False}
    use = HubBridge.USE_SESSION_TOOL
    assert use.name == "revit_use_session"
    assert use.description == (
        "CEMENGAL TOOL (RevitMCP sessions, read-only) — bind this connection to one of your connected Revits (an id "
        "from revit_sessions): every later Revit call goes to it, and fails if that Revit disconnects (never another "
        "one). Needed when you have several Revits connected."
    )
    assert use.inputSchema == {
        "type": "object",
        "properties": {"session": {"type": "string", "description": "The session id, as revit_sessions lists it"}},
        "required": ["session"],
        "additionalProperties": False,
    }


def test_the_service_serves_the_125_revit_tools_under_revits_version():
    from cem_revit_mcp import __version__
    from cem_revit_mcp.tools import ALL_TOOLS

    service = RevitMcpService(identity=None)
    assert list(service.server.service_tools) == [tool.name for tool in ALL_TOOLS] and len(ALL_TOOLS) == 125
    assert service.server._mcp_server.version == __version__ and service.server.name == "cem-revitmcp"
    assert service.port == 7445 and service.relay is RelayConnection


def test_what_a_tool_call_answers_is_worded_as_before():
    assert T.role_refusal("create_level", "editor", "ana@cemengal.com", "lector") == "create_level needs the CEM role editor; ana@cemengal.com is lector"
    assert T.bound_malformed() == "The bound Revit session id is malformed: call revit_sessions, then revit_use_session with one of its ids"
    assert T.bound_gone(ID) == (
        f"The Revit session {ID} this connection is bound to is not connected any more: call revit_sessions "
        "to see your connected Revits, then revit_use_session with one of them"
    )
    assert T.none_connected("ana@cemengal.com") == "No Revit is connected for ana@cemengal.com: in Revit, press CEM_RevitMCP (Cemengal tab, panel CEM_AI) and sign in"
    assert T.several_connected(2, "ana@cemengal.com", "x; y") == (
        "2 Revits are connected for ana@cemengal.com: x; y. Choose one with revit_use_session "
        "(its id) before calling a Revit tool"
    )
    assert T.session_expired("ana@cemengal.com") == "The Revit session of ana@cemengal.com has expired: sign in again in Revit (CEM_RevitMCP)"


def test_why_an_add_ins_link_is_closed_is_worded_as_before():
    assert Texts.CLOSE_EXPIRED == "Session expired: sign in again"
    assert Texts.CLOSE_SIGN_IN == "Sign in again"
    assert Texts.CLOSE_MALFORMED == "Malformed session id"
    assert T.close_too_many(8) == "Too many Revits connected: at most 8; close one, then press CEM_RevitMCP again"
    assert T.close_replaced() == "Replaced by a newer link of the same Revit session"


def test_the_log_lines_are_worded_as_before():
    assert T.log_expired() == "revit session expired"
    assert T.log_refused(ID, 8) == f"revit refused session={ID}: 8 already attached"
    assert T.log_attached(ID) == f"revit attached session={ID}"
    assert T.log_label(ID, "PC-1", 4242, "Torre.rvt") == f"revit label session={ID} machine=PC-1 pid=4242 document=Torre.rvt"
    assert T.log_detached(ID) == f"revit detached session={ID}"


def test_the_relays_errors_are_worded_as_before_and_are_revit_errors():
    assert T.relay_gone() == "Revit disconnected from the service: press CEM_RevitMCP in Revit again"
    assert T.relay_timed_out(120, "get_warnings") == "Command timed out after 120 s waiting for Revit: get_warnings"
    assert T.relay_dropped() == "Revit disconnected from the service before answering"
    assert T.relay_unknown_error() == "Unknown error from Revit"
    assert issubclass(RevitError, Exception) and RelayConnection.TEXTS.relay_gone() == T.relay_gone()


def test_the_bridges_messages_are_worded_as_before():
    assert HubBridge.NO_SESSION == "No Revit session: in Revit, press CEM_RevitMCP (Cemengal tab, panel CEM_AI) and sign in"
    assert HubBridge.REFUSED == "The Revit session is not valid any more: in Revit, press CEM_RevitMCP (Cemengal tab, panel CEM_AI) and sign in again"
    assert HubBridge.UNAVAILABLE == "The sign-in service is unavailable; try again shortly"
    assert T.session_env_invalid("nope") == "CEM_REVITMCP_SESSION must be a session id as revit_sessions lists it (32 lowercase hex, or legacy): 'nope'"
    assert T.url_env_invalid("http://nes/x") == (
        "CEM_REVITMCP_HUB_URL must be an https address, or plain http on this machine only (localhost, 127.0.0.1): 'http://nes/x'"
    )
    assert T.id_malformed() == "The session id is malformed: use an id exactly as revit_sessions lists it"
    assert T.sessions_not_listed() == "The RevitMCP service did not list the sessions"
    assert T.not_one_of_yours(ID) == f"{ID} is not one of your connected Revits: call revit_sessions and bind one of its ids"
    assert T.bound_to(ID, "PC-1", 4242, "Torre.rvt") == (
        f"Bound to the Revit session {ID}: PC-1 · pid 4242 · Torre.rvt. Every Revit call of this connection goes to it."
    )
    url = "http://localhost:7445/revit/mcp"
    assert T.not_sent(url, "why") == f"The Revit session was not sent to {url}: why"
    assert T.answered(url, 500) == f"The Revit MCP service at {url} answered HTTP 500"
    assert T.not_reachable(url, "ConnectError") == f"The Revit MCP service at {url} is not reachable (ConnectError)"
    assert T.could_not_reach(url, "ValueError") == f"The Revit MCP bridge could not reach the service at {url} (ValueError)"
