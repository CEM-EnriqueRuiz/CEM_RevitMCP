"""Every MCP tool maps to a command.json entry and the reverse (decision 0001: tool name == commandName, byte for byte).

A mismatch fails silently: the plugin answers "method not found" for a tool whose name it does not register, and a
command with no tool is unreachable. command.json stays the source of truth.
"""

import json

from cem_revit_mcp.tools import ALL_TOOLS

from .paths import REPO

# Commands registered in command.json with no MCP tool, and why (CEM_RevitMCP box: modules/toolset.md). Deliberate:
# tag_walls and tag_rooms were consolidated into the single tag_elements tool, and the C# side still serves both names. The TS server
# had no tool for them either.
COMMANDS_WITHOUT_A_TOOL = {
    "tag_walls": "consolidated into tag_elements",
    "tag_rooms": "consolidated into tag_elements",
}


def command_names() -> list[str]:
    return [c["commandName"] for c in json.loads((REPO / "command.json").read_text(encoding="utf-8-sig"))["commands"]]


def test_every_tool_is_a_command_json_entry_byte_for_byte():
    commands = set(command_names())
    assert [t.name for t in ALL_TOOLS if t.name not in commands] == []


def test_every_command_json_entry_is_a_tool_except_the_listed_ones():
    tools = {t.name for t in ALL_TOOLS}
    assert {c for c in command_names() if c not in tools} == set(COMMANDS_WITHOUT_A_TOOL)


def test_tool_names_are_unique():
    names = [t.name for t in ALL_TOOLS]
    assert len(names) == len(set(names))


# The counts the box's skills state (cem-revitmcp and cem-revitmcp-dev, in the CEM_RevitMCP box since
# CEMENGAL/CEM_Workspace#19, so no test reads them). A tool or command added or removed fails here: update both skills
# in the box first, then these pins.
SKILL_TOOL_COUNT = 125
SKILL_COMMAND_COUNT = 127


def test_the_tool_and_command_counts_are_the_ones_the_box_skills_state():
    # Moved from the TS guards/modeller-pins.test.ts (the review fix batch, 2026-11-01), then off the skill files.
    update = "update the counts in the box's cem-revitmcp and cem-revitmcp-dev skills, then this pin"
    assert len(ALL_TOOLS) == SKILL_TOOL_COUNT, update
    assert len(command_names()) == SKILL_COMMAND_COUNT, update
