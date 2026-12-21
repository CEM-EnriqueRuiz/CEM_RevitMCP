"""Pins decision 0022 (CEM_RevitMCP box: decisions/0022-local-shared-secret-handshake.md, SEC-5) in the plugin's C#
source.

The C# runs only inside Revit (exempt, 0016), as test_no_acc_writes.py does for root decision 0031. The Revit socket
runs any C# through send_code_to_revit, and this machine has other local accounts (the Codex sandbox) that can reach
127.0.0.1:
1. each listener start writes a fresh 32-byte CSPRNG token to %LOCALAPPDATA%\\Cemengal\\RevitMCP\\token, readable only
   by the user and SYSTEM, atomically, never through a junction or link;
2. a request without the token is refused before CommandExecutor, in constant time, with no detail;
3. the token never reaches a log, a trace or the commands. The client side is connection/test_auth.py.
Ported from the TS guards/socket-auth-pins.test.ts, pin for pin.

CEMENGAL/CEM_Workspace#68: the token, its file and the check of each request are CEM_CSharpExtended's (CemLocalToken,
CemProtectedFolder, CemJsonRpcGate), shared with the other applications' add-ins, and are tested there by running them
(CEM_CSharpExtended.Tests/Service: CemJsonRpcGateTests, CemServiceFilesTests, and CemLocalSecretGuardTests for the
generator and the constant-time comparison). What stays here is what is Revit's: the listener (this machine only, its
port held exclusively), when it issues and revokes the token, that every message goes through the library's gate with
Revit's folder and nothing else reaches CommandExecutor, Revit's closing, and the add-in's own logs.
"""

import re

import pytest

from ..paths import REPO
from .source import RepoSource as S

SOCKET = "plugin/Core/SocketService.cs"
# The JSON-RPC dispatch and the closing hook the socket shares with the service link (CEMENGAL/CEM_Workspace#21).
ENDPOINT = "plugin/Core/JsonRpcEndpoint.cs"
ACTIONS = "plugin/Utils/ActionLogger.cs"
LINK = "plugin/Core/RevitServiceLink.cs"
# The library's gate, in the sibling repo: only the two codes the Python client tells apart are read from it.
GATE = REPO.parent.parent / "CEM_CSharpExtended" / "CEM_CSharpExtended.Connection.Service" / "CemJsonRpcGate.cs"


def code(path: str) -> str:
    return S.code(S.read(path))


