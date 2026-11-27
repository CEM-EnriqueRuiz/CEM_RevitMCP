"""The opt-in Streamable HTTP transport: loopback only, and no way around decision 0022.

The socket to Revit runs any C#; its token (0022) is readable only by the Revit user. An HTTP endpoint any local
account could call would bypass that, so the transport:
- binds 127.0.0.1 only, and refuses to start on any other host;
- rejects a Host that is not a loopback name for its port, and any request with an Origin header (a browser), with the
  SDK's DNS-rebinding protection, as CEM_API's /mcp does (root 0040);
- requires `Authorization: Bearer <token>`, the token being a per-user file the server writes at startup with the same
  protected ACL as 0022's (user and SYSTEM only): see test_http_token.py.
"""

import json
import socket
import threading
import time

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from starlette.testclient import TestClient

from cem_revit_mcp.http_transport import LoopbackHttpTransport
from cem_revit_mcp.server import RevitMcpServer

TOKEN = "e" * 64
PORT = LoopbackHttpTransport.DEFAULT_PORT
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_the_default_port_is_not_revits_8080():
    assert PORT != 8080


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost", "::1", "::", "192.168.1.10", ""])
def test_refuses_to_start_on_any_host_but_127_0_0_1(host):
    with pytest.raises(ValueError, match="127.0.0.1"):
        LoopbackHttpTransport(RevitMcpServer(), TOKEN, host=host)


def test_refuses_an_empty_or_short_token():
    for token in ("", "abc"):
        with pytest.raises(ValueError):
            LoopbackHttpTransport(RevitMcpServer(), token)


@pytest.fixture
def client():
    transport = LoopbackHttpTransport(RevitMcpServer(), TOKEN, port=PORT)
    with TestClient(transport.app(), base_url=f"http://127.0.0.1:{PORT}") as test_client:
        yield test_client


def post(client, headers=None):
    return client.post("/mcp", content=json.dumps(INITIALIZE), headers={**MCP_HEADERS, **(headers or {})})


def test_the_right_bearer_token_from_a_loopback_host_is_served(client):
    response = post(client, {"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200


def test_localhost_with_the_port_is_a_loopback_host_name(client):
    response = post(client, {"Authorization": f"Bearer {TOKEN}", "Host": f"localhost:{PORT}"})
    assert response.status_code == 200


@pytest.mark.parametrize("authorization", [None, "", "Bearer", "Bearer ", f"Bearer {'f' * 64}", f"Basic {TOKEN}", f"bearer{TOKEN}", TOKEN])
def test_a_missing_or_wrong_bearer_token_is_refused(client, authorization):
    headers = {} if authorization is None else {"Authorization": authorization}
    response = post(client, headers)
    assert response.status_code == 401
    assert response.headers.get("www-authenticate", "").startswith("Bearer")
    assert TOKEN not in response.text


@pytest.mark.parametrize("host", ["evil.example", f"evil.example:{PORT}", f"127.0.0.1:{PORT + 1}", "192.168.1.10", f"[::1]:{PORT}"])
def test_a_foreign_host_header_is_refused_even_with_the_token(client, host):
    response = post(client, {"Authorization": f"Bearer {TOKEN}", "Host": host})
    assert response.status_code == 421


@pytest.mark.parametrize("origin", [f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}", "http://evil.example", "null", ""])
def test_any_origin_header_is_refused_even_a_loopback_one(client, origin):
    response = post(client, {"Authorization": f"Bearer {TOKEN}", "Origin": origin})
    assert response.status_code == 403


def test_a_get_or_delete_without_the_token_is_refused_too(client):
    assert client.get("/mcp", headers={"Accept": "text/event-stream"}).status_code == 401
    assert client.delete("/mcp").status_code == 401


def test_the_startup_banner_names_the_token_file_never_the_token():
    transport = LoopbackHttpTransport(RevitMcpServer(), TOKEN)
    banner = transport.banner("C:\\x\\mcp-http-token")
    assert "http://127.0.0.1:" in banner and "mcp-http-token" in banner
    assert TOKEN not in banner


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.anyio
async def test_a_real_mcp_client_lists_the_tools_over_http_with_the_token_and_is_refused_without_it():
    port = free_port()
    transport = LoopbackHttpTransport(RevitMcpServer(), TOKEN, port=port)
    server = transport.uvicorn_server()
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        url = f"http://127.0.0.1:{port}/mcp"
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"}) as http:
            async with streamable_http_client(url, http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
        assert len(tools.tools) == 125
        refused = httpx.post(url, json=INITIALIZE, headers=MCP_HEADERS)
        assert refused.status_code == 401
        # It listens on IPv4 loopback only.
        with pytest.raises(OSError):
            socket.create_connection(("::1", port), timeout=1).close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
