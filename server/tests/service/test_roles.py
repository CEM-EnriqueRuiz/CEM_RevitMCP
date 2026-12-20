"""Tools by role (CEMENGAL/CEM_Workspace#21): lector reads, editor also changes the model, admin also runs any C#.

The service shows and runs only the tools a CEM_API role reaches. A tool's role is set in its own domain module, next to
its name; a tool that sets none is admin, so a new tool nobody classified is closed, never open.
"""

import ast

import pytest

from cem_mcp_service.roles import Role

from cem_revit_mcp.tools import ALL_TOOLS
from cem_revit_mcp.tools.base import RevitTool

from ..paths import SERVER

LECTOR = {
    "ai_element_filter", "analyze_model_statistics", "cem_swap_find_types", "cem_swap_list_presets",
    "coord_audit_model", "export_room_data", "export_view_image", "family_get_types", "find_elements",
    "get_available_family_types", "get_current_view_elements", "get_current_view_info", "get_element_geometry",
    "get_element_info", "get_element_parameters", "get_material_quantities", "get_selected_elements", "get_warnings",
    "list_parameters_for_category", "mep_get_system_info", "parent_link_extract_geometry",
    "parent_solid_to_member_params", "parent_validate_deviation", "say_hello", "take_screenshot", "viz_list_materials",
}
ADMIN = {"send_code_to_revit"}
TOOLS = {tool.name: tool for tool in ALL_TOOLS}


def test_the_roles_are_ordered_lector_editor_admin():
    assert Role.NAMES == ("lector", "editor", "admin")
    assert Role.reaches("admin", "lector") and Role.reaches("admin", "editor") and Role.reaches("admin", "admin")
    assert Role.reaches("editor", "lector") and Role.reaches("editor", "editor")
    assert not Role.reaches("editor", "admin")
    assert Role.reaches("lector", "lector")
    assert not Role.reaches("lector", "editor") and not Role.reaches("lector", "admin")


@pytest.mark.parametrize("unknown", ["", "Admin", "superuser", None, "guest"])
def test_an_unknown_user_role_reaches_nothing(unknown):
    assert not any(Role.reaches(unknown, role) for role in Role.NAMES)


def test_a_tool_that_sets_no_role_is_admin():
    tool = RevitTool(name="x", description="x", input_schema={"type": "object"}, failure="x failed")
    assert tool.role == "admin"


def test_a_tool_refuses_an_unknown_role():
    with pytest.raises(ValueError, match="role"):
        RevitTool(name="x", description="x", input_schema={"type": "object"}, failure="x failed", role="guest")


def test_the_read_tools_are_lector_send_code_is_admin_and_every_other_tool_is_editor():
    assert LECTOR <= TOOLS.keys() and ADMIN <= TOOLS.keys()
    expected = {name: "lector" if name in LECTOR else "admin" if name in ADMIN else "editor" for name in TOOLS}
    assert {name: tool.role for name, tool in TOOLS.items()} == expected
    assert len(TOOLS) == 125


def test_every_tool_sets_its_role_in_its_own_module():
    """The table is in the domain modules, beside each name: no tool takes the admin default by omission."""
    for module in sorted((SERVER / "cem_revit_mcp" / "tools").glob("*.py")):
        if module.name in ("__init__.py", "base.py"):
            continue
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            keywords = {k.arg: k.value for k in node.keywords}
            name = keywords.get("name")
            if isinstance(name, ast.Constant) and name.value in TOOLS:
                assert "role" in keywords, f"{module.name}: {name.value} sets no role"


def test_each_role_sees_its_tools():
    assert {t.name for t in ALL_TOOLS if Role.reaches("lector", t.role)} == LECTOR
    assert {t.name for t in ALL_TOOLS if Role.reaches("editor", t.role)} == TOOLS.keys() - ADMIN
    assert {t.name for t in ALL_TOOLS if Role.reaches("admin", t.role)} == TOOLS.keys()
