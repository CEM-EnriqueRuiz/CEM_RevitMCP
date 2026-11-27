"""Proof of parity: the Python server's tools/list against the TypeScript server's.

fixtures/ts-tools-list.json is the TS server's own tools/list (server/build/index.js), captured with the MCP Python
SDK's client before the TS server was deleted (CEMENGAL/CEM_Workspace#10). Every tool keeps its name, description and
input schema: field names, types, required flags, enums, defaults, bounds and every field description.

Normalisations: none. The Python server publishes the schemas as JSON Schema, in the same draft-07 form the TS server's
zod-to-json-schema produced ($schema, additionalProperties, $ref to a reused shape), and the same `execution` block, so
the comparison is exact. If a future SDK adds a field to tools/list, list it in NORMALISED_TOOL_KEYS with its reason.
"""

import json

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from cem_revit_mcp.server import RevitMcpServer

from .paths import FIXTURES

# Keys of a tools/list entry ignored by the comparison, each with why. Empty: nothing differs.
NORMALISED_TOOL_KEYS: dict[str, str] = {}

pytestmark = pytest.mark.anyio


def ts_tools() -> dict:
    return {t["name"]: t for t in json.loads((FIXTURES / "ts-tools-list.json").read_text(encoding="utf-8"))["tools"]}


async def python_tools() -> dict:
    async with create_connected_server_and_client_session(RevitMcpServer()._mcp_server) as client:
        listed = await client.list_tools()
    return {t.name: t.model_dump(mode="json", exclude_none=True, by_alias=True) for t in listed.tools}


def normalise(tool: dict) -> dict:
    return {k: v for k, v in tool.items() if k not in NORMALISED_TOOL_KEYS}


async def test_the_same_tool_names():
    assert sorted(await python_tools()) == sorted(ts_tools())


async def test_every_tool_has_the_same_description_and_input_schema():
    expected = ts_tools()
    actual = await python_tools()
    different = [name for name in expected if normalise(actual.get(name, {})) != normalise(expected[name])]
    assert different == []
    assert len(expected) == 125


async def test_tools_list_comes_in_name_order_as_the_ts_directory_scan_gave_it():
    async with create_connected_server_and_client_session(RevitMcpServer()._mcp_server) as client:
        names = [t.name for t in (await client.list_tools()).tools]
    assert names == sorted(names)
