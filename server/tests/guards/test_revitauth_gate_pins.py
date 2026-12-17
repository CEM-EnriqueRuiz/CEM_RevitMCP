"""Pins the Revit MCP's gates (decision 0014, root 0051 and 0052, CEMENGAL/CEM_Workspace#11 and #21).

A person reaches Revit through this MCP only after the CEM_RevitMCP ribbon command passes CEM_RevitAuth's licence
check; the listener and its token (0022) exist only after it. Since #21 the NES service also asks CEM_API who each caller
is, so the Python side is pinned to one way of doing that. The C# runs only inside Revit (exempt, 0016), and the C# test
project needs a live, licensed Revit, so these pins read the source:
1. MCPServiceConnection derives from AuthenticatedExternalCommand, whose sealed Execute runs EnsureAuthorized first,
   and it starts the listener (and the service link) only from ExecuteAuthorized;
2. the token is issued once, in SocketService.Start after the bind, and nothing else starts the service: not the
   add-in's start-up, not the command set, not CEM_RibbonUI;
3. the Python server's HTTP clients and every CEM_API name (its routes, hosts and tokens) are in cem_api_identity.py
   only, which reaches CEM_API over https on loopback only; its one other outbound socket is connection.py's, to
   127.0.0.1; no proxy header (cf-*, X-Forwarded-*) is named anywhere. The one exception is the stdio bridge
   (hub_bridge.py, QA-1), which reaches the RevitMCP service only: its one URL is the service's, its client is the MCP
   SDK's streamable HTTP one, and it sends no request of its own;
4. a tool's role defaults to admin; the service routes a call by the caller's CEM_API user id only; it binds 127.0.0.1
   only, with uvicorn's proxy headers off;
5. the service is reached through the VPN only (CEMENGAL/CEM_Workspace#41): ServiceGuard refuses a request that carries
   a header only Cloudflare adds (any cf-*, cdn-loop) with 403 revitmcp_vpn_only before anything else, the Origin and
   the token checks included. Those names are 3's one exception, in ServiceGuard's CLOUDFLARE tuple only: they refuse,
   and never say who anyone is.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import ast
import re
from pathlib import Path

import pytest

from ..paths import REPO
from .source import RepoSource as S

COMMAND = "plugin/Core/MCPServiceConnection.cs"
SOCKET = "plugin/Core/SocketService.cs"
APPLICATION = "plugin/Core/Application.cs"
TOKEN = "plugin/Security/McpAuthToken.cs"
REVITAPI = REPO.parents[1] / "CEM_RevitAPI"
BASE = REVITAPI / "CEM_RevitAuth" / "AuthenticatedExternalCommand.cs"
PACKAGE = REPO / "server" / "cem_revit_mcp"
CONNECTION = "connection.py"
IDENTITY = "cem_api_identity.py"
SERVICE = "service.py"
BASE_PY = "tools/base.py"
HTTP = "http_transport.py"
BRIDGE = "hub_bridge.py"
BRIDGE_URL = "https://vpn.cemengal.app/revit/mcp"


class Gate:
    """The checks, each over source text, returning what it found wrong (empty when the gate holds)."""

    METHOD = re.compile(r"(?:public|protected|private|internal)[\w\s<>\[\],]*?\s(\w+)\s*\([^)]*\)\s*\{")

    @classmethod
    def command(cls, text: str) -> list[str]:
        code = S.code(text)
        wrong = []
        if not re.search(r"class\s+MCPServiceConnection\s*:\s*AuthenticatedExternalCommand\b", code):
            wrong.append("MCPServiceConnection does not derive from AuthenticatedExternalCommand")
        if re.search(r"\bIExternalCommand\b|override\s+(?:Result|void)\s+Execute\s*\(", code):
            wrong.append("MCPServiceConnection bypasses the sealed Execute")
        methods = cls.METHOD.findall(code)
        if methods != ["ExecuteAuthorized"]:
            wrong.append(f"MCPServiceConnection has methods other than ExecuteAuthorized: {methods}")
        if not re.search(r"protected\s+override\s+void\s+ExecuteAuthorized\s*\(\s*\)", code):
            wrong.append("MCPServiceConnection does not override ExecuteAuthorized")
        at = code.find("ExecuteAuthorized")
        starts = [m.start() for m in re.finditer(r"\.\s*Start\s*\(", code)]
        if not starts:
            wrong.append("MCPServiceConnection never starts the service")
        elif at < 0 or min(starts) < at:
            wrong.append("MCPServiceConnection starts the service outside ExecuteAuthorized")
        return wrong

    @staticmethod
    def base(text: str) -> list[str]:
        code = S.code(text)
        wrong = []
        if not re.search(r"abstract\s+class\s+AuthenticatedExternalCommand\b", code):
            wrong.append("AuthenticatedExternalCommand is gone")
        if not re.search(r"protected\s+abstract\s+void\s+ExecuteAuthorized\s*\(\s*\)\s*;", code):
            wrong.append("ExecuteAuthorized is not abstract")
        body = re.search(r"public\s+sealed\s+override\s+void\s+Execute\s*\(\s*\)\s*\{([\s\S]*?)\n\s*\}", code)
        if not body:
            wrong.append("Execute is not sealed")
        elif not re.fullmatch(
            r"\s*if\s*\(\s*!\s*LicenseCommandGuard\.EnsureAuthorized\([^)]*\)\s*\)\s*return\s*;\s*ExecuteAuthorized\(\s*\)\s*;\s*",
            body.group(1),
        ):
            wrong.append("Execute does not return before ExecuteAuthorized when EnsureAuthorized fails")
        return wrong

    @staticmethod
    def issue_sites(sources: dict[str, str]) -> list[str]:
        """sources: path -> C# text of plugin/ and commandset/. The token is issued once, in Start, after the bind."""
        wrong = []
        sites = [(p, m.start()) for p, t in sources.items() for m in re.finditer(r"\bMcpAuthToken\s*\.\s*Issue\s*\(", S.code(t))]
        if [p for p, _ in sites] != [SOCKET]:
            wrong.append(f"McpAuthToken.Issue is called from {[p for p, _ in sites]}, not once from {SOCKET}")
            return wrong
        code = S.code(sources[SOCKET])
        start = re.search(r"public\s+void\s+Start\s*\(\s*\)\s*\{", code)
        stop = re.search(r"public\s+(?:override\s+)?void\s+Stop\s*\(\s*\)", code)
        issue = sites[0][1]
        if not start or not stop or not start.end() < issue < stop.start():
            wrong.append("McpAuthToken.Issue is not inside SocketService.Start")
        bind = code.find("_listener.Start();")
        if bind < 0 or not bind < issue:
            wrong.append("McpAuthToken.Issue runs before the port is bound")
        return wrong

    @staticmethod
    def starters(sources: dict[str, str]) -> list[str]:
        """Only the gated command initialises or starts SocketService; start-up only stops it."""
        wrong = []
        naming = sorted(p for p, t in sources.items() if p != SOCKET and re.search(r"\bSocketService\b", S.code(t)))
        if naming != sorted([COMMAND, APPLICATION]):
            wrong.append(f"SocketService is named outside its command and Application: {naming}")
        if APPLICATION in sources and re.search(r"\.\s*(?:Start|Initialize)\s*\(", S.code(sources[APPLICATION])):
            wrong.append("Application starts or initialises the service")
        if SOCKET in sources:
            own = S.code(sources[SOCKET])
            calls = re.findall(r"(?<![\w.])(?:this\s*\.\s*)?(?:Start|Initialize)\s*\(", own)
            definitions = re.findall(r"void\s+(?:Start|Initialize)\s*\(", own)
            if len(calls) != len(definitions):
                wrong.append("SocketService starts itself")
        return wrong

    @staticmethod
    def foreign(sources: dict[str, str]) -> list[str]:
        """Code outside the plugin (the command set, CEM_RevitAPI) never names the service or its token."""
        return sorted(p for p, t in sources.items() if re.search(r"\b(?:SocketService|McpAuthToken)\b", S.code(t)))

    CLIENTS = ("httpx", "requests", "urllib.request", "urllib3", "http.client", "aiohttp", "websockets", "mcp.client")
    CEM_API = re.compile(r"CEM_API|cemengal\.app|cmglot\.com|cemmcp_|cemat_|X-Cem-Machine|/oauth|/api/|/auth/", re.I)
    PROXY = re.compile(r"^(?:cf-|x-forwarded|forwarded$|x-real-ip)", re.I)
    URL_HOSTS = {"json-schema.org", "127.0.0.1", "localhost", ""}
    CONNECTS = {"open_connection", "create_connection", "connect", "connect_ex", "urlopen"}
    BRIDGE_CLIENTS = {"httpx", "mcp.client.streamable_http", "mcp.client.streamable_http.streamable_http_client"}
    REQUESTS = {"get", "post", "put", "patch", "delete", "request", "stream", "send", "head", "options"}

    @staticmethod
    def _docstrings(tree: ast.AST) -> set[int]:
        return {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }

    @staticmethod
    def _cloudflare_names(tree: ast.AST) -> set[int]:
        """service.py's one exception to "no proxy header" (CEMENGAL/CEM_Workspace#41): the cf-* names in ServiceGuard's
        CLOUDFLARE tuple, which only refuse a request that came through Cloudflare's edge and never say who anyone is."""
        return {
            id(constant)
            for guard in ast.walk(tree)
            if isinstance(guard, ast.ClassDef) and guard.name == "ServiceGuard"
            for node in guard.body
            if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == ["CLOUDFLARE"]
            for constant in ast.walk(node.value)
            if isinstance(constant, ast.Constant) and isinstance(constant.value, str) and constant.value.lower().startswith("cf-")
        }

    @staticmethod
    def _mapping_lookup(call: ast.Call) -> bool:
        """`x.get("key")` / `x.get("key", default)`: a dict lookup by a plain string key, never an HTTP request (#59
        fix batch, QA-2). An HTTP get names a URL or a path, which is a variable here (the URL constant check above
        catches a literal one), or a string with "://" or a leading "/"."""
        if getattr(call.func, "attr", None) != "get" or not call.args or len(call.args) > 2 or call.keywords:
            return False
        key = call.args[0]
        return (
            isinstance(key, ast.Constant) and isinstance(key.value, str)
            and "://" not in key.value and not key.value.startswith("/")
        )

    @classmethod
    def python(cls, sources: dict[str, str]) -> list[str]:
        """sources: file name -> Python text of server/cem_revit_mcp. CEM_API only through cem_api_identity.py, on
        loopback; one socket client; no proxy header but the Cloudflare names service.py refuses."""
        wrong = []
        for name, text in sources.items():
            tree = ast.parse(text)
            docstrings = cls._docstrings(tree)
            refused = cls._cloudflare_names(tree) if name == SERVICE else set()
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    modules = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                for module in modules:
                    allowed = name == IDENTITY or name == BRIDGE and module in cls.BRIDGE_CLIENTS
                    if any(module == c or module.startswith(c + ".") for c in cls.CLIENTS) and not allowed:
                        wrong.append(f"{name} imports the client {module}")
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    if name == BRIDGE and node.value == BRIDGE_URL:
                        continue  # the service's own address, the bridge's only one
                    if name == BRIDGE and "://" in node.value:
                        wrong.append(f"{name} holds a URL other than the service's: {node.value[:60]!r}")
                    if cls.CEM_API.search(node.value) and name != IDENTITY:
                        wrong.append(f"{name} names CEM_API: {node.value[:60]!r}")
                    if cls.PROXY.search(node.value.strip()) and id(node) not in refused:
                        wrong.append(f"{name} reads a proxy header: {node.value[:60]!r}")
                    for host in re.findall(r"(?:https?|wss?)://([^/:'\"{}\s]*)", node.value):
                        if host not in cls.URL_HOSTS:
                            wrong.append(f"{name} holds a URL to {host}")
                if isinstance(node, ast.Call):
                    func = node.func
                    called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                    if called in cls.CONNECTS and name != CONNECTION:
                        wrong.append(f"{name} opens an outbound connection ({called})")
                    on_env = isinstance(func, ast.Attribute) and getattr(func.value, "id", "") == "env"
                    if name == BRIDGE and called in cls.REQUESTS and not on_env and not cls._mapping_lookup(node):
                        wrong.append(f"{name} sends a request of its own ({called})")
        connection = sources.get(CONNECTION, "")
        if not re.search(r'^REVIT_HOST\s*=\s*"127\.0\.0\.1"\s*$', connection, re.M):
            wrong.append("connection.py does not pin 127.0.0.1")
        bridge = sources.get(BRIDGE)
        if bridge is not None and not re.search(r"streamable_http_client\(self\.url, http_client=http\)", bridge):
            wrong.append("hub_bridge.py reaches something other than its service address")
        identity = sources.get(IDENTITY, "")
        if not re.search(r'^\s*LOOPBACK\s*=\s*\("localhost",\s*"127\.0\.0\.1"\)\s*$', identity, re.M):
            wrong.append("cem_api_identity.py does not pin loopback")
        if not re.search(r"self\.base_url\s*=\s*self\.require_loopback\(", identity):
            wrong.append("cem_api_identity.py does not check that its address is loopback")
        if not re.search(r'parts\.scheme\s*!=\s*"https"\s+or\s+parts\.hostname\s+not\s+in\s+cls\.LOOPBACK', identity):
            wrong.append("cem_api_identity.py accepts an address that is not https on loopback")
        return wrong

    @staticmethod
    def role_default(text: str) -> list[str]:
        """tools/base.py: RevitTool's role defaults to admin, and an unknown role is refused."""
        tree = ast.parse(text)
        init = next(
            (
                f
                for c in ast.walk(tree)
                if isinstance(c, ast.ClassDef) and c.name == "RevitTool"
                for f in c.body
                if isinstance(f, ast.FunctionDef) and f.name == "__init__"
            ),
            None,
        )
        if init is None:
            return ["RevitTool.__init__ is gone"]
        names = [a.arg for a in init.args.args]
        defaults = dict(zip(names[len(names) - len(init.args.defaults):], init.args.defaults))
        role = defaults.get("role")
        wrong = []
        if not (isinstance(role, ast.Constant) and role.value == "admin"):
            wrong.append("RevitTool's role does not default to admin")
        if not re.search(r"if\s+role\s+not\s+in\s+Role\.NAMES:\s*\n\s*raise\s+ValueError", text):
            wrong.append("RevitTool accepts an unknown role")
        return wrong

    @staticmethod
    def same_user(text: str) -> list[str]:
        """service.py: a call goes to a registry entry of the caller's CEM_API user id, and nothing else picks a Revit.
        CEMENGAL/CEM_Workspace#59: a user may have several Revits, one per (user id, session id); every lookup still starts
        from the caller's user id (registry.get(user.id, <session>) or registry.sessions(user.id)), so another user's
        session is never reached, and the X-Cem-Revit-Session header only picks among the caller's own."""
        code = S.python_code(text)
        wrong = []
        lookups = re.findall(r"registry\.(get|sessions|full)\(([^,)]*)", code)
        if not lookups or any(first.strip() != "user.id" for _, first in lookups) or re.search(r"registry\.(?!get\(|sessions\(|full\(|attach\(|detach\()\w+\(", code):
            wrong.append("the service picks a Revit by something other than the caller's user id")
        if not (
            re.search(r"key\s*=\s*\(relay\.user_id,\s*relay\.session_id\)", code)
            and re.search(r"self\._revits\[key\]\s*=\s*relay", code)
        ):
            wrong.append("a Revit is not registered under its own user id")
        if not re.search(r"still\s+is\s+None\s+or\s+still\.id\s*!=\s*user\.id", code):
            wrong.append("the attached Revit's session is not checked against the caller before a call")
        if re.search(r"request\.client|scope\[.client.\]|\.headers\.get\((?!\"authorization\"|RevitMcpService\.SESSION_HEADER\))", code):
            wrong.append("the service reads the client address or a header other than Authorization")
        return wrong

    @staticmethod
    def service_loopback(service: str, http: str) -> list[str]:
        """The service is a LoopbackListener (127.0.0.1, exclusive bind), checks its host and runs with proxy headers off."""
        code = S.python_code(service)
        wrong = []
        if not re.search(r"class\s+RevitMcpService\(LoopbackListener\)", code):
            wrong.append("RevitMcpService is not a LoopbackListener")
        if not re.search(r'^\s*HOST\s*=\s*"127\.0\.0\.1"\s*$', S.python_code(http), re.M):
            wrong.append("LoopbackListener.HOST is not 127.0.0.1")
        if not re.search(r"class RevitMcpService[\s\S]*?def __init__\([^)]*\):\s*\n\s*self\.check_host\(host\)", code):
            wrong.append("RevitMcpService does not check its host first")
        server = code.split("def uvicorn_server", 1)[-1]
        if not re.search(r"host=self\.HOST", server) or re.search(r"\bhost=(?!self\.HOST)", server):
            wrong.append("the service's uvicorn binds a host other than 127.0.0.1")
        if not re.search(r"proxy_headers=False", server):
            wrong.append("uvicorn trusts proxy headers")
        return wrong

    @staticmethod
    def vpn_only(service: str) -> list[str]:
        """service.py (CEMENGAL/CEM_Workspace#41): ServiceGuard names the headers only Cloudflare adds (any cf-*, cdn-loop)
        in one tuple, matches every header name lower-cased, and refuses a request that carries one with 403
        revitmcp_vpn_only before anything else: before reading the headers, the Origin check and any token check."""
        code = S.python_code(service)
        if "class ServiceGuard" not in code or "class RevitMcpService" not in code:
            return ["ServiceGuard is gone"]
        guard = S.between(code, "class ServiceGuard", "class RevitMcpService")
        wrong = []
        if not re.search(r'^\s*CLOUDFLARE\s*=\s*\("cf-",\s*"cdn-loop"\)\s*$', guard, re.M):
            wrong.append("ServiceGuard does not refuse every cf-* header and cdn-loop")
        if not re.search(r"\.lower\(\)\s*\n\s*if name\.startswith\(cls\.CLOUDFLARE\):", guard):
            wrong.append("a header name is not matched lower-cased against CLOUDFLARE")
        if not re.search(r'"code":\s*"revitmcp_vpn_only"', guard):
            wrong.append("the refusal does not carry its code revitmcp_vpn_only")
        if not re.search(r"JSONResponse\(self\.VPN_ONLY, status_code=403\)", guard):
            wrong.append("the refusal is not a 403")
        call = guard.split("async def __call__", 1)[1] if "async def __call__" in guard else ""
        refusal = call.find("self.through_cloudflare(scope)")
        if refusal < 0:
            wrong.append("ServiceGuard does not refuse a request that came through Cloudflare")
        for marker, what in (("Headers(", "reading the headers"), ('"origin"', "the Origin check"), ("whoami(", "the token check")):
            at = call.find(marker)
            if refusal >= 0 and 0 <= at < refusal:
                wrong.append(f"the Cloudflare refusal comes after {what}")
        return wrong


