"""cem_api_identity.py: the only module that calls CEM_API, and only on this machine's loopback (#21).

The service runs beside CEM_API on NES and asks it one thing, with no CEM_API change: `GET /auth/me`, who a session token
is (people sign in with CEM_API's own `POST /auth/token`, from the Revit add-in). Each
answer about a token is cached for at most 60 s, so a revoked or expired token stops working within a minute.
"""

import httpx
import pytest

from cem_revit_mcp.cem_api_identity import CemApiIdentity, CemUser, IdentityRefused

pytestmark = pytest.mark.anyio

TOKEN = "eyJ.good.token"
ME = {"id": 7, "email": "ana@cemengal.com", "full_name": "Ana", "is_active": True, "role": "editor", "created_at": "x"}


class FakeCemApi:
    """CEM_API's two routes, answering as CEM_API does, and counting calls."""

    def __init__(self, me: dict | None = None):
        self.me = dict(me or ME)
        self.calls: list[httpx.Request] = []
        self.down = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if self.down:
            raise httpx.ConnectError("refused", request=request)
        if request.method == "POST" and request.url.path == "/auth/token":
            form = dict(httpx.QueryParams(request.content.decode()))
            if form == {"username": "ana@cemengal.com", "password": "right"}:
                return httpx.Response(200, json={"access_token": TOKEN, "token_type": "bearer"})
            return httpx.Response(401, json={"detail": "Incorrect username or password."})
        if request.method == "GET" and request.url.path == "/auth/me":
            if request.headers.get("authorization") == f"Bearer {TOKEN}":
                return httpx.Response(200, json=self.me)
            return httpx.Response(401, json={"detail": "Could not validate credentials"})
        return httpx.Response(404)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def api():
    return FakeCemApi()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def identity(api, clock):
    return CemApiIdentity("https://localhost:7443", transport=httpx.MockTransport(api.handler), clock=clock)


@pytest.mark.parametrize(
    "url",
    [
        "https://cemengal.app",
        "https://nes.tail774a7a.ts.net:7443",
        "http://localhost:7443",
        "https://10.0.0.5:7443",
        "https://localhost.example.com",
        "https://user:pw@localhost:7443",
        "localhost:7443",
        "",
    ],
)
def test_it_reaches_cem_api_only_over_https_on_loopback(url):
    with pytest.raises(ValueError, match="loopback"):
        CemApiIdentity(url)


@pytest.mark.parametrize("url", ["https://localhost:7443", "https://127.0.0.1:7443", "https://localhost", "https://localhost:443/"])
def test_a_loopback_https_address_is_accepted(url):
    assert CemApiIdentity(url).base_url == url.rstrip("/")


# Where CEM_API is: always this machine, on CEM_API's own port rule (CEM_PythonExtended's
# cem_python_extended/utils/public_url.py: CEM_API_PORT, else 443), so the same code finds the dev CEM_API on a developer's
# PC (443, what a Debug add-in signs in to) and production's on NES (run_service.sh sets 7443, the port CEM_APIProxy's
# run.py production gives its Caddy). No setting names another host.


@pytest.mark.parametrize("env, url", [({}, "https://localhost:443"), ({"CEM_API_PORT": ""}, "https://localhost:443"),
                                      ({"CEM_API_PORT": "7443"}, "https://localhost:7443"), ({"CEM_API_PORT": " 7443 "}, "https://localhost:7443")])
def test_cem_api_is_on_localhost_at_cem_apis_own_port(env, url):
    assert CemApiIdentity.local_url(env) == url


@pytest.mark.parametrize("port", ["abc", "0", "65536", "-1", "7443/x", "nes:7443"])
def test_a_port_that_is_not_a_port_is_refused(port):
    with pytest.raises(ValueError, match="CEM_API_PORT"):
        CemApiIdentity.local_url({"CEM_API_PORT": port})


def test_on_this_machine_is_localhost_at_cem_apis_port_verified_with_its_certificate():
    # CEM_API presents its self-signed localhost certificate (CEM_APIProxy/certs) in every mode. No default is derived from
    # this package's location (test_no_acc_writes), so the caller names it: run_service.sh does. Any PEM file stands in.
    import certifi

    cert = certifi.where()
    assert CemApiIdentity.on_this_machine(cert, {}).base_url == "https://localhost:443"
    assert CemApiIdentity.on_this_machine(cert, {"CEM_API_PORT": "7443"}).base_url == "https://localhost:7443"


