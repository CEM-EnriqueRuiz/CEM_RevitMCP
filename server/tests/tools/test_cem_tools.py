"""The input schemas of the cem_* tools: the Cemengal add-ins of the sibling CEM_RevitAPI repo reached through the MCP
(CEM_RevitMCP box: concepts/cemengal-addins-via-mcp.md). Ported from the TS tools/cem_tools.test.ts.

The inline swap is parsed in C# by CEM Swap's own SwapPresetStore; the schema keeps the LLM inside the shape and enums
that parser accepts (0025). The C# side (commandset/Services/Cemengal) runs only inside Revit and is exempt (0016).
"""

from .schema_case import SchemaCase


class TestCemOpenTool(SchemaCase):
    tool_name = "cem_open_tool"

    def test_accepts_no_tool_and_a_tool_label(self):
        assert self.accepts({})
        assert self.accepts({"tool": "CEM Swap"})

    def test_rejects_a_non_string_tool(self):
        assert not self.accepts({"tool": 3})


class TestCemSwapFindTypes(SchemaCase):
    tool_name = "cem_swap_find_types"

    def test_accepts_an_empty_and_a_fully_specified_search(self):
        assert self.accepts({})
        assert self.accepts({"text": "Placa", "placedOnly": True, "max": 20})

    def test_rejects_a_non_positive_or_fractional_max(self):
        assert not self.accepts({"max": 0})
        assert not self.accepts({"max": 2.5})


class TestCemSwapListPresets(SchemaCase):
    tool_name = "cem_swap_list_presets"

    def test_takes_no_arguments(self):
        assert self.accepts({})


class TestCemSwapRemoveTrial(SchemaCase):
    tool_name = "cem_swap_remove_trial"

    def test_takes_no_arguments(self):
        assert self.accepts({})


class TestCemSwapRun(SchemaCase):
    tool_name = "cem_swap_run"
    BASE = {"sources": [{"family": "F", "type": "A"}], "target": {"family": "F", "type": "B"}}

    def test_accepts_a_preset_by_name_trial_by_default(self):
        assert self.accepts({"preset": "Placas de anclaje"})
        assert self.accepts({"preset": "Placas de anclaje", "mode": "all", "maxPairs": 10})

    def test_accepts_an_inline_swap_in_the_swap_presets_json_shape(self):
        swap = {
            "sources": [{"family": "Old plate", "type": "200x200"}],
            "target": {"family": "New plate", "type": "200x200"},
            "links": [
                {"target": "CEM_Thickness", "targetScope": "Instance", "source": "Thickness", "sourceScope": "Type"},
                {"target": "CEM_Thread", "targetScope": "Instance", "constant": "M"},
                {"target": "CEM_Area", "targetScope": "Instance", "expression": "{Width} * {Height}"},
            ],
            "offset": {"x": 0, "y": 0, "z": -15, "rotationDegrees": 90},
            "conditions": [
                {"parameter": "Mark", "scope": "Instance", "action": "Exclude", "comparison": "Contains", "value": "TEMP"}
            ],
            "placement": {"mode": "OpeningCentres", "expectedCount": 4},
            "watches": [{"source": "Comments", "message": "The comment is not carried over"}],
        }
        assert self.accepts({"swap": swap, "mode": "trial"})

    def test_rejects_an_unknown_mode(self):
        assert not self.accepts({"preset": "x", "mode": "everything"})

    def test_rejects_an_inline_swap_without_sources_or_target(self):
        assert not self.accepts({"swap": {"target": {"family": "F", "type": "T"}}})
        assert not self.accepts({"swap": {"sources": [], "target": {"family": "F", "type": "T"}}})
        assert not self.accepts({"swap": {"sources": [{"family": "F", "type": "T"}]}})

    def test_rejects_values_outside_the_add_ins_enums(self):
        assert not self.accepts({"swap": {**self.BASE, "links": [{"target": "P", "targetScope": "Both"}]}})
        assert not self.accepts({"swap": {**self.BASE, "placement": {"mode": "Everywhere"}}})
        condition = {"parameter": "P", "comparison": "Like", "value": "x"}
        assert not self.accepts({"swap": {**self.BASE, "conditions": [condition]}})


class TestCemRulesApply(SchemaCase):
    tool_name = "cem_rules_apply"

    def test_accepts_no_arguments_and_a_detail_cap(self):
        assert self.accepts({})
        assert self.accepts({"maxDetails": 5})

    def test_rejects_a_non_positive_detail_cap(self):
        assert not self.accepts({"maxDetails": 0})
