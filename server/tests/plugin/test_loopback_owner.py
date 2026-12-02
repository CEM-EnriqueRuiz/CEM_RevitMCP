"""SEC-3, run in the built plugin DLL (CEMENGAL/CEM_Workspace#21, fix batch 1).

A Debug add-in attaches to the service on http://localhost:7445 in the clear, so before its CEM session goes, every
listener a loopback connection to that port could reach (127.x, ::1, any address) must belong to the Windows user running
Revit (plugin/Security/LoopbackListenerOwner.cs). This test listens on its own ports, so the owner is this user, and
fixtures/loopback-owner-runtime.ps1 asks the DLL who they are; another user's listener, one whose owner cannot be read,
and no listener at all are refused, with a reason. A missing DLL skips; a stale one fails (test_runtime.py's check).
"""

import json
import os
import socket
import subprocess
import sys

import pytest

from ..paths import FIXTURES
from .test_runtime import DLL

pytestmark = pytest.mark.skipif(not (sys.platform == "win32" and DLL.exists()), reason="the plugin DLL is not built")


def _listen(family: int, address: str) -> socket.socket:
    listener = socket.socket(family, socket.SOCK_STREAM)
    listener.bind((address, 0))
    listener.listen()
    return listener


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="module")
def run():
    v4, v6, anywhere = _listen(socket.AF_INET, "127.0.0.1"), _listen(socket.AF_INET6, "::1"), _listen(socket.AF_INET, "0.0.0.0")
    try:
        ps = subprocess.run(
            [
                "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(FIXTURES / "loopback-owner-runtime.ps1"),
                "-Dll", str(DLL), "-Pid4", str(os.getpid()), "-PortV4", str(v4.getsockname()[1]),
                "-PortV6", str(v6.getsockname()[1]), "-PortAny", str(anywhere.getsockname()[1]), "-PortFree", str(_free_port()),
            ],
            capture_output=True, text=True, timeout=120,
        )
    finally:
        for listener in (v4, v6, anywhere):
            listener.close()
    lines = ps.stdout.strip().splitlines()
    assert lines and lines[-1].startswith("{"), ps.stderr
    return json.loads(lines[-1])


def test_it_finds_this_processs_listeners_on_ipv4_ipv6_and_any_address(run):
    assert (run["v4"], run["v6"], run["any"]) == (True, True, True)
    assert run["userIsMe"] is True


def test_this_users_own_listener_is_accepted(run):
    assert run["ownV4"] is None and run["ownV6"] is None
    assert run["mine"] is None


def test_no_listener_is_refused(run):
    assert run["free"] == 0
    assert "nothing listens" in run["none"]


def test_another_users_listener_is_refused_with_why(run):
    assert "another Windows user" in run["other"] and "S-1-5-18" in run["other"]
    assert "another Windows user" in run["mixed"]  # one foreign listener among this user's is enough


def test_a_listener_whose_owner_cannot_be_read_is_refused(run):
    assert "cannot be checked" in run["unreadable"]
