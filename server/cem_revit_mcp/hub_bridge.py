"""`python -m cem_revit_mcp --transport bridge`: the local stdio server every MCP client runs for the RevitMCP service.

CEMENGAL/CEM_Workspace#21, QA-1. The service (service.py) wants the add-in's CEM session as a bearer. Claude Code could
send it through a headersHelper; Codex reads a bearer only from an environment variable, so it could not. Both clients
understand a stdio server, so both run this one:
- each request reads the session the Revit add-in wrote when its user signed in (%LOCALAPPDATA%\\Cemengal\\RevitMCP\\
  session-token, this user only), so a new sign-in takes effect at the next request with no client restart;
- tools/list and tools/call are forwarded, as they are, to the service with the MCP SDK's own client, and the service
  decides everything (who the caller is, the tools their role reaches, which Revit the call goes to);
- the service is https://vpn.cemengal.app/revit/mcp, NES through the VPN only (CEM_APIProxy's Caddy, CEMENGAL/
  CEM_Workspace#41), or CEM_REVITMCP_HUB_URL (https:// anywhere; plain http:// only on this machine, the
  `cem-revitmcp-local` entry). It reaches nothing else: CEM_API is the service's business (cem_api_identity.py stays
  its only caller);
- on plain http, the session goes only when every listener on that port belongs to this Windows user (SEC-4,
  loopback_owner.py); otherwise nothing is sent and the client reads why.
The token never reaches a log line or an error; a missing or refused session says to sign in with CEM_RevitMCP in Revit.
"""

from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

import anyio
import httpx
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import McpError

from .connection import RevitTokenFile
from .loopback_owner import ListenerNotOwned, LoopbackListenerOwner

T = TypeVar("T")


class BridgeError(Exception):
    """What the client reads when the service could not answer: never the token."""


class HubBridge:
    NAME = "cem-revitmcp"
    DEFAULT_URL = "https://vpn.cemengal.app/revit/mcp"
    URL_ENV = "CEM_REVITMCP_HUB_URL"
    SESSION_TOKEN = "session-token"
    THIS_MACHINE = ("localhost", "127.0.0.1")
    # A call waits for Revit up to the service's own 120 s (relay_connection.py), plus the way there and back.
    TIMEOUT = httpx.Timeout(30.0, read=180.0)

    NO_SESSION = "No Revit session: in Revit, press CEM_RevitMCP (Cemengal tab) and sign in"
    REFUSED = "The Revit session is not valid any more: in Revit, press CEM_RevitMCP (Cemengal tab) and sign in again"
    UNAVAILABLE = "The sign-in service is unavailable; try again shortly"

    def __init__(self, url: str, session_file: Path | None = None, owner=LoopbackListenerOwner):
        self.url = url
        self.owner = owner  # who may receive the session on plain http (SEC-4)
        self.session_file = Path(session_file) if session_file else RevitTokenFile.default_path().with_name(self.SESSION_TOKEN)
        self.server = Server(self.NAME)
        self.server.list_tools()(self._list_tools)
        # The service validates the arguments and the result; the bridge passes both as they are.
        self.server.call_tool(validate_input=False)(self._call_tool)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "HubBridge":
        return cls(cls.hub_url(env))

    @classmethod
    def hub_url(cls, env: Mapping[str, str]) -> str:
        """The service's MCP address: the default, or CEM_REVITMCP_HUB_URL when it is https:// (any host) or http:// on
        this machine, with no user name or password."""
        raw = (env.get(cls.URL_ENV) or "").strip() or cls.DEFAULT_URL
        parts = urlsplit(raw)
        secure = parts.scheme == "https" and bool(parts.hostname)
        local = parts.scheme == "http" and parts.hostname in cls.THIS_MACHINE
        if not (secure or local) or parts.username or parts.password:
            raise ValueError(
                f"{cls.URL_ENV} must be an https address, or plain http on this machine only (localhost, 127.0.0.1): {raw!r}"
            )
        return raw

    def run(self) -> None:
        anyio.run(self._serve)

    async def _serve(self) -> None:
        async with stdio_server() as (read, write):
            await self.server.run(read, write, self.server.create_initialization_options())

    async def _list_tools(self, request: types.ListToolsRequest) -> types.ListToolsResult:
        return await self._forward(lambda session: session.list_tools())

    async def _call_tool(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        return await self._forward(lambda session: session.call_tool(name, arguments))

    def _session_token(self) -> str:
        try:
            token = RevitTokenFile.read_text(self.session_file)
        except OSError:
            token = ""
        if not token:
            raise BridgeError(self.NO_SESSION)
        return token

    def _require_owned_listener(self) -> None:
        """SEC-4: on plain http, the session goes only to a service this Windows user runs (loopback_owner.py); https
        needs no check, its certificate says who answers."""
        parts = urlsplit(self.url)
        if parts.scheme != "http":
            return
        try:
            self.owner.require_current_user(parts.port or 80)
        except ListenerNotOwned as refused:
            raise BridgeError(f"The Revit session was not sent to {self.url}: {refused}") from None

    async def _forward(self, action: Callable[[ClientSession], Awaitable[T]]) -> T:
        token = self._session_token()
        self._require_owned_listener()
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with httpx.AsyncClient(headers=headers, timeout=self.TIMEOUT, follow_redirects=False) as http:
                async with streamable_http_client(self.url, http_client=http) as (read, write, _):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        return await action(session)
        except Exception as error:  # an ExceptionGroup from the client's task group included
            raise self._explain(error) from None

    def _explain(self, error: BaseException) -> Exception:
        """The client's failure in words a person can act on; built from the error's kind, never its text, which could
        carry a request."""
        found = list(self._leaves(error))
        for leaf in found:
            if isinstance(leaf, McpError):
                return BridgeError(leaf.error.message)  # the service's own JSON-RPC error
            if isinstance(leaf, httpx.HTTPStatusError):
                status = leaf.response.status_code
                if status in (401, 403):
                    return BridgeError(self.REFUSED)
                if status == 503:
                    return BridgeError(self.UNAVAILABLE)
                return BridgeError(f"The Revit MCP service at {self.url} answered HTTP {status}")
        for leaf in found:
            if isinstance(leaf, httpx.TransportError):
                return BridgeError(f"The Revit MCP service at {self.url} is not reachable ({type(leaf).__name__})")
        kinds = ", ".join(sorted({type(leaf).__name__ for leaf in found})) or type(error).__name__
        return BridgeError(f"The Revit MCP bridge could not reach the service at {self.url} ({kinds})")

    @classmethod
    def _leaves(cls, error: BaseException):
        if isinstance(error, BaseExceptionGroup):
            for inner in error.exceptions:
                yield from cls._leaves(inner)
            return
        yield error
        if error.__cause__ is not None:
            yield from cls._leaves(error.__cause__)
