"""The MCP server: the official SDK's FastMCP, publishing the Revit tools with their own JSON Schemas.

FastMCP builds a tool's schema from a Python signature; these tools keep the draft-07 schemas the TS server published
(exact parity, tests/test_tools_list_parity.py), so the server lists and calls them itself. Everything else (the
protocol, stdio, Streamable HTTP and its DNS-rebinding protection) is the SDK's. The transport is chosen by the caller
(cli.py); a later step can add one without touching a tool.
"""

from typing import Any

from cem_mcp_service.roles import Connection, Role
from cem_mcp_service.tool_server import ToolServer

from . import __version__
from .connection import RevitConnection
from .profile import REVIT
from .tools import ALL_TOOLS
from .tools.base import RevitTool


class RevitMcpServer(ToolServer):
    """Listing and calling the tools, and the three hooks of the caller's view (shows, refusal, connection_for_call),
    are the shared core's ToolServer: every tool here; a lector's in the default mode (ReadOnlyMcpServer, below); the
    signed-in person's role on the RevitMCP service (service.py, the core's ServiceMcpServer)."""

    NAME = REVIT.server_name

    def __init__(self, tools: list[RevitTool] | None = None, connection: Connection | None = None, **settings: Any):
        super().__init__(self.NAME, __version__, tools if tools is not None else ALL_TOOLS, **settings)
        # One connection, and so one lock: never two Revit calls at once.
        self.connection = connection or RevitConnection()

    async def connection_for_call(self, tool: RevitTool) -> Connection:
        """The Revit this call goes to."""
        return self.connection


class ReadOnlyMcpServer(RevitMcpServer):
    """The default mode (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30): this PC's Revit without a CEM sign-in, through
    the add-in's local socket (stdio, the cem-revitmcp-default entry, and loopback HTTP). A lector's tools only; the
    socket refuses the rest too (plugin/Security/ReadOnlyCommands.cs)."""

    ROLE = "lector"
    REFUSAL = (
        "{name} is not read-only, and this PC's Revit MCP is read-only (the default mode). In Revit, press CEM_RevitMCP "
        "(Cemengal tab, panel CEM_AI) and sign in with your CEM account, then use cem-revitmcp: your role's tools are there."
    )

    def shows(self, tool: RevitTool) -> bool:
        return Role.reaches(self.ROLE, tool.role)

    def refusal(self, tool: RevitTool) -> str | None:
        return None if self.shows(tool) else self.REFUSAL.format(name=tool.name)

    def refusal_for(self, tool: RevitTool, arguments: dict[str, Any]) -> str | None:
        """A tool whose arguments ask for more than a lector's role (its `role_for`, the core's roles.py) is refused as
        one that is not read-only. No Revit tool has that hook today."""
        return None if Role.reaches(self.ROLE, Role.for_call(tool, arguments).role) else self.REFUSAL.format(name=tool.name)
