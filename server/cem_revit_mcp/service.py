"""The Revit MCP service on NES (CEMENGAL/CEM_Workspace#21): one MCP endpoint for everyone, each call to its own Revit.

It serves plain HTTP on 127.0.0.1 only; the outside reaches it through the VPN only (CEMENGAL/CEM_Workspace#41):
CEM_APIProxy's Caddy terminates TLS on its VPN door, `https://vpn.cemengal.app` (a real certificate), and forwards
exactly `/revit/mcp` and `/revit/connect` to `http://127.0.0.1:7445`; its public door, Cloudflare's tunnel, never routes
them. Inside the VPN are the office network and the office router's WireGuard clients (CEMENGAL/CEM_Workspace#51); the
door is always named `vpn.cemengal.app`, never by an address. As a second wall, a request that carries a header only
Cloudflare adds (`cdn-loop`, any `cf-*`) came through the public edge: it is refused with 403 `revitmcp_vpn_only`
before anything else, its token included. A
person signs in with CEM_API's own login (`POST /auth/token`, from the Revit add-in), and the service asks CEM_API on
loopback who each token is (`GET /auth/me`, cem_api_identity.py). Two routes:
- `/revit/mcp`: the SDK's Streamable HTTP (stateless) with `Authorization: Bearer <token>`. CEM_API's `/auth/me` gives
  the user and role; `tools/list` shows only the tools that role reaches (tools/base.py's Role), `tools/call` refuses
  the others before anything reaches Revit, and a call goes only to a Revit of the same CEM_API user id: the session
  the `X-Cem-Revit-Session` header binds (the bridge's revit_use_session sets it), else the only one attached; with
  several and none bound the call lists them and asks to bind, and a bound session that is gone says so, never falling
  to another. `revit_sessions` lists the caller's own sessions; another user's session id is refused exactly like an
  unknown one (#59).
- WebSocket `/revit/connect`: the add-in attaches with the same token, after RevitAuth's licence check in Revit. Several
  Revits per user id (CEMENGAL/CEM_Workspace#59): one per (user id, session id), the session id the add-in names
  (`?session=<32 hex>`, one per Revit process; an add-in that names none is the `legacy` session, one per user as
  before). A reconnect of the same session replaces only that one (4409). Its token is checked again before each call, so an expired one
  is detached and told to sign in again (close code 4401). While CEM_API cannot say (down, or failing), nothing is
  detached: the add-in is closed with 4503 (unavailable: retry) and keeps its session.
Identity comes only from the bearer token: Caddy's `X-Forwarded-*` and the client address decide nothing (the Cloudflare
headers only refuse), and uvicorn's proxy headers are off. Any Origin header (a browser page) is refused. Each call is logged with its user id, email and
tool; every line the service writes, the SDK's and uvicorn's included, is escaped as the plugin's Logger escapes caller
text, so no caller text can start a line (SEC-1). Never a token or a password.
"""

import json
import logging
from collections.abc import Sequence
from typing import Any

import uvicorn
from mcp import types
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import JSONResponse, Response
from starlette.routing import WebSocketRoute
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket, WebSocketDisconnect

from .cem_api_identity import CemUser, IdentityRefused
from .http_transport import LoopbackListener
from .relay_connection import RelayConnection
from .server import RevitMcpServer
from .tools.base import Connection, Role, RevitTool


