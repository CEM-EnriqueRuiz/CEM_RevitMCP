"""`python -m cem_revit_mcp` / `cem-revit-mcp`: stdio by default, what the cem-revitmcp-default entry runs.

`--transport http [--port P]` serves Streamable HTTP on 127.0.0.1 only, with a bearer token written to
%LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token once the port is bound, and deleted at exit. stdio and http are the
default mode (CEMENGAL/CEM_Workspace#21): this PC's Revit without a CEM sign-in, a lector's tools only, and they never
call CEM_API.

`--transport service --cem-api-cert F [--port 7445]` is the RevitMCP service (service.py, CEMENGAL/CEM_Workspace#21),
the same code on NES and on a developer's PC: plain HTTP on 127.0.0.1 only (in production CEM_APIProxy's Caddy ends TLS
on its VPN door and forwards https://vpn.cemengal.app/revit/mcp and /revit/connect to it, CEMENGAL/CEM_Workspace#41;
Cloudflare's tunnel never does), CEM_API on this machine asked who each caller is (https://localhost at CEM_API's own
port: CEM_API_PORT, else 443), tools by role, each call to the caller's own Revit. Everything is checked before the
port is bound.

`--transport bridge` is what the `cem-revitmcp` and `cem-revitmcp-local` entries run (hub_bridge.py, QA-1): a stdio server
that forwards each request to the service with the session the Revit add-in wrote, so Claude Code and Codex reach the
service the same way. CEM_REVITMCP_HUB_URL names the service when it is not production's; CEM_REVITMCP_SESSION binds
one of the person's Revit sessions at start (CEMENGAL/CEM_Workspace#59; revit_sessions lists them, revit_use_session binds
one later). cem-revitmcp-default (stdio) stays one Revit per computer: the add-in's local socket is 127.0.0.1:8080, and
the first Revit that starts it answers.

Windows only: Revit, its token's ACL (decision 0022) and this server's are Windows ones.
"""

import argparse
import os
import signal
import socket
import sys

from .cem_api_identity import CemApiIdentity
from .http_token import McpHttpToken
from .http_transport import LoopbackHttpTransport
from .hub_bridge import HubBridge
from .service import CallLog, RevitMcpService
from .server import ReadOnlyMcpServer


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    # No abbreviations: the removed --cem-api would otherwise be read as --cem-api-cert.
    parser = argparse.ArgumentParser(prog="cem-revit-mcp", description="Cemengal's Revit MCP server (cem-revitmcp).", allow_abbrev=False)
    parser.add_argument("--transport", choices=("stdio", "http", "service", "bridge"), default="stdio", help="stdio (default), http, service or bridge")
    parser.add_argument("--host", default=LoopbackHttpTransport.HOST, help="http and service: 127.0.0.1, the only host allowed")
    parser.add_argument("--port", type=int, default=None, help=f"http: default {LoopbackHttpTransport.DEFAULT_PORT}; service: default {RevitMcpService.DEFAULT_PORT}")
    parser.add_argument(
        "--cem-api-cert", default=None,
        help="service only (required): the self-signed certificate the platform API on this machine presents, its certs/localhost-cert.pem",
    )
    options = parser.parse_args(argv)
    if options.port is None:
        options.port = RevitMcpService.DEFAULT_PORT if options.transport == "service" else LoopbackHttpTransport.DEFAULT_PORT
    return options


def main(argv: list[str] | None = None) -> None:
    options = parse_arguments(argv)
    if sys.platform != "win32":
        _fail("the Revit MCP server runs on Windows only, beside Revit, whose token ACL it relies on")
    if options.transport == "bridge":
        _run_bridge()
        return
    server = ReadOnlyMcpServer(log_level="WARNING")
    if options.transport == "stdio":
        print("Revit MCP Server start success (stdio)", file=sys.stderr)
        server.run("stdio")
        return
    if options.transport == "service":
        _run_service(options)
        return
    try:
        LoopbackHttpTransport.check_host(options.host)  # before anything is written
    except ValueError as error:
        _fail(str(error))
    try:
        listener = LoopbackHttpTransport.bind(options.port)
    except OSError as error:
        # Another server holds the port: its token file is its clients', so nothing is written or revoked here.
        _fail(f"cannot bind 127.0.0.1:{options.port} ({error.strerror or error}); is another server running on it?")
    token_file = McpHttpToken()
    token = None
    # uvicorn stops on Ctrl+C, Ctrl+Break or SIGTERM, then raises the signal again under the handler it found. Python's
    # default for Ctrl+Break ends the process at once; this one unwinds it, so the token is revoked.
    for stop in _STOP_SIGNALS:
        signal.signal(stop, _unwind)
    try:
        token = token_file.issue()  # only now that this run owns the port
        transport = LoopbackHttpTransport(server, token, host=options.host, port=options.port)
        print(transport.banner(str(token_file.path)), file=sys.stderr)
        transport.uvicorn_server().run(sockets=[listener])
    except KeyboardInterrupt:
        pass
    finally:
        listener.close()
        if token is not None:
            token_file.revoke(token)


def _run_bridge() -> None:
    try:
        bridge = HubBridge.from_env(os.environ)  # the address checked before anything runs
    except ValueError as error:
        _fail(str(error))
    bound = f", bound to the Revit session {bridge.bound}" if bridge.bound else ""
    print(f"Revit MCP bridge to {bridge.url} (stdio){bound}", file=sys.stderr)
    bridge.run()


def _run_service(options: argparse.Namespace) -> None:
    try:
        RevitMcpService.check_host(options.host)
        identity = CemApiIdentity.on_this_machine(options.cem_api_cert)
    except ValueError as error:
        _fail(str(error))
    service = RevitMcpService(identity, host=options.host, port=options.port)
    try:
        listener = RevitMcpService.bind(options.port)
    except OSError as error:
        _fail(f"cannot bind 127.0.0.1:{options.port} ({error.strerror or error}); is another service running on it?")
    CallLog.configure(sys.stderr)
    for stop in _STOP_SIGNALS:
        signal.signal(stop, _unwind)
    print(
        f"RevitMCP service on http://{RevitMcpService.HOST}:{options.port}{RevitMcpService.MCP_PATH} (Revit {RevitMcpService.CONNECT_PATH}); "
        f"who each token is, through {identity.base_url}",
        file=sys.stderr,
    )
    try:
        service.uvicorn_server().run(sockets=[listener])
    except KeyboardInterrupt:
        pass
    finally:
        listener.close()


def _fail(message: str) -> None:
    print(f"cem-revit-mcp: {message}", file=sys.stderr)
    sys.exit(2)


_STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGBREAK") if hasattr(signal, name))


def _unwind(signum, frame) -> None:
    raise KeyboardInterrupt
