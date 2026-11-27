"""`python -m cem_revit_mcp` / `cem-revit-mcp`: stdio by default, what every .mcp.json runs.

`--transport http [--port P]` serves Streamable HTTP on 127.0.0.1 only, with a bearer token written to
%LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token once the port is bound, and deleted at exit.

Windows only: Revit, its token's ACL (decision 0022) and this server's are Windows ones.
"""

import argparse
import signal
import socket
import sys

from .http_token import McpHttpToken
from .http_transport import LoopbackHttpTransport
from .server import RevitMcpServer


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="cem-revit-mcp", description="Cemengal's Revit MCP server (cem-revit-ai).")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio", help="stdio (default) or http")
    parser.add_argument("--host", default=LoopbackHttpTransport.HOST, help="http only: 127.0.0.1, the only host allowed")
    parser.add_argument("--port", type=int, default=LoopbackHttpTransport.DEFAULT_PORT, help="http only: the port")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    options = parse_arguments(argv)
    if sys.platform != "win32":
        _fail("the Revit MCP server runs on Windows only, beside Revit, whose token ACL it relies on")
    server = RevitMcpServer(log_level="WARNING")
    if options.transport == "stdio":
        print("Revit MCP Server start success (stdio)", file=sys.stderr)
        server.run("stdio")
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


def _fail(message: str) -> None:
    print(f"cem-revit-mcp: {message}", file=sys.stderr)
    sys.exit(2)


_STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGBREAK") if hasattr(signal, name))


def _unwind(signum, frame) -> None:
    raise KeyboardInterrupt
