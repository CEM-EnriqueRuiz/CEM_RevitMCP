"""This Revit's session on the RevitMCP service (CEMENGAL/CEM_Workspace#59), run in the built plugin DLL.

One person may attach several Revits to the service, one per session: plugin/Core/ServiceSession.cs makes one id per
Revit process (32 lowercase hex), the add-in names it on /revit/connect (?session=<id>, plugin/Configuration/
ServiceAddress.cs) and tells the service its label (machine, process id, active document) in a session/label JSON-RPC
notification with no id. The connected dialog names this Revit (plugin/UI/ConnectedAccount.cs).
fixtures/service-session-runtime.ps1 loads the DLL in Windows PowerShell. A missing DLL skips; a stale one fails
(test_runtime.py's check).
"""

import json
import subprocess
import sys

import pytest

from ..paths import FIXTURES
from .test_runtime import DLL

pytestmark = pytest.mark.skipif(not (sys.platform == "win32" and DLL.exists()), reason="the plugin DLL is not built")


@pytest.fixture(scope="module")
def run():
    ps = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "service-session-runtime.ps1"), "-Dll", str(DLL)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    return json.loads(lines[-1])


def test_the_session_id_is_32_lowercase_hex_and_stays_the_same_in_the_process(run):
    assert len(run["id"]) == 32 and all(c in "0123456789abcdef" for c in run["id"])
    assert run["idStable"] is True and run["idValid"] is True


def test_anything_else_is_not_a_session_id(run):
    # The last one is 32 hex and a trailing newline, which .NET's ^...$ accepted (#59 fix batch).
    assert run["badIds"] == [False] * 7


def test_the_pid_is_this_processes(run):
    assert run["pidIsThisProcess"] is True


def test_the_label_is_a_session_label_notification_with_no_id(run):
    label = json.loads(run["label"])
    assert label == {"jsonrpc": "2.0", "method": "session/label", "params": {"machine": "PC-A", "pid": 1234, "document": "Torre ñ.rvt"}}
    assert json.loads(run["labelNoDocument"])["params"]["document"] is None


def test_the_dialog_names_this_revit(run):
    assert run["describe"] == "PC-A · pid 1234 · Torre.rvt (session 0123abcd)"
    assert run["describeNoDocument"] == "PC-A · pid 1234 · no document (session 0123abcd)"
    assert run["dialog"].endswith(" This Revit: PC-A · pid 1234 · Torre.rvt (session 0123abcd).")
    assert "as a@example.com (role admin)" in run["dialog"]
    assert run["dialogNoRevit"] is True


def test_the_connect_address_names_the_session(run):
    assert run["connectNes"] == f"wss://vpn.cemengal.app/revit/connect?session={'a' * 32}"
    assert run["connectHere"] == f"ws://localhost:7445/revit/connect?session={'b' * 32}"
    assert run["connectBadRefused"] is True
