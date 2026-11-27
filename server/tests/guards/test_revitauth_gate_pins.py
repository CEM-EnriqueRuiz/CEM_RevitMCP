"""Pins the Revit MCP's only gate (decision 0014, root 0050, CEMENGAL/CEM_Workspace#11): RevitAuth, and no login.

A person reaches Revit through this MCP only after the CEM_AIModeler ribbon command passes CEM_RevitAuth's licence
check; the listener and its token (0022) exist only after it. The Python server has no login of its own and never calls
CEM_API. The C# runs only inside Revit (exempt, 0016), and the C# test project needs a live, licensed Revit, so these
pins read the source:
1. MCPServiceConnection derives from AuthenticatedExternalCommand, whose sealed Execute runs EnsureAuthorized first,
   and it starts the listener only from ExecuteAuthorized;
2. the token is issued once, in SocketService.Start after the bind, and nothing else starts the service: not the
   add-in's start-up, not the command set, not CEM_RibbonUI;
3. the Python server imports no HTTP or MCP client, names no CEM_API host, route or token, and opens one kind of
   socket: connection.py's, to 127.0.0.1.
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
        stop = re.search(r"public\s+void\s+Stop\s*\(\s*\)", code)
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
    CEM_API = re.compile(r"CEM_API|cmglot\.com|cemmcp_|cemat_|X-Cem-Machine|/oauth|/api/", re.I)
    URL_HOSTS = {"json-schema.org", "127.0.0.1", ""}
    CONNECTS = {"open_connection", "create_connection", "connect", "connect_ex", "urlopen"}

    @classmethod
    def python(cls, sources: dict[str, str]) -> list[str]:
        """sources: file name -> Python text of server/cem_revit_mcp. No CEM_API call, one socket client."""
        wrong = []
        for name, text in sources.items():
            tree = ast.parse(text)
            docstrings = {
                id(node.body[0].value)
                for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                and node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            }
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    modules = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                for module in modules:
                    if any(module == c or module.startswith(c + ".") for c in cls.CLIENTS):
                        wrong.append(f"{name} imports the client {module}")
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    if cls.CEM_API.search(node.value):
                        wrong.append(f"{name} names CEM_API: {node.value[:60]!r}")
                    for host in re.findall(r"https?://([^/:'\"{}\s]*)", node.value):
                        if host not in cls.URL_HOSTS:
                            wrong.append(f"{name} holds a URL to {host}")
                if isinstance(node, ast.Call):
                    func = node.func
                    called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                    if called in cls.CONNECTS and name != CONNECTION:
                        wrong.append(f"{name} opens an outbound connection ({called})")
        connection = sources.get(CONNECTION, "")
        if not re.search(r'^REVIT_HOST\s*=\s*"127\.0\.0\.1"\s*$', connection, re.M):
            wrong.append("connection.py does not pin 127.0.0.1")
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
    assert re.search(r'<ProjectReference Include="[^"]*CEM_RevitAuth\\CEM_RevitAuth\.csproj"', S.read("plugin/CEM_IAModeler.csproj"))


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


# 3. the Python server never calls CEM_API


def test_the_python_server_never_calls_cem_api_and_connects_only_to_revit_on_loopback():
    sources = python_sources()
    assert CONNECTION in sources
    assert Gate.python(sources) == []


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

GOOD_PYTHON = {
    CONNECTION: 'REVIT_HOST = "127.0.0.1"\nasync def call():\n    await asyncio.open_connection(REVIT_HOST, 8080)\n',
    "tools/core.py": "SCHEMA = {'$schema': 'http://json-schema.org/draft-07/schema#'}\n",
    "http_transport.py": 'def banner(self):\n    return f"on http://{self.HOST}:{self.port}"\n',
}


def test_the_synthetic_good_sources_pass():
    assert Gate.command(GOOD_COMMAND) == []
    assert Gate.base(GOOD_BASE) == []
    assert Gate.issue_sites(GOOD_PLUGIN) == []
    assert Gate.starters(GOOD_PLUGIN) == []
    assert Gate.python(GOOD_PYTHON) == []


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
        {**GOOD_PYTHON, "server.py": "from urllib.request import urlopen\n"},
        {**GOOD_PYTHON, "server.py": "from mcp.client.streamable_http import streamablehttp_client\n"},
        {**GOOD_PYTHON, "server.py": "from mcp import client\n"},
        {**GOOD_PYTHON, "server.py": 'URL = "https://cmglot.com/mcp"\n'},
        {**GOOD_PYTHON, "server.py": 'TOKEN_PREFIX = "cemmcp_"\n'},
        {**GOOD_PYTHON, "server.py": 'LOGIN = f"http://{host}/oauth/requests/{rid}"\n'},
        {**GOOD_PYTHON, "server.py": 'API = "https://example.org/x"\n'},
        {**GOOD_PYTHON, "server.py": "async def f():\n    await asyncio.open_connection('10.0.0.1', 443)\n"},
        {**GOOD_PYTHON, "server.py": "def f(s):\n    s.connect(('10.0.0.1', 443))\n"},
        {**GOOD_PYTHON, CONNECTION: GOOD_PYTHON[CONNECTION].replace("127.0.0.1", "0.0.0.0")},
    ],
    ids=["httpx", "urllib", "mcp-client", "mcp-client-from", "cem-api-host", "mcp-token", "oauth-route",
         "foreign-url", "open-connection", "socket-connect", "connection-off-loopback"],
)
def test_the_python_check_catches_a_cem_api_call(bad):
    assert Gate.python(bad) != []


def test_a_docstring_may_name_cem_api_only_code_counts():
    assert Gate.python({**GOOD_PYTHON, "server.py": '"""Unlike CEM_API\'s /mcp, no login here."""\nX = 1\n'}) == []
