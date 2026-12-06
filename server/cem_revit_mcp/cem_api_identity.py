"""Who a service caller is: the only module that calls CEM_API (CEMENGAL/CEM_Workspace#21), and only on loopback.

The service (service.py) runs on NES beside CEM_API. A person signs in with CEM_API's own login (`POST /auth/token`, from the
Revit add-in's dialog); the service then asks CEM_API one thing, through a route that already exists (no CEM_API change):
- `GET /auth/me` with `Authorization: Bearer <token>`: `{id, email, full_name, is_active, role}`; CEM_API refuses an
  expired or invalid token.

CEM_API is always on this machine, at CEM_API's own port rule (CEM_PythonExtended's cem_python_extended/utils/public_url.py:
`CEM_API_PORT`, else 443): the dev CEM_API on a developer's PC, which a Debug add-in signs in to, and production's on NES,
where run_service.sh sets 7443, the port CEM_APIProxy's run.py production gives its Caddy. Cloudflare publishes both as
cemengal.app; the service never reaches CEM_API through it. The address must be https:// on localhost or 127.0.0.1, so
nothing can send a token off this machine.

Only a token CEM_API refuses (401 or 403 from `/auth/me`, an inactive user, a role it does not define) means "sign in
again"; any other answer (a 5xx, a 404, a body that is not a user) or no answer at all is the sign-in service being
unavailable (IdentityRefused, 503), which the caller is told without CEM_API's address: that goes to the service's log
only (SEC-2). What CEM_API says about a token is cached for at most 60 s (a revoked or expired token stops working
within a minute); a refusal or a failure is never cached. A token never appears in an error or a log line.
"""

import hashlib
import logging
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .tools.base import Role


@dataclass(frozen=True)
class CemUser:
    id: int
    email: str
    full_name: str
    role: str


class IdentityRefused(Exception):
    """CEM_API could not say who a token is (503): `status` is the HTTP status the service answers with, and the message
    is what the caller reads, never where CEM_API is."""

    UNAVAILABLE = "sign-in service unavailable"

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class CemApiIdentity:
    LOOPBACK = ("localhost", "127.0.0.1")
    PORT_ENV = "CEM_API_PORT"  # CEM_API's own (CEM_PythonExtended/cem_python_extended/utils/public_url.py)
    DEFAULT_PORT = 443  # CEM_API's default, the dev server; production's 7443 is what CEM_APIProxy's run.py gives Caddy
    TTL_SECONDS = 60
    TIMEOUT_SECONDS = 10
    REFUSED = (401, 403)  # the only answers that mean "this token is not valid": sign in again
    LOG = logging.getLogger("cem_revit_mcp.cem_api_identity")

    def __init__(
        self,
        base_url: str,
        verify: str | bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.base_url = self.require_loopback(base_url)
        self._client = httpx.AsyncClient(
            base_url=self.base_url, verify=verify, transport=transport, timeout=self.TIMEOUT_SECONDS, follow_redirects=False
        )
        self._clock = clock
        self._cache: dict[str, tuple[float, CemUser]] = {}

    @classmethod
    def on_this_machine(cls, cert: str | None, env: Mapping[str, str] = os.environ) -> "CemApiIdentity":
        """CEM_API on this machine (local_url), verified with the self-signed certificate it presents (CEM_APIProxy/certs/
        localhost-cert.pem), which must exist."""
        if not cert or not Path(cert).is_file():
            raise ValueError(f"CEM_API's certificate is missing: {cert or '(none given)'}; pass CEM_APIProxy/certs/localhost-cert.pem")
        return cls(cls.local_url(env), verify=cert)

    @classmethod
    def local_url(cls, env: Mapping[str, str] = os.environ) -> str:
        """https://localhost:<CEM_API_PORT, else 443>: where CEM_API listens on this machine (its own rule)."""
        raw = (env.get(cls.PORT_ENV) or "").strip()
        if not raw:
            return f"https://localhost:{cls.DEFAULT_PORT}"
        if not raw.isdigit() or not 1 <= int(raw) <= 65535:
            raise ValueError(f"{cls.PORT_ENV} must be a port number from 1 to 65535: {raw!r}")
        return f"https://localhost:{int(raw)}"

    @classmethod
    def require_loopback(cls, base_url: str) -> str:
        parts = urlsplit((base_url or "").strip())
        if parts.scheme != "https" or parts.hostname not in cls.LOOPBACK or parts.username or parts.password:
            raise ValueError(f"CEM_API is reached only over https on loopback (localhost or 127.0.0.1), not {base_url!r}")
        return base_url.strip().rstrip("/")

    async def whoami(self, token: str) -> CemUser | None:
        """The active user this token belongs to, with a role CEM_API defines; None for any other token."""
        if not token:
            return None
        key = hashlib.sha256(token.encode("utf-8")).hexdigest()
        cached = self._cache.get(key)
        now = self._clock()
        if cached and now - cached[0] < self.TTL_SECONDS:
            return cached[1]
        self._cache.pop(key, None)
        response = await self._send("GET", "/auth/me", headers={"Authorization": f"Bearer {token}"})
        if response.status_code in self.REFUSED:
            return None
        if response.status_code != 200:
            raise self._unavailable(f"answered {response.status_code}")
        try:
            me = response.json()
        except ValueError:
            me = None
        if not isinstance(me, dict):
            raise self._unavailable("answered 200 without a user")
        if me.get("is_active") is not True or me.get("role") not in Role.NAMES or not isinstance(me.get("id"), int):
            return None
        user = CemUser(id=me["id"], email=str(me.get("email", "")), full_name=str(me.get("full_name") or ""), role=me["role"])
        self._cache[key] = (now, user)
        return user

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _send(self, method: str, path: str, **request) -> httpx.Response:
        try:
            return await self._client.request(method, path, **request)
        except httpx.HTTPError as error:
            raise self._unavailable(f"is not reachable ({type(error).__name__})") from None

    def _unavailable(self, why: str) -> IdentityRefused:
        """The details for the service's log, a generic refusal for the caller (SEC-2)."""
        self.LOG.warning("CEM_API at %s %s on /auth/me", self.base_url, why)
        return IdentityRefused(503, IdentityRefused.UNAVAILABLE)
