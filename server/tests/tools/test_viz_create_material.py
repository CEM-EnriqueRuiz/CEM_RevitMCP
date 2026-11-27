"""viz_create_material's input schema (viz_*, Autodesk.Revit.DB.Visual): numeric bounds and a fixed-length array.

Ported from the TS tools/viz_create_material.test.ts: colorRgb 0-255 x3, transparency 0-100, shininess 0-128.
"""

from .schema_case import SchemaCase


class TestVizCreateMaterial(SchemaCase):
    tool_name = "viz_create_material"

    def test_accepts_a_minimal_payload_with_only_the_required_name(self):
        assert self.accepts({"name": "Concrete"})

    def test_accepts_a_fully_specified_payload_within_bounds(self):
        payload = {
            "name": "Steel",
            "colorRgb": [120, 120, 130],
            "transparency": 0,
            "shininess": 64,
            "smoothness": 50,
            "surfacePatternName": "Diagonal",
            "cutPatternName": "Solid black",
            "appearanceAssetName": "Metal - Brushed",
        }
        assert self.accepts(payload)

    def test_rejects_a_missing_required_field_name(self):
        assert not self.accepts({"transparency": 50})

    def test_rejects_color_rgb_with_fewer_than_3_entries(self):
        assert not self.accepts({"name": "Glass", "colorRgb": [10, 20]})

    def test_rejects_a_color_rgb_component_out_of_range(self):
        assert not self.accepts({"name": "Glass", "colorRgb": [10, 20, 300]})

    def test_rejects_transparency_out_of_range(self):
        assert not self.accepts({"name": "Glass", "transparency": 150})

    def test_rejects_shininess_out_of_range(self):
        assert not self.accepts({"name": "Glass", "shininess": 200})

    def test_rejects_a_non_integer_transparency(self):
        assert not self.accepts({"name": "Glass", "transparency": 50.5})
