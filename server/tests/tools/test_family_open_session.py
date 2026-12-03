"""family_open_session's input schema (CEM_RevitMCP box: modules/family-editing.md).

Ported from the TS tools/family_open_session.test.ts. hostDocument (QA-2, 2026-11-01): a second open by familyName
must not search the active family's nested families; the host defaults to the open project, and hostDocument names
another open document explicitly. The C# resolution is pinned in guards/test_modeller_pins.py.
"""

from .schema_case import SchemaCase


class TestFamilyOpenSession(SchemaCase):
    tool_name = "family_open_session"

    def test_accepts_an_empty_payload_the_active_family(self):
        assert self.accepts({})

    def test_accepts_a_family_by_name_with_an_explicit_host_document_and_keeps_it(self):
        assert self.parse({"familyName": "Motor", "hostDocument": "Operativa"})["hostDocument"] == "Operativa"

    def test_accepts_a_family_by_path(self):
        assert self.accepts({"familyPath": "C:\\families\\pump.rfa"})

    def test_rejects_a_non_string_host_document(self):
        assert not self.accepts({"familyName": "Motor", "hostDocument": 3})
