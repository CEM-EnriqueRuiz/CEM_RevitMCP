"""`python -m cem_revit_mcp` / `cem-revit-mcp`: stdio by default, what every .mcp.json runs.

`--transport http [--port P]` serves Streamable HTTP on 127.0.0.1 only, with a bearer token written to
%LOCALAPPDATA%\\Cemengal\\RevitMCP\\mcp-http-token at start and deleted at exit.
"""

import argparse
import signal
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
    server = RevitMcpServer(log_level="WARNING")
    if options.transport == "stdio":
        print("Revit MCP Server start success (stdio)", file=sys.stderr)
        server.run("stdio")
        return
    try:
        LoopbackHttpTransport.check_host(options.host)  # before anything is written
    except ValueError as error:
        print(f"cem-revit-mcp: {error}", file=sys.stderr)
        sys.exit(2)
    token_file = McpHttpToken()
    token = token_file.issue()
    # uvicorn stops on Ctrl+C, Ctrl+Break or SIGTERM, then raises the signal again under the handler it found. Python's
    # default for Ctrl+Break ends the process at once; this one unwinds it, so the token is revoked.
    for stop in _STOP_SIGNALS:
        signal.signal(stop, _unwind)
    try:
        transport = LoopbackHttpTransport(server, token, host=options.host, port=options.port)
        print(transport.banner(str(token_file.path)), file=sys.stderr)
        transport.uvicorn_server().run()
    except KeyboardInterrupt:
        pass
    finally:
        token_file.revoke(token)


_STOP_SIGNALS = tuple(getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGBREAK") if hasattr(signal, name))


def _unwind(signum, frame) -> None:
    raise KeyboardInterrupt