@pytest.mark.parametrize("cert", [None, "", "no-such-cert.pem"])
def test_on_this_machine_needs_cem_apis_certificate(cert):
    with pytest.raises(ValueError, match="certificate"):
        CemApiIdentity.on_this_machine(cert, {})


async def test_whoami_gives_the_user_and_role(identity, api):
    user = await identity.whoami(TOKEN)
    assert user == CemUser(id=7, email="ana@cemengal.com", full_name="Ana", role="editor")
    assert api.calls[-1].headers["authorization"] == f"Bearer {TOKEN}"


async def test_whoami_is_cached_for_at_most_60_seconds(identity, api, clock):
    await identity.whoami(TOKEN)
    clock.now += 59
    await identity.whoami(TOKEN)
    assert len(api.calls) == 1
    clock.now += 2
    await identity.whoami(TOKEN)
    assert len(api.calls) == 2


async def test_an_invalid_or_expired_token_is_refused_and_never_cached(identity, api):
    for _ in range(2):
        assert await identity.whoami("eyJ.expired") is None
    assert len(api.calls) == 2


async def test_a_token_revoked_after_its_cache_is_refused_within_60_seconds(identity, api, clock):
    assert await identity.whoami(TOKEN) is not None
    api.me["is_active"] = False
    clock.now += 61
    assert await identity.whoami(TOKEN) is None


@pytest.mark.parametrize("role", ["", "guest", "Admin", None])
async def test_a_role_cem_api_does_not_define_is_refused(api, clock, role):
    api.me["role"] = role
    identity = CemApiIdentity("https://localhost:7443", transport=httpx.MockTransport(api.handler), clock=clock)
    assert await identity.whoami(TOKEN) is None


async def test_an_empty_token_never_reaches_cem_api(identity, api):
    assert await identity.whoami("") is None
    assert api.calls == []


async def test_cem_api_down_on_whoami_is_an_error_not_a_user(identity, api):
    api.down = True
    with pytest.raises(IdentityRefused) as refused:
        await identity.whoami(TOKEN)
    assert refused.value.status == 503
    assert TOKEN not in str(refused.value)


# QA-2: only a token CEM_API refuses means "sign in again"; any other failure is the sign-in service being unavailable.
# SEC-2: what the caller reads never names CEM_API's internal address; the details go to the service's log only.


@pytest.mark.parametrize("status", [401, 403])
async def test_only_a_token_cem_api_refuses_is_none(clock, status):
    answer = lambda request: httpx.Response(status, json={"detail": "no"})  # noqa: E731
    identity = CemApiIdentity("https://localhost:7443", transport=httpx.MockTransport(answer), clock=clock)
    assert await identity.whoami(TOKEN) is None


@pytest.mark.parametrize(
    "answer",
    [
        lambda r: httpx.Response(500, text="Internal Server Error"),
        lambda r: httpx.Response(502),
        lambda r: httpx.Response(503, json={"detail": "db down"}),
        lambda r: httpx.Response(404),
        lambda r: httpx.Response(200, text="<html>not json</html>"),
        lambda r: httpx.Response(200, json=["not", "an", "object"]),
    ],
    ids=["500", "502", "503", "404", "200-not-json", "200-not-an-object"],
)
async def test_a_cem_api_failure_is_unavailable_never_sign_in_again(clock, answer):
    identity = CemApiIdentity("https://localhost:7443", transport=httpx.MockTransport(answer), clock=clock)
    with pytest.raises(IdentityRefused) as refused:
        await identity.whoami(TOKEN)
    assert refused.value.status == 503
    assert str(refused.value) == IdentityRefused.UNAVAILABLE


async def test_an_unreachable_cem_api_says_only_sign_in_service_unavailable_and_logs_where(identity, api, caplog):
    api.down = True
    with caplog.at_level("WARNING"):
        with pytest.raises(IdentityRefused) as refused:
            await identity.whoami(TOKEN)
    message = str(refused.value)
    assert message == IdentityRefused.UNAVAILABLE == "sign-in service unavailable"
    assert "localhost" not in message and "7443" not in message and "CEM_API" not in message
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "https://localhost:7443" in logged and "ConnectError" in logged
    assert TOKEN not in logged


async def test_a_failure_is_never_cached(clock):
    answers = iter([httpx.Response(500), httpx.Response(200, json=ME)])
    identity = CemApiIdentity("https://localhost:7443", transport=httpx.MockTransport(lambda r: next(answers)), clock=clock)
    with pytest.raises(IdentityRefused):
        await identity.whoami(TOKEN)
    assert (await identity.whoami(TOKEN)).id == 7