def csharp(*folders: str) -> dict[str, str]:
    return {S.rel(f): f.read_text(encoding="utf-8-sig") for f in S.csharp(*folders)}


def python_sources() -> dict[str, str]:
    return {f.relative_to(PACKAGE).as_posix(): f.read_text(encoding="utf-8") for f in sorted(PACKAGE.rglob("*.py"))
            if "__pycache__" not in f.parts}


def revitapi_csharp() -> dict[str, str]:
    assert REVITAPI.is_dir(), f"{REVITAPI} is missing: the plugin's ProjectReference to CEM_RevitAuth needs it"
    return {
        f.relative_to(REVITAPI).as_posix(): f.read_text(encoding="utf-8-sig", errors="replace")
        for f in sorted(REVITAPI.rglob("*.cs"))
        if not set(f.parts) & S.SKIP
    }


# 1. the command is gated by RevitAuth


def test_mcpserviceconnection_derives_from_authenticatedexternalcommand_and_starts_only_once_authorized():
    assert Gate.command(S.read(COMMAND)) == []


def test_the_base_command_seals_execute_and_returns_before_executeauthorized_without_a_licence():
    assert BASE.is_file(), f"{BASE} is missing"
    assert Gate.base(BASE.read_text(encoding="utf-8-sig")) == []


