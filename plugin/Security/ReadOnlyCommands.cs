using System;
using System.Collections.Generic;

namespace CEM_RevitMCP.Security
{
    /// <summary>
    /// The commands the local socket runs (CEMENGAL/CEM_Workspace#21, the user, 2026-11-30): the read-only ones, a
    /// lector's tools, since a command is its tool's name (decision 0001). The local socket is the default mode, this PC
    /// without a CEM sign-in, opened by the RevitAuth licence alone; any process of this Windows user that reads its
    /// token can call it, so the socket itself refuses the rest, whatever the Python side shows. Editing, and
    /// send_code_to_revit, go through the RevitMCP service, by the signed-in person's CEM role.
    /// A guard (server/tests/guards/test_read_only_pins.py) keeps this list equal to the tools whose role is lector.
    /// </summary>
    public static class ReadOnlyCommands
    {
        /// <summary>
        /// The refusal's JSON-RPC code: its own, never Unauthorized (-33200), which the Python client reads as a token
        /// mismatch and retries (found live). It is the code CEM_CSharpExtended's gate answers with
        /// (<c>CemJsonRpcGate.NotAllowed</c>, CEMENGAL/CEM_Workspace#68), which the local socket refuses through.
        /// </summary>
        public const int ErrorCode = -33201;

        public const string Refusal =
            "Read-only on this PC: this command changes the model. In Revit, press CEM_RevitMCP (Cemengal tab, panel CEM_AI) and sign in with your CEM account; your role's tools are then on the RevitMCP service.";

        /// <summary>The list, for the local socket's gate (<see cref="Core.SocketService"/>), which compares exactly.</summary>
        public static IEnumerable<string> All => Names;

        private static readonly HashSet<string> Names = new HashSet<string>(StringComparer.Ordinal)
        {
            "ai_element_filter",
            "analyze_model_statistics",
            "cem_swap_find_types",
            "cem_swap_list_presets",
            "coord_audit_model",
            "export_room_data",
            "export_view_image",
            "family_get_types",
            "find_elements",
            "get_available_family_types",
            "get_current_view_elements",
            "get_current_view_info",
            "get_element_geometry",
            "get_element_info",
            "get_element_parameters",
            "get_material_quantities",
            "get_selected_elements",
            "get_warnings",
            "list_parameters_for_category",
            "mep_get_system_info",
            "parent_link_extract_geometry",
            "parent_solid_to_member_params",
            "parent_validate_deviation",
            "say_hello",
            "take_screenshot",
            "viz_list_materials",
        };

        public static bool Allows(string method) => method != null && Names.Contains(method);
    }
}
