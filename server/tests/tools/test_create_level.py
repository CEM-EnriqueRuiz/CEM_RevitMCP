"""create_level's input schema (Core domain): an array of objects, required vs optional vs defaulted fields.

Ported from the TS tools/create_level.test.ts. The schema is the request-shape contract the LLM fills in (mm in/out).
"""

from .schema_case import SchemaCase


class TestCreateLevel(SchemaCase):
    tool_name = "create_level"

    def test_accepts_a_minimal_valid_single_level_payload(self):
        assert self.accepts({"data": [{"name": "Level 2", "elevation": 3000}]})

    def test_accepts_a_fully_specified_level_payload(self):
        level = {
            "name": "Roof",
            "elevation": 9000,
            "description": "Top level",
            "isMainLevel": True,
            "isBuildingStory": False,
            "computationHeight": 100,
            "viewPlanOffset": 0,
            "viewSectionOffset": 0,
            "viewElevationOffset": 0,
            "createFloorPlan": True,
            "createCeilingPlan": False,
        }
        assert self.accepts({"data": [level]})

    def test_rejects_a_missing_required_field_elevation(self):
        assert not self.accepts({"data": [{"name": "Level 2"}]})

    def test_rejects_a_missing_required_field_name(self):
        assert not self.accepts({"data": [{"elevation": 3000}]})

    def test_rejects_a_wrong_type_for_elevation(self):
        assert not self.accepts({"data": [{"name": "Level 2", "elevation": "3000"}]})

    def test_rejects_a_missing_data_array(self):
        assert not self.accepts({})

    def test_fills_the_defaults_inside_each_level(self):
        level = self.parse({"data": [{"name": "Level 2", "elevation": 3000}]})["data"][0]
        assert level["isMainLevel"] is True
        assert level["createCeilingPlan"] is True
