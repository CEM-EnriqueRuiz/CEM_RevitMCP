"""The sign-in window's «Servicio» choice, run in the built plugin DLL (CEMENGAL/CEM_Workspace#47).

The CEM_RevitMCP command's sign-in window offers a fixed list of two, whatever the build (the user, 2026-12-09):
«NES (VPN)», the default, the service at https://vpn.cemengal.app with its sign-in at https://cemengal.app; «Este
equipo», the service at http://localhost:7445 with its sign-in at the development CEM_API, https://localhost:443. Each
entry pairs a service with the CEM_API that signs in for it. The choice is remembered per Windows user in
%LOCALAPPDATA%\\Cemengal\\RevitMCP\\service.json, which holds only the entry's key, never a token or an address, and is
written like the secrets beside it (ProtectedTokenFile), and read only through the path that writer accepts (fix batch:
QA-2, SEC-2). A missing, unreadable or unknown file names no entry: the window opens on NES, and a saved session is not
reused, since a session only ever sits beside the entry it was issued for (QA-1, QA-4, SEC-1; the command's rule, pinned
in guards/test_service_link_pins.py, on the primitives tested here). fixtures/service-choice-runtime.ps1 loads the DLL in
Windows PowerShell and writes only into a scratch folder. The DLL is built when it is missing or stale (conftest.py's
built_plugin, QA-7: a skip is only for a live service).
"""

import json
import subprocess

import pytest

from ..paths import FIXTURES

NES = {
    "key": "nes",
    "label": "NES (VPN)",
    "service": "https://vpn.cemengal.app",
    "signIn": "https://cemengal.app",
    "shown": "NES (VPN)",
}
THIS_COMPUTER = {
    "key": "local",
    "label": "Este equipo",
    "service": "http://localhost:7445",
    "signIn": "https://localhost:443",
    "shown": "Este equipo",
}


@pytest.fixture(scope="module")
def run(tmp_path_factory, built_plugin):
    folder = tmp_path_factory.mktemp("cem-revitmcp-choice-") / "RevitMCP"
    folder.mkdir()
    ps = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "service-choice-runtime.ps1"),
            "-Dll", str(built_plugin), "-Folder", str(folder),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    return json.loads(lines[-1])


# The list and its pairs


def test_the_list_is_nes_then_this_computer_each_a_service_with_its_sign_in(run):
    assert run["all"] == [NES, THIS_COMPUTER]


def test_nes_is_the_default(run):
    assert run["default"] == "nes"


def test_the_list_cannot_be_changed_by_its_callers(run):
    assert run["listIsReadOnly"].startswith("System.Collections.ObjectModel.ReadOnlyCollection")


def test_each_service_is_reached_where_its_entry_says_nes_over_tls(run):
    assert run["connect"] == ["wss://vpn.cemengal.app/revit/connect", "ws://localhost:7445/revit/connect"]


def test_every_sign_in_is_https_without_credentials_in_the_address(run):
    assert run["signInIsHttps"] == [True, True]


@pytest.mark.parametrize(
    "case, expected",
    [("nes", "nes"), ("local", "local"), ("upper", "none"), ("spaced", "none"), ("empty", "none"), ("other", "none"),
     ("address", "none"), ("null", "none")],
)
def test_a_key_names_an_entry_exactly_and_anything_else_names_none(run, case, expected):
    assert run["fromKey"][case] == expected


# The memory: only the key, and no entry whenever it cannot be read (the window then opens on NES)


def test_the_file_holds_the_key_and_nothing_else(run):
    assert run["textNes"] == '{"service":"nes"}'
    assert run["textLocal"] == '{"service":"local"}'


@pytest.mark.parametrize(
    "case, expected",
    [
        ("nes", "nes"), ("local", "local"), ("extraKey", "local"),
        ("empty", "none"), ("blank", "none"), ("null", "none"), ("notJson", "none"), ("truncated", "none"),
        ("array", "none"), ("number", "none"), ("nullValue", "none"), ("unknown", "none"), ("upper", "none"),
        ("address", "none"), ("otherKey", "none"), ("nested", "none"),
    ],
)
def test_a_files_text_names_an_entry_or_none(run, case, expected):
    assert run["parse"][case] == expected


