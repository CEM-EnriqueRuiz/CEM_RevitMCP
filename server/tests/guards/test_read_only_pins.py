"""Pins the add-in's default mode (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30) in its C# source.

Without a CEM sign-in, this PC's Revit is reached only through the add-in's local socket, opened by the RevitAuth
licence. The socket itself is read-only, whatever the Python side does, since any process of this Windows user that
reads its token could call it:
1. `ReadOnlyCommands` names exactly the lector tools (tools/*.py, role='lector'): a command is a tool's name (0001);
2. the local socket refuses every other command, after the token check and before the command runs, with the list's
   own code (-33201), never Unauthorized (-33200), which the client reads as a token mismatch and retries (found
   live). Since CEMENGAL/CEM_Workspace#68 the check is CEM_CSharpExtended's CemJsonRpcGate, tested there by running it
   (`TheLocalListenerRefusesACommandThatIsNotListedWithItsOwnCode`); here, that the socket gives the gate this list
   and this refusal, and that the gate is the socket's only way in (test_socket_auth_pins.py);
3. the service and its sign-in come from the library's fixed list alone (CEMENGAL/CEM_Workspace#47; the list and the
   window that offers the default mode beside the CEM sign-in are CEM_CSharpExtended's since #68, tested there): no
   file of the add-in holds an address, reads a variable for one, or builds an entry of its own.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from cem_revit_mcp.profile import REVIT
from cem_revit_mcp.server import ReadOnlyMcpServer
from cem_revit_mcp.tools import ALL_TOOLS

from .source import RepoSource as S

COMMANDS = "plugin/Security/ReadOnlyCommands.cs"
SOCKET = "plugin/Core/SocketService.cs"
COMMAND = "plugin/Core/MCPServiceConnection.cs"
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
    def socket(text: str, commands: str) -> list[str]:
        wrong = []
        if not re.search(r"new CemJsonRpcGate\([^;]*?,\s*_token,\s*ReadOnlyCommands\.All,\s*ReadOnlyCommands\.Refusal,", text):
            wrong.append("the local socket's gate does not take the read-only list and its refusal")
        if not re.search(r"public static IEnumerable<string> All => Names;", commands):
            wrong.append("the list the gate takes is not the read-only list")
        return wrong

    @staticmethod
    def address(plugin: dict[str, str]) -> list[str]:
        """plugin: file name -> C# code of the add-in. The service and its sign-in are the library's list alone."""
        wrong = []
        for name, text in sorted(plugin.items()):
            if re.search(r"GetEnvironmentVariable|CEM_API_URL|CEM_REVITMCP", text):
                wrong.append(f"{name} reads a variable")
            if re.search(r"\b(?:https?|wss?)://", text):
                wrong.append(f"{name} holds an address")
            if re.search(r"new CemServiceChoice\(|new CemServiceSignIn\(|CemServiceChoice\.FromKey\(", text):
                wrong.append(f"{name} builds a service entry or a sign-in of its own")
        command = plugin.get(COMMAND, "")
        if not re.search(r"CemServiceChoice service = files\.ReadChoice\(\) \?\? CemServiceChoice\.Default;", command):
            wrong.append("the window does not open on the remembered entry, or NES")
        if re.findall(r"\bservice = (?!files\.ReadChoice)[^;]*;", command) != ["service = signIn.Service;"]:
            wrong.append("the service is not the one the person signed in for")
        if not re.search(r"CemServiceLoginDialog\.Ask\(base\.Application\.MainWindowHandle, RevitServiceLink\.App, service, link\.NotConnectedBecause\);", command):
            wrong.append("the sign-in is not the library's window")
        if not re.search(r"if \(login\.Answer == CemServiceLoginAnswer\.ReadOnly\) break;", command):
            wrong.append("the default (read-only) answer does not leave the add-in unsigned")
        return wrong


def plugin_code() -> dict[str, str]:
    return {S.rel(f): S.code(f.read_text(encoding="utf-8-sig")) for f in S.csharp("plugin")}


def test_the_read_only_commands_are_exactly_the_lector_tools():
    assert len(LECTOR) == 26
    assert ReadOnly.list_matches(code(COMMANDS)) == []


def test_the_local_socket_gives_its_gate_the_read_only_list_and_its_refusal():
    assert ReadOnly.socket(code(SOCKET), code(COMMANDS)) == []


def test_every_message_that_sends_a_person_to_the_button_says_where_it_is():
    # CEMENGAL/CEM_Workspace#76: the panel too, as the other programs' do; connection.py's is in test_connection.py.
    press = f"press {REVIT.button} (Cemengal tab, panel CEM_AI) and sign in"
    assert REVIT.sign_in == f"in Revit, {press}"
    assert press in ReadOnlyMcpServer.REFUSAL
    assert press in S.between(code(COMMANDS), "public const string Refusal =", ";\n")


def test_the_service_and_its_sign_in_come_from_the_librarys_fixed_list_alone():
    assert ReadOnly.address(plugin_code()) == []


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
    "path, old, new",
    [
        (SOCKET, "ReadOnlyCommands.All,", "new[] { \"send_code_to_revit\" },"),
        (SOCKET, "ReadOnlyCommands.Refusal,", "\"no\","),
        (COMMANDS, "All => Names;", "All => Everything;"),
    ],
    ids=["another-list", "another-refusal", "not-the-list"],
)
def test_the_socket_check_catches_a_gate_with_another_list(path, old, new):
    texts = {SOCKET: code(SOCKET), COMMANDS: code(COMMANDS)}
    assert old in texts[path], old
    texts[path] = texts[path].replace(old, new)
    assert ReadOnly.socket(texts[SOCKET], texts[COMMANDS]) != []


@pytest.mark.parametrize(
    "path, old, new",
    [
        (SOCKET, "_isRunning = true;", '_isRunning = true; var u = Environment.GetEnvironmentVariable("CEM_API_URL");'),
        (COMMANDS, "public const int ErrorCode", 'private const string Fallback = "https://example.com";\n        public const int ErrorCode'),
        (COMMAND, "service = signIn.Service;", "service = CemServiceChoice.FromKey(\"local\");"),
        (COMMAND, "service = signIn.Service;", "service = signIn.Service; service = CemServiceChoice.Default;"),
        (COMMAND, "files.ReadChoice() ?? CemServiceChoice.Default;", "CemServiceChoice.All[1];"),
        (COMMAND, "if (login.Answer == CemServiceLoginAnswer.ReadOnly) break;", ""),
        (COMMAND, "CemServiceLoginDialog.Ask(base.Application.MainWindowHandle, RevitServiceLink.App, service, link.NotConnectedBecause);", "OwnWindow.Ask(service);"),
    ],
    ids=["variable", "address", "own-entry", "another-service", "not-remembered", "no-default", "own-window"],
)
def test_the_address_check_catches_an_address_from_outside_the_list(path, old, new):
    plugin = plugin_code()
    assert old in plugin[path], old
    plugin[path] = plugin[path].replace(old, new)
    assert ReadOnly.address(plugin) != []
