"""The default mode (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30): this PC's Revit without a CEM sign-in.

The local transports (stdio, the `cem-revitmcp-default` entry, and loopback HTTP) reach the add-in's local socket, which
the RevitAuth licence opens. Without a CEM account behind them they are read-only: they show and run a lector's tools
only, and refuse the rest before anything reaches Revit. The add-in refuses the rest too (guards/test_read_only_pins.py).
Editing, and send_code_to_revit, need the RevitMCP service and a CEM sign-in with that role.
"""

from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from cem_revit_mcp import cli
from cem_revit_mcp.server import ReadOnlyMcpServer, RevitMcpServer
from cem_revit_mcp.tools import ALL_TOOLS

LECTOR = sorted(tool.name for tool in ALL_TOOLS if tool.role == "lector")
NOT_LECTOR = sorted(tool.name for tool in ALL_TOOLS if tool.role != "lector")


class Recorder:
    """A Revit that records what reaches it."""

    def __init__(self):
        self.calls = []

    async def call(self, command, params=None):
        self.calls.append(command)
        return {"ok": True}


def test_there_are_26_read_only_tools_and_the_rest_are_not():
    assert len(LECTOR) == 26
    assert "send_code_to_revit" in NOT_LECTOR and "set_element_parameters" in NOT_LECTOR


@pytest.mark.anyio
async def test_the_default_mode_lists_only_the_read_only_tools():
    async with create_connected_server_and_client_session(ReadOnlyMcpServer(connection=Recorder())._mcp_server) as client:
        await client.initialize()
        listed = await client.list_tools()
    assert sorted(tool.name for tool in listed.tools) == LECTOR


@pytest.mark.anyio
@pytest.mark.parametrize("name", ["set_element_parameters", "send_code_to_revit", "delete_element"])
async def test_the_default_mode_refuses_any_other_tool_before_revit(name):
    revit = Recorder()
    async with create_connected_server_and_client_session(ReadOnlyMcpServer(connection=revit)._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(name, {})
    assert result.isError
    assert "read-only" in result.content[0].text and "sign in" in result.content[0].text
    assert revit.calls == []


@pytest.mark.anyio
async def test_the_default_mode_runs_a_read_only_tool():
    revit = Recorder()
    async with create_connected_server_and_client_session(ReadOnlyMcpServer(connection=revit)._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("get_current_view_info", {})
    assert not result.isError
    assert revit.calls == ["get_current_view_info"]


def test_stdio_serves_the_default_mode(monkeypatch):
    served = []
    monkeypatch.setattr(RevitMcpServer, "run", lambda self, transport: served.append((type(self), transport)))
    cli.main(["--transport", "stdio"])
    assert served == [(ReadOnlyMcpServer, "stdio")]


def test_the_cli_builds_only_the_read_only_server_for_its_local_transports():
    # stdio and loopback HTTP share the one server main() builds; the service builds its own (service.py).
    source = Path(cli.__file__).read_text(encoding="utf-8")
    assert "server = ReadOnlyMcpServer(" in source
    assert "RevitMcpServer(" not in source
