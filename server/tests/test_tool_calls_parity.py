"""Proof of parity: each tool's call against the TypeScript handler it replaces.

fixtures/ts-tool-calls.json holds, for every tool, a minimal input (required fields only), a full one (every field,
plus an unknown key that zod strips) and a call Revit refuses, plus hand-written cases for the paths no generated
input reaches. Each was run through the TS server's own handler before it was deleted: the input parsed by the tool's
zod shape (defaults filled, unknown keys stripped, bad input refused), the params the handler sent to a fake plugin,
and the content it returned for the fake's answer. Here the same inputs go through the Python tools against a fake
connection, and must send the same params, in the same key order, and return the same content.
"""

import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from cem_revit_mcp.server import RevitMcpServer
from cem_revit_mcp.tools import ALL_TOOLS

from .paths import FIXTURES

FIXTURE = json.loads((FIXTURES / "ts-tool-calls.json").read_text(encoding="utf-8"))
TOOLS = {tool.name: tool for tool in ALL_TOOLS}

pytestmark = pytest.mark.anyio


class RecordingConnection:
    """Stands in for RevitConnection: records each call and answers like the TS capture's fake plugin."""

    def __init__(self, case: dict):
        self.case = case
        self.sent = []

    async def call(self, command: str, params: dict | None = None):
        self.sent.append({"method": command, "params": params})
        if "revitError" in self.case:
            raise RuntimeError(self.case["revitError"])
        if "revitResult" in self.case:
            return self.case["revitResult"]
        return json.loads(FIXTURE["revitResultJson"])


def case_id(case: dict) -> str:
    return f"{case['tool']}:{case['case']}"


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=case_id)
async def test_the_call_matches_the_ts_handler(case):
    tool = TOOLS[case["tool"]]
    connection = RecordingConnection(case)
    if not case["valid"]:
        with pytest.raises(ValueError):
            await tool.run(connection, case["input"])
        assert connection.sent == []
        return
    content = await tool.run(connection, case["input"])
    assert connection.sent == case["sent"]
    # Key order too: the TS handler's object literal order, or the zod shape's for passed-through arguments.
    assert [json.dumps(s["params"]) for s in connection.sent] == [json.dumps(s["params"]) for s in case["sent"]]
    assert [block.model_dump(mode="json", exclude_none=True) for block in content] == case["content"]


def test_every_tool_is_covered_by_the_fixture():
    assert {case["tool"] for case in FIXTURE["cases"]} == set(TOOLS)


async def test_bad_input_is_an_error_result_through_the_server_and_nothing_reaches_revit():
    connection = RecordingConnection({"tool": "create_level"})
    server = RevitMcpServer(connection=connection)
    async with create_connected_server_and_client_session(server._mcp_server) as client:
        result = await client.call_tool("create_level", {"data": [{"name": "L", "elevation": "3000"}]})
    assert result.isError is True
    assert "create_level" in result.content[0].text
    assert connection.sent == []


async def test_a_call_through_the_server_returns_the_tools_content():
    connection = RecordingConnection({"tool": "say_hello"})
    server = RevitMcpServer(connection=connection)
    async with create_connected_server_and_client_session(server._mcp_server) as client:
        result = await client.call_tool("say_hello", {})
    assert result.isError is False
    assert json.loads(result.content[0].text)["elevation"] == 3000
    assert connection.sent == [{"method": "say_hello", "params": {}}]


async def test_an_unknown_tool_is_an_error_result():
    server = RevitMcpServer(connection=RecordingConnection({"tool": "x"}))
    async with create_connected_server_and_client_session(server._mcp_server) as client:
        result = await client.call_tool("no_such_tool", {})
    assert result.isError is True
