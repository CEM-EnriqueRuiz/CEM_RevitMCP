"""Pins the add-in's default mode (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30) in its C# source.

Without a CEM sign-in, this PC's Revit is reached only through the add-in's local socket, opened by the RevitAuth
licence. The socket itself is read-only, whatever the Python side does, since any process of this Windows user that
reads its token could call it:
1. `ReadOnlyCommands` names exactly the lector tools (tools/*.py, role='lector'): a command is a tool's name (0001);
2. `SocketService.Authorize` refuses every other command, after the token check and before the command runs, with
   the list's own code (-33201), never Unauthorized (-33200), which the client reads as a token mismatch and retries
   (found live);
3. the login window offers that default mode beside the CEM sign-in;
4. the service and its sign-in come from the window's fixed list alone (CEMENGAL/CEM_Workspace#47, which ended «the
   build's alone»): no variable overrides either, nor the remembered choice's file, which names an entry, never an
   address.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from cem_revit_mcp.tools import ALL_TOOLS

from .source import RepoSource as S

COMMANDS = "plugin/Security/ReadOnlyCommands.cs"
SOCKET = "plugin/Core/SocketService.cs"
LOGIN = "plugin/UI/LoginWindow.cs"
SETTINGS = "plugin/Configuration/ServiceAddress.cs"
CHOICE = "plugin/Configuration/ServiceChoice.cs"
MEMORY = "plugin/Security/ServiceChoiceFile.cs"
LECTOR = sorted(tool.name for tool in ALL_TOOLS if tool.role == "lector")


def code(path: str) -> str:
    return S.code(S.read(path))


class ReadOnly:
    @staticmethod
    def names(text: str) -> list[str]:
        body = S.between(text, "private static readonly HashSet<string> Names", "};")
        return sorted(re.findall(r'"([a-z_]+)"', body))

    @staticmethod
    def list_matches(text: str) -> list[str]:
        named = ReadOnly.names(text)
        wrong = [f"not read-only, yet allowed: {n}" for n in sorted(set(named) - set(LECTOR))]
        wrong += [f"read-only, yet refused: {n}" for n in sorted(set(LECTOR) - set(named))]
        if not re.search(r"public static bool Allows\(string method\) => method != null && Names\.Contains\(method\);", text):
            wrong.append("Allows is not an exact lookup in the list")
        if not re.search(r"new HashSet<string>\(StringComparer\.Ordinal\)", text):
            wrong.append("the list does not compare names exactly")
        if not re.search(r"public const int ErrorCode = -33201;", text):
            wrong.append("the refusal's code is not -33201")
        return wrong

    @staticmethod
    def socket(text: str) -> list[str]:
        authorize = S.between(text, "protected override string Authorize(", "private static string Shorten(")
        wrong = []
        token = authorize.find("McpAuthToken.Matches(")
        allows = authorize.find("if (!ReadOnlyCommands.Allows(request.Method))")
        passes = authorize.rfind("return null;")
        if allows < 0:
            wrong.append("the local socket runs any command")
        elif not token < allows < passes:
            wrong.append("the read-only check is not between the token check and the pass")
        elif not re.search(r"if \(!ReadOnlyCommands\.Allows\(request\.Method\)\)\s*\{\s*(?:_logger\.\w+\([^;]*\);\s*)?return CreateErrorResponse\(request\.Id, ReadOnlyCommands\.ErrorCode, ReadOnlyCommands\.Refusal\);", authorize):
            wrong.append("a command that is not read-only is not refused with the read-only code")
        return wrong

    @staticmethod
    def login(text: str) -> list[str]:
        wrong = []
        if not re.search(r"public enum Answer \{ Cancel, ReadOnly, SignedIn \}", text):
            wrong.append("the login window does not answer cancel, read-only or signed in")
        if not re.search(r"_readOnly\.Click \+= \(sender, e\) => \{ _answer = Answer\.ReadOnly; DialogResult = true; \};", text):
            wrong.append("the default (read-only) choice is missing")
        return wrong

    @staticmethod
    def address(settings: str, choice: str, memory: str) -> list[str]:
        wrong = []
        if any(re.search(r"GetEnvironmentVariable|EnvironmentVariable|CEM_API_URL", t) for t in (settings, choice, memory)):
            wrong.append("a variable overrides the service or its sign-in")
        if not re.search(r"\? ServiceChoice\.FromKey\(\(string\)key\.Value\)\s*: null;", memory):
            wrong.append("the remembered file does not name an entry of the fixed list")
        if re.search(r"new ServiceChoice\(|https?://", memory):
            wrong.append("the remembered file can hold an address")
        return wrong


def test_the_read_only_commands_are_exactly_the_lector_tools():
    assert len(LECTOR) == 26
    assert ReadOnly.list_matches(code(COMMANDS)) == []


def test_the_local_socket_refuses_any_command_that_is_not_read_only():
    assert ReadOnly.socket(code(SOCKET)) == []


def test_the_login_window_offers_the_default_read_only_mode():
    assert ReadOnly.login(code(LOGIN)) == []


def test_the_service_and_its_sign_in_come_from_the_fixed_list_alone():
    assert ReadOnly.address(code(SETTINGS), code(CHOICE), code(MEMORY)) == []


# Each check catches a violation (synthetic snippets; no repo file is changed)


@pytest.mark.parametrize(
    "old, new",
    [
        ('"get_current_view_info",', '"get_current_view_info", "set_element_parameters",'),
        ('"say_hello",', ""),
        ("Names.Contains(method);", "true;"),
        ("StringComparer.Ordinal", "StringComparer.OrdinalIgnoreCase"),
        ("ErrorCode = -33201;", "ErrorCode = -33200;"),
    ],
    ids=["editor-allowed", "lector-missing", "allows-anything", "case-insensitive", "unauthorized-code"],
)
def test_the_list_check_catches_a_wrong_list(old, new):
    text = code(COMMANDS)
    assert old in text, old
    assert ReadOnly.list_matches(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("if (!ReadOnlyCommands.Allows(request.Method))", "if (false)"),
        ("return CreateErrorResponse(request.Id, ReadOnlyCommands.ErrorCode, ReadOnlyCommands.Refusal);", "_logger.Info(\"x\");"),
        ("ReadOnlyCommands.ErrorCode, ReadOnlyCommands.Refusal", "JsonRPCErrorCodes.Unauthorized, ReadOnlyCommands.Refusal"),
    ],
    ids=["no-check", "logged-not-refused", "unauthorized-code"],
)
def test_the_socket_check_catches_a_socket_that_runs_anything(old, new):
    text = code(SOCKET)
    assert old in text, old
    assert ReadOnly.socket(text.replace(old, new)) != []


def test_the_socket_check_catches_the_read_only_check_before_the_token():
    text = code(SOCKET)
    moved = text.replace("protected override string Authorize(JsonRPCRequest request)\n        {",
                         "protected override string Authorize(JsonRPCRequest request)\n        {\n            if (!ReadOnlyCommands.Allows(request.Method)) { }", 1)
    assert moved != text
    assert ReadOnly.socket(moved) != []


@pytest.mark.parametrize(
    "old, new",
    [("_answer = Answer.ReadOnly; DialogResult = true;", "_answer = Answer.Cancel; DialogResult = false;")],
    ids=["no-default"],
)
def test_the_login_check_catches_a_window_without_the_default(old, new):
    text = code(LOGIN)
    assert old in text, old
    assert ReadOnly.login(text.replace(old, new)) != []


@pytest.mark.parametrize(
    "path, old, new",
    [
        (SETTINGS, 'NesSignInUrl = "https://cemengal.app";', 'NesSignInUrl = Environment.GetEnvironmentVariable("CEM_API_URL") ?? "https://cemengal.app";'),
        (CHOICE, "SignInUrl = signInUrl;", 'SignInUrl = Environment.GetEnvironmentVariable("X") ?? signInUrl;'),
        (MEMORY, "? ServiceChoice.FromKey((string)key.Value)", "? ServiceChoice.FromUrl((string)key.Value)"),
        (MEMORY, "private const string ServiceKey", 'private const string Fallback = "https://example.com";\n        private const string ServiceKey'),
    ],
    ids=["sign-in-variable", "choice-variable", "file-not-a-key", "file-holds-address"],
)
def test_the_address_check_catches_an_address_from_outside_the_list(path, old, new):
    texts = {p: code(p) for p in (SETTINGS, CHOICE, MEMORY)}
    assert old in texts[path], old
    texts[path] = texts[path].replace(old, new)
    assert ReadOnly.address(texts[SETTINGS], texts[CHOICE], texts[MEMORY]) != []