def test_the_plugin_references_cem_revitauth():
    assert re.search(r'<ProjectReference Include="[^"]*CEM_RevitAuth\\CEM_RevitAuth\.csproj"', S.read("plugin/CEM_RevitMCP.csproj"))


# 2. the token exists only on that path


def test_the_token_is_issued_once_in_socketservice_start_after_the_bind():
    assert Gate.issue_sites(csharp("plugin", "commandset")) == []


def test_nothing_but_the_gated_command_starts_the_service_not_the_add_ins_start_up():
    assert Gate.starters(csharp("plugin")) == []


def test_the_command_set_never_names_the_service_or_its_token():
    assert Gate.foreign(csharp("commandset")) == []


def test_cem_revitapi_reaches_the_service_only_through_the_gated_command():
    sources = revitapi_csharp()
    assert Gate.foreign(sources) == []
    assert any(re.search(r"AddPushButton<MCPServiceConnection>", S.code(t)) for t in sources.values())


# 3. CEM_API only through cem_api_identity.py, on loopback


def test_the_python_server_calls_cem_api_only_through_cem_api_identity_on_loopback():
    sources = python_sources()
    assert {CONNECTION, IDENTITY, SERVICE, BRIDGE} <= sources.keys()
    assert Gate.python(sources) == []


