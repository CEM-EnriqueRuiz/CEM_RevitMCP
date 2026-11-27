"""family_add_parameter's input schema (family_* domain): enums and defaults.

Ported from the TS tools/family_add_parameter.test.ts: one of the small composable family tools (0009).
"""

from .schema_case import SchemaCase


class TestFamilyAddParameter(SchemaCase):
    tool_name = "family_add_parameter"

    def test_accepts_a_minimal_valid_payload_relying_on_defaults(self):
        data = self.parse({"name": "Width"})
        assert data is not None
        assert data["dataType"] == "Text"
        assert data["group"] == "Data"
        assert data["isInstance"] is False

    def test_accepts_a_fully_specified_payload_with_a_formula(self):
        payload = {"name": "Height", "dataType": "Length", "group": "Dimensions", "isInstance": True, "formula": "Width * 2"}
        assert self.accepts(payload)

    def test_rejects_a_missing_required_field_name(self):
        assert not self.accepts({"dataType": "Length"})

    def test_rejects_a_data_type_outside_the_enum(self):
        assert not self.accepts({"name": "Width", "dataType": "Currency"})

    def test_rejects_a_group_outside_the_enum(self):
        assert not self.accepts({"name": "Width", "group": "NotARealGroup"})

    def test_rejects_a_wrong_type_for_is_instance(self):
        assert not self.accepts({"name": "Width", "isInstance": "true"})
