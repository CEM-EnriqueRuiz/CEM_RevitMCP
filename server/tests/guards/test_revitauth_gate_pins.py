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
CEMENGAL/CEM_Workspace#68: the service, its guard, the identity, the relay and the bridge are the shared core's
(cem-mcp-service, CEM_PythonExtended/software_mcp), installed beside this package, and Revit's package uses them with its
profile (cem_revit_mcp/profile.py). What 3, 4 and 5 hold of the core's own code is pinned there, with its violations
(software_mcp/tests/guards/test_core_pins.py: CEM_API and every connection in one place each, the caller's own
application only, loopback only, the Cloudflare refusal, the bridge's owner check). Here stay the C# pins (1, 2), 3
over Revit's own package (connection.py on 127.0.0.1, the one address in profile.py, no client and no CEM_API name of
its own), 4's role default, 5's code in Revit's profile, and
6. Revit's own service, bridge, relay and identity modules only bind the core to that profile: they define no route,
   guard, request or listener of their own.
In the C# the token and the check of each request are CEM_CSharpExtended's since #68 (CemLocalToken, CemJsonRpcGate):
2 holds where the add-in issues it.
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
LINK = "plugin/Core/RevitServiceLink.cs"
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
PROFILE = "profile.py"  # Revit's profile: where the bridge's one address is spelt since #68
RELAY = "relay_connection.py"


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
        made = sorted(p for p, t in sources.items() if re.search(r"\bnew\s+CemLocalToken\s*\(", S.code(t)))
        if made != [SOCKET]:
            wrong.append(f"the listener's token is made in {made}, not only in {SOCKET}")
        sites = [(p, m.start()) for p, t in sources.items() for m in re.finditer(r"\b_token\s*\.\s*Issue\s*\(|\bCemLocalToken\b[^;]*\.\s*Issue\s*\(", S.code(t))]
        if [p for p, _ in sites] != [SOCKET]:
            wrong.append(f"the token is issued from {[p for p, _ in sites]}, not once from {SOCKET}")
            return wrong
        code = S.code(sources[SOCKET])
        start = re.search(r"public\s+void\s+Start\s*\(\s*\)\s*\{", code)
        stop = re.search(r"public\s+(?:override\s+)?void\s+Stop\s*\(\s*\)", code)
        issue = sites[0][1]
        if not start or not stop or not start.end() < issue < stop.start():
            wrong.append("the token is not issued inside SocketService.Start")
        bind = code.find("_listener.Start();")
        if bind < 0 or not bind < issue:
            wrong.append("the token is issued before the port is bound")
        return wrong

    @staticmethod
    def starters(sources: dict[str, str]) -> list[str]:
        """Only the gated command initialises or starts SocketService; start-up only stops it."""
        wrong = []
        naming = sorted(p for p, t in sources.items() if p not in (SOCKET, LINK) and re.search(r"\b(?:SocketService|RevitServiceLink)\b", S.code(t)))
        if naming != sorted([COMMAND, APPLICATION]):
            wrong.append(f"SocketService or the service link is named outside its command and Application: {naming}")
        if APPLICATION in sources and re.search(r"\.\s*(?:Start|Initialize)\s*\(|\bRevitServiceLink\b", S.code(sources[APPLICATION])):
            wrong.append("Application starts or initialises the service, or reaches the service link")
        if SOCKET in sources and re.search(r"\bRevitServiceLink\s*\.\s*(?!App\b)\w+", S.code(sources[SOCKET])):
            wrong.append("SocketService reaches the service link, beyond the application's values")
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
        return sorted(p for p, t in sources.items() if re.search(r"\b(?:SocketService|RevitServiceLink|CemLocalToken|McpAuthToken)\b", S.code(t)))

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
        """sources: file name -> Python text of server/cem_revit_mcp (the shared core has its own pins, #68). CEM_API only
        through cem_api_identity.py; one socket client, connection.py's, to 127.0.0.1; the one address, the service's,
        in profile.py; no proxy header."""
        wrong = []
        for name, text in sources.items():
            path = name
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
                    if (name == BRIDGE or path == PROFILE) and node.value == BRIDGE_URL:
                        continue  # the service's own address, the bridge's only one (in Revit's profile since #68)
                    if (name == BRIDGE or path == PROFILE) and "://" in node.value:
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
    def vpn_code(profile: str) -> list[str]:
        """profile.py (CEMENGAL/CEM_Workspace#41): the code of the core's 403 to a request that came through Cloudflare
        is Revit's own, the one clients of the day before read."""
        return [] if re.search(r'^\s*vpn_only_code\s*=\s*"revitmcp_vpn_only",\s*$', S.python_code(profile), re.M) else [
            "the refusal's code is not revitmcp_vpn_only"]

    LAYER = (SERVICE, BRIDGE, IDENTITY, RELAY)
    BOUND = {
        SERVICE: r"class\s+RevitMcpService\(McpService\):[\s\S]*?super\(\).__init__\(REVIT,",
        BRIDGE: r"^HubBridge\s*=\s*_HubBridge\.of\(REVIT\)\s*$",
        IDENTITY: r"^CemApiIdentity\s*=\s*_CemApiIdentity\.of\(REVIT\)\s*$",
        RELAY: r"^RelayConnection\s*=\s*_RelayConnection\.of\(REVIT\)\s*$",
    }

    @classmethod
    def revit_layer(cls, sources: dict[str, str]) -> list[str]:
        """CEMENGAL/CEM_Workspace#68: Revit's service.py, hub_bridge.py, cem_api_identity.py and relay_connection.py only
        bind the shared core to Revit's profile. What the pins above hold is the core's code, so none of these may
        define a function, a route, a guard or a request of its own, or override what the core checks."""
        wrong = []
        for name in cls.LAYER:
            text = sources.get(name)
            if text is None:
                wrong.append(f"{name} is gone")
                continue
            tree = ast.parse(text)
            if not re.search(cls.BOUND[name], S.python_code(text), re.M):
                wrong.append(f"{name} does not bind the core to Revit's profile")
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not (name == SERVICE and node.name == "__init__"):
                    wrong.append(f"{name} defines {node.name} of its own")
                if isinstance(node, ast.ClassDef) and node.name != "RevitMcpService":
                    wrong.append(f"{name} defines the class {node.name} of its own")
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    module = node.module or "" if isinstance(node, ast.ImportFrom) else ",".join(a.name for a in node.names)
                    if not (module.startswith("cem_mcp_service") or isinstance(node, ast.ImportFrom) and node.level == 1):
                        wrong.append(f"{name} imports {module}")
        return wrong