class CallLog:
    """One line per service event, caller text escaped as the plugin's Logger escapes it (EscapeForLog, CWE-117)."""

    LOGGER = "cem_revit_mcp.service"
    _NAMED = {"\r": "\\r", "\n": "\\n", "\t": "\\t"}

    @classmethod
    def escape(cls, value: Any) -> str:
        out = []
        for char in str(value):
            code = ord(char)
            if char in cls._NAMED:
                out.append(cls._NAMED[char])
            elif code < 0x20 or 0x7F <= code <= 0x9F or code in (0x2028, 0x2029):
                out.append(f"\\u{code:04x}")
            else:
                out.append(char)
        return "".join(out)

    @classmethod
    def configure(cls, stream) -> "ServiceLog":
        """Every line the service writes goes to `stream` through one escaping handler: the call log at INFO (FastMCP sets
        the root logger to WARNING, which would drop it), and the root logger's warnings (the MCP SDK's, uvicorn's) in
        place of FastMCP's handler, which writes caller text raw (the SDK logs an unlisted tool's name as given)."""
        return ServiceLog(stream)

    @classmethod
    def call(cls, user: CemUser, tool: str, outcome: str) -> None:
        logging.getLogger(cls.LOGGER).info(
            "call user=%d email=%s tool=%s outcome=%s", user.id, cls.escape(user.email), cls.escape(tool), outcome
        )

    @classmethod
    def event(cls, what: str, user: CemUser | None = None) -> None:
        who = f" user={user.id} email={cls.escape(user.email)}" if user else ""
        logging.getLogger(cls.LOGGER).info("%s%s", what, who)


class EscapedFormatter(logging.Formatter):
    """A whole record on one line: its message, arguments and traceback escaped (CallLog.escape), so a caller's newline
    cannot start a line of its own."""

    def format(self, record: logging.LogRecord) -> str:
        return CallLog.escape(super().format(record))


class ServiceLog:
    """The service's logging, installed by CallLog.configure; uninstall() puts back what was there (tests)."""

    FORMAT = "%(asctime)s %(name)s %(levelname)s %(message)s"
    # uvicorn's own loggers keep their handlers when a uvicorn ran with its default logging config in this process:
    # they are emptied and propagate to the root's escaping handler.
    UVICORN = ("uvicorn", "uvicorn.error", "uvicorn.access")

    def __init__(self, stream):
        self.handler = logging.StreamHandler(stream)
        self.handler.setFormatter(EscapedFormatter(self.FORMAT))
        root, calls = logging.getLogger(), logging.getLogger(CallLog.LOGGER)
        self._saved = {
            logger: (logger.handlers[:], logger.level, logger.propagate)
            for logger in (root, calls, *map(logging.getLogger, self.UVICORN))
        }
        root.handlers[:] = [self.handler]
        root.setLevel(logging.WARNING)
        calls.handlers[:] = [self.handler]
        calls.setLevel(logging.INFO)
        calls.propagate = False
        for name in self.UVICORN:
            logging.getLogger(name).handlers[:] = []
            logging.getLogger(name).propagate = True

    def uninstall(self) -> None:
        for logger, (handlers, level, propagate) in self._saved.items():
            logger.handlers[:] = handlers
            logger.setLevel(level)
            logger.propagate = propagate


class RevitRegistry:
    """(CEM_API user id, session id) -> that Revit (CEMENGAL/CEM_Workspace#59). Every lookup starts from the caller's user
    id, so another user's session is never found: it reads exactly as an unknown one. A user attaches at most
    MAX_SESSIONS Revits (CWE-770): a session already attached may always be attached again (it replaces itself)."""

    MAX_SESSIONS = 8

    def __init__(self):
        self._revits: dict[tuple[int, str], RelayConnection] = {}

    def attach(self, relay: RelayConnection) -> RelayConnection | None:
        key = (relay.user_id, relay.session_id)
        previous = self._revits.get(key)
        self._revits[key] = relay
        return previous

    def detach(self, relay: RelayConnection) -> None:
        key = (relay.user_id, relay.session_id)
        if self._revits.get(key) is relay:
            del self._revits[key]

    def full(self, user_id: int, session_id: str) -> bool:
        """Whether attaching this session would pass the user's cap: only a new session counts."""
        if (user_id, session_id) in self._revits:
            return False
        return sum(1 for uid, _ in self._revits if uid == user_id) >= self.MAX_SESSIONS

    def get(self, user_id: int, session_id: str) -> RelayConnection | None:
        return self._revits.get((user_id, session_id))

    def sessions(self, user_id: int) -> list[RelayConnection]:
        """The user's attached Revits, the oldest first."""
        return sorted((r for (uid, _), r in self._revits.items() if uid == user_id), key=lambda r: r.attached_at)


