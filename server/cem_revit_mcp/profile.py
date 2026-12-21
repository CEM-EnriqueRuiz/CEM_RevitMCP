"""Revit's profile for the shared service core (cem_mcp_service, CEMENGAL/CEM_Workspace#68).

The service, its guard, the identity, the relay and the bridge are cem_mcp_service's, which names no software. Every
name that says "revit" (the routes, the port, the header, the refusal code, the two session tools, the variables, the
folder, the words a person reads) is here, unchanged from before #68: an add-in and a client of that day keep working.
"""

from cem_mcp_service.profile import SoftwareProfile

REVIT = SoftwareProfile(
    key="revit",
    path_prefix="/revit",  # /revit/mcp and /revit/connect
    default_port=7445,  # beside CEM_API's 7443 on NES; 443, 8443/8444 and 9443/9444 are taken
    server_name="cem-revitmcp",
    session_header="X-Cem-Revit-Session",
    vpn_only_code="revitmcp_vpn_only",
    sessions_tool="revit_sessions",
    use_session_tool="revit_use_session",
    sessions_tool_description=(
        "CEMENGAL TOOL (RevitMCP sessions, read-only) — the Revits you have connected to the RevitMCP service, one per "
        "Revit window you signed in with CEM_RevitMCP: id, machine, Revit process id, active document, and which one "
        "this connection is bound to. With several, bind one with revit_use_session before any other call."
    ),
    use_session_tool_description=(
        "CEMENGAL TOOL (RevitMCP sessions, read-only) — bind this connection to one of your connected Revits (an id "
        "from revit_sessions): every later Revit call goes to it, and fails if that Revit disconnects (never another "
        "one). Needed when you have several Revits connected."
    ),
    url_env="CEM_REVITMCP_HUB_URL",
    session_env="CEM_REVITMCP_SESSION",
    default_url="https://vpn.cemengal.app/revit/mcp",
    user_folder=("Cemengal", "RevitMCP"),
    logger="cem_revit_mcp",
    app="Revit",
    apps="Revits",
    an_app="a Revit",
    log_noun="revit",
    button="CEM_RevitMCP",
    sign_in="in Revit, press CEM_RevitMCP (Cemengal tab, panel CEM_AI) and sign in",
    service_label="RevitMCP",
    mcp_label="Revit MCP",
    session_file="session-token",
    max_sessions=8,
    call_timeout=120,  # connection.py's ATTEMPT_TIMEOUT
    concurrent_calls=1,  # Revit runs one command at a time
    max_message_bytes=16 * 1024 * 1024,  # uvicorn's own default, what the service took before #68
)
