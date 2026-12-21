"""Runtime checks of plugin code that never touches Revit (decision 0022).

The built net48 CEM_RevitMCP.dll is loaded into Windows PowerShell by fixtures/plugin-runtime.ps1, unlike the
Revit-bound C# that is only pinned in its source (0016). It checks:
1. the Logger escapes what a caller controls (CR, LF, the other C0 and C1 controls, U+2028/U+2029) before mcp-*.log,
   with CEM_CSharpExtended's EscapeForLog under its own EscapeArgs policy (CEMENGAL/CEM_AutocadAPI#4);
2. the local socket's token file survives readers holding it: 200 writes all succeed while an antivirus-like .NET
   reader and the Python client's own read (fixtures/token_reader.py, RevitTokenFile.read_text) keep opening it, and
   every read is a whole token. Since CEMENGAL/CEM_Workspace#68 the writer is CEM_CSharpExtended's CemProtectedFolder
   (what CemLocalToken.Issue calls), from the DLL the add-in ships beside its own; the library tests its own side, and
   this is the contract between that writer and this repo's Python reader, in the folder the add-in names;
3. the add-in's values for the library (RevitServiceLink.App, ConcurrentCalls), read from the built DLL, are the
   service's own profile's;
4. what a press of CEM_RevitMCP does first and says at the end, with and without this Revit's own port (ButtonPress,
   CEMENGAL/CEM_Workspace#76): a second Revit has the link alone, the local port being the first one's.
The DLL must be built from the current source (plugin Debug R24): conftest.py's built_plugin builds a missing or stale
one, never deploying (CEMENGAL/CEM_Workspace#47, QA-7). Ported from the TS plugin/runtime.test.ts; the Node reader became
the Python client's.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ..paths import FIXTURES, REPO, SERVER

DLL = REPO / "plugin" / "bin" / "Debug" / "2024" / "CEM_RevitMCP.dll"
LIBRARY = DLL.with_name("CEM_CSharpExtended.Connection.Service.dll")
SOURCES = ["plugin/Utils/Logger.cs", "plugin/Utils/McpLocalFiles.cs", "plugin/Core/RevitServiceLink.cs", "plugin/Core/SocketService.cs", "plugin/Core/JsonRpcEndpoint.cs", "plugin/Core/MCPServiceConnection.cs", "plugin/Core/ButtonPress.cs", "plugin/Security/ReadOnlyCommands.cs"]

pytestmark = pytest.mark.usefixtures("built_plugin")


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("cem-revitmcp-runtime-")
    folder = scratch / "Cemengal" / "RevitMCP"  # where the library puts the add-in's folder under its root
    stop = scratch / "stop"
    env = {**os.environ, "PYTHONPATH": str(SERVER)}
    reader = subprocess.Popen(
        [sys.executable, str(FIXTURES / "token_reader.py"), str(folder / "token"), str(stop)],
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    )
    ps = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "plugin-runtime.ps1"),
            "-Dll", str(DLL), "-Root", str(scratch), "-StopFile", str(stop), "-Issues", "200",
        ],
        capture_output=True,
        text=True,
        timeout=170,
    )
    reader_out, _ = reader.communicate(timeout=30)
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    runtime = json.loads(lines[-1])
    assert Path(runtime["folder"]) == folder, "the add-in's folder is not the one the Python reader was given"
    return runtime, json.loads(reader_out.strip())


def test_the_dll_is_built_from_the_current_source():
    built = DLL.stat().st_mtime
    assert [f for f in SOURCES if (REPO / f).exists() and (REPO / f).stat().st_mtime > built] == []


def test_the_plugin_keeps_no_escaper_of_its_own_log_text_is_gone_the_loggers_escape_args_is_there(run):
    runtime, _ = run
    assert runtime["logTextGone"] is True
    assert runtime["loggerEscape"] is True


def test_the_logger_leaves_no_line_break_or_control_character_in_caller_text_in_lower_case_hex_and_is_idempotent(run):
    runtime, _ = run
    out = "".join(map(chr, runtime.get("escaped") or []))
    # Built from code points: U+2028/U+2029 are line terminators, never raw in the source.
    controls = "".join(map(chr, [*range(0x00, 0x20), *range(0x7F, 0xA0), 0x2028, 0x2029]))
    assert not any(c in controls for c in out)
    # Lower-case hex since CEMENGAL/CEM_AutocadAPI#4 (was \u001B): the user's accepted change.
    assert out == r"a\r\nb\tc\u0000\u001b\u007f\u0085\u009b\u2028\u2029d"
    assert runtime["idempotent"] is True


def test_the_logger_keeps_ordinary_text_whole_accents_included_and_never_cuts_it(run):
    runtime, _ = run
    assert runtime["plain"] == runtime["plainIn"]


def test_a_null_argument_stays_null_and_an_argument_whose_text_is_null_escapes_to_an_empty_string(run):
    runtime, _ = run
    assert runtime["nullArgIsNull"] is True
    # Was "(null)" before CEMENGAL/CEM_AutocadAPI#4: the user's accepted change.
    assert runtime["nullTextEscaped"] == ""
    assert runtime["nullArgs"] is True


def test_the_logger_escapes_a_char_argument_through_its_text_and_keeps_numbers_and_dates_formattable(run):
    runtime, _ = run
    assert runtime["charEscaped"] == r"\u001b"
    assert runtime["formattable"] is True
    assert runtime["formatted"] == "x\\ny|1.5|2026-11-09"


def test_200_token_writes_all_succeed_while_readers_keep_opening_the_file(run):
    runtime, reader = run
    assert runtime["writeSeam"] is True
    assert {"failures": runtime["failures"], "firstError": runtime["firstError"]} == {"failures": 0, "firstError": None}
    assert runtime["lastMatches"] is True
    # The readers really were reading during the writes.
    assert runtime["dotnetReads"] > 10
    assert reader["reads"] > 50


def test_every_read_is_a_whole_token_the_file_never_vanishes_once_written_and_the_acl_and_folder_stay_clean(run):
    runtime, reader = run
    assert {"partial": reader["partial"], "enoentAfterFirst": reader["enoentAfterFirst"]} == {"partial": 0, "enoentAfterFirst": 0}
    assert runtime["protected"] is True
    assert sorted(runtime["identities"]) == sorted([runtime["user"], "S-1-5-18"])
    assert runtime["entries"] == ["token"]


def test_the_built_add_in_ships_the_shared_library_and_gives_it_the_services_own_values(run):
    from cem_revit_mcp.profile import REVIT

    runtime, _ = run
    assert LIBRARY.is_file(), "CEM_CSharpExtended.Connection.Service.dll is not beside the add-in's DLL"
    app = runtime["app"]
    assert ("Cemengal", app["folder"]) == REVIT.user_folder
    assert (app["route"], app["port"]) == (REVIT.path_prefix, REVIT.default_port)
    assert (app["product"], app["application"]) == (REVIT.service_label, REVIT.app)
    # More than one: Revit queues its own commands, so the link must not refuse the next request (the user, #68).
    assert runtime["calls"] == 64


def said(runtime, key: str) -> str:
    return "".join(map(chr, runtime["said"][key]))


def test_a_press_closes_a_revit_attached_to_the_service_whoever_has_the_local_port(run):
    runtime, _ = run
    # attached, its own port -> what the press does first. «True,False» is the second Revit.
    assert runtime["press"] == {"True,True": "Close", "True,False": "Close", "False,True": "Ask", "False,False": "SignIn"}
    assert said(runtime, "closed") == "Conexión cerrada. Ningún agente puede usar este Revit hasta que se vuelva a pulsar el botón."


def test_with_its_own_port_a_press_that_did_not_connect_says_the_local_port_is_open(run):
    runtime, _ = run
    assert said(runtime, "port,Unreachable") == (
        "Puerto local abierto, solo lectura: el servicio RevitMCP de https://servicio no responde (motivo). "
        "Vuelva a pulsar el botón para iniciar sesión o para elegir otro servicio."
    )
    assert said(runtime, "port,SignInNeeded") == (
        "Puerto local abierto, solo lectura: no se ha iniciado sesión. Los agentes de este equipo pueden consultar el modelo, pero no cambiarlo."
    )


def test_without_its_own_port_it_says_this_revit_is_connected_in_neither_way(run):
    runtime, _ = run
    assert said(runtime, "none,Unreachable") == (
        "Este Revit no está conectado, ni con el servicio RevitMCP ni por el puerto local: el servicio RevitMCP de https://servicio no responde (motivo), "
        "y el puerto local no se ha podido abrir, normalmente porque lo tiene otro Revit. Vuelva a pulsar el botón para iniciar sesión o para elegir otro servicio."
    )
    assert said(runtime, "none,SignInNeeded") == (
        "Este Revit no está conectado, ni con el servicio RevitMCP ni por el puerto local: no se ha iniciado sesión, "
        "y el puerto local no se ha podido abrir, normalmente porque lo tiene otro Revit. Vuelva a pulsar el botón para iniciar sesión."
    )