def csharp(*folders: str) -> dict[str, str]:
    return {S.rel(f): f.read_text(encoding="utf-8-sig") for f in S.csharp(*folders)}


def python_sources() -> dict[str, str]:
    """Revit's package by file name. The shared core (#68) is installed beside it and pinned in its own repo."""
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
    assert {CONNECTION, IDENTITY, SERVICE, BRIDGE, PROFILE} <= sources.keys()
    assert not (PACKAGE.parent / "cem_mcp_service").exists(), "a second copy of the shared core is back in this repo"
    assert Gate.python(sources) == []


def test_revits_service_modules_only_bind_the_core_to_revits_profile():
    assert Gate.revit_layer(python_sources()) == []


# 4. roles closed by default (same-user routing and loopback only are the core's pins)


def test_a_tools_role_defaults_to_admin():
    assert Gate.role_default(python_sources()[BASE_PY]) == []


# 5. through the VPN only (CEMENGAL/CEM_Workspace#41): the refusal is the core's, its code Revit's


def test_the_cloudflare_refusals_code_is_revits_own():
    from cem_revit_mcp.profile import REVIT

    assert Gate.vpn_code(python_sources()[PROFILE]) == []
    assert REVIT.vpn_only_code == "revitmcp_vpn_only" and REVIT.vpn_only["code"] == "revitmcp_vpn_only"


def test_the_code_check_catches_another_code():
    profile = python_sources()[PROFILE]
    assert 'vpn_only_code="revitmcp_vpn_only",' in profile
    assert Gate.vpn_code(profile.replace('vpn_only_code="revitmcp_vpn_only",', 'vpn_only_code="forbidden",')) != []
    assert Gate.vpn_code(profile.replace('    vpn_only_code="revitmcp_vpn_only",', '    # vpn_only_code="revitmcp_vpn_only",')) != []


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
    private readonly CemLocalToken _token = new CemLocalToken(new CemProtectedFolder(RevitServiceLink.App.Folder));
    public void Initialize(UIApplication uiApp) { }
    public void Start()
    {
        _listener.Start();
        _token.Issue();
        _listenerThread.Start();
    }
    public void Stop() { _token.Revoke(); }
}
"""

GOOD_APPLICATION = "public Result OnShutdown(UIControlledApplication a) { SocketService.Instance.Stop(); }"

GOOD_PLUGIN = {SOCKET: GOOD_SOCKET, COMMAND: GOOD_COMMAND, APPLICATION: GOOD_APPLICATION, LINK: "public sealed class RevitServiceLink : JsonRpcEndpoint { }"}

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
    PROFILE: "REVIT = SoftwareProfile(\n    vpn_only_code=\"revitmcp_vpn_only\",\n    default_url='https://vpn.cemengal.app/revit/mcp',\n)\n",
}

GOOD_BASE_PY = """
class RevitTool:
    def __init__(self, name, description, input_schema, failure, params=None, role="admin"):
        if role not in Role.NAMES:
            raise ValueError(role)
