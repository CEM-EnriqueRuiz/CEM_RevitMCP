"""The opt-in Streamable HTTP transport (the SDK's), on 127.0.0.1 only and behind a per-user bearer token.

The Revit socket runs any C#; decision 0022 keeps every other Windows account away from it. This endpoint must not
become a way around that, so:
- it binds 127.0.0.1 only, and refuses to start on any other host (not even "localhost", which may resolve to ::1);
- the SDK's DNS-rebinding protection rejects a Host that is not 127.0.0.1 or localhost on this port (421) and any
  request with an Origin header, a browser's (403), as CEM_API's /mcp does (root 0040);
- every request needs `Authorization: Bearer <token>`, the token from McpHttpToken's per-user file, compared in
  constant time; without it, 401 before the SDK sees the request.
"""

import hmac

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from .server import RevitMcpServer


class BearerTokenGuard:
    """ASGI middleware: refuses every HTTP request without the bearer token (the app's lifespan passes through)."""

    def __init__(self, app: ASGIApp, token: str):
        self.app = app
        self._expected = token.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "lifespan" and not self._authorised(scope):
            refusal = Response("Unauthorized", status_code=401, headers={"WWW-Authenticate": 'Bearer realm="cem-revit-ai"'})
            await refusal(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _authorised(self, scope: Scope) -> bool:
        scheme, _, presented = Headers(scope=scope).get("authorization", "").partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(presented.strip().encode("utf-8"), self._expected)


class LoopbackHttpTransport:
    HOST = "127.0.0.1"
    DEFAULT_PORT = 8765  # not Revit's 8080
    PATH = "/mcp"

    def __init__(self, server: RevitMcpServer, token: str, host: str = HOST, port: int = DEFAULT_PORT):
        self.check_host(host)
        if len(token) < 32:
            raise ValueError("The MCP HTTP bearer token must be at least 32 characters")
        self.server = server
        self.port = port
        self._token = token
        server.settings.host = self.HOST
        server.settings.port = port
        server.settings.streamable_http_path = self.PATH
        server.settings.transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[f"127.0.0.1:{port}", f"localhost:{port}"],
            allowed_origins=[],  # any Origin header is refused: no browser page may call this endpoint
        )

    @classmethod
    def check_host(cls, host: str) -> None:
        if host != cls.HOST:
            raise ValueError(f"The HTTP transport binds 127.0.0.1 only; refusing to start on {host!r}")

    def app(self) -> ASGIApp:
        return BearerTokenGuard(self.server.streamable_http_app(), self._token)

    def uvicorn_server(self) -> uvicorn.Server:
        config = uvicorn.Config(self.app(), host=self.HOST, port=self.port, log_level="warning", lifespan="on")
        return uvicorn.Server(config)

    def banner(self, token_file: str) -> str:
        return (
            f"Revit MCP server on http://{self.HOST}:{self.port}{self.PATH} (Streamable HTTP). Each request needs "
            f"'Authorization: Bearer <token>', the token being the content of {token_file} (this user only)."
        )
