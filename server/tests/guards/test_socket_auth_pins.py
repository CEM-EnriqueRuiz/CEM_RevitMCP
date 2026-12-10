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
"""

import re

from ..paths import REPO
from .source import RepoSource as S

TOKEN = "plugin/Security/McpAuthToken.cs"
# The file mechanics McpAuthToken shares with the service session (McpSessionToken, CEMENGAL/CEM_Workspace#21).
TOKEN_BASE = "plugin/Security/ProtectedTokenFile.cs"
SOCKET = "plugin/Core/SocketService.cs"
# The JSON-RPC dispatch and the closing hook the socket shares with the service link (CEMENGAL/CEM_Workspace#21).
ENDPOINT = "plugin/Core/JsonRpcEndpoint.cs"
ACTIONS = "plugin/Utils/ActionLogger.cs"


def code(path: str) -> str:
    return S.code(S.read(path))


def token_code() -> str:
    """McpAuthToken and the parent class whose file mechanics it uses: the token file's whole code."""
    return code(TOKEN) + "\n" + code(TOKEN_BASE)


def search(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


# 0022: the token file


def test_is_32_bytes_from_a_csprng_issued_at_each_listener_start():
    token = token_code()
    assert search(r"new byte\[TokenBytes\]", token)
    assert search(r"const int TokenBytes = 32;", token)
    assert search(r"RandomNumberGenerator\.Create\(\)[\s\S]*?\.GetBytes\(bytes\)", token)
    assert not search(r"new Random\(|Guid\.NewGuid\(\)\.ToString\(\)\s*;", token)


def test_lives_in_localappdata_never_temp_cemtempfolder_or_acc():
    token = token_code()
    assert search(
        r"Path\.Combine\(\s*Environment\.GetFolderPath\(\s*Environment\.SpecialFolder\.LocalApplicationData\s*\),\s*\"Cemengal\",\s*McpLocalFiles\.App\s*\)",
        token,
    )
    assert search(r"Path\.Combine\(\s*Folder,\s*\"token\"\s*\)", token)
    assert not search(r"GetTempPath|CemTempFolder|ACCDocs", token)


def test_the_folder_and_the_file_allow_the_user_and_system_only_with_inheritance_off():
    token = token_code()
    # Two protected security descriptors (folder, file), with nothing inherited.
    assert len(re.findall(r"SetAccessRuleProtection\(\s*true,\s*false\s*\)", token)) == 2
    # The only identities granted: the current user's SID and LocalSystem.
    assert search(
        r"return new\[\] \{ user\.User, new SecurityIdentifier\(WellKnownSidType\.LocalSystemSid, null\) \};",
        S.between(token, "private static SecurityIdentifier[] AllowedAccounts(", "[DllImport"),
    )
    assert re.findall(r"AddAccessRule\(new FileSystemAccessRule\((\w+),", token) == ["sid", "sid"]
    assert len(re.findall(r"foreach \(var sid in AllowedAccounts\(\)\)", token)) == 2
    assert not search(r"NTAccount|\"Everyone\"|\"Users\"|BuiltinUsersSid|WorldSid|AuthenticatedUserSid", token)
    assert search(r"new DirectoryInfo\(\s*folder\s*\)\.SetAccessControl\(", token)
    assert search(r"new FileInfo\(\s*temp\s*\)\.SetAccessControl\(\s*ProtectedFile\(\)\s*\)", token)


def test_is_written_atomically_a_new_temp_file_its_acl_before_its_content_then_one_replacing_move():
    write = S.between(token_code(), "protected static void Write(", "private static ")
    assert search(
        r"new FileStream\(\s*temp,\s*FileMode\.CreateNew,[\s\S]*?new FileInfo\(\s*temp\s*\)\.SetAccessControl\([\s\S]*?new FileStream\(\s*temp,\s*FileMode\.Open,[\s\S]*?stream\.Write\([\s\S]*?ReplaceWithRetry\(\s*temp,\s*file\s*\)",
        write,
    )
    # Only Issue writes, and only to the token folder; Write takes the folder so the runtime test can use a scratch one.
    assert search(r"Write\(Folder, hex\.ToString\(\)\);", S.between(token_code(), "public static void Issue(", "public static void Revoke("))
    assert search(r"string file = Path\.Combine\(folder, name\);", write)
    assert search(r"private static void Write\(string folder, string token\) => Write\(folder, \"token\", token\);", code(TOKEN))


def test_a_reader_holding_the_file_delays_the_replacing_move_within_a_bound_it_never_makes_the_write_fail():
    # MoveFileEx(REPLACE_EXISTING) fails with ERROR_ACCESS_DENIED or ERROR_SHARING_VIOLATION while another handle (the
    # client's read, an antivirus scan) has the token open. Proven at runtime in plugin/test_runtime.py.
    replace = S.between(token_code(), "private static void ReplaceWithRetry(", "private static ")
    # A POSIX-semantics rename first (it replaces a file a delete-sharing reader holds), MoveFileEx where unsupported.
    assert search(r"ReplacePosix\(temp, file\)[\s\S]*?if \(error == PosixUnsupported\)\s*error = MoveFileEx\(", replace)
    assert search(
        r"FileRenameFlagReplaceIfExists \| FileRenameFlagPosixSemantics[\s\S]*?SetFileInformationByHandle\(handle, FileRenameInfoEx,",
        S.between(token_code(), "private static int ReplacePosix(", "private static "),
    )
    assert search(r"MoveFileEx\(\s*temp,\s*file,\s*MoveFileReplaceExisting \| MoveFileWriteThrough\s*\)", replace)
    assert search(r"error != ErrorAccessDenied && error != ErrorSharingViolation", replace)
    assert search(r"attempt >= ReplaceBackoffMs\.Length", replace)
    assert search(r"throw new IOException\(", replace)
    assert search(r"const int ErrorAccessDenied = 5;[\s\S]*?const int ErrorSharingViolation = 32;", token_code())


def test_never_through_a_junction_or_link_the_folders_and_the_file_are_checked_before_and_after_the_write():
    write = S.between(token_code(), "protected static void Write(", "private static ")
    assert search(
        r"RefuseLinkedPath\(\s*file\s*\)[\s\S]*?Directory\.CreateDirectory\(\s*folder\s*\)[\s\S]*?RefuseLinkedPath\(\s*file\s*\)[\s\S]*?ReplaceWithRetry[\s\S]*?RefuseLinkedPath\(\s*file\s*\)",
        write,
    )
    # The rule Write, ReadAccepted and DeleteAny share (CEMENGAL/CEM_Workspace#47, QA-8): the parent, the folder, the file.
    assert search(
        r"string folder = Path\.GetDirectoryName\(file\);\s*McpLocalFiles\.RefuseReparsePoint\(Path\.GetDirectoryName\(folder\), folder, file\);",
        S.between(token_code(), "private static void RefuseLinkedPath(", "protected static "),
    )
    local = code("plugin/Utils/McpLocalFiles.cs")
    assert search(r"FileAttributes\.ReparsePoint", local)
    assert search(r"throw new CemTempFolderUnsafeException\(path\)", local)


def test_a_token_folder_another_account_owns_is_refused():
    write = S.between(token_code(), "protected static void Write(", "private static ")
    assert search(r"RefuseForeignOwner\(folder\);\s*new DirectoryInfo\(folder\)\.SetAccessControl\(", write)
    owner = S.between(token_code(), "private static void RefuseForeignOwner(", "private static ")
    assert search(r"GetOwner\(typeof\(SecurityIdentifier\)\)", owner)
    assert search(r"throw new UnauthorizedAccessException\(", owner)


def test_the_listener_issues_the_token_once_the_port_is_bound_and_before_it_accepts_a_client_and_revokes_it_on_stop():
    socket = code(SOCKET)
    assert search(
        r"_listener\.Start\(\)[\s\S]*?McpAuthToken\.Issue\(\)[\s\S]*?_listenerThread\.Start\(\)",
        S.between(socket, "public void Start()", "public override void Stop()"),
    )
    assert search(r"McpAuthToken\.Revoke\(\)", S.between(socket, "public override void Stop()", "private void ListenForClients"))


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
        r"UnhookShutdown\(\);\s*if \(!_isRunning\) return;[\s\S]*?McpAuthToken\.Revoke\(\)",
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


def process_request() -> str:
    """The socket's Authorize (the token check), then the parent's dispatch, in the order they run."""
    authorize = S.between(code(SOCKET), "protected override string Authorize(", "private static string Shorten(")
    dispatch = S.between(code(ENDPOINT), "protected string ProcessJsonRPCRequest(", "protected void HookShutdown(")
    return authorize + "\n" + dispatch


def test_checks_the_token_before_command_executor_and_strips_it_before_the_command_and_the_action_log_see_the_params():
    assert search(
        r"!McpAuthToken\.Matches\([\s\S]*?return CreateErrorResponse\([\s\S]*?\.Remove\(\s*McpAuthToken\.Param\s*\)[\s\S]*?_commandExecutor\.ExecuteCommand\(request\)",
        process_request(),
    )
    # The parent runs Authorize before CommandExecutor, and returns its refusal instead of dispatching.
    assert search(
        r"string refused = Authorize\(request\);\s*if \(refused != null\) return refused;[\s\S]*?return _commandExecutor\.ExecuteCommand\(request\);",
        S.between(code(ENDPOINT), "protected string ProcessJsonRPCRequest(", "protected void HookShutdown("),
    )
    # The only dispatch: nothing else in the plugin calls CommandExecutor.
    callers = sorted(
        S.rel(f) for f in S.csharp("plugin") if re.search(r"_commandExecutor\.ExecuteCommand\(", S.code(f.read_text(encoding="utf-8-sig")))
    )
    assert callers == [ENDPOINT]


def test_answers_the_sdks_unauthorized_code_with_no_detail_and_the_requests_id():
    assert search(
        r"CreateErrorResponse\(\s*request\.Id,\s*JsonRPCErrorCodes\.Unauthorized,\s*\"Unauthorized\"\s*\)", process_request()
    )


def test_compares_in_constant_time_no_early_exit_no_string_equality():
    compare = S.between(token_code(), "protected static bool FixedTimeEquals(", "protected static void Write(")
    assert search(r"for \(int i = 0; i < wanted\.Length; i\+\+\)[\s\S]*?diff \|=", compare)
    assert not search(
        r"for \([\s\S]*return false;|\bbreak;|string\.Equals|==\s*(expected|wanted)\b|\.SequenceEqual\(", compare
    )
    assert search(r"return diff == 0;", compare)


def test_refuses_everything_once_the_listener_stopped():
    token = token_code()
    assert search(r"_current = null;", S.between(token, "public static void Revoke(", "public static "))
    assert search(
        r"if \(candidate == null \|\| expected == null\) return false;",
        S.between(token, "protected static bool FixedTimeEquals(", "protected static void Write("),
    )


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


def test_the_rejection_is_logged_with_the_method_only():
    assert re.search(r"_logger\.Warning\([^;]*Unauthorized[^;]*,\s*Shorten\(request\.Method\)\s*\)", process_request(), re.I)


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


def test_the_refused_method_is_escaped_before_it_is_shortened():
    assert search(r"private static string Shorten\(string method\)[\s\S]*?method\.EscapeForLog\(\)", code(SOCKET))


def test_the_plugin_keeps_no_escaper_of_its_own_log_text_is_gone():
    assert not (REPO / "plugin/Utils/LogText.cs").exists()
    users = [S.rel(f) for f in S.csharp("plugin", "commandset") if re.search(r"\bLogText\b", S.code(f.read_text(encoding="utf-8-sig")))]
    assert users == []


def test_the_action_log_drops_an_auth_param_whatever_reaches_it():
    assert search(
        r"\.Remove\(\s*\"auth\"\s*\)",
        S.between(code(ACTIONS), "private static JToken BuildInputToken(", "private static string Truncate("),
    )