"""

def test_the_synthetic_good_sources_pass():
    assert Gate.command(GOOD_COMMAND) == []
    assert Gate.base(GOOD_BASE) == []
    assert Gate.issue_sites(GOOD_PLUGIN) == []
    assert Gate.starters(GOOD_PLUGIN) == []
    assert Gate.python(GOOD_PYTHON) == []
    assert Gate.role_default(GOOD_BASE_PY) == []
    assert Gate.vpn_code(GOOD_PYTHON[PROFILE]) == []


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
        {**GOOD_PLUGIN, APPLICATION: GOOD_APPLICATION + " void OnStartup() { new CemLocalToken(folder).Issue(); }"},
        {**GOOD_PLUGIN, "commandset/Commands/Core/X.cs": "_token.Issue();"},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("        _token.Issue();\n", "").replace("public void Initialize(UIApplication uiApp) { }", "public void Initialize(UIApplication uiApp) { _token.Issue(); }")},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("        _listener.Start();\n        _token.Issue();", "        _token.Issue();\n        _listener.Start();")},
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
        {**GOOD_PLUGIN, "plugin/UI/Page.cs": "RevitServiceLink.Instance.Stop();"},
        {**GOOD_PLUGIN, APPLICATION: GOOD_APPLICATION + " void X() { var up = RevitServiceLink.Instance.IsRunning; }"},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("public void Stop() {", "public void Stop() { RevitServiceLink.Instance.Stop();")},
        {**GOOD_PLUGIN, SOCKET: GOOD_SOCKET.replace("public void Initialize(UIApplication uiApp) { }", "public void Initialize(UIApplication uiApp) { Start(); }")},
    ],
    ids=["start-up-starts", "start-up-initialises", "another-plugin-file", "link-from-another-file", "link-from-start-up",
         "link-from-the-socket", "initialize-starts"],
)
def test_the_starter_check_catches_a_start_off_the_gated_path(bad):
    assert Gate.starters(bad) != []


def test_the_foreign_check_catches_the_service_reached_from_outside():
    assert Gate.foreign({"CEM_RibbonUI/Application.cs": "AddPushButton<MCPServiceConnection>(\"x\");"}) == []
    assert Gate.foreign({"CEM_RibbonUI/Application.cs": "SocketService.Instance.Start();"}) != []
    assert Gate.foreign({"commandset/X.cs": "var t = new CemLocalToken(folder).FilePath;"}) != []
    assert Gate.foreign({"CEM_RibbonUI/Application.cs": "RevitServiceLink.Instance.Stop();"}) != []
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
        {**GOOD_PYTHON, "service.py": 'WHO = "cf-access-authenticated-user-email"\n'},
        {**GOOD_PYTHON, "service.py": 'WHO = "X-Forwarded-For"\n'},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE] + 'WHO = "cf-connecting-ip"\n'},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE].replace('"cdn-loop")', '"cdn-loop", "X-Forwarded-For")')},
        {**GOOD_PYTHON, SERVICE: GOOD_PYTHON[SERVICE].replace("class ServiceGuard", "class Other")},
        {**GOOD_PYTHON, "server.py": GOOD_PYTHON[SERVICE]},
        {**GOOD_PYTHON, "server.py": "async def f():\n    await asyncio.open_connection('10.0.0.1', 443)\n"},
        {**GOOD_PYTHON, IDENTITY: GOOD_IDENTITY + "def f(s):\n    s.connect(('10.0.0.1', 443))\n"},
        {**GOOD_PYTHON, CONNECTION: GOOD_PYTHON[CONNECTION].replace("127.0.0.1", "0.0.0.0")},
        {**GOOD_PYTHON, PROFILE: GOOD_PYTHON[PROFILE] + "OTHER = 'https://cemengal.app/revit/mcp'\n"},
        {**GOOD_PYTHON, PROFILE: GOOD_PYTHON[PROFILE] + "API = 'https://localhost:7443'\n"},
    ],
    ids=["httpx", "httpx-in-service", "urllib", "mcp-client", "mcp-client-from", "ws-client-in-service", "cem-api-host",
         "auth-route-in-service", "vpn-host", "cem-api-named-in-service", "mcp-token", "oauth-route", "foreign-url",
         "identity-off-loopback-url", "bridge-auth-route", "bridge-cem-api", "bridge-other-url", "bridge-own-request",
         "bridge-own-get", "bridge-get-a-path", "bridge-get-with-params", "bridge-urllib",
         "cf-header", "forwarded-header", "cf-name-off-the-guards-tuple", "forwarded-in-the-guards-tuple",
         "cf-tuple-off-the-guard", "cf-tuple-off-the-service", "open-connection", "socket-connect", "connection-off-loopback",
         "profile-other-url", "profile-cem-api"],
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


def test_a_docstring_may_name_cem_api_only_code_counts():
    assert Gate.python({**GOOD_PYTHON, "server.py": '"""Unlike CEM_API\'s /mcp, no login here."""\nX = 1\n'}) == []


