"""The base of the schema tests: a tool's input contract, as the server applies it before any call reaches Revit.

`parse` is what the TS tests' `schema.safeParse` was: the tool's own preparation (case normalisation where the tool
has one, unknown keys stripped, defaults filled, then JSON Schema validation). It returns the arguments the handler
gets, or None when the input is refused.
"""

from cem_revit_mcp.tools import ALL_TOOLS

TOOLS = {tool.name: tool for tool in ALL_TOOLS}


class SchemaCase:
    tool_name = ""

    @classmethod
    def parse(cls, arguments):
        try:
            return TOOLS[cls.tool_name].prepare(arguments)
        except ValueError:
            return None

    @classmethod
    def accepts(cls, arguments) -> bool:
        return cls.parse(arguments) is not None
