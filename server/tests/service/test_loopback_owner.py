"""loopback_owner.py: who listens on a port of this machine (CEMENGAL/CEM_Workspace#21, fix batch 2, SEC-4).

The `cem-revitmcp-local` bridge sends the add-in's CEM session to the service on plain http://localhost:7445. Whatever
listens there receives it, so before it goes every listener a loopback connection to that port could reach (127.x, ::1,
any address) must belong to the Windows user running the bridge, as the add-in's LoopbackListenerOwner.cs does for its
own link (SEC-3). Run here on this test's own listeners (so this user's) and on fake owners for the refusals.
"""

import os
import socket

import pytest

from cem_revit_mcp.loopback_owner import ListenerNotOwned, LoopbackListenerOwner as Owner

ME = "S-1-5-21-1-2-3-1001"
OTHER = "S-1-5-21-1-2-3-1002"


def _listen(family: int, address: str) -> socket.socket:
    listener = socket.socket(family, socket.SOCK_STREAM)
    listener.bind((address, 0))
    listener.listen()
    return listener


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# The rule


def test_every_listener_of_this_user_passes():
    Owner.check(7445, [10, 11], {10: ME, 11: ME}.get, ME)


def test_no_listener_is_refused():
    with pytest.raises(ListenerNotOwned, match="nothing listens on this machine's port 7445"):
        Owner.check(7445, [], {}.get, ME)


def test_another_users_listener_is_refused_even_beside_ours():
    with pytest.raises(ListenerNotOwned, match=r"process 11\) belongs to another Windows user \(S-1-5-21-1-2-3-1002\)"):
        Owner.check(7445, [10, 11], {10: ME, 11: OTHER}.get, ME)


def test_a_listener_whose_owner_cannot_be_read_is_refused():
    with pytest.raises(ListenerNotOwned, match=r"owner of the listener on port 7445 \(process 12\) cannot be checked"):
        Owner.check(7445, [12], {}.get, ME)


def test_an_unknown_current_user_is_refused():
    with pytest.raises(ListenerNotOwned, match="cannot be checked"):
        Owner.check(7445, [10], {10: ME}.get, None)


# On this machine


@pytest.mark.parametrize(
    "family, address",
    [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"), (socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")],
    ids=["127.0.0.1", "::1", "any-v4", "any-v6"],
)
def test_this_processs_listener_is_found_on_loopback_or_any_address(family, address):
    with _listen(family, address) as listener:
        port = listener.getsockname()[1]
        assert os.getpid() in Owner.listener_processes(port)
        Owner.require_current_user(port)


def test_a_connected_socket_is_not_a_listener():
    with _listen(socket.AF_INET, "127.0.0.1") as listener:
        port = listener.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port)) as client, listener.accept()[0]:
            assert Owner.listener_processes(client.getsockname()[1]) == set()


def test_a_port_nobody_listens_on_is_refused():
    port = _free_port()
    with pytest.raises(ListenerNotOwned, match=f"nothing listens on this machine's port {port}"):
        Owner.require_current_user(port)


def test_this_process_runs_as_the_current_user():
    me = Owner.current_user()
    assert me and me.startswith("S-1-5-") and Owner.process_user(os.getpid()) == me


def test_a_process_that_cannot_be_opened_has_no_user():
    assert Owner.process_user(0) is None  # the System Idle Process: no token to read
