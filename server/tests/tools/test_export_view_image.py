"""export_view_image's input schema (Core flat name, Views folder; CEM_RevitMCP box: modules/toolset.md).

Ported from the TS tools/export_view_image.test.ts. One view of the active document to a PNG under
%TEMP%\\Cemengal\\RevitMCP\\images: by id or by name (the active view when neither), the pixel size, and an optional
detail level applied only for the export, accepted in any case and normalised (the TS zod preprocess). The C# side is
Revit-bound (0016); its rollback-only group and read access tag are pinned in guards/test_modeller_pins.py.
"""

from .schema_case import SchemaCase


class TestExportViewImage(SchemaCase):
    tool_name = "export_view_image"

    def test_accepts_an_empty_payload_the_active_view_at_the_default_size(self):
        data = self.parse({})
        assert data is not None
        assert data["pixelSize"] == 1600

    def test_accepts_a_view_by_id_a_pixel_size_and_a_detail_level(self):
        assert self.accepts({"viewId": 12345, "pixelSize": 2048, "detailLevel": "Fine"})

    def test_accepts_a_view_by_name(self):
        assert self.accepts({"viewName": "Front"})

    def test_accepts_the_detail_level_by_name_in_any_case_and_normalises_it(self):
        assert self.parse({"detailLevel": "coarse"})["detailLevel"] == "Coarse"
        assert self.accepts({"detailLevel": "MEDIUM"})

    def test_rejects_an_unknown_detail_level(self):
        assert not self.accepts({"detailLevel": "Ultra"})

    def test_rejects_a_pixel_size_out_of_range_or_not_an_integer(self):
        for pixel_size in (16, 20000, 800.5):
            assert not self.accepts({"pixelSize": pixel_size}), pixel_size

    def test_rejects_a_non_integer_view_id(self):
        assert not self.accepts({"viewId": 12.5})
