"""The MCP server: the official SDK's FastMCP, publishing the Revit tools with their own JSON Schemas.

FastMCP builds a tool's schema from a Python signature; these tools keep the draft-07 schemas the TS server published
(exact parity, tests/test_tools_list_parity.py), so the server lists and calls them itself. Everything else (the
protocol, stdio, Streamable HTTP and its DNS-rebinding protection) is the SDK's. The transport is chosen by the caller
(cli.py); a later step can add one without touching a tool.
"""

from collections.abc import Sequence
from typing import Any

from mcp import types
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from . import __version__
from .connection import RevitConnection
from .tools import ALL_TOOLS
from .tools.base import Connection, RevitTool, Role


class RevitMcpServer(FastMCP):
    NAME = "cem-revitmcp"

    def __init__(self, tools: list[RevitTool] | None = None, connection: Connection | None = None, **settings: Any):
        super().__init__(name=self.NAME, **settings)
        self._mcp_server.version = __version__
        self.revit_tools = {tool.name: tool for tool in (tools if tools is not None else ALL_TOOLS)}
        # One connection, and so one lock: never two Revit calls at once.
        self.connection = connection or RevitConnection()

    async def list_tools(self) -> list[types.Tool]:
        return [self.revit_tools[name].definition() for name in sorted(self.revit_tools) if self.shows(self.revit_tools[name])]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Sequence[types.ContentBlock]:
        tool = self.revit_tools.get(name)
        if tool is None:
            raise ToolError(f"Tool {name} not found")
        refused = self.refusal(tool)
        if refused:
            raise ToolError(refused)
        connection = await self.connection_for_call(tool)
        try:
            return await tool.run(connection, arguments)
        except ValueError as error:  # input the schema refuses: an error result, nothing sent to Revit
            raise ToolError(str(error)) from None

    # The caller's view: every tool here; a lector's in the default mode (ReadOnlyMcpServer, below); the signed-in
    # person's role on the RevitMCP service (service.py).

    def shows(self, tool: RevitTool) -> bool:
        """Whether the caller sees this tool in tools/list."""
        return True

    def refusal(self, tool: RevitTool) -> str | None:
        """Why the caller may not call this tool, or None: checked before anything reaches Revit."""
        return None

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
        "(Cemengal tab) and sign in with your CEM account, then use cem-revitmcp: your role's tools are there."
    )

    def shows(self, tool: RevitTool) -> bool:
        return Role.reaches(self.ROLE, tool.role)

    def refusal(self, tool: RevitTool) -> str | None:
        return None if self.shows(tool) else self.REFUSAL.format(name=tool.name)