def test_the_file_is_service_json_in_the_users_local_revitmcp_folder(run):
    path = run["realFile"].replace("/", "\\").lower()
    assert path.endswith("\\appdata\\local\\cemengal\\revitmcp\\service.json"), run["realFile"]


def test_a_missing_file_names_no_entry(run):
    assert run["missingFolder"] == "none"


def test_a_saved_choice_is_read_back_and_the_next_save_replaces_it(run):
    assert run["savedLocal"] == "local"
    assert run["savedNes"] == "nes"
    assert run["unlocked"] == "local"


def test_the_saved_file_is_the_key_alone_without_a_bom_and_never_a_token(run):
    assert run["savedText"] == '{"service":"local"}'
    assert run["savedBom"] is False


def test_the_file_is_written_like_the_secrets_beside_it_user_and_system_only(run):
    assert run["parentIsTheSecretsWriter"] is True
    assert run["protected"] is True
    assert sorted(run["identities"]) == sorted([run["user"], "S-1-5-18"])


@pytest.mark.parametrize("case", ["locked", "garbage", "unknown", "at1025", "emptyFile", "folderAtFile"])
def test_an_unreadable_or_unknown_file_names_no_entry(run, case):
    assert run[case] == "none"


def test_the_size_bound_is_1024_bytes(run):
    assert (run["at1024"], run["at1025"]) == ("local", "none")


def test_no_choice_is_refused_before_anything_is_written(run):
    assert run["saveNullRefused"] is True


def test_saving_leaves_only_the_file_in_the_folder(run):
    assert run["entries"] == ["service.json"]


# Fix batch (QA-2, SEC-2, I-1): a protected file is read only through the path its writer accepts. A junction at
# Cemengal, at RevitMCP or at service.json makes the read name no entry, as the writer refuses to write there, and the
# junction's target keeps what it held.


def test_the_junction_cases_start_from_a_layout_that_is_read(run):
    assert run["junctionControl"] == "local"


@pytest.mark.parametrize("level", ["cemengal", "revitmcp", "file"])
def test_a_junction_at_any_level_is_refused_by_the_read_as_by_the_write(run, level):
    assert run["junction"][level] == {"read": "none", "write": "refused"}


def test_nothing_is_written_through_a_junction(run):
    assert run["junctionTargets"] == {"cemengal": '{"service":"local"}', "revitmcp": '{"service":"local"}', "file": []}


# Fix batch (QA-1, QA-4, SEC-1, I-2): a session only ever sits beside the entry it was issued for. The command deletes a
# saved session whatever it holds (McpSessionToken.Clear, ProtectedTokenFile.DeleteAny) when service.json names no
# entry, and before saving another entry, and saves nothing while one is left: the delete says so.


def test_a_saved_session_is_deleted_whatever_it_holds(run):
    assert run["clear"]["any"] is True and run["clear"]["anyGone"] is True
    assert run["clear"]["blank"] is True


def test_no_saved_session_is_nothing_left(run):
    assert run["clear"]["none"] is True


def test_a_session_held_without_delete_sharing_is_left_and_said_so(run):
    assert (run["clear"]["held"], run["clear"]["heldKept"]) == (False, True)
    assert run["clear"]["released"] is True


def test_a_junction_at_the_session_is_never_followed_and_said_so(run):
    assert run["clear"]["junction"] is False
    assert run["clear"]["junctionTarget"] == ["kept"]


# QA-8, SEC-3: the delete goes only through the path the writer accepts, so a junction at Cemengal or at RevitMCP is
# refused too (the command then stops, as when a delete fails), and the session-token at its target stays.


def test_the_folder_junction_cases_start_from_a_session_that_is_deleted(run):
    assert (run["clear"]["folderControl"], run["clear"]["folderControlGone"]) == (True, True)


@pytest.mark.parametrize("level", ["cemengal", "revitmcp"])
def test_a_junction_at_either_folder_is_never_deleted_through_and_said_so(run, level):
    assert run["clear"]["folderJunction"][level] == {"answer": False, "kept": True}


# The build chooses neither address: the DLL carries no CEM_API stamp (CemConnection.props is not imported)


def test_the_built_dll_carries_no_cem_api_address_stamp(built_plugin):
    assert b"CemApi.BuiltInUrl" not in built_plugin.read_bytes()
    assert b"CemApi.ProductionUrl" not in built_plugin.read_bytes()