# 4. roles closed by default, same-user routing, loopback only


def test_a_tools_role_defaults_to_admin():
    assert Gate.role_default(python_sources()[BASE_PY]) == []


def test_the_service_sends_a_call_only_to_the_callers_own_revit():
    assert Gate.same_user(python_sources()[SERVICE]) == []


def test_the_service_binds_loopback_only():
    sources = python_sources()
    assert Gate.service_loopback(sources[SERVICE], sources[HTTP]) == []


# 5. through the VPN only (CEMENGAL/CEM_Workspace#41)


def test_the_service_refuses_what_came_through_cloudflare_before_anything_else():
    assert Gate.vpn_only(python_sources()[SERVICE]) == []


# Each check catches a violation (no repo file is changed: the snippets are synthetic)

GOOD_COMMAND = """
public class MCPServiceConnection : AuthenticatedExternalCommand
{
    protected override void ExecuteAuthorized()
    {
        SocketService service = SocketService.Instance;
        service.Initialize(base.Application);
        service.Start();
    }
}
"""

GOOD_BASE = """
public abstract class AuthenticatedExternalCommand : ExternalCommand
{
    public sealed override void Execute()
    {
        if (!LicenseCommandGuard.EnsureAuthorized(CommandTitle))
            return;

        ExecuteAuthorized();
    }
    protected abstract void ExecuteAuthorized();
}
"""

