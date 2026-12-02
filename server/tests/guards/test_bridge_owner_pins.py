"""Pins the bridge's listener-owner check (CEMENGAL/CEM_Workspace#21, fix batch 2, SEC-4) in its Python source.

The `cem-revitmcp-local` bridge reaches the RevitMCP service on plain http://localhost, so whatever listens on that port
would receive the add-in's CEM session. These pins hold the rule, the way test_service_link_pins.py holds the add-in's
own (SEC-3):
1. hub_bridge.py checks the listener before the token is put in a header or a client is opened, on plain http only
   (https needs none), on the URL's port (80 by default), with loopback_owner.py's check by default;
2. loopback_owner.py reads the listeners of both address families from the owning-PID listener table, and refuses no
   listener, an owner it cannot read (or an unknown current user), and any other owner.
Each check is a function over text; the tests at the end prove each one catches a violation on a synthetic snippet.
"""

import re

import pytest

from .source import RepoSource as S

BRIDGE = "server/cem_revit_mcp/hub_bridge.py"
OWNER = "server/cem_revit_mcp/loopback_owner.py"


def code(path: str) -> str:
    return S.python_code(S.read(path))


class Pins:
    @staticmethod
    def bridge(text: str) -> list[str]:
        wrong = []
        forward = S.between(text, "async def _forward(", "def _explain(") if "async def _forward(" in text else ""
        check = forward.find("self._require_owned_listener()")
        header, client = forward.find("Bearer"), forward.find("httpx.AsyncClient(")
        if check < 0:
            wrong.append("_forward does not check the listener's owner")
        elif not (0 <= check < header and check < client):
            wrong.append("_forward puts the token in a header or opens a client before the owner check")
        rule = S.between(text, "def _require_owned_listener(", "async def _forward(") if "def _require_owned_listener(" in text else ""
        if not re.search(r'if parts\.scheme != "http":\s*return\b', rule):
            wrong.append("the owner check is skipped for something other than https")
        if "self.owner.require_current_user(parts.port or 80)" not in rule:
            wrong.append("the owner check is not on the URL's port")
        if not re.search(r"def __init__\([^)]*owner\s*=\s*LoopbackListenerOwner\b", text):
            wrong.append("the bridge does not check with LoopbackListenerOwner by default")
        if not re.search(r"self\.owner\s*=\s*owner\b", text):
            wrong.append("the bridge does not keep its owner check")
        return wrong

    @staticmethod
    def owner(text: str) -> list[str]:
        wrong = []
        if not re.search(r"^\s*TCP_TABLE_OWNER_PID_LISTENER\s*=\s*3\s*$", text, re.M):
            wrong.append("the listeners are not read from the owning-PID listener table")
        if not re.search(r"^\s*AF_INET\s*=\s*2\s*$", text, re.M) or not re.search(r"^\s*AF_INET6\s*=\s*23\s*$", text, re.M):
            wrong.append("the address families are wrong")
        listeners = S.between(text, "def listener_processes(", "def process_user(") if "def listener_processes(" in text else ""
        for family in ("AF_INET,", "AF_INET6,"):
            if f"_rows(cls.{family}" not in listeners:
                wrong.append(f"listener_processes skips {family.rstrip(',')}")
        rule = S.between(text, "def check(", "def listener_processes(") if "def check(" in text else ""
        if not re.search(r"if not pids:\s*raise ListenerNotOwned\(", rule):
            wrong.append("no listener is not refused")
        if not re.search(r"if owner is None or me is None:\s*raise ListenerNotOwned\(", rule):
            wrong.append("an owner that cannot be read is not refused")
        if not re.search(r"if owner != me:\s*raise ListenerNotOwned\(", rule):
            wrong.append("another user's listener is not refused")
        return wrong


def test_the_bridge_checks_the_listener_before_the_session_leaves_on_plain_http():
    assert Pins.bridge(code(BRIDGE)) == []


def test_the_owner_rule_refuses_anything_but_this_users_listeners():
    assert Pins.owner(code(OWNER)) == []


@pytest.mark.parametrize(
    "old, new",
    [
        ("        self._require_owned_listener()\n", ""),
        ('if parts.scheme != "http":', 'if parts.scheme != "https":'),
        ('if parts.scheme != "http":', 'if parts.hostname:'),
        ("self.owner.require_current_user(parts.port or 80)", "self.owner.require_current_user(7445)"),
        ("owner=LoopbackListenerOwner", "owner=None"),
    ],
)
def test_the_bridge_pin_catches_a_session_sent_unchecked(old, new):
    text = code(BRIDGE)
    assert old in text
    assert Pins.bridge(text.replace(old, new)) != []


def test_the_bridge_pin_catches_the_check_after_the_header():
    text = code(BRIDGE)
    check = "        self._require_owned_listener()\n"
    moved = text.replace(check, "").replace("        try:\n            async with httpx", check + "        try:\n            async with httpx", 1)
    assert moved != text
    assert Pins.bridge(moved) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ("TCP_TABLE_OWNER_PID_LISTENER = 3", "TCP_TABLE_OWNER_PID_LISTENER = 5"),
        ("_rows(cls.AF_INET6,", "_rows(cls.AF_INET,"),
        ("if not pids:", "if pids is None:"),
        ("if owner is None or me is None:", "if owner is None:"),
        ("if owner != me:", "if owner == OTHER:"),
    ],
)
def test_the_owner_pin_catches_a_loosened_rule(old, new):
    text = code(OWNER)
    assert old in text
    assert Pins.owner(text.replace(old, new)) != []
