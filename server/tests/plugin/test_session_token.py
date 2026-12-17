"""The service session file, run in the built plugin DLL (CEMENGAL/CEM_Workspace#21).

The CEM_RevitMCP command saves the CEM session the login dialog returned in
%LOCALAPPDATA%\\Cemengal\\RevitMCP\\session-token, which the add-in attaches to the service with and Claude Code's
`cem-revitmcp` entry reads as its bearer. It is a secret like decision 0022's token, so it is written by the same
parent class (ProtectedTokenFile): user and SYSTEM only, inheritance off, atomically, and deleted only while it still
holds the session it was given. fixtures/session-token-runtime.ps1 loads the DLL in Windows PowerShell and writes into a
scratch folder, never the real one. A missing DLL skips; a stale one fails (test_runtime.py's freshness check).
"""

import json
import subprocess
import sys

import pytest

from ..paths import FIXTURES
from .test_runtime import DLL

pytestmark = pytest.mark.skipif(not (sys.platform == "win32" and DLL.exists()), reason="the plugin DLL is not built")


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    folder = tmp_path_factory.mktemp("cem-revitmcp-session-") / "RevitMCP"
    ps = subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "session-token-runtime.ps1"),
            "-Dll", str(DLL), "-Folder", str(folder),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    return json.loads(lines[-1])


def test_both_secrets_share_one_parent_class(run):
    assert (run["parentIsAbstract"], run["sessionIsChild"], run["authIsChild"]) == (True, True, True)
    assert run["fileName"] == "session-token"


def test_the_session_is_written_whole_and_readable_by_the_user_and_system_only(run):
    assert run["firstWritten"] is True
    assert run["protected"] is True and run["folderProtected"] is True
    assert sorted(run["identities"]) == sorted([run["user"], "S-1-5-18"])
    assert sorted(run["folderIdentities"]) == sorted([run["user"], "S-1-5-18"])


def test_ending_an_older_session_leaves_a_newer_sign_in_alone_and_ending_the_current_one_deletes_it(run):
    assert run["newerKept"] is True
    assert run["deletedWhenHeld"] is True
    assert run["entries"] == []


def test_an_empty_session_is_refused(run):
    assert run["emptyRefused"] is True


# CEMENGAL/CEM_Workspace#59: several Revits per person, each with its own copy of its session


def test_a_revits_own_copy_is_named_by_its_session_id_and_a_bad_id_is_refused(run):
    assert run["ownName"] is True and run["ownBadRefused"] is True


def test_clear_removes_the_shared_file_and_every_revits_copy_and_nothing_else(run):
    assert run["clearedAll"] is True
    assert sorted(run["clearLeft"]) == sorted([n for n in run["clearLeft"] if n.endswith(".tmp") or n == "session-token.notanid"])
    assert len(run["clearLeft"]) == 2
