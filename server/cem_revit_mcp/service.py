"""The Revit MCP service on NES (CEMENGAL/CEM_Workspace#21): one MCP endpoint for everyone, each call to its own Revit.

cem_mcp_service's McpService with Revit's profile and the 125 Revit tools (CEMENGAL/CEM_Workspace#68). Everything the
service does is the core's (cem_mcp_service/service.py says how): plain HTTP on 127.0.0.1:7445 only, reached through
the VPN only (`https://vpn.cemengal.app`, #41; a request through Cloudflare is refused with 403 `revitmcp_vpn_only`),
`/revit/mcp` with the caller's CEM session as a bearer, tools by role, a call only to a Revit of the same CEM_API user
id, and WebSocket `/revit/connect` for the add-in, one session per Revit process, at most 8 per user (#59).
"""

from cem_mcp_service.listener import LoopbackListener
from cem_mcp_service.log import EscapedFormatter, ServiceLog
from cem_mcp_service.log import CallLog as _CallLog
from cem_mcp_service.service import McpService, ServiceGuard, ServiceMcpServer

from . import __version__
from .profile import REVIT
from .relay_connection import RelayConnection
from .tools import ALL_TOOLS

CallLog = _CallLog.named(REVIT.service_logger)


class RevitMcpService(McpService):
    PROFILE = REVIT
    DEFAULT_PORT = REVIT.default_port  # beside CEM_API's 7443 on NES
    MCP_PATH = REVIT.mcp_path
    CONNECT_PATH = REVIT.connect_path
    MAX_SESSIONS = REVIT.max_sessions  # Revits per user (#59, CWE-770): the profile's number, the registry's cap
    SESSION_HEADER = REVIT.session_header.lower()  # the bridge's binding (#59)

    def __init__(self, identity, host: str = LoopbackListener.HOST, port: int = DEFAULT_PORT):
        super().__init__(REVIT, identity, ALL_TOOLS, __version__, host=host, port=port, relay=RelayConnection)


__all__ = ["CallLog", "EscapedFormatter", "RevitMcpService", "ServiceGuard", "ServiceLog", "ServiceMcpServer"]
