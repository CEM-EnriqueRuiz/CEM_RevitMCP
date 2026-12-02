"""The CEM_RevitMCP command's "connected" dialog, run in the built plugin DLL (CEMENGAL/CEM_Workspace#21).

Found live (2026-12-01): an admin signed in from Revit read "with your CEM role's tools; read-only on this PC too" as
read-only. The dialog now names the account and its role, from CEM_API's /auth/me after the login
(plugin/UI/ConnectedAccount.cs): "Connected to the RevitMCP service at <url> as <email> (role <role>). Without signing
in, this PC's direct mode is read-only." A reconnect with the saved session has no login to ask, so it says it uses the
last sign-in's account. fixtures/connected-account-runtime.ps1 loads the DLL in Windows PowerShell. A missing DLL skips; a
stale one fails (test_runtime.py's check).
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
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "connected-account-runtime.ps1"), "-Dll", str(DLL)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    return json.loads(lines[-1])


def test_the_account_and_role_come_from_auth_me(run):
    assert (run["email"], run["role"]) == ("enruilo1@example.com", "admin")


def test_the_connected_dialog_names_the_account_and_role(run):
    assert run["connected"] == (
        "Connected to the RevitMCP service at http://localhost:7445 as enruilo1@example.com (role admin). "
        "Without signing in, this PC's direct mode is read-only."
    )


def test_a_reconnect_with_the_saved_session_says_whose_it_is_without_guessing_a_role(run):
    assert run["saved"] == (
        "Connected to the RevitMCP service at http://localhost:7445 with the session of your last sign-in, with that "
        "account's role. Without signing in, this PC's direct mode is read-only."
    )


@pytest.mark.parametrize("case", ["noRole", "noEmail", "notObject", "notJson", "empty", "nullBody"])
def test_an_answer_that_is_not_a_user_gives_no_account(run, case):
    assert run[case] is True
