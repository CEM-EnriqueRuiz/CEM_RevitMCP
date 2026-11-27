"""JSON as the TS server wrote it (JSON.stringify): what the tools return as text, and what goes to Revit.

Revit's Newtonsoft writes doubles as 3000.0; JavaScript read that as the number 3000 and wrote it back as 3000. The
Python server keeps that, so a tool's text and a request's params are byte for byte what the TS server produced.
"""

from cem_revit_mcp.js_json import JsJson


def test_an_integral_float_is_written_without_its_fraction():
    assert JsJson.dumps({"elevation": 3000.0, "negative": -0.0, "big": 1e15}) == '{"elevation":3000,"negative":0,"big":1000000000000000}'


def test_other_numbers_keep_their_shortest_form():
    assert JsJson.dumps([0.5, 2.25, 0.000125, 12345678901234, True, None]) == "[0.5,2.25,0.000125,12345678901234,true,null]"


def test_indent_2_is_json_stringify_null_2():
    assert JsJson.dumps({"a": [1, {"b": []}], "c": {}}, indent=2) == '{\n  "a": [\n    1,\n    {\n      "b": []\n    }\n  ],\n  "c": {}\n}'


def test_text_is_not_ascii_escaped_but_control_characters_are():
    assert JsJson.dumps({"t": "Revisión € 漢字\n\x1b"}) == '{"t":"Revisión € 漢字\\n\\u001b"}'