GOOD_SOCKET = """
public class SocketService
{
    public void Initialize(UIApplication uiApp) { }
    public void Start()
    {
        _listener.Start();
        McpAuthToken.Issue();
        _listenerThread.Start();
    }
    public void Stop() { McpAuthToken.Revoke(); }
}
"""

GOOD_APPLICATION = "public Result OnShutdown(UIControlledApplication a) { SocketService.Instance.Stop(); }"

GOOD_PLUGIN = {SOCKET: GOOD_SOCKET, COMMAND: GOOD_COMMAND, APPLICATION: GOOD_APPLICATION, TOKEN: ""}

GOOD_IDENTITY = (
    "import httpx\n"
    "class CemApiIdentity:\n"
    '    LOOPBACK = ("localhost", "127.0.0.1")\n'
    "    DEFAULT_URL = 'https://localhost:7443'\n"
    "    def __init__(self, base_url):\n"
    "        self.base_url = self.require_loopback(base_url)\n"
    "    @classmethod\n"
    "    def require_loopback(cls, base_url):\n"
    '        if parts.scheme != "https" or parts.hostname not in cls.LOOPBACK:\n'
    "            raise ValueError\n"
    "    async def login(self):\n"
    '        await self._client.request("POST", "/auth/token")\n'
)

GOOD_BRIDGE = (
    "import httpx\n"
    "from mcp.client.streamable_http import streamable_http_client\n"
    "class HubBridge:\n"
    "    DEFAULT_URL = 'https://vpn.cemengal.app/revit/mcp'\n"
    "    def hub_url(cls, env):\n"
    "        return env.get('CEM_REVITMCP_HUB_URL') or cls.DEFAULT_URL\n"
    "    async def _forward(self):\n"
    "        async with httpx.AsyncClient() as http:\n"
    "            async with streamable_http_client(self.url, http_client=http) as s:\n"
    "                pass\n"
)

GOOD_PYTHON = {
    CONNECTION: 'REVIT_HOST = "127.0.0.1"\nasync def call():\n    await asyncio.open_connection(REVIT_HOST, 8080)\n',
    IDENTITY: GOOD_IDENTITY,
    "tools/core.py": "SCHEMA = {'$schema': 'http://json-schema.org/draft-07/schema#'}\n",
    "http_transport.py": 'def banner(self):\n    return f"on http://{self.HOST}:{self.port}"\n',
    BRIDGE: GOOD_BRIDGE,
    SERVICE: 'class ServiceGuard:\n    CLOUDFLARE = ("cf-", "cdn-loop")\n',
}