def test_a_dict_lookup_by_a_plain_key_in_the_bridge_is_not_a_request():
    # #59 fix batch, QA-2: the check is about HTTP requests; a dict's .get("key") is a lookup.
    lookup = GOOD_BRIDGE + "def f(found):\n    return found.get('machine') or found.get('pid', 0)\n"
    assert Gate.python({**GOOD_PYTHON, BRIDGE: lookup}) == []


# 6. Revit's modules only bind the core (CEMENGAL/CEM_Workspace#68)

GOOD_LAYER = {
    SERVICE: (
        "from cem_mcp_service.service import McpService\nfrom .profile import REVIT\n"
        "class RevitMcpService(McpService):\n    MCP_PATH = REVIT.mcp_path\n"
        "    def __init__(self, identity, host='127.0.0.1', port=7445):\n"
        "        super().__init__(REVIT, identity, ALL_TOOLS, __version__, host=host, port=port)\n"
    ),
    BRIDGE: "from cem_mcp_service.hub_bridge import HubBridge as _HubBridge\nfrom .profile import REVIT\nHubBridge = _HubBridge.of(REVIT)\n",
    IDENTITY: (
        "from cem_mcp_service.cem_api_identity import CemApiIdentity as _CemApiIdentity\nfrom .profile import REVIT\n"
        "CemApiIdentity = _CemApiIdentity.of(REVIT)\n"
    ),
    RELAY: "from cem_mcp_service.relay_connection import RelayConnection as _RelayConnection\nfrom .profile import REVIT\nRelayConnection = _RelayConnection.of(REVIT)\n",
}


def test_the_synthetic_layer_passes():
    assert Gate.revit_layer(GOOD_LAYER) == []


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD_LAYER, SERVICE: GOOD_LAYER[SERVICE] + "    def uvicorn_server(self):\n        return uvicorn.Config(self.app(), host='0.0.0.0')\n"},
        {**GOOD_LAYER, SERVICE: GOOD_LAYER[SERVICE] + "    async def connect(self, socket):\n        await socket.accept()\n"},
        {**GOOD_LAYER, SERVICE: GOOD_LAYER[SERVICE] + "class ServiceGuard:\n    pass\n"},
        {**GOOD_LAYER, SERVICE: GOOD_LAYER[SERVICE].replace("super().__init__(REVIT,", "super().__init__(OTHER,")},
        {**GOOD_LAYER, SERVICE: GOOD_LAYER[SERVICE] + "import uvicorn\n"},
        {**GOOD_LAYER, BRIDGE: GOOD_LAYER[BRIDGE] + "async def _forward(self):\n    pass\n"},
        {**GOOD_LAYER, BRIDGE: GOOD_LAYER[BRIDGE].replace("_HubBridge.of(REVIT)", "_HubBridge")},
        {**GOOD_LAYER, BRIDGE: GOOD_LAYER[BRIDGE] + "import httpx\n"},
        {**GOOD_LAYER, IDENTITY: GOOD_LAYER[IDENTITY] + "class CemApiIdentity:\n    pass\n"},
        {**GOOD_LAYER, RELAY: GOOD_LAYER[RELAY] + "def is_session_id(value):\n    return True\n"},
        {k: v for k, v in GOOD_LAYER.items() if k != RELAY},
    ],
    ids=["own-uvicorn", "own-connect", "own-guard", "another-profile", "service-imports-uvicorn", "bridge-own-forward",
         "bridge-unbound", "bridge-imports-httpx", "own-identity", "own-session-rule", "relay-gone"],
)
def test_the_layer_check_catches_a_revit_module_doing_the_cores_work(bad):
    assert Gate.revit_layer(bad) != []
