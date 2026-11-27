"""Every MCP tool maps to a command.json entry and the reverse (decision 0001: tool name == commandName, byte for byte).

A mismatch fails silently: the plugin answers "method not found" for a tool whose name it does not register, and a
command with no tool is unreachable. command.json stays the source of truth.
"""

import json

from cem_revit_mcp.tools import ALL_TOOLS

from .paths import REPO

# Commands registered in command.json with no MCP tool, and why (docs/modules/toolset.md). Deliberate: tag_walls and
# tag_rooms were consolidated into the single tag_elements tool, and the C# side still serves both names. The TS server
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


def test_both_skills_give_the_tool_count_and_the_registrys_command_count():
    # Moved from the TS guards/modeller-pins.test.ts (the review fix batch, 2026-11-01): the counts the skills state.
    tools = len(ALL_TOOLS)
    commands = len(command_names())
    for skill in (".claude/skills/cem-aimodeler/SKILL.md", ".claude/skills/cem-revitmcp-dev/SKILL.md"):
        text = (REPO / skill).read_text(encoding="utf-8")
        assert f"{tools} MCP tools" in text, skill
        assert f"{commands} commands" in text, skill