GOOD_BASE_PY = """
class RevitTool:
    def __init__(self, name, description, input_schema, failure, params=None, role="admin"):
        if role not in Role.NAMES:
            raise ValueError(role)
"""

GOOD_SERVICE = """
class RevitRegistry:
    def attach(self, relay):
        key = (relay.user_id, relay.session_id)
        self._revits[key] = relay
class ServiceMcpServer:
    def bound_session(self):
        return request.headers.get(RevitMcpService.SESSION_HEADER)
    async def connection_for_call(self, tool):
        user = self.caller()
        relay = self.service.registry.get(user.id, self.bound_session()) or self.service.registry.sessions(user.id)[0]
        still = await self.service.identity.whoami(relay.token)
        if still is None or still.id != user.id:
            raise ToolError("expired")
class ServiceGuard:
    CLOUDFLARE = ("cf-", "cdn-loop")
    VPN_ONLY = {"code": "revitmcp_vpn_only", "detail": "through the VPN only"}
    @classmethod
    def through_cloudflare(cls, scope):
        for raw, _ in scope.get("headers", ()):
            name = raw.decode("latin-1").lower()
            if name.startswith(cls.CLOUDFLARE):
                return name
    async def refuse(self, scope, receive, send):
        await JSONResponse(self.VPN_ONLY, status_code=403)(scope, receive, send)
    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if self.through_cloudflare(scope):
            await self.refuse(scope, receive, send)
            return
        headers = Headers(scope=scope)
        if "origin" in headers:
            return
        user = await self.service.identity.whoami(RevitMcpService.bearer(headers))
class RevitMcpService(LoopbackListener):
    def __init__(self, identity, host=LoopbackListener.HOST, port=7445):
        self.check_host(host)
    @staticmethod
    def bearer(headers):
        return headers.get("authorization", "")
    def uvicorn_server(self):
        return uvicorn.Config(self.app(), host=self.HOST, proxy_headers=False)
"""

GOOD_HTTP = 'class LoopbackListener:\n    HOST = "127.0.0.1"\n'


def test_the_synthetic_good_sources_pass():
    assert Gate.command(GOOD_COMMAND) == []
    assert Gate.base(GOOD_BASE) == []
    assert Gate.issue_sites(GOOD_PLUGIN) == []
    assert Gate.starters(GOOD_PLUGIN) == []
    assert Gate.python(GOOD_PYTHON) == []
    assert Gate.role_default(GOOD_BASE_PY) == []
    assert Gate.same_user(GOOD_SERVICE) == []
    assert Gate.service_loopback(GOOD_SERVICE, GOOD_HTTP) == []
    assert Gate.vpn_only(GOOD_SERVICE) == []


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_COMMAND.replace(": AuthenticatedExternalCommand", ": IExternalCommand"),
        GOOD_COMMAND.replace("protected override void ExecuteAuthorized()", "public Result Execute(ExternalCommandData d)"),
        GOOD_COMMAND.replace("{\n    protected", "{\n    public MCPServiceConnection() { SocketService.Instance.Start(); }\n    protected"),
        GOOD_COMMAND.replace("        service.Start();\n", ""),
    ],
    ids=["plain-command", "own-execute", "start-in-constructor", "never-starts"],
)
def test_the_command_check_catches_an_ungated_command(bad):
    assert Gate.command(bad) != []


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_BASE.replace("sealed ", ""),
        GOOD_BASE.replace("            return;\n", ""),
        GOOD_BASE.replace("if (!LicenseCommandGuard.EnsureAuthorized(CommandTitle))\n            return;", "ExecuteAuthorized();"),
        GOOD_BASE.replace("protected abstract void ExecuteAuthorized();", ""),
    ],
    ids=["not-sealed", "no-return", "no-check", "not-abstract"],
)
def test_the_base_check_catches_a_licence_bypass(bad):
    assert Gate.base(bad) != []


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD_PLUGIN, APPLICATION: GOOD_APPLICATION + " void OnStartup() { McpAuthToken.Issue(); }"},
        {**GOOD_PLUGIN, "commandset/Commands/Core/X.cs": "McpAuthToken.Issue();"},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("        McpAuthToken.Issue();\n", "").replace("public void Initialize(UIApplication uiApp) { }", "public void Initialize(UIApplication uiApp) { McpAuthToken.Issue(); }")},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("        _listener.Start();\n        McpAuthToken.Issue();", "        McpAuthToken.Issue();\n        _listener.Start();")},
    ],
    ids=["at-start-up", "from-a-command", "in-initialize", "before-the-bind"],
)
def test_the_issue_check_catches_a_token_off_the_gated_path(bad):
    assert Gate.issue_sites(bad) != []


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD_PLUGIN, APPLICATION: "public Result OnStartup(UIControlledApplication a) { SocketService.Instance.Start(); }"},
        {**GOOD_PLUGIN, APPLICATION: "public Result OnStartup(UIControlledApplication a) { SocketService.Instance.Initialize(null); }"},
        {**GOOD_PLUGIN, "plugin/UI/Page.cs": "SocketService.Instance.Start();"},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("public void Initialize(UIApplication uiApp) { }", "public void Initialize(UIApplication uiApp) { Start(); }")},
    ],
    ids=["start-up-starts", "start-up-initialises", "another-plugin-file", "initialize-starts"],
)
def test_the_starter_check_catches_a_start_off_the_gated_path(bad):
    assert Gate.starters(bad) != []


