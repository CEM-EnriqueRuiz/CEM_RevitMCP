"""What every tool shares: its published contract, the input preparation the TS server's zod did, and the call.

A tool is one command of command.json (decision 0001: tool name == commandName, byte for byte). Its input schema is
the JSON Schema the TS server published (draft-07, from zod-to-json-schema), kept as is so tools/list does not change.
Before a call, the arguments are prepared as zod parsed them: unknown keys stripped, defaults filled, then validated.
Bad input is an error result and never reaches Revit. Then the params are built as the TS handler built them, sent,
and the result returned as text (or, for some tools, their own content). A failure is a text block, never raised.
"""

import copy
from typing import Any, Protocol

from jsonschema import Draft7Validator
from mcp import types

from ..js_json import JsJson


class Connection(Protocol):
    async def call(self, command: str, params: dict | None = None) -> Any: ...


class InputSchema:
    """A tool's draft-07 input schema, applied the way zod applied the shape it came from."""

    def __init__(self, schema: dict):
        self.schema = schema
        self._validator = Draft7Validator(schema)

    def prepare(self, tool_name: str, arguments: dict | None) -> dict:
        args = self._apply(self.schema, copy.deepcopy(arguments if arguments is not None else {}))
        errors = sorted(self._validator.iter_errors(args), key=lambda e: list(e.absolute_path))
        if errors:
            problems = "; ".join(f"{'.'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in errors)
            raise ValueError(f"Input validation error: Invalid arguments for tool {tool_name}: {problems}")
        return args

    def _resolve(self, node: dict) -> dict:
        while isinstance(node, dict) and "$ref" in node:
            target: Any = self.schema
            for part in node["$ref"].lstrip("#/").split("/"):
                target = target[part]
            node = target
        return node

    def _apply(self, node: dict, value: Any) -> Any:
        """zod's object parse: the shape's keys in its order, unknown keys stripped, missing ones given their
        default; then the same inside every nested object and array item."""
        node = self._resolve(node)
        if isinstance(value, dict) and "properties" in node:
            properties = node["properties"]
            shaped = {}
            for key, child in properties.items():
                if key in value:
                    shaped[key] = self._apply(child, value[key])
                elif "default" in self._resolve(child):
                    shaped[key] = copy.deepcopy(self._resolve(child)["default"])
            if node.get("additionalProperties") is not False:
                shaped.update({k: v for k, v in value.items() if k not in properties})
            return shaped
        if isinstance(value, list) and isinstance(node.get("items"), dict):
            return [self._apply(node["items"], item) for item in value]
        return value


class _Missing:
    """An argument the caller left out: the TS handler's `undefined`, dropped from the params by JSON.stringify."""


MISSING = _Missing()


def js_truthy(value: Any) -> bool:
    """JavaScript's truthiness: an empty list or object is true, only these are false."""
    return not (value is MISSING or value is None or value is False or value == "" or (isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0))


class Arg:
    """`args.x`: the argument as given; left out when the caller left it out."""

    def value(self, args: dict, key: str) -> Any:
        return args.get(key, MISSING)


class ArgOr(Arg):
    """`args.x ?? default`: the default when the argument is missing or null."""

    def __init__(self, default: Any):
        self.default = default

    def value(self, args: dict, key: str) -> Any:
        given = args.get(key, MISSING)
        return copy.deepcopy(self.default) if given is MISSING or given is None else given


class ArgOrIfFalsy(ArgOr):
    """`args.x || default`: the default when the argument is falsy in JavaScript (0, "", false, null, missing)."""

    def value(self, args: dict, key: str) -> Any:
        given = args.get(key, MISSING)
        return given if js_truthy(given) else copy.deepcopy(self.default)


class Fixed(Arg):
    """A constant the handler always sends."""

    def __init__(self, constant: Any):
        self.constant = constant

    def value(self, args: dict, key: str) -> Any:
        return copy.deepcopy(self.constant)


class Params:
    """How a tool turns its prepared arguments into the command's params: the TS handler's object literal.

    `spread=True` starts from every argument (`{...args}`, or `args` itself), and the fields then replace or add keys
    in place; `spread=False` sends only the fields. A field left out by the caller is not sent.
    """

    def __init__(self, spread: bool = True, **fields: Arg):
        self.spread = spread
        self.fields = fields

    def build(self, args: dict) -> dict:
        params = dict(args) if self.spread else {}
        for key, field in self.fields.items():
            params[key] = field.value(args, key)
        return {key: value for key, value in params.items() if value is not MISSING}


class Role:
    """CEM_API's user roles, in order (CEMENGAL/CEM_Workspace#21): a lector reads, an editor also changes the model, an
    admin also runs any C# (send_code_to_revit). A role reaches its own tools and every lower role's; a role CEM_API
    does not define reaches nothing."""

    NAMES = ("lector", "editor", "admin")

    @classmethod
    def reaches(cls, user_role: str | None, tool_role: str) -> bool:
        if user_role not in cls.NAMES or tool_role not in cls.NAMES:
            return False
        return cls.NAMES.index(user_role) >= cls.NAMES.index(tool_role)


class RevitTool:
    """One MCP tool: one Revit command, sent with the TS handler's params and reported with its words.

    `role` is the lowest CEM_API role that may see and call it through the service (service.py). Left out, it is admin: a tool
    nobody classified is closed. The local transports (stdio, loopback HTTP) are the default mode, a lector's tools only
    (server.ReadOnlyMcpServer).
    """

    def __init__(
        self,
        name: str,
        description: str,
        input_schema: dict,
        failure: str,
        params: Params | None = None,
        role: str = "admin",
    ):
        if role not in Role.NAMES:
            raise ValueError(f"Tool {name}: unknown role {role!r}; one of {', '.join(Role.NAMES)}")
        self.role = role
        self.name = name
        self.description = description
        self.input_schema = input_schema
        self.failure = failure  # the TS handler's error prefix: "<failure>: <reason>"
        self.params = params or Params()
        self._schema = InputSchema(input_schema)

    def definition(self) -> types.Tool:
        return types.Tool(
            name=self.name,
            description=self.description,
            inputSchema=self.input_schema,
            execution=types.ToolExecution(taskSupport="forbidden"),
        )

    def normalise(self, arguments: dict) -> dict:
        """What a tool accepts beyond its schema before validation (zod's preprocess). None by default."""
        return arguments

    def prepare(self, arguments: dict | None) -> dict:
        """The arguments as the handler gets them; ValueError for input the schema refuses."""
        return self._schema.prepare(self.name, self.normalise(dict(arguments or {})))

    def refusal(self, args: dict) -> str | None:
        """A reason to answer without calling Revit, checked before the call. None by default."""
        return None

    async def run(self, connection: Connection, arguments: dict | None) -> list[types.ContentBlock]:
        args = self.prepare(arguments)  # bad input raises: the server returns it as an error result
        refused = self.refusal(args)
        if refused:
            return [self.text(refused)]
        try:
            result = await connection.call(self.name, self.params.build(args))
            return self.content(result)
        except Exception as error:  # never raise out of a handler: a text block, as the TS server did
            return [self.text(f"{self.failure}: {error}")]

    def content(self, result: Any) -> list[types.ContentBlock]:
        """The result as the TS handler returned it: JSON.stringify(result, null, 2)."""
        return [self.text(JsJson.dumps(result, indent=2))]

    @staticmethod
    def text(text: str) -> types.TextContent:
        return types.TextContent(type="text", text=text)