def search(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


# 0022: the token file


def test_the_listener_issues_the_token_once_the_port_is_bound_and_before_it_accepts_a_client_and_revokes_it_on_stop():
    socket = code(SOCKET)
    assert search(
        r"_listener\.Start\(\)[\s\S]*?_token\.Issue\(\)[\s\S]*?_listenerThread\.Start\(\)",
        S.between(socket, "public void Start()", "public override void Stop()"),
    )
    assert search(r"_token\.Revoke\(\)", S.between(socket, "public override void Stop()", "private void ListenForClients"))
    assert len(re.findall(r"_token\.Issue\(\)", socket)) == 1


def test_revits_closing_stops_the_listener_and_revokes_the_token_whether_or_not_the_host_calls_on_shutdown():
    # CEM_RibbonUI, which hosts the plugin, has no OnShutdown: the token file outlived Revit (live check, 2026-11-01).
    # The subscription lives in the parent both endpoints share (JsonRpcEndpoint, CEMENGAL/CEM_Workspace#21).
    socket, endpoint = code(SOCKET), code(ENDPOINT)
    assert search(r"class SocketService : JsonRpcEndpoint\b", socket)
    assert search(r"HookShutdown\(uiApp\);", S.between(socket, "public void Initialize(", "public void Start()"))
    assert search(
        r"if \(_closingSource != null\) return;[\s\S]*?uiApp\.ApplicationClosing \+= OnApplicationClosing;[\s\S]*?_closingSource = uiApp;",
        S.between(endpoint, "protected void HookShutdown(", "protected void UnhookShutdown("),
    )
    assert search(
        r"OnApplicationClosing\(object sender, ApplicationClosingEventArgs e\)\s*=>\s*Stop\(\);",
        S.between(endpoint, "private void OnApplicationClosing(", "protected string CreateSuccessResponse("),
    )
    assert search(r"public abstract void Stop\(\);", endpoint)


def test_the_closing_handler_is_removed_on_stop_from_the_instance_it_was_added_to_and_stop_stays_idempotent():
    socket, endpoint = code(SOCKET), code(ENDPOINT)
    assert search(
        r"UnhookShutdown\(\);\s*if \(!_isRunning\) return;[\s\S]*?_token\.Revoke\(\)",
        S.between(socket, "public override void Stop()", "private void ListenForClients("),
    )
    assert search(
        r"var source = _closingSource;\s*if \(source == null\) return;\s*_closingSource = null;\s*try \{ source\.ApplicationClosing -= OnApplicationClosing; \}",
        S.between(endpoint, "protected void UnhookShutdown(", "private void OnApplicationClosing("),
    )
    # The plugin's own OnShutdown path stays, and finds the listener already stopped.
    assert search(
        r"if \(SocketService\.HasInstance && SocketService\.Instance\.IsRunning\)\s*\{\s*SocketService\.Instance\.Stop\(\);",
        code("plugin/Core/Application.cs"),
    )


def test_a_token_that_cannot_be_written_stops_the_listener_and_says_so():
    start = S.between(code(SOCKET), "public void Start()", "public override void Stop()")
    assert search(r"catch \(Exception ex\)[\s\S]*?_listener\.Stop\(\)[\s\S]*?throw new InvalidOperationException\(", start)


# 0022: the plugin refuses a request without the token


class Gate:
    """The local socket's way in: every message through the library's gate, built with Revit's own values."""

    @staticmethod
    def socket(text: str, link: str, local: str) -> list[str]:
        wrong = []
        if not re.search(r"_token = new CemLocalToken\(new CemProtectedFolder\(RevitServiceLink\.App\.Folder\)\);", text):
            wrong.append("the token is not the library's, in Revit's own folder under its default name")
        if not re.search(r"App = new CemServiceApp\(McpLocalFiles\.App,", link) or not re.search(r'const string App = "RevitMCP";', local):
            wrong.append("Revit's folder is not RevitMCP")
        if not re.search(
            r"_gate = new CemJsonRpcGate\(\s*\(request, stop\) => Task\.FromResult\(Dispatch\(request, stop\)\),\s*_token,\s*"
            r"ReadOnlyCommands\.All,\s*ReadOnlyCommands\.Refusal,",
            text,
        ):
            wrong.append("the gate is not built with the listener's token and the read-only list")
        if len(re.findall(r"new CemJsonRpcGate\(", text)) != 1 or len(re.findall(r"\b_gate\s*=(?!=)", text)) != 1:
            wrong.append("the socket has more than one gate")
        handler = S.between(text, "private void HandleClientCommunication(", None) if "private void HandleClientCommunication(" in text else ""
        if not re.search(r"string response = _gate\.ProcessAsync\(message\)\.GetAwaiter\(\)\.GetResult\(\);", handler):
            wrong.append("a client's message is not answered by the gate")
        if len(re.findall(r"\bDispatch\(", text)) != 1 or re.search(r"ExecuteCommand\(|JsonConvert|JObject\.Parse", text):
            wrong.append("the socket reads or runs a request outside the gate")
        return wrong

    @staticmethod
    def dispatch(endpoint: str) -> list[str]:
        """The parent's dispatch runs what a gate handed over and nothing decides there any more."""
        wrong = []
        body = S.between(endpoint, "protected string Dispatch(", "protected void HookShutdown(") if "protected string Dispatch(" in endpoint else ""
        if not re.search(r"return _commandExecutor\.ExecuteCommand\(request, closing\);", body):
            wrong.append("Dispatch does not run through CommandExecutor")
        if re.search(r"\bpublic\b[^;{]*\bDispatch\(|\binternal\b[^;{]*\bDispatch\(", endpoint):
            wrong.append("Dispatch can be called from outside an endpoint")
        return wrong


def test_every_message_of_the_local_socket_goes_through_the_librarys_gate_with_revits_token_and_list():
    assert Gate.socket(code(SOCKET), code(LINK), code("plugin/Utils/McpLocalFiles.cs")) == []
    assert Gate.dispatch(code(ENDPOINT)) == []
    # The only dispatch: nothing else in the plugin calls CommandExecutor, and only the two endpoints' gates reach it.
    sources = {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("plugin")}
    assert sorted(name for name, text in sources.items() if re.search(r"_commandExecutor\.ExecuteCommand\(", text)) == [ENDPOINT]
    assert sorted(name for name, text in sources.items() if re.search(r"(?<!string )\bDispatch\(", text)) == [LINK, SOCKET]


@pytest.mark.parametrize(
    "old, new",
    [
        ("new CemLocalToken(new CemProtectedFolder(RevitServiceLink.App.Folder))", 'new CemLocalToken(new CemProtectedFolder("Shared"))'),
        ("new CemLocalToken(new CemProtectedFolder(RevitServiceLink.App.Folder))", 'new CemLocalToken(new CemProtectedFolder(RevitServiceLink.App.Folder), "token.txt")'),
        ("                _token,\n", "                new CemLocalToken(null),\n"),
        ("ReadOnlyCommands.All,", "AllCommands(),"),
        ("string response = _gate.ProcessAsync(message).GetAwaiter().GetResult();", "string response = Dispatch(message);"),
        ("string response = _gate.ProcessAsync(message).GetAwaiter().GetResult();", "string response = _commandExecutor.ExecuteCommand(JsonConvert.DeserializeObject<JsonRPCRequest>(message));"),
        ("_isRunning = true;", "_isRunning = true; _gate = new CemJsonRpcGate((request, stop) => Task.FromResult(Dispatch(request, stop)));"),
    ],
    ids=["another-folder", "another-file", "another-token", "any-command", "no-gate", "straight-to-the-executor", "a-second-gate"],
)
def test_the_gate_pin_catches_a_socket_that_lets_a_request_in_another_way(old, new):
    text = code(SOCKET)
    assert old in text, old
    assert Gate.socket(text.replace(old, new, 1), code(LINK), code("plugin/Utils/McpLocalFiles.cs")) != []


def test_the_gate_pin_catches_another_folder_and_a_dispatch_anyone_can_call():
    link, local = code(LINK), code("plugin/Utils/McpLocalFiles.cs")
    assert Gate.socket(code(SOCKET), link.replace("new CemServiceApp(McpLocalFiles.App,", 'new CemServiceApp("Other",'), local) != []
    assert Gate.socket(code(SOCKET), link, local.replace('App = "RevitMCP"', 'App = "Other"')) != []
    endpoint = code(ENDPOINT)
    assert "protected string Dispatch(" in endpoint
    assert Gate.dispatch(endpoint.replace("protected string Dispatch(", "public string Dispatch(")) != []
    assert Gate.dispatch(endpoint.replace("return _commandExecutor.ExecuteCommand(request, closing);", "return null;")) != []


def test_the_librarys_gate_answers_the_two_codes_the_python_client_tells_apart():
    # connection.py reads the token again and retries on -33200 only; -33201 is the read-only refusal (found live).
    gate = S.code(GATE.read_text(encoding="utf-8-sig"))
    assert search(r"public const int Unauthorized = -33200;", gate)
    assert search(r"public const int NotAllowed = -33201;", gate)
    assert search(r"public const int ErrorCode = -33201;", code("plugin/Security/ReadOnlyCommands.cs"))


def test_a_refusal_of_the_gate_goes_to_the_add_ins_log_as_an_escaped_argument():
    assert search(r"line => _logger\.Warning\(\"\{0\}\", line\)\);", code(SOCKET))


def test_stays_loopback_only_0021():
    assert search(r"BindAddress = IPAddress\.Loopback;", code(SOCKET))


def test_holds_its_port_exclusively_set_on_each_new_listener_before_it_binds():
    # Start makes a fresh listener every time (Stop drops it), so the ribbon's stop/start sets it again (SEC-5.2).
    start = S.between(code(SOCKET), "public void Start()", "public override void Stop()")
    assert search(
        r"_listener = new TcpListener\(BindAddress, _port\);\s*_listener\.ExclusiveAddressUse = true;\s*_listener\.Start\(\);",
        start,
    )
    assert len(re.findall(r"_listener\.Start\(\)", start)) == 1


# 0022: the token never reaches a log or a trace


def test_no_log_trace_or_exception_message_in_the_plugin_or_the_command_set_names_the_token():
    # The token's own variables, as a format argument or an interpolation; words in the message text are fine.
    secret = r"(_current|token|issued|hex|presented|candidate)\b"
    leaks = re.compile(r"((_logger|Logger|Trace|Debug|Console)\.\w+|new \w*Exception)\(([^;]*[,{])?\s*" + secret)
    offenders = [S.rel(f) for f in S.csharp("plugin", "commandset") if leaks.search(S.code(f.read_text(encoding="utf-8-sig")))]
    assert offenders == []


def test_the_socket_no_longer_traces_the_raw_request_which_carries_the_token():
    assert not search(r"Trace\.WriteLine\([^;]*\{message\}", code(SOCKET))


def test_caller_text_cannot_forge_mcp_log_lines_every_format_argument_is_escaped():
    # The format strings are the plugin's own; the arguments can carry CR/LF from a caller (CWE-117). The escaping
    # itself is checked at runtime in plugin/test_runtime.py.
    logger = code("plugin/Utils/Logger.cs")
    assert search(r"string\.Format\(message, EscapeArgs\(args\)\)", logger)
    # EscapeArgs is the Logger's own policy, on CEM_CSharpExtended's EscapeForLog (CEMENGAL/CEM_AutocadAPI#4).
    assert search(r"private static object\[\] EscapeArgs\(object\[\] args\)[\s\S]*?\.EscapeForLog\(\)", logger)
    # So no logger call may build its message by interpolation, which would bypass the escaping.
    interpolated = [
        S.rel(f) for f in S.csharp("plugin") if re.search(r"(_logger|Logger)\.\w+\(\s*\$\"", S.code(f.read_text(encoding="utf-8-sig")))
    ]
    assert interpolated == []


def test_the_plugin_keeps_no_escaper_of_its_own_log_text_is_gone():
    assert not (REPO / "plugin/Utils/LogText.cs").exists()
    users = [S.rel(f) for f in S.csharp("plugin", "commandset") if re.search(r"\bLogText\b", S.code(f.read_text(encoding="utf-8-sig")))]
    assert users == []


def test_the_action_log_drops_an_auth_param_whatever_reaches_it():
    assert search(
        r"\.Remove\(\s*\"auth\"\s*\)",
        S.between(code(ACTIONS), "private static JToken BuildInputToken(", "private static string Truncate("),
    )
