"""JSON written as the TypeScript server wrote it (JSON.stringify), for the text tools return and the requests sent.

Revit's Newtonsoft writes a double as 3000.0. JavaScript read that as the number 3000 and wrote it back as 3000, so
the TS server's tool text and request params never held an integral ".0". Python keeps the float and would write
3000.0; JsJson writes 3000, like the server it replaces. Non-ASCII text stays as is, as JSON.stringify leaves it.
"""

import json
import math
from typing import Any


class JsJson:
    @classmethod
    def dumps(cls, value: Any, indent: int | None = None) -> str:
        separators = (",", ": ") if indent else (",", ":")
        return json.dumps(cls._numbers_as_js(value), indent=indent, separators=separators, ensure_ascii=False, allow_nan=False)

    @classmethod
    def string(cls, value: Any) -> str:
        """JavaScript's String(value), for a value read from a result and put in a template string."""
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (int, float)):
            return cls.dumps(value)
        if isinstance(value, list):
            return ",".join("" if item is None else cls.string(item) for item in value)
        if isinstance(value, dict):
            return "[object Object]"
        return str(value)

    @classmethod
    def _numbers_as_js(cls, value: Any) -> Any:
        if isinstance(value, float) and math.isfinite(value) and value == int(value) and abs(value) < 1e21:
            return int(value)
        if isinstance(value, dict):
            return {key: cls._numbers_as_js(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._numbers_as_js(item) for item in value]
        return value