def test_the_foreign_check_catches_the_service_reached_from_outside():
    assert Gate.foreign({"CEM_RibbonUI/Application.cs": "AddPushButton<MCPServiceConnection>(\"x\");"}) == []
    assert Gate.foreign({"CEM_RibbonUI/Application.cs": "SocketService.Instance.Start();"}) != []
    assert Gate.foreign({"commandset/X.cs": "var t = McpAuthToken.FilePath;"}) != []
    assert Gate.foreign({"commandset/X.cs": "// SocketService.Instance.Start();"}) == []


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD_PYTHON, "server.py": "import httpx\n"},
        {**GOOD_PYTHON, "service.py": "import httpx\n"},
        {**GOOD_PYTHON, "server.py": "from urllib.request import urlopen\n"},
        {**GOOD_PYTHON, "server.py": "from mcp.client.streamable_http import streamablehttp_client\n"},
        {**GOOD_PYTHON, "server.py": "from mcp import client\n"},
        {**GOOD_PYTHON, "service.py": "from websockets.sync.client import connect\n"},
        {**GOOD_PYTHON, "server.py": 'URL = "https://cmglot.com/mcp"\n'},
        {**GOOD_PYTHON, "service.py": 'ROUTE = "/auth/me"\n'},
        {**GOOD_PYTHON, "cli.py": 'API = "https://vpn.cemengal.app"\n'},
        {**GOOD_PYTHON, "service.py": 'WHERE = "CEM_API"\n'},
        {**GOOD_PYTHON, "server.py": 'TOKEN_PREFIX = "cemmcp_"\n'},
        {**GOOD_PYTHON, "server.py": 'LOGIN = f"http://{host}/oauth/requests/{rid}"\n'},
        {**GOOD_PYTHON, "server.py": 'API = "https://example.org/x"\n'},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY + "    OTHER = 'https://cemengal.app'\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "ME = '/auth/me'\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "API = 'https://localhost:7443'\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "OTHER = 'https://cemengal.app/api/x'\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "async def f(http):\n    await http.post(URL)\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "async def f(http):\n    await http.get(URL)\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "async def f(http):\n    await http.get('/auth/me')\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "async def f(http):\n    await http.get('x', params={'a': 1})\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE + "import urllib.request\n"},
        {**GOOD_PYTHON, BRIDGE: GOOD_BRIDGE.replace("self.url, http_client", "OTHER, http_client")},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY.replace('("localhost", "127.0.0.1")', '("localhost", "127.0.0.1", "nes")')},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY.replace("self.require_loopback(base_url)", "base_url")},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY.replace('parts.scheme != "https" or ', "")},
        {**GOOD_PYTHON, "service.py": 'WHO = "cf-access-authenticated-user-email"\n'},
        {**GOOD_PYTHON, "service.py": 'WHO = "X-Forwarded-For"\n'},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE] + 'WHO = "cf-connecting-ip"\n'},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE].replace('"cdn-loop")', '"cdn-loop", "X-Forwarded-For")')},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE].replace("class ServiceGuard", "class Other")},
        {**GOOD_PYTHON, "server.py": GOOD_PYTHON[SERVICE]},
        {**GOOD_PYTHON, "server.py": "async def f():\n    await asyncio.open_connection('10.0.0.1', 443)\n"},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY + "def f(s):\n    s.connect(('10.0.0.1', 443))\n"},
        {**GOOD_PYTHON, CONNECTION: GOOD_PYTHON[CONNECTION].replace("127.0.0.1", "0.0.0.0")},
    ],
    ids=["httpx", "httpx-in-service", "urllib", "mcp-client", "mcp-client-from", "ws-client-in-service", "cem-api-host",
         "auth-route-in-service", "vpn-host", "cem-api-named-in-service", "mcp-token", "oauth-route", "foreign-url",
         "identity-off-loopback-url", "bridge-auth-route", "bridge-cem-api", "bridge-other-url", "bridge-own-request",
         "bridge-own-get", "bridge-get-a-path", "bridge-get-with-params", "bridge-urllib", "bridge-other-address", "identity-loopback-widened", "identity-unchecked", "identity-http-allowed",
         "cf-header", "forwarded-header", "cf-name-off-the-guards-tuple", "forwarded-in-the-guards-tuple",
         "cf-tuple-off-the-guard", "cf-tuple-off-the-service", "open-connection", "socket-connect", "connection-off-loopback"],
)
def test_the_python_check_catches_cem_api_reached_another_way(bad):
    assert Gate.python(bad) != []


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_BASE_PY.replace('role="admin"', 'role="lector"'),
        GOOD_BASE_PY.replace('role="admin"', 'role="editor"'),
        GOOD_BASE_PY.replace(', role="admin"', ""),
        GOOD_BASE_PY.replace("        if role not in Role.NAMES:\n            raise ValueError(role)\n", "        pass\n"),
    ],
    ids=["default-lector", "default-editor", "no-role", "unknown-role-accepted"],
)
def test_the_role_check_catches_an_open_default(bad):
    assert Gate.role_default(bad) != []


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_SERVICE.replace("registry.get(user.id,", "registry.get(tool.name,"),
        GOOD_SERVICE.replace("registry.sessions(user.id)[0]", "registry.sessions(user.id)[0] or self.service.registry.get(1, None)"),
        GOOD_SERVICE.replace("self._revits[key] = relay", "self._revits[len(self._revits)] = relay"),
        GOOD_SERVICE.replace(" or still.id != user.id", ""),
        GOOD_SERVICE + "\ndef who(request):\n    return request.client.host\n",
        GOOD_SERVICE + '\ndef who(request):\n    return request.headers.get("x-user")\n',
        GOOD_SERVICE.replace("registry.sessions(user.id)", "registry.sessions(bound)"),
        GOOD_SERVICE.replace("key = (relay.user_id, relay.session_id)", "key = relay.session_id"),
        GOOD_SERVICE.replace("registry.sessions(user.id)[0]", "registry.everyone()[0]"),
    ],
    ids=["by-tool", "fallback", "registered-by-count", "session-unchecked", "client-address", "other-header",
         "sessions-of-another", "registered-by-session-only", "any-users-revit"],
)
def test_the_routing_check_catches_a_call_to_another_users_revit(bad):
    assert Gate.same_user(bad) != []


