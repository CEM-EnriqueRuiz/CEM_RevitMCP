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

Several Revits per person (CEMENGAL/CEM_Workspace#59). The service is stateless and this process is one MCP connection,
so the binding lives here: `revit_use_session` (listed beside the service's tools) checks the id against the service's
`revit_sessions` (the caller's own only) and binds it; every later request carries it in `X-Cem-Revit-Session`, and the
service never sends a bound call to another Revit. CEM_REVITMCP_SESSION binds at start (an id as revit_sessions lists
it: 32 lowercase hex, or `legacy` for a Revit whose add-in predates #59). Each Revit keeps its own session file
(`session-token.<session id>`) beside the shared `session-token`. A bound connection uses its session's own file, so it
is never sent with the token of another CEM account signed in on another Revit; otherwise, or when that file is gone,
the newest of them is read, so closing the Revit that signed in last leaves the others reachable.
"""

from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

import json

import anyio
import httpx
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import McpError

from .connection import RevitTokenFile
from .relay_connection import RelayConnection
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

    SESSION_ENV = "CEM_REVITMCP_SESSION"
    SESSION_HEADER = "X-Cem-Revit-Session"
    USE_SESSION = "revit_use_session"
    USE_SESSION_TOOL = types.Tool(
        name=USE_SESSION,
        description=(
            "CEMENGAL TOOL (RevitMCP sessions, read-only) — bind this connection to one of your connected Revits (an id "
            "from revit_sessions): every later Revit call goes to it, and fails if that Revit disconnects (never another "
            "one). Needed when you have several Revits connected."
        ),
        inputSchema={
            "type": "object",
            "properties": {"session": {"type": "string", "description": "The session id, as revit_sessions lists it"}},
            "required": ["session"],
            "additionalProperties": False,
        },
    )

    NO_SESSION = "No Revit session: in Revit, press CEM_RevitMCP (Cemengal tab) and sign in"
    REFUSED = "The Revit session is not valid any more: in Revit, press CEM_RevitMCP (Cemengal tab) and sign in again"
    UNAVAILABLE = "The sign-in service is unavailable; try again shortly"

    def __init__(self, url: str, session_file: Path | None = None, owner=LoopbackListenerOwner, bound: str | None = None):
        self.url = url
        self.bound = bound  # the session id this connection is bound to (#59), or None
        self.owner = owner  # who may receive the session on plain http (SEC-4)
        self.session_file = Path(session_file) if session_file else RevitTokenFile.default_path().with_name(self.SESSION_TOKEN)
        self.server = Server(self.NAME)
        self.server.list_tools()(self._list_tools)
        # The service validates the arguments and the result; the bridge passes both as they are.
        self.server.call_tool(validate_input=False)(self._call_tool)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "HubBridge":
        return cls(cls.hub_url(env), bound=cls.session_from_env(env))

    @classmethod
    def session_from_env(cls, env: Mapping[str, str]) -> str | None:
        """CEM_REVITMCP_SESSION: a session id to bind at start, as revit_sessions lists it (32 lowercase hex, or legacy for
        a Revit whose add-in predates #59), or None."""
        raw = (env.get(cls.SESSION_ENV) or "").strip()
        if not raw:
            return None
        if not RelayConnection.is_session_id(raw):
            raise ValueError(
                f"{cls.SESSION_ENV} must be a session id as revit_sessions lists it (32 lowercase hex, or legacy): {raw!r}"
            )
        return raw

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
        listed = await self._forward(lambda session: session.list_tools())
        return types.ListToolsResult(tools=[*listed.tools, self.USE_SESSION_TOOL])

    async def _call_tool(self, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        if name == self.USE_SESSION:
            return await self._use_session(arguments)
        return await self._forward(lambda session: session.call_tool(name, arguments))

    @staticmethod
    def _said(text: str, error: bool = False) -> types.CallToolResult:
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)], isError=error)

    async def _use_session(self, arguments: dict[str, Any]) -> types.CallToolResult:
        """Binds this connection to one of the caller's own sessions, checked against the service's revit_sessions;
        a refused id leaves the binding as it was."""
        wanted = (arguments or {}).get("session")
        if not RelayConnection.is_session_id(wanted):
            return self._said("The session id is malformed: use an id exactly as revit_sessions lists it", error=True)
        # Checked with that session's own token when its file is here: the account that attached it.
        listed = await self._forward(lambda session: session.call_tool("revit_sessions", {}), bound=None, token_of=wanted)
        if listed.isError:
            return listed
        try:
            sessions = json.loads("".join(b.text for b in listed.content if b.type == "text"))["sessions"]
        except (ValueError, KeyError, TypeError):
            return self._said("The RevitMCP service did not list the sessions", error=True)
        found = next((s for s in sessions if isinstance(s, dict) and s.get("id") == wanted), None)
        if found is None:
            return self._said(
                f"{wanted} is not one of your connected Revits: call revit_sessions and bind one of its ids", error=True
            )
        self.bound = wanted
        return self._said(
            f"Bound to the Revit session {wanted}: {found.get('machine') or '?'} · pid {found.get('pid') or '?'} · "
            f"{found.get('document') or 'no document'}. Every Revit call of this connection goes to it."
        )

    def _session_files(self) -> list[Path]:
        """The shared session file and each Revit's own (session-token.<session id>), never a temp file or other name."""
        try:
            beside = [p for p in self.session_file.parent.iterdir() if self._own_session(p.name) is not None]
        except OSError:
            beside = []
        return [self.session_file, *beside]

    def _own_session(self, name: str) -> str | None:
        """The session id of a Revit's own file name, session-token.<32 hex>, or None (a temp file, another name)."""
        prefix = self.session_file.name + "."
        session_id = name[len(prefix):] if name.startswith(prefix) else None
        ok = session_id != RelayConnection.LEGACY_SESSION and RelayConnection.is_session_id(session_id)
        return session_id if ok else None

    def _session_token(self, session_id: str | None = None) -> str:
        """The session to send (#59). With a session id whose own file is here, that file's: the CEM account that
        attached that Revit, which may not be the one that signed in last. Otherwise the newest session any Revit of
        this Windows user wrote: the service decides by the user id behind it."""
        if session_id is not None and session_id != RelayConnection.LEGACY_SESSION:
            try:
                token = RevitTokenFile.read_text(self.session_file.with_name(f"{self.session_file.name}.{session_id}"))
            except OSError:
                token = ""
            if token:
                return token
        found = []
        for path in self._session_files():
            try:
                modified = path.stat().st_mtime
                token = RevitTokenFile.read_text(path)
            except OSError:
                continue
            if token:
                found.append((modified, token))
        if not found:
            raise BridgeError(self.NO_SESSION)
        return max(found, key=lambda pair: pair[0])[1]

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

    _UNSET = object()

    async def _forward(
        self, action: Callable[[ClientSession], Awaitable[T]], bound: Any = _UNSET, token_of: str | None = None
    ) -> T:
        session_id = self.bound if bound is self._UNSET else bound
        token = self._session_token(token_of or session_id)
        self._require_owned_listener()
        headers = {"Authorization": f"Bearer {token}"}
        if session_id:
            headers[self.SESSION_HEADER] = session_id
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
