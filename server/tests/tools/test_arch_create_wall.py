"""arch_create_wall's input schema (arch_* domain): an array with at least one item, nested point/segment objects.

Ported from the TS tools/arch_create_wall.test.ts: the mm-in-mm-out point/segment contract.
"""

from .schema_case import SchemaCase

SEGMENT = {"start": {"x": 0, "y": 0, "z": 0}, "end": {"x": 5000, "y": 0, "z": 0}}


class TestArchCreateWall(SchemaCase):
    tool_name = "arch_create_wall"

    def test_accepts_a_minimal_single_segment_payload_relying_on_defaults(self):
        data = self.parse({"segments": [SEGMENT]})
        assert data is not None
        assert data["height"] == 3000
        assert data["baseOffset"] == 0
        assert data["flip"] is False

    def test_accepts_multiple_fully_specified_segments_plus_optional_fields(self):
        second = {"start": {"x": 5000, "y": 0, "z": 0}, "end": {"x": 5000, "y": 5000, "z": 0}}
        payload = {
            "segments": [{**SEGMENT, "height": 3500}, second],
            "typeName": "Generic - 200mm",
            "level": "Level 1",
            "height": 3000,
            "baseOffset": 100,
            "flip": True,
            "structural": True,
        }
        assert self.accepts(payload)

    def test_rejects_an_empty_segments_array(self):
        assert not self.accepts({"segments": []})

    def test_rejects_a_missing_required_field_segments(self):
        assert not self.accepts({})

    def test_rejects_a_segment_point_missing_a_coordinate(self):
        assert not self.accepts({"segments": [{"start": {"x": 0, "y": 0}, "end": {"x": 5000, "y": 0, "z": 0}}]})

    def test_rejects_a_wrong_type_for_a_coordinate(self):
        bad = {"start": {"x": "0", "y": 0, "z": 0}, "end": {"x": 5000, "y": 0, "z": 0}}
        assert not self.accepts({"segments": [bad]})