class ServiceMcpServer(RevitMcpServer):
    """The Revit MCP server as each caller sees it: the tools their role reaches, on their own Revit."""

    # CEMENGAL/CEM_Workspace#59: the service's own tool, never sent to Revit, open to every role (it shows only the
    # caller's own sessions). The bridge adds revit_use_session, which binds one of them.
    SESSIONS_TOOL = types.Tool(
        name="revit_sessions",
        description=(
            "CEMENGAL TOOL (RevitMCP sessions, read-only) — the Revits you have connected to the RevitMCP service, one per "
            "Revit window you signed in with CEM_RevitMCP: id, machine, Revit process id, active document, and which one "
            "this connection is bound to. With several, bind one with revit_use_session before any other call."
        ),
        inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
    )

    def __init__(self, service: "RevitMcpService"):
        super().__init__(log_level="WARNING")
        self.service = service

    def caller(self) -> CemUser:
        request = self.get_context().request_context.request
        user = getattr(request.state, "cem_user", None) if request is not None else None
        if not isinstance(user, CemUser):
            raise ToolError("Unauthorized")
        return user

    def shows(self, tool: RevitTool) -> bool:
        return Role.reaches(self.caller().role, tool.role)

    def refusal(self, tool: RevitTool) -> str | None:
        user = self.caller()
        if Role.reaches(user.role, tool.role):
            return None
        return f"{tool.name} needs the CEM role {tool.role}; {user.email} is {user.role}"

    def bound_session(self) -> str | None:
        """The session id this call's X-Cem-Revit-Session header binds, or None; a malformed one is refused."""
        request = self.get_context().request_context.request
        raw = request.headers.get(RevitMcpService.SESSION_HEADER) if request is not None else None
        if raw is None or raw.strip() == "":
            return None
        bound = raw.strip()
        if not RelayConnection.is_session_id(bound):
            raise ToolError("The bound Revit session id is malformed: call revit_sessions, then revit_use_session with one of its ids")
        return bound

    @staticmethod
    def describe(relay: RelayConnection) -> str:
        """One Revit as the caller's model reads it. The machine and the document title are third-party text (a shared
        model's name): their control characters are flattened as the log flattens them (CWE-74), so a title cannot
        start a line of its own in the model's text."""
        label = relay.label()
        pid = f"pid {label['pid']}" if label["pid"] else "pid ?"
        machine = CallLog.escape(label["machine"]) if label["machine"] else "?"
        document = CallLog.escape(label["document"]) if label["document"] else "no document"
        return f"{relay.session_id}: {machine} · {pid} · {document}"

    async def connection_for_call(self, tool: RevitTool) -> Connection:
        user = self.caller()
        bound = self.bound_session()
        if bound is not None:
            relay = self.service.registry.get(user.id, bound)
            if relay is None:
                raise ToolError(
                    f"The Revit session {bound} this connection is bound to is not connected any more: call revit_sessions "
                    "to see your connected Revits, then revit_use_session with one of them"
                )
        else:
            attached = self.service.registry.sessions(user.id)
            if not attached:
                raise ToolError(
                    f"No Revit is connected for {user.email}: in Revit, press CEM_RevitMCP (Cemengal tab) and sign in"
                )
            if len(attached) > 1:
                listed = "; ".join(self.describe(r) for r in attached)
                raise ToolError(
                    f"{len(attached)} Revits are connected for {user.email}: {listed}. Choose one with revit_use_session "
                    "(its id) before calling a Revit tool"
                )
            relay = attached[0]
        try:
            still = await self.service.identity.whoami(relay.token)
        except IdentityRefused as error:
            raise ToolError(str(error)) from None
        if still is None or still.id != user.id:
            self.service.registry.detach(relay)
            await relay.close(RevitMcpService.CLOSE_SIGN_IN, "Session expired: sign in again")
            CallLog.event("revit session expired", user)
            raise ToolError(f"The Revit session of {user.email} has expired: sign in again in Revit (CEM_RevitMCP)")
        return relay

    async def list_tools(self) -> list[types.Tool]:
        return [*await super().list_tools(), self.SESSIONS_TOOL]

    def sessions(self) -> Sequence[types.ContentBlock]:
        """revit_sessions: the caller's own attached Revits, never another user's."""
        user, bound = self.caller(), self.bound_session()
        listed = [
            {"id": r.session_id, **r.label(), "attached_at": r.attached_at, "bound": r.session_id == bound}
            for r in self.service.registry.sessions(user.id)
        ]
        return [types.TextContent(type="text", text=json.dumps({"sessions": listed}, ensure_ascii=False))]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Sequence[types.ContentBlock]:
        user = self.caller()
        try:
            if name == self.SESSIONS_TOOL.name:
                result = self.sessions()
            else:
                result = await super().call_tool(name, arguments)
        except ToolError:
            CallLog.call(user, name, "refused")
            raise
        CallLog.call(user, name, "ok")
        return result