@pytest.mark.parametrize(
    "bad, http",
    [
        (GOOD_SERVICE.replace("class RevitMcpService(LoopbackListener)", "class RevitMcpService"), GOOD_HTTP),
        (GOOD_SERVICE, GOOD_HTTP.replace("127.0.0.1", "0.0.0.0")),
        (GOOD_SERVICE.replace("        self.check_host(host)\n", "        pass\n"), GOOD_HTTP),
        (GOOD_SERVICE.replace("host=self.HOST", 'host="0.0.0.0"'), GOOD_HTTP),
        (GOOD_SERVICE.replace("proxy_headers=False", "proxy_headers=True"), GOOD_HTTP),
    ],
    ids=["not-loopback-listener", "host-widened", "host-unchecked", "uvicorn-wildcard", "proxy-headers"],
)
def test_the_loopback_check_catches_a_service_off_loopback(bad, http):
    assert Gate.service_loopback(bad, http) != []


CF_REFUSAL = "        if self.through_cloudflare(scope):\n            await self.refuse(scope, receive, send)\n            return\n"
ORIGIN_CHECK = '        if "origin" in headers:\n            return\n'
TOKEN_CHECK = "        user = await self.service.identity.whoami(RevitMcpService.bearer(headers))\n"


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_SERVICE.replace('("cf-", "cdn-loop")', '("cf-ray",)'),
        GOOD_SERVICE.replace('("cf-", "cdn-loop")', '("cf-ray", "cdn-loop")'),
        GOOD_SERVICE.replace('raw.decode("latin-1").lower()', 'raw.decode("latin-1")'),
        GOOD_SERVICE.replace('"revitmcp_vpn_only"', '"forbidden"'),
        GOOD_SERVICE.replace("status_code=403", "status_code=200"),
        GOOD_SERVICE.replace(CF_REFUSAL, ""),
        GOOD_SERVICE.replace(CF_REFUSAL, "").replace(ORIGIN_CHECK, ORIGIN_CHECK + CF_REFUSAL),
        GOOD_SERVICE.replace(CF_REFUSAL, "").replace(TOKEN_CHECK, TOKEN_CHECK + CF_REFUSAL),
        GOOD_SERVICE.replace("class ServiceGuard:", "class Guard:"),
    ],
    ids=["no-cdn-loop", "only-some-cf-headers", "case-sensitive", "no-code", "not-403", "no-refusal", "after-origin",
         "after-token", "no-guard"],
)
def test_the_vpn_only_check_catches_a_public_request_let_through(bad):
    assert CF_REFUSAL in GOOD_SERVICE and ORIGIN_CHECK in GOOD_SERVICE and TOKEN_CHECK in GOOD_SERVICE
    assert Gate.vpn_only(bad) != []


def test_a_docstring_may_name_cem_api_only_code_counts():
    assert Gate.python({**GOOD_PYTHON, "server.py": '"""Unlike CEM_API\'s /mcp, no login here."""\nX = 1\n'}) == []


def test_a_dict_lookup_by_a_plain_key_in_the_bridge_is_not_a_request():
    # #59 fix batch, QA-2: the check is about HTTP requests; a dict's .get("key") is a lookup.
    lookup = GOOD_BRIDGE + "def f(found):\n    return found.get('machine') or found.get('pid', 0)\n"
    assert Gate.python({**GOOD_PYTHON, BRIDGE: lookup}) == []
