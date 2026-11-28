"""The MCP's names follow the repo (CEMENGAL/CEM_Workspace#12, root decision 0050 point 8).

- The `.mcp.json` entry is `cem-<repo, lowercase>`, plus `-local` because it runs on the user's computer, not
  production: `cem-revitmcp-local`. The plain name is kept for a production version.
- The server's own name (`serverInfo.name`, and the HTTP transport's Bearer realm) is `cem-revitmcp`, with no `-local`:
  the server is the same program wherever it runs, as CEM_API's `cem-api` is.
- The old entry name `cem-revit-ai` is gone from `.mcp.json`.
"""

import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from starlette.testclient import TestClient

from cem_revit_mcp.http_transport import LoopbackHttpTransport
from cem_revit_mcp.server import RevitMcpServer

from ..paths import REPO

ENTRY = "cem-revitmcp-local"
SERVER_NAME = "cem-revitmcp"
OLD_ENTRY = "cem-revit-ai"


@pytest.mark.anyio
async def test_the_server_calls_itself_cem_revitmcp():
    async with create_connected_server_and_client_session(RevitMcpServer()._mcp_server) as client:
        result = await client.initialize()
    assert result.serverInfo.name == SERVER_NAME


def test_the_mcp_json_entry_is_cem_revitmcp_local():
    text = (REPO / ".mcp.json").read_text(encoding="utf-8")
    servers = json.loads(text)["mcpServers"]
    assert ENTRY in servers
    assert servers[ENTRY]["args"] == ["-m", "cem_revit_mcp"]
    assert OLD_ENTRY not in text


def test_the_http_bearer_realm_is_the_servers_name():
    transport = LoopbackHttpTransport(RevitMcpServer(), "e" * 64)
    port = LoopbackHttpTransport.DEFAULT_PORT
    with TestClient(transport.app(), base_url=f"http://127.0.0.1:{port}") as client:
        refused = client.post("/mcp", json={})
    assert refused.status_code == 401
    assert refused.headers["WWW-Authenticate"] == f'Bearer realm="{SERVER_NAME}"'
