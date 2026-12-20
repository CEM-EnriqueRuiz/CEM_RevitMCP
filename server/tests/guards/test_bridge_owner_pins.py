"""Revit's bridge is the shared core's, with its listener-owner check (CEMENGAL/CEM_Workspace#21, fix batch 2, SEC-4).

The `cem-revitmcp-local` bridge reaches the RevitMCP service on plain http://localhost, so whatever listens on that port
would receive the add-in's CEM session: the bridge checks the listener's owner before the session leaves. Since
CEMENGAL/CEM_Workspace#68 the bridge and the owner rule are the shared core's, pinned there with their violations
(CEM_PythonExtended/software_mcp/tests/guards/test_core_pins.py: `bridge`, `owner`). What stays here is that Revit's
bridge is that one: its module only binds the core's class to Revit's profile and overrides nothing of the rule.
"""

import re

from .source import RepoSource as S

REVIT_BRIDGE = "server/cem_revit_mcp/hub_bridge.py"
# What the core's pins hold of its bridge: none of it may be Revit's own.
PINNED = ("_forward", "_require_owned_listener", "__init__", "_session_token")


def code(path: str) -> str:
    return S.python_code(S.read(path))


def test_revits_bridge_and_owner_rule_are_the_pinned_ones():
    from cem_mcp_service import hub_bridge as core_bridge, loopback_owner as core_owner
    from cem_revit_mcp import hub_bridge

    assert hub_bridge.HubBridge("https://localhost/revit/mcp").owner is core_owner.LoopbackListenerOwner
    assert issubclass(hub_bridge.HubBridge, core_bridge.HubBridge)
    for name in PINNED:
        assert getattr(hub_bridge.HubBridge, name) is getattr(core_bridge.HubBridge, name), name
    assert not re.search(r"\bdef \w+|\bclass \w+", code(REVIT_BRIDGE))


def test_the_check_catches_a_bridge_with_a_rule_of_its_own():
    from cem_mcp_service import hub_bridge as core_bridge

    class Own(core_bridge.HubBridge):
        def _require_owned_listener(self):
            return None

    assert any(getattr(Own, name) is not getattr(core_bridge.HubBridge, name) for name in PINNED)
    assert re.search(r"\bdef \w+|\bclass \w+", S.python_code("class HubBridge(_HubBridge):\n    def _forward(self):\n        pass\n"))
