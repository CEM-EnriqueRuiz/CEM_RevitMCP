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
from .tools.base import Connection, RevitTool


class RevitMcpServer(FastMCP):
    NAME = "cem-revitmcp"

    def __init__(self, tools: list[RevitTool] | None = None, connection: Connection | None = None, **settings: Any):
        super().__init__(name=self.NAME, **settings)
        self._mcp_server.version = __version__
        self.revit_tools = {tool.name: tool for tool in (tools if tools is not None else ALL_TOOLS)}
        # One connection, and so one lock: never two Revit calls at once.
        self.connection = connection or RevitConnection()

    async def list_tools(self) -> list[types.Tool]:
        return [self.revit_tools[name].definition() for name in sorted(self.revit_tools)]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Sequence[types.ContentBlock]:
        tool = self.revit_tools.get(name)
        if tool is None:
            raise ToolError(f"Tool {name} not found")
        try:
            return await tool.run(self.connection, arguments)
        except ValueError as error:  # input the schema refuses: an error result, nothing sent to Revit
            raise ToolError(str(error)) from None
