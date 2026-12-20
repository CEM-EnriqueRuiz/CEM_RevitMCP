#!/usr/bin/env bash
#
# run_service.sh -- start or stop the RevitMCP service on NES, beside CEM_API (CEMENGAL/CEM_Workspace#21).
#
# The service is `python -m cem_revit_mcp --transport service`: plain HTTP on 127.0.0.1:7445 only, reached through the
# VPN only (CEMENGAL/CEM_Workspace#41): CEM_APIProxy's Caddy forwards exactly /revit/mcp and /revit/connect to it.
# Starting and stopping is the same for every software's service (CEMENGAL/CEM_Workspace#68), so this is only Revit's
# names given to the shared script, CEM_PythonExtended/software_mcp/run_service.sh, which says the rest.
#
# Run from Git Bash on NES:
#     server/run_service.sh           start the service in the foreground; a service already on :7445 is replaced
#     server/run_service.sh --stop    stop the service
#
# Overrides (environment), as before: CEM_REVITMCP_PYTHON (default: server/.venv's python.exe),
# CEM_REVITMCP_SERVICE_PORT (7445) and CEM_REVITMCP_CEM_API_CERT (the certificate CEM_API presents, default
# CEM_APIProxy's certs/localhost-cert.pem).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHARED="$HERE/../../../CEM_PythonExtended/software_mcp/run_service.sh"
[[ -f "$SHARED" ]] || { printf '\033[31mERROR:\033[0m %s\n' "the shared script is missing: $SHARED (pull CEM_PythonExtended beside CEM_IA)" >&2; exit 1; }
exec bash "$SHARED" \
  --module cem_revit_mcp --label RevitMCP --path /revit --port 7445 --env CEM_REVITMCP --server-dir "$HERE" "$@"