class ServiceGuard:
    """ASGI middleware: through the VPN only; no browser pages anywhere; on /revit/mcp, the bearer token's CEM_API user,
    or 401."""

    REALM = 'Bearer realm="cem-revitmcp"'
    # CEMENGAL/CEM_Workspace#41: Cloudflare adds these to every request through its edge (cf-connecting-ip, cf-ray,
    # cf-ipcountry, cf-visitor, its Access's cf-access-*; cdn-loop), and Caddy's VPN door adds none of them. A name
    # starting with any of them is refused; it never says who the caller is (0029: only the bearer does).
    CLOUDFLARE = ("cf-", "cdn-loop")
    VPN_ONLY = {"code": "revitmcp_vpn_only", "detail": "The RevitMCP service is reached through the VPN only"}

    def __init__(self, app: ASGIApp, service: "RevitMcpService"):
        self.app = app
        self.service = service

    @classmethod
    def through_cloudflare(cls, scope: Scope) -> str | None:
        """The name of the first header of this request that only Cloudflare adds (never its value), or None."""
        for raw, _ in scope.get("headers", ()):
            name = raw.decode("latin-1").lower()
            if name.startswith(cls.CLOUDFLARE):
                return name
        return None

    async def refuse(self, scope: Scope, receive: Receive, send: Send, header: str) -> None:
        """403 revitmcp_vpn_only; a WebSocket is closed before it is accepted, so its handshake gets the 403."""
        CallLog.event(f"refused {scope['type']} {CallLog.escape(scope.get('path', ''))}: came through Cloudflare ({CallLog.escape(header)})")
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await JSONResponse(self.VPN_ONLY, status_code=403)(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if header := self.through_cloudflare(scope):
            await self.refuse(scope, receive, send, header)
            return
        headers = Headers(scope=scope)
        if "origin" in headers:
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            else:
                await Response("Invalid Origin header", status_code=403)(scope, receive, send)
            return
        if scope["type"] == "http" and scope["path"].rstrip("/") == RevitMcpService.MCP_PATH:
            try:
                user = await self.service.identity.whoami(RevitMcpService.bearer(headers))
            except IdentityRefused as error:
                await JSONResponse({"detail": str(error)}, status_code=error.status)(scope, receive, send)
                return
            if user is None:
                await Response("Unauthorized", status_code=401, headers={"WWW-Authenticate": self.REALM})(scope, receive, send)
                return
            scope.setdefault("state", {})["cem_user"] = user
        await self.app(scope, receive, send)


class RevitMcpService(LoopbackListener):
    DEFAULT_PORT = 7445  # beside CEM_API's 7443 on NES; 443, 8443/8444 and 9443/9444 are taken
    MCP_PATH = "/revit/mcp"
    CONNECT_PATH = "/revit/connect"
    CLOSE_SIGN_IN = 4401  # the add-in signs in again
    CLOSE_REPLACED = 4409  # a newer link of the same Revit session took over (#59: never another session's)
    CLOSE_BAD_SESSION = 4400  # the add-in named a malformed session id
    CLOSE_TOO_MANY = 4429  # the user already has MAX_SESSIONS Revits attached (#59, CWE-770)
    MAX_SESSIONS = RevitRegistry.MAX_SESSIONS
    SESSION_HEADER = "x-cem-revit-session"  # the bridge's binding (#59)
    LEGACY_SESSION = RelayConnection.LEGACY_SESSION
    # CEM_API cannot say now: the add-in keeps its session and retries. An application code (4000-4999): .NET Framework's
    # ClientWebSocket refuses 1013 (Try Again Later) as a protocol error, seen live.
    CLOSE_UNAVAILABLE = 4503

    def __init__(self, identity, host: str = LoopbackListener.HOST, port: int = DEFAULT_PORT):
        self.check_host(host)
        self.identity = identity  # CemApiIdentity, or a test's fake with the same two methods
        self.port = port
        self.registry = RevitRegistry()
        self.server = ServiceMcpServer(self)
        settings = self.server.settings
        settings.host = self.HOST
        settings.port = port
        settings.streamable_http_path = self.MCP_PATH
        settings.stateless_http = True
        settings.json_response = True
        # The Host is Caddy's VPN name (vpn.cemengal.app), so the SDK's Host allow-list does not apply here; ServiceGuard
        # refuses any Origin, and a bearer token a page cannot read is required on every call.
        settings.transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)

    @staticmethod
    def bearer(headers: Headers) -> str:
        scheme, _, token = headers.get("authorization", "").partition(" ")
        return token.strip() if scheme.lower() == "bearer" else ""

    def app(self) -> ASGIApp:
        app = self.server.streamable_http_app()
        app.router.routes.extend(
            [WebSocketRoute(self.CONNECT_PATH, self.connect)]
        )
        return ServiceGuard(app, self)

    async def connect(self, socket: WebSocket) -> None:
        token = self.bearer(socket.headers)
        try:
            user = await self.identity.whoami(token)
        except IdentityRefused as error:
            await socket.accept()
            await socket.close(self.CLOSE_UNAVAILABLE, str(error))
            return
        await socket.accept()
        if user is None:
            await socket.close(self.CLOSE_SIGN_IN, "Sign in again")
            return
        named = socket.query_params.get("session")
        # An add-in names a 32-hex id; "legacy" is the service's own name for one that names none, never claimed.
        if named is not None and (named == self.LEGACY_SESSION or not RelayConnection.is_session_id(named)):
            await socket.close(self.CLOSE_BAD_SESSION, "Malformed session id")
            return
        session_id = named or self.LEGACY_SESSION
        if self.registry.full(user.id, session_id):
            await socket.close(
                self.CLOSE_TOO_MANY,
                f"Too many Revits connected: at most {self.MAX_SESSIONS}; close one, then press CEM_RevitMCP again",
            )
            CallLog.event(f"revit refused session={session_id}: {self.MAX_SESSIONS} already attached", user)
            return
        relay = RelayConnection(socket.send_text, lambda code, reason: socket.close(code, reason), user.id, token, session_id)
        previous = self.registry.attach(relay)
        if previous is not None:
            await previous.close(self.CLOSE_REPLACED, "Replaced by a newer link of the same Revit session")
        CallLog.event(f"revit attached session={session_id}", user)
        try:
            while True:
                if relay.deliver(await socket.receive_text()):
                    label = relay.label()
                    CallLog.event(
                        f"revit label session={session_id} machine={CallLog.escape(label['machine'])} pid={label['pid']} "
                        f"document={CallLog.escape(label['document'])}",
                        user,
                    )
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            relay.disconnected()
            self.registry.detach(relay)
            CallLog.event(f"revit detached session={session_id}", user)

    def uvicorn_server(self, port: int | None = None) -> uvicorn.Server:
        """Plain HTTP on 127.0.0.1: TLS ends at Caddy's VPN door, and only a process on this machine reaches the port.
        uvicorn installs no handler of its own (log_config=None): its records reach the service's escaping one."""
        config = uvicorn.Config(
            self.app(),
            host=self.HOST,
            port=port or self.port,
            log_config=None,
            log_level="warning",
            lifespan="on",
            ws="websockets-sansio",
            proxy_headers=False,
            server_header=False,
        )
        return uvicorn.Server(config)
