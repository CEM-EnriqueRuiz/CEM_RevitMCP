"""`python -m cem_revit_mcp --transport bridge`: the local stdio server every MCP client runs for the RevitMCP service.

cem_mcp_service's HubBridge with Revit's profile (CEMENGAL/CEM_Workspace#21, QA-1; #59): the session the Revit add-in
wrote (%LOCALAPPDATA%\\Cemengal\\RevitMCP\\session-token, or a Revit's own session-token.<session id>), sent to
https://vpn.cemengal.app/revit/mcp (NES through the VPN only, #41) or to CEM_REVITMCP_HUB_URL (https:// anywhere; plain
http:// only on this machine, the `cem-revitmcp-local` entry, and then only after the listener's owner check, SEC-4).
`revit_use_session` and CEM_REVITMCP_SESSION bind the connection to one of the person's Revits.
"""

from cem_mcp_service.hub_bridge import BridgeError
from cem_mcp_service.hub_bridge import HubBridge as _HubBridge

from .profile import REVIT

HubBridge = _HubBridge.of(REVIT)

__all__ = ["BridgeError", "HubBridge"]
