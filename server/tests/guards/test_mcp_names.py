"""The MCP's names follow the repo (CEMENGAL/CEM_Workspace#12, root decision 0050 point 8).

- The `.mcp.json` entries are `cem-<repo, lowercase>`: `cem-revitmcp` is production, and `cem-revitmcp-local` the same
  service on this computer, as `cem-api` and `cem-api-local` are (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30). Both run
  the same stdio bridge (hub_bridge.py, QA-1: one path Claude Code and Codex both understand) with the add-in's session;
  only the service's address differs, and which service the add-in attaches to is its build (Release production, Debug
  this computer).
- The server's own name (`serverInfo.name`, and the HTTP transport's Bearer realm) is `cem-revitmcp`, with no `-local`:
  the server is the same program wherever it runs, as CEM_API's `cem-api` is.
- The old entry name `cem-revit-ai` is gone from `.mcp.json`.
"""

import json
import re

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from starlette.testclient import TestClient

from cem_revit_mcp.http_transport import LoopbackHttpTransport
from cem_revit_mcp.hub_bridge import HubBridge
from cem_revit_mcp.server import RevitMcpServer

from ..paths import REPO

ENTRY = "cem-revitmcp-local"
SERVER_NAME = "cem-revitmcp"
OLD_ENTRY = "cem-revit-ai"
BRIDGE = ["-m", "cem_revit_mcp", "--transport", "bridge"]


@pytest.mark.anyio
async def test_the_server_calls_itself_cem_revitmcp():
    async with create_connected_server_and_client_session(RevitMcpServer()._mcp_server) as client:
        result = await client.initialize()
    assert result.serverInfo.name == SERVER_NAME


def test_the_mcp_json_entry_is_cem_revitmcp_local_the_service_on_this_computer():
    # The same service as NES's, on the add-in's «Este equipo» address (CEM_CSharpExtended's CemServiceChoice.ThisComputer) and the same
    # path (CEMENGAL/CEM_Workspace#47: the person's choice in the sign-in window, no longer a Debug build's).
    text = (REPO / ".mcp.json").read_text(encoding="utf-8")
    servers = json.loads(text)["mcpServers"]
    local, production = servers[ENTRY], servers[SERVER_NAME]
    assert local["type"] == "stdio"
    assert local["args"] == production["args"] == BRIDGE
    assert local["command"] == production["command"]
    assert local["env"] == {HubBridge.URL_ENV: "http://localhost:7445/revit/mcp"}
    assert not {"headers", "headersHelper", "url"} & set(local)  # no token in the file, no helper printing it
    assert OLD_ENTRY not in text


def test_the_default_entry_is_the_read_only_stdio_server():
    # The default mode (the user, 2026-11-30): this PC's Revit without a CEM sign-in, read-only (test_read_only.py).
    servers = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    entry = servers["cem-revitmcp-default"]
    assert entry["type"] == "stdio"
    assert entry["args"] == ["-m", "cem_revit_mcp"]


LINK = REPO / "plugin" / "Core" / "RevitServiceLink.cs"
# CEM_CSharpExtended's list of services (CEMENGAL/CEM_Workspace#68): the add-in gives it its route and port.
CHOICES = REPO.parent.parent / "CEM_CSharpExtended" / "CEM_CSharpExtended.Connection.Service" / "CemServiceChoice.cs"


def add_in_app() -> tuple[str, int]:
    """The route prefix and the local port the add-in gives the library (RevitServiceLink.App)."""
    found = re.search(r'App = new CemServiceApp\(McpLocalFiles\.App, "(/\w+)", (\d+), "RevitMCP", "Revit"\);', LINK.read_text(encoding="utf-8-sig"))
    assert found, "RevitServiceLink.App is not the pinned one"
    return found.group(1), int(found.group(2))


def test_the_local_entry_matches_the_add_ins_this_computer_service():
    route, port = add_in_app()
    url = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"][ENTRY]["env"][HubBridge.URL_ENV]
    assert url == f"http://localhost:{port}{route}/mcp"
    # «Este equipo» is the library's: http://localhost:<the application's port>.
    assert 'app => "http://localhost:" + app.LocalPort.ToString(CultureInfo.InvariantCulture)' in CHOICES.read_text(encoding="utf-8-sig")


def test_the_production_entry_matches_the_add_ins_nes_service():
    # CEMENGAL/CEM_Workspace#47: «NES (VPN)» in the add-in is the service the cem-revitmcp bridge reaches by default.
    route, _ = add_in_app()
    origin = HubBridge.hub_url({}).removesuffix(f"{route}/mcp")
    assert origin == "https://vpn.cemengal.app"
    assert f'"{origin}"' in CHOICES.read_text(encoding="utf-8-sig")


def test_the_http_bearer_realm_is_the_servers_name():
    transport = LoopbackHttpTransport(RevitMcpServer(), "e" * 64)
    port = LoopbackHttpTransport.DEFAULT_PORT
    with TestClient(transport.app(), base_url=f"http://127.0.0.1:{port}") as client:
        refused = client.post("/mcp", json={})
    assert refused.status_code == 401
    assert refused.headers["WWW-Authenticate"] == f'Bearer realm="{SERVER_NAME}"'


def test_the_production_entry_is_cem_revitmcp_the_bridge_to_vpn_cemengal_app():
    # CEMENGAL/CEM_Workspace#21: the plain name is the production version, the NES service. Since #41 it is reached through
    # the VPN only (CEM_APIProxy's Caddy, vpn.cemengal.app), never through the tunnel. The bridge's default address is
    # production's; its bearer is the session token the Revit add-in writes, read at each request.
    servers = json.loads((REPO / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    entry = servers[SERVER_NAME]
    assert entry["type"] == "stdio" and entry["args"] == BRIDGE
    assert HubBridge.URL_ENV not in entry.get("env", {})
    assert HubBridge.hub_url({}) == "https://vpn.cemengal.app/revit/mcp"
    assert not {"headers", "headersHelper", "url"} & set(entry)  # no token in the file
