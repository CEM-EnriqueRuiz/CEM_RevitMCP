"""mep_create_duct's input schema (mep_* domain): round diameter or rectangular width/height, all optional.

Ported from the TS tools/mep_create_duct.test.ts.
"""

from .schema_case import SchemaCase

RUN = {"start": {"x": 0, "y": 0, "z": 0}, "end": {"x": 3000, "y": 0, "z": 0}}


class TestMepCreateDuct(SchemaCase):
    tool_name = "mep_create_duct"

    def test_accepts_a_minimal_round_duct_segment(self):
        assert self.accepts({"segments": [{**RUN, "diameter": 200}]})

    def test_accepts_a_rectangular_duct_segment_with_optional_type_fields(self):
        payload = {
            "segments": [{**RUN, "width": 300, "height": 200}],
            "typeName": "Default",
            "systemTypeName": "Supply Air",
            "level": "Level 1",
        }
        assert self.accepts(payload)

    def test_accepts_a_segment_with_no_diameter_width_or_height(self):
        assert self.accepts({"segments": [RUN]})

    def test_rejects_an_empty_segments_array(self):
        assert not self.accepts({"segments": []})

    def test_rejects_a_missing_required_field_segments(self):
        assert not self.accepts({})

    def test_rejects_a_wrong_type_for_diameter(self):
        assert not self.accepts({"segments": [{**RUN, "diameter": "200"}]})
